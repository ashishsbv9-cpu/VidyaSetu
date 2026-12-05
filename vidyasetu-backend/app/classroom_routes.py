import csv
import io
import json
import re
import secrets
import sqlite3
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Callable, Optional

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field

from app.auth import decode_access_token, extract_bearer_token
from app.db import get_conn as _default_get_conn
from app.engine import WHY_MESSAGES
from app.question_gen import has_target_script, translate_chunks_batch

router = APIRouter(prefix="/api/classrooms", tags=["classrooms"])

JOIN_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_TOPIC_STOPWORDS = {
    "class", "grade", "chapter", "topic", "unit", "and", "the", "for", "with", "from", "into",
}

# Allows unit tests to swap in a temporary SQLite connection factory cleanly.
_conn_provider: Callable[[], sqlite3.Connection] = _default_get_conn


def set_connection_provider(provider: Callable[[], sqlite3.Connection]) -> None:
    global _conn_provider
    _conn_provider = provider


def _get_conn() -> sqlite3.Connection:
    return _conn_provider()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _normalize_code(code: str) -> str:
    return re.sub(r"\s+", "", code or "").upper()


def _generate_join_code(subject_name: str) -> str:
    prefix_chars = [c for c in subject_name.upper() if c in JOIN_ALPHABET]
    prefix = "".join(prefix_chars[:4])
    needed = 6 - len(prefix)
    suffix = "".join(secrets.choice(JOIN_ALPHABET) for _ in range(needed))
    return (prefix + suffix)[:6]


def _extract_topic_keywords(topic: str, subject_name: str = "") -> list[str]:
    words = re.findall(r"[A-Za-z0-9]{3,}", f"{topic} {subject_name}".lower())
    seen: set[str] = set()
    keywords: list[str] = []
    for w in words:
        if w not in _TOPIC_STOPWORDS and w not in seen:
            seen.add(w)
            keywords.append(w)
    return keywords


def _parse_iso_dt(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


class ClassroomCreateRequest(BaseModel):
    subject_name: str = Field(min_length=1, max_length=120)
    topic: str = Field(min_length=1, max_length=160)
    grade: Optional[str] = Field(default=None, max_length=20)
    section: Optional[str] = Field(default=None, max_length=20)
    teacher_id: Optional[str] = Field(default=None, max_length=120)
    teacher_name: Optional[str] = Field(default=None, max_length=120)


class ClassroomJoinRequest(BaseModel):
    student_id: str = Field(min_length=1, max_length=120)
    join_code: str = Field(min_length=1, max_length=16)


def _resolve_auth_user(conn: sqlite3.Connection, authorization: Optional[str]) -> Optional[dict]:
    token = extract_bearer_token(authorization)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        return None
    try:
        row = conn.execute(
            "SELECT id, role, display_name FROM users WHERE id = ?",
            (payload["sub"],),
        ).fetchone()
        return dict(row) if row else {"id": payload["sub"], "role": payload.get("role"), "display_name": None}
    except sqlite3.OperationalError:
        return {"id": payload["sub"], "role": payload.get("role"), "display_name": None}


def verify_classroom_access(
    conn: sqlite3.Connection,
    classroom_id: str,
    student_id: Optional[str] = None,
    syllabus_file: Optional[str] = None,
) -> sqlite3.Row:
    cls = conn.execute("SELECT * FROM classrooms WHERE id = ?", (classroom_id,)).fetchone()
    if not cls:
        raise HTTPException(status_code=404, detail="Classroom not found.")

    if student_id:
        member = conn.execute(
            "SELECT 1 FROM classroom_memberships WHERE classroom_id = ? AND student_id = ?",
            (classroom_id, student_id),
        ).fetchone()
        if not member:
            raise HTTPException(
                status_code=403,
                detail="Access denied: you must join this classroom first.",
            )

    if syllabus_file:
        bound = conn.execute(
            "SELECT 1 FROM classroom_files WHERE classroom_id = ? AND syllabus_file = ?",
            (classroom_id, syllabus_file),
        ).fetchone()
        if not bound:
            raise HTTPException(
                status_code=403,
                detail="Access denied: this study file does not belong to the selected classroom.",
            )
    return cls


def _row_to_classroom(row: sqlite3.Row, student_count: int = 0) -> dict:
    keys = row.keys()
    return {
        "id": row["id"],
        "subject_name": row["subject_name"],
        "topic": row["topic"],
        "grade": row["grade"],
        "section": row["section"],
        "join_code": row["join_code"],
        "teacher_id": row["teacher_id"] if "teacher_id" in keys else None,
        "teacher_name": row["teacher_name"] if "teacher_name" in keys else None,
        "created_at": row["created_at"],
        "student_count": student_count,
    }


def _find_classroom_by_code(conn: sqlite3.Connection, join_code: str) -> sqlite3.Row:
    code = _normalize_code(join_code)
    if not code:
        raise HTTPException(status_code=422, detail="Join code cannot be empty.")
    row = conn.execute(
        "SELECT * FROM classrooms WHERE UPPER(join_code) = ?",
        (code,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Classroom '{code}' not found.")
    return row


@router.post("/create")
def create_classroom(
    req: ClassroomCreateRequest,
    authorization: Optional[str] = Header(default=None),
):
    subject_name = req.subject_name.strip()
    topic = req.topic.strip()
    grade = req.grade.strip() if req.grade and req.grade.strip() else None
    section = req.section.strip() if req.section and req.section.strip() else None
    if not subject_name or not topic:
        raise HTTPException(status_code=422, detail="subject_name and topic are required.")

    conn = _get_conn()
    try:
        auth_user = _resolve_auth_user(conn, authorization)
        teacher_id = (
            (req.teacher_id or "").strip()
            or (auth_user["id"] if auth_user and auth_user.get("role") == "teacher" else None)
        )
        teacher_name = (
            (req.teacher_name or "").strip()
            or (auth_user.get("display_name") if auth_user and auth_user.get("role") == "teacher" else None)
        )

        cur = conn.cursor()
        classroom_id = f"cls_{uuid.uuid4().hex[:12]}"
        created_at = _utc_now_iso()

        for _ in range(30):
            code = _generate_join_code(subject_name)
            try:
                cur.execute(
                    """
                    INSERT INTO classrooms (id, subject_name, topic, grade, section, join_code, teacher_id, teacher_name, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (classroom_id, subject_name, topic, grade, section, code, teacher_id, teacher_name, created_at),
                )
                conn.commit()
                row = cur.execute("SELECT * FROM classrooms WHERE id = ?", (classroom_id,)).fetchone()
                return _row_to_classroom(row, student_count=0)
            except sqlite3.IntegrityError:
                continue
        raise HTTPException(status_code=409, detail="Could not allocate a unique join code; please retry.")
    finally:
        conn.close()


@router.get("")
def list_classrooms(
    grade: Optional[str] = None,
    subject: Optional[str] = None,
    topic: Optional[str] = None,
    teacher_id: Optional[str] = None,
):
    conn = _get_conn()
    try:
        query = """
            SELECT c.*, COUNT(m.id) AS student_count
            FROM classrooms c
            LEFT JOIN classroom_memberships m ON m.classroom_id = c.id
            WHERE 1=1
        """
        params: list[str] = []
        if grade and grade.strip():
            query += " AND LOWER(COALESCE(c.grade, '')) = LOWER(?)"
            params.append(grade.strip())
        if subject and subject.strip():
            query += " AND LOWER(c.subject_name) LIKE LOWER(?)"
            params.append(f"%{subject.strip()}%")
        if topic and topic.strip():
            query += " AND LOWER(c.topic) LIKE LOWER(?)"
            params.append(f"%{topic.strip()}%")
        if teacher_id and teacher_id.strip():
            query += " AND c.teacher_id = ?"
            params.append(teacher_id.strip())
        query += " GROUP BY c.id ORDER BY c.created_at DESC"

        rows = conn.execute(query, params).fetchall()
        return {
            "classrooms": [_row_to_classroom(r, int(r["student_count"] or 0)) for r in rows]
        }
    finally:
        conn.close()


@router.post("/join")
def join_classroom(req: ClassroomJoinRequest):
    student_id = req.student_id.strip()
    if not student_id:
        raise HTTPException(status_code=422, detail="student_id is required.")

    conn = _get_conn()
    try:
        classroom = _find_classroom_by_code(conn, req.join_code)
        existing = conn.execute(
            "SELECT id, joined_at FROM classroom_memberships WHERE classroom_id = ? AND student_id = ?",
            (classroom["id"], student_id),
        ).fetchone()
        already_joined = existing is not None
        if not already_joined:
            conn.execute(
                """
                INSERT INTO classroom_memberships (id, classroom_id, student_id, joined_at)
                VALUES (?, ?, ?, ?)
                """,
                (f"mem_{uuid.uuid4().hex[:12]}", classroom["id"], student_id, _utc_now_iso()),
            )
            conn.commit()

        count_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM classroom_memberships WHERE classroom_id = ?",
            (classroom["id"],),
        ).fetchone()
        return {
            "already_joined": already_joined,
            "classroom": _row_to_classroom(classroom, int(count_row["cnt"] if count_row else 1)),
        }
    finally:
        conn.close()


@router.get("/student/{student_id}")
def list_student_classrooms(student_id: str):
    clean_id = student_id.strip()
    if not clean_id:
        raise HTTPException(status_code=422, detail="student_id is required.")

    conn = _get_conn()
    try:
        rows = conn.execute(
            """
            SELECT c.*, m.joined_at,
                   (SELECT COUNT(*) FROM classroom_memberships m2 WHERE m2.classroom_id = c.id) AS student_count
            FROM classroom_memberships m
            JOIN classrooms c ON c.id = m.classroom_id
            WHERE m.student_id = ?
            ORDER BY m.joined_at DESC
            """,
            (clean_id,),
        ).fetchall()
        items = []
        for r in rows:
            item = _row_to_classroom(r, int(r["student_count"] or 0))
            item["joined_at"] = r["joined_at"]
            items.append(item)
        return {"student_id": clean_id, "classrooms": items}
    finally:
        conn.close()


@router.get("/{join_code}/materials")
def get_classroom_materials(
    join_code: str,
    student_id: Optional[str] = None,
    strict: bool = False,
    language: str = "en",
    authorization: Optional[str] = Header(default=None),
):
    conn = _get_conn()
    try:
        classroom = _find_classroom_by_code(conn, join_code)
        auth_user = _resolve_auth_user(conn, authorization)
        effective_student_id = (
            student_id.strip()
            if student_id and student_id.strip()
            else (auth_user["id"] if auth_user and auth_user.get("role") == "student" else None)
        )
        if effective_student_id:
            verify_classroom_access(conn, classroom["id"], student_id=effective_student_id)

        count_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM classroom_memberships WHERE classroom_id = ?",
            (classroom["id"],),
        ).fetchone()
        cls_dict = _row_to_classroom(classroom, int(count_row["cnt"] if count_row else 0))

        # Private classroom files (encapsulated strictly to this classroom_id)
        try:
            cf_rows = conn.execute(
                """
                SELECT cf.syllabus_file, cf.display_filename, cf.topic, cf.uploaded_by, cf.created_at,
                       COALESCE(sf.chunk_count, 0) AS chunk_count,
                       COALESCE(sf.question_count, 0) AS question_count,
                       COALESCE(sf.route, 'uploaded') AS route
                FROM classroom_files cf
                LEFT JOIN syllabus_files sf ON sf.filename = cf.syllabus_file
                WHERE cf.classroom_id = ?
                ORDER BY cf.created_at DESC
                """,
                (classroom["id"],),
            ).fetchall()
        except sqlite3.OperationalError:
            cf_rows = conn.execute(
                "SELECT syllabus_file, display_filename, topic, uploaded_by, created_at FROM classroom_files WHERE classroom_id = ? ORDER BY created_at DESC",
                (classroom["id"],),
            ).fetchall()

        files_out = [dict(r) for r in cf_rows]
        bound_filenames = [f["syllabus_file"] for f in files_out]

        chunk_cols = {r["name"] for r in conn.execute("PRAGMA table_info(chunks)").fetchall()}
        has_text_kn = "text_kn" in chunk_cols
        sel_cols = (
            "id, syllabus_file, concept_id, misconception_tag, text_en, text_hi, text_kn, source_label, page, enabled"
            if has_text_kn
            else "id, syllabus_file, concept_id, misconception_tag, text_en, text_hi, source_label, page, enabled"
        )

        ws_bound = [
            dict(r)
            for r in conn.execute(
                """
                SELECT w.id, w.topic, w.items_json, w.status, w.teacher_note, w.approved_at
                FROM classroom_worksheets cw
                JOIN worksheets w ON w.id = cw.worksheet_id
                WHERE cw.classroom_id = ? AND w.status IN ('approved', 'edited')
                ORDER BY w.id DESC
                """,
                (classroom["id"],),
            ).fetchall()
        ]

        if bound_filenames or strict:
            if bound_filenames:
                placeholders = ",".join("?" for _ in bound_filenames)
                chunks_out = [
                    dict(r)
                    for r in conn.execute(
                        f"SELECT {sel_cols} "
                        f"FROM chunks WHERE enabled = 1 AND syllabus_file IN ({placeholders}) ORDER BY syllabus_file ASC, page ASC, id ASC",
                        bound_filenames,
                    ).fetchall()
                ]
            else:
                chunks_out = []

            if language in ("hi", "kn") and chunks_out:
                to_translate = [
                    ch
                    for ch in chunks_out[:6]
                    if (
                        (language == "hi" and not has_target_script(str(ch.get("text_hi") or ""), "hi"))
                        or (language == "kn" and not has_target_script(str(ch.get("text_kn") or ""), "kn"))
                    )
                ]
                if to_translate:
                    tr_map = translate_chunks_batch(to_translate, language)
                    if tr_map:
                        for ch in chunks_out:
                            cid = int(ch["id"])
                            if cid in tr_map:
                                if language == "hi":
                                    ch["text_hi"] = tr_map[cid]
                                    conn.execute("UPDATE chunks SET text_hi = ? WHERE id = ?", (tr_map[cid], cid))
                                elif has_text_kn:
                                    ch["text_kn"] = tr_map[cid]
                                    conn.execute("UPDATE chunks SET text_kn = ? WHERE id = ?", (tr_map[cid], cid))
                        conn.commit()

            return {
                "classroom": cls_dict,
                "match_mode": "classroom_encapsulated",
                "worksheet_match_mode": "classroom_encapsulated",
                "files": files_out,
                "chunks": chunks_out,
                "worksheets": ws_bound,
            }

        # Standalone non-strict compatibility when no classroom_files exist yet anywhere
        has_any_bound_files = conn.execute("SELECT 1 FROM classroom_files LIMIT 1").fetchone() is not None
        if has_any_bound_files:
            return {
                "classroom": cls_dict,
                "match_mode": "classroom_encapsulated",
                "worksheet_match_mode": "classroom_encapsulated",
                "files": [],
                "chunks": [],
                "worksheets": ws_bound,
            }

        keywords = _extract_topic_keywords(classroom["topic"], classroom["subject_name"])
        all_chunks = [
            dict(r)
            for r in conn.execute(
                "SELECT id, syllabus_file, concept_id, misconception_tag, text_en, text_hi, source_label, page, enabled "
                "FROM chunks WHERE enabled = 1 ORDER BY page ASC, id ASC"
            ).fetchall()
        ]
        if keywords:
            matched_chunks = [
                ch
                for ch in all_chunks
                if any(
                    kw
                    in " ".join(
                        [
                            str(ch.get("syllabus_file") or ""),
                            str(ch.get("source_label") or ""),
                            str(ch.get("concept_id") or ""),
                            str(ch.get("text_en") or ""),
                            str(ch.get("text_hi") or ""),
                        ]
                    ).lower()
                    for kw in keywords
                )
            ]
        else:
            matched_chunks = []

        chunks_out = matched_chunks if matched_chunks else []
        match_mode = "topic_keyword" if matched_chunks else "empty"

        all_worksheets = [
            dict(r)
            for r in conn.execute(
                "SELECT id, topic, items_json, status, teacher_note, approved_at "
                "FROM worksheets WHERE status IN ('approved', 'edited') ORDER BY id DESC"
            ).fetchall()
        ]
        matched_ws = (
            [
                ws
                for ws in all_worksheets
                if any(
                    kw in f"{ws.get('topic') or ''} {ws.get('items_json') or ''}".lower()
                    for kw in keywords
                )
            ]
            if keywords
            else []
        )
        ws_out = matched_ws if matched_ws else []
        ws_match_mode = "topic_keyword" if matched_ws else "empty"

        return {
            "classroom": cls_dict,
            "match_mode": match_mode,
            "worksheet_match_mode": ws_match_mode,
            "files": files_out,
            "chunks": chunks_out,
            "worksheets": ws_out,
        }
    finally:
        conn.close()


def _compute_monitor_payload(conn: sqlite3.Connection, join_code: str) -> dict:
    classroom = _find_classroom_by_code(conn, join_code)
    members = conn.execute(
        """
        SELECT m.student_id, m.joined_at, s.display_name, s.language
        FROM classroom_memberships m
        LEFT JOIN students s ON s.id = m.student_id
        WHERE m.classroom_id = ?
        ORDER BY m.joined_at ASC
        """,
        (classroom["id"],),
    ).fetchall()

    enrolled_ids = [m["student_id"] for m in members]
    cls_dict = _row_to_classroom(classroom, len(enrolled_ids))

    misc_dist = {f"M{i}": 0 for i in range(1, 6)}
    routes_used: Counter[str] = Counter()
    latencies: list[int] = []
    student_rows: list[dict] = []

    pre_vals: list[float] = []
    post_vals: list[float] = []
    delta_vals: list[float] = []
    active_count = 0

    has_classroom_scope = (
        conn.execute(
            """
            SELECT 1 FROM classroom_files WHERE classroom_id = ?
            UNION ALL
            SELECT 1 FROM classroom_sessions WHERE classroom_id = ?
            LIMIT 1
            """,
            (classroom["id"], classroom["id"]),
        ).fetchone()
        is not None
    )

    for m in members:
        sid = m["student_id"]
        if has_classroom_scope:
            pre_row = conn.execute(
                """
                SELECT s.score, s.started_at FROM sessions s
                WHERE s.student_id = ? AND s.phase = 'pre'
                  AND (
                    s.id IN (SELECT session_id FROM classroom_sessions WHERE classroom_id = ?)
                    OR s.syllabus_file IN (SELECT syllabus_file FROM classroom_files WHERE classroom_id = ?)
                  )
                ORDER BY s.id DESC LIMIT 1
                """,
                (sid, classroom["id"], classroom["id"]),
            ).fetchone()
            post_row = conn.execute(
                """
                SELECT s.score, s.started_at FROM sessions s
                WHERE s.student_id = ? AND s.phase = 'post'
                  AND (
                    s.id IN (SELECT session_id FROM classroom_sessions WHERE classroom_id = ?)
                    OR s.syllabus_file IN (SELECT syllabus_file FROM classroom_files WHERE classroom_id = ?)
                  )
                ORDER BY s.id DESC LIMIT 1
                """,
                (sid, classroom["id"], classroom["id"]),
            ).fetchone()
            latest_sess = conn.execute(
                """
                SELECT s.started_at FROM sessions s
                WHERE s.student_id = ?
                  AND (
                    s.id IN (SELECT session_id FROM classroom_sessions WHERE classroom_id = ?)
                    OR s.syllabus_file IN (SELECT syllabus_file FROM classroom_files WHERE classroom_id = ?)
                  )
                ORDER BY s.id DESC LIMIT 1
                """,
                (sid, classroom["id"], classroom["id"]),
            ).fetchone()
            resp_rows = conn.execute(
                """
                SELECT r.misconception_id, r.correct, r.created_at
                FROM responses r
                JOIN sessions s ON s.id = r.session_id
                WHERE s.student_id = ?
                  AND (
                    s.id IN (SELECT session_id FROM classroom_sessions WHERE classroom_id = ?)
                    OR s.syllabus_file IN (SELECT syllabus_file FROM classroom_files WHERE classroom_id = ?)
                  )
                ORDER BY r.id DESC
                """,
                (sid, classroom["id"], classroom["id"]),
            ).fetchall()
        else:
            pre_row = conn.execute(
                "SELECT score, started_at FROM sessions WHERE student_id = ? AND phase = 'pre' ORDER BY id DESC LIMIT 1",
                (sid,),
            ).fetchone()
            post_row = conn.execute(
                "SELECT score, started_at FROM sessions WHERE student_id = ? AND phase = 'post' ORDER BY id DESC LIMIT 1",
                (sid,),
            ).fetchone()
            latest_sess = conn.execute(
                "SELECT started_at FROM sessions WHERE student_id = ? ORDER BY id DESC LIMIT 1",
                (sid,),
            ).fetchone()
            resp_rows = conn.execute(
                """
                SELECT r.misconception_id, r.correct, r.created_at
                FROM responses r
                JOIN sessions s ON s.id = r.session_id
                WHERE s.student_id = ?
                ORDER BY r.id DESC
                """,
                (sid,),
            ).fetchall()

        dec_rows = conn.execute(
            "SELECT route, latency_ms, ts FROM decisions WHERE student_id = ?",
            (sid,),
        ).fetchall()

        pre_score = float(pre_row["score"]) if pre_row and pre_row["score"] is not None else None
        post_score = float(post_row["score"]) if post_row and post_row["score"] is not None else None
        delta = (
            round(post_score - pre_score, 1)
            if (pre_score is not None and post_score is not None)
            else None
        )

        attempts = len(resp_rows)
        student_misc_counts: Counter[str] = Counter()
        for rr in resp_rows:
            mid = rr["misconception_id"]
            if mid:
                student_misc_counts[mid] += 1
                if mid in misc_dist:
                    misc_dist[mid] += 1

        top_misc = student_misc_counts.most_common(1)[0][0] if student_misc_counts else None

        timestamps: list[str] = []
        if latest_sess and latest_sess["started_at"]:
            timestamps.append(str(latest_sess["started_at"]))
        if resp_rows and resp_rows[0]["created_at"]:
            timestamps.append(str(resp_rows[0]["created_at"]))
        for dr in dec_rows:
            route_raw = str(dr["route"] or "local")
            if route_raw.startswith("groq:"):
                routes_used["groq"] += 1
            elif route_raw.startswith("ollama:"):
                routes_used["ollama"] += 1
            elif "fallback" in route_raw:
                routes_used["fallback"] += 1
            else:
                routes_used["local"] += 1
            if dr["latency_ms"] is not None and int(dr["latency_ms"]) > 0:
                latencies.append(int(dr["latency_ms"]))
            if dr["ts"]:
                timestamps.append(str(dr["ts"]))

        parsed_dts = [dt for dt in (_parse_iso_dt(t) for t in timestamps) if dt is not None]
        last_active = max(parsed_dts).isoformat() if parsed_dts else None

        max_same_misc = student_misc_counts.most_common(1)[0][1] if student_misc_counts else 0
        if attempts == 0 and pre_score is None and post_score is None:
            status_flag = "not_started"
        else:
            active_count += 1
            if (delta is not None and delta <= 0) or max_same_misc >= 2:
                status_flag = "needs_help"
            elif delta is not None and delta > 0:
                status_flag = "improving"
            else:
                status_flag = "in_progress"

        if pre_score is not None:
            pre_vals.append(pre_score)
        if post_score is not None:
            post_vals.append(post_score)
        if delta is not None:
            delta_vals.append(delta)

        student_rows.append(
            {
                "student_id": sid,
                "display_name": m["display_name"] or sid,
                "language": m["language"] or "en",
                "pre_score": pre_score,
                "post_score": post_score,
                "delta": delta,
                "attempts": attempts,
                "top_misconception": top_misc,
                "misconception_counts": dict(student_misc_counts),
                "last_active": last_active,
                "status": status_flag,
            }
        )

    summary = {
        "enrolled_count": len(enrolled_ids),
        "active_count": active_count,
        "avg_pre": round(sum(pre_vals) / len(pre_vals), 1) if pre_vals else None,
        "avg_post": round(sum(post_vals) / len(post_vals), 1) if post_vals else None,
        "avg_delta": round(sum(delta_vals) / len(delta_vals), 1) if delta_vals else None,
        "misconception_distribution": misc_dist,
        "routes_used": dict(routes_used),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
    }

    return {"classroom": cls_dict, "summary": summary, "students": student_rows}


@router.get("/{join_code}/monitor")
def monitor_classroom(join_code: str):
    conn = _get_conn()
    try:
        return _compute_monitor_payload(conn, join_code)
    finally:
        conn.close()


@router.get("/{join_code}/insights")
def classroom_insights(join_code: str):
    conn = _get_conn()
    try:
        monitor = _compute_monitor_payload(conn, join_code)
        cls = monitor["classroom"]
        students = monitor["students"]
        summary = monitor["summary"]
        now = datetime.now(timezone.utc)

        flagged: list[dict] = []
        misc_students: dict[str, set[str]] = {f"M{i}": set() for i in range(1, 6)}

        for st in students:
            reasons: list[str] = []
            urgency = 99

            mc_map = st.get("misconception_counts") or {}
            for mid, cnt in mc_map.items():
                if mid in misc_students:
                    misc_students[mid].add(st["student_id"])
                if cnt >= 2:
                    reasons.append(f"Stuck on {mid} across {cnt} attempts")
                    urgency = min(urgency, 1)

            pre_s = st["pre_score"]
            post_s = st["post_score"]
            if pre_s is not None and post_s is not None and post_s <= pre_s:
                if post_s < pre_s:
                    reasons.append(f"Post-test score dropped ({pre_s}% -> {post_s}%)")
                    urgency = min(urgency, 1)
                else:
                    reasons.append(f"No improvement from pre to post ({pre_s}%)")
                    urgency = min(urgency, 2)

            if st["status"] == "not_started":
                reasons.append("Not started yet")
                urgency = min(urgency, 3)
            else:
                last_dt = _parse_iso_dt(st["last_active"])
                if last_dt is not None and (now - last_dt).days >= 7:
                    reasons.append(f"Inactive for {(now - last_dt).days} days")
                    urgency = min(urgency, 2)

            if reasons:
                flagged.append(
                    {
                        "student_id": st["student_id"],
                        "display_name": st["display_name"],
                        "urgency": urgency,
                        "reason": "; ".join(reasons),
                        "reasons": reasons,
                        "top_misconception": st["top_misconception"],
                    }
                )

        flagged.sort(key=lambda item: (item["urgency"], item["display_name"]))

        affected_ranked = sorted(
            ((mid, len(sids)) for mid, sids in misc_students.items() if len(sids) > 0),
            key=lambda pair: (-pair[1], pair[0]),
        )[:2]

        teach_tomorrow = []
        for mid, cnt in affected_ranked:
            desc = WHY_MESSAGES.get(mid, {}).get(
                "en",
                f"Review core concept behind misconception {mid}.",
            )
            teach_tomorrow.append(
                {
                    "misconception_id": mid,
                    "students_affected": cnt,
                    "suggested_focus": desc,
                }
            )

        enrolled = summary["enrolled_count"]
        if teach_tomorrow:
            top = teach_tomorrow[0]
            line1 = (
                f"{top['students_affected']} of {enrolled} students struggle with "
                f"{top['misconception_id']}. Suggested: a 10-minute targeted re-teach."
            )
        elif enrolled == 0:
            line1 = f"Share join code {cls['join_code']} so students can enroll in {cls['subject_name']}."
        else:
            line1 = f"No repeated misconceptions recorded yet across {enrolled} enrolled students."

        if flagged:
            line2 = (
                f"{len(flagged)} student(s) need attention now "
                f"(top priority: {flagged[0]['display_name']} — {flagged[0]['reasons'][0]})."
            )
        else:
            line2 = "All active enrolled students are progressing cleanly."

        if summary["avg_delta"] is not None:
            sign = "+" if summary["avg_delta"] >= 0 else ""
            line3 = (
                f"Class average pre/post delta: {sign}{summary['avg_delta']}% "
                f"({summary['active_count']}/{enrolled} active)."
            )
        else:
            line3 = f"{summary['active_count']} of {enrolled} enrolled students have started practice."

        return {
            "classroom": cls,
            "who_needs_help_now": flagged,
            "teach_tomorrow": teach_tomorrow,
            "summary_lines": [line1, line2, line3],
        }
    finally:
        conn.close()


@router.get("/{join_code}/export.csv")
def export_classroom_csv(join_code: str):
    conn = _get_conn()
    try:
        monitor = _compute_monitor_payload(conn, join_code)
    finally:
        conn.close()

    code = monitor["classroom"]["join_code"]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["student_id", "pre", "post", "delta", "attempts", "top_misconception", "last_active", "status"]
    )
    for st in monitor["students"]:
        writer.writerow(
            [
                st["student_id"],
                "" if st["pre_score"] is None else st["pre_score"],
                "" if st["post_score"] is None else st["post_score"],
                "" if st["delta"] is None else st["delta"],
                st["attempts"],
                st["top_misconception"] or "",
                st["last_active"] or "",
                st["status"],
            ]
        )

    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{code}_progress.csv"'},
    )
