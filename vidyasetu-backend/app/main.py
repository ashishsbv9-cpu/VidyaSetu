import json
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import FastAPI, File, Form, Header, HTTPException, Response, UploadFile
from app.auth import (
    create_access_token,
    decode_access_token,
    extract_bearer_token,
    hash_password,
    verify_password,
)
from app.db import (
    DEFAULT_SYLLABUS,
    ensure_syllabus_questions,
    extract_pdf_text,
    get_conn,
    ingest_teacher_txt,
    init_db,
    list_file_chapters,
    list_syllabus_files,
    log_decision,
    regenerate_questions_for_file,
)
from app.engine import (
    compute_weighted_score,
    evaluate_answer,
    format_localized_question,
    select_next_item,
)
from app.llm_router import generate_with_fallback, get_router_status, warmup_ollama
from app.question_gen import (
    TIER_WEIGHT,
    ensure_syllabus_questions_localized,
    translate_questions_batch,
)
from app.schemas import (
    AnswerRequest,
    ApproveRequest,
    AuthResponse,
    LanguageCode,
    LoginRequest,
    RegenerateQuestionsRequest,
    RegisterRequest,
    SessionStartRequest,
    StudentAskRequest,
    TeacherQuestionCreateRequest,
    TeacherQuestionUpdateRequest,
    TutorExplainRequest,
    TutorFollowupRequest,
    TutorFollowupResponse,
    VoiceSpeakRequest,
    VoiceTranscribeResponse,
    WorksheetDraftRequest,
)
from app.tutor import (
    answer_student_question,
    answer_tutor_followup,
    build_tutor_explanation,
)
from app.voice import synthesize_speech_bytes, transcribe_audio_bytes, warmup_voice_models
from app.classroom_migrations import run_classroom_migrations
from app.classroom_routes import router as classroom_router, verify_classroom_access
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="VidyaLoop AI / VidyaSetu Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _background_local_warmup() -> None:
    warmup_ollama()
    warmup_voice_models()


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    _cm_conn = get_conn()
    run_classroom_migrations(_cm_conn)
    _cm_conn.close()
    threading.Thread(target=_background_local_warmup, daemon=True).start()


def _resolve_optional_user(authorization: Optional[str]) -> Optional[dict]:
    token = extract_bearer_token(authorization)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        return None
    conn = get_conn()
    row = conn.execute(
        "SELECT id, email, role, display_name, avatar, language FROM users WHERE id = ?",
        (payload["sub"],),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


@app.post("/api/auth/register", response_model=AuthResponse)
def register_user(req: RegisterRequest):
    email = req.email.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    display_name = req.display_name.strip()
    if not display_name:
        raise HTTPException(status_code=400, detail="Display name is required.")

    default_avatar = "👩‍🏫" if req.role == "teacher" else "🎓"
    avatar = (req.avatar or "").strip() or default_avatar
    user_id = f"{req.role}_{uuid.uuid4().hex[:10]}"
    pw_hash = hash_password(req.password)

    conn = get_conn()
    existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if existing:
        conn.close()
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO users (id, email, password_hash, role, display_name, avatar, language)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, email, pw_hash, req.role, display_name, avatar, req.language),
    )
    if req.role == "student":
        cur.execute(
            """
            INSERT INTO students (id, display_name, avatar, language, email)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, display_name, avatar, req.language, email),
        )
    conn.commit()
    conn.close()

    log_decision(
        student_id=user_id,
        step="user_register",
        rule_or_model=req.role,
        input_summary=f"email={email}",
        output_summary=f"role={req.role}, name={display_name}",
        route="local",
    )

    token = create_access_token(user_id, req.role)
    return {
        "token": token,
        "user": {
            "id": user_id,
            "email": email,
            "role": req.role,
            "display_name": display_name,
            "avatar": avatar,
            "language": req.language,
        },
    }


@app.post("/api/auth/login", response_model=AuthResponse)
def login_user(req: LoginRequest):
    email = req.email.strip().lower()
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()

    if not row or not verify_password(req.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if req.role and row["role"] != req.role:
        raise HTTPException(
            status_code=403,
            detail=f"This email is registered as a {row['role']}. Please switch to the {row['role']} tab.",
        )

    log_decision(
        student_id=row["id"],
        step="user_login",
        rule_or_model=row["role"],
        input_summary=f"email={email}",
        output_summary=f"role={row['role']}",
        route="local",
    )

    token = create_access_token(row["id"], row["role"])
    return {
        "token": token,
        "user": {
            "id": row["id"],
            "email": row["email"],
            "role": row["role"],
            "display_name": row["display_name"],
            "avatar": row["avatar"],
            "language": row["language"],
        },
    }


@app.get("/api/auth/me")
def get_me(authorization: Optional[str] = Header(default=None)):
    user = _resolve_optional_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    return {"user": user}


@app.post("/teacher/upload-file")
@app.post("/teacher/upload-txt")
async def upload_txt(
    file: UploadFile = File(...),
    topic: Optional[str] = Form(default=None),
    classroom_id: Optional[str] = Form(default=None),
    num_questions: int = Form(default=6, ge=1, le=25),
    authorization: Optional[str] = Header(default=None),
):
    fname_lower = (file.filename or "").lower()
    if not file.filename or not fname_lower.endswith((".pdf", ".txt")):
        raise HTTPException(status_code=400, detail="Only .pdf and .txt files are supported.")
    raw = await file.read()

    page_chunks = None
    if fname_lower.endswith(".pdf"):
        try:
            content, page_chunks = extract_pdf_text(raw)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Failed to read PDF file: {exc}")
    else:
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError:
            content = raw.decode("latin-1")
        if not content.strip():
            raise HTTPException(status_code=400, detail="Uploaded .txt file is empty.")

    teacher_user = _resolve_optional_user(authorization)
    actor_id = teacher_user["id"] if teacher_user else "teacher"

    clean_cls_id = classroom_id.strip() if classroom_id and classroom_id.strip() else None
    if clean_cls_id:
        conn = get_conn()
        cls_row = verify_classroom_access(conn, clean_cls_id)
        if (
            teacher_user
            and teacher_user.get("role") == "teacher"
            and cls_row["teacher_id"]
            and cls_row["teacher_id"] != teacher_user["id"]
        ):
            conn.close()
            raise HTTPException(status_code=403, detail="Access denied: you do not own this classroom.")
        conn.close()

    res = ingest_teacher_txt(
        file.filename,
        content,
        topic=topic,
        classroom_id=clean_cls_id,
        uploaded_by=actor_id,
        raw_bytes=raw,
        page_chunks=page_chunks,
        num_questions=num_questions,
    )
    log_decision(
        student_id=actor_id,
        step="teacher_upload_pdf" if fname_lower.endswith(".pdf") else "teacher_upload_txt",
        rule_or_model=res["route"],
        input_summary=f"filename={res['filename']}, cls={clean_cls_id}, chars={len(content)}",
        output_summary=f"chunks={res['chunks_created']}, questions={res['questions_created']}",
        route=res["route"],
        latency_ms=res["latency_ms"],
    )
    return {
        "status": "uploaded",
        "filename": res["filename"],
        "display_filename": res["display_filename"],
        "classroom_id": res["classroom_id"],
        "topic": res["topic"],
        "chunks_created": res["chunks_created"],
        "questions_created": res["questions_created"],
        "route": res["route"],
    }


@app.get("/api/syllabi")
def get_syllabi(classroom_id: Optional[str] = None, teacher_id: Optional[str] = None):
    return {"syllabi": list_syllabus_files(classroom_id=classroom_id, teacher_id=teacher_id)}


@app.post("/teacher/regenerate-questions")
def teacher_regenerate_questions(
    req: RegenerateQuestionsRequest,
    authorization: Optional[str] = Header(default=None),
):
    teacher_user = _resolve_optional_user(authorization)
    actor_id = teacher_user["id"] if teacher_user else "teacher"
    if req.classroom_id and req.classroom_id.strip():
        conn = get_conn()
        cls_row = verify_classroom_access(
            conn,
            req.classroom_id.strip(),
            syllabus_file=req.syllabus_file,
        )
        if (
            teacher_user
            and teacher_user.get("role") == "teacher"
            and cls_row["teacher_id"]
            and cls_row["teacher_id"] != teacher_user["id"]
        ):
            conn.close()
            raise HTTPException(status_code=403, detail="Access denied: you do not own this classroom.")
        conn.close()

    try:
        res = regenerate_questions_for_file(
            req.syllabus_file,
            num_questions=req.num_questions,
            topic=req.topic,
            chapter=req.chapter,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    log_decision(
        student_id=actor_id,
        step="teacher_regenerate_questions",
        rule_or_model=res["route"],
        input_summary=f"file={res['filename']}, num={req.num_questions}",
        output_summary=f"chunks={res['chunks_created']}, questions={res['questions_created']}",
        route=res["route"],
        latency_ms=res["latency_ms"],
    )
    return {"status": "regenerated", **res}


def _verify_teacher_file_scope(
    conn,
    syllabus_file: str,
    classroom_id: Optional[str],
    teacher_user: Optional[dict],
) -> None:
    if classroom_id and classroom_id.strip():
        cls_row = verify_classroom_access(
            conn,
            classroom_id.strip(),
            syllabus_file=syllabus_file,
        )
        if (
            teacher_user
            and teacher_user.get("role") == "teacher"
            and cls_row["teacher_id"]
            and cls_row["teacher_id"] != teacher_user["id"]
        ):
            raise HTTPException(status_code=403, detail="Access denied: you do not own this classroom.")
    elif teacher_user and teacher_user.get("role") == "teacher":
        cf = conn.execute(
            """
            SELECT c.teacher_id
            FROM classroom_files cf
            LEFT JOIN classrooms c ON c.id = cf.classroom_id
            WHERE cf.syllabus_file = ?
            LIMIT 1
            """,
            (syllabus_file,),
        ).fetchone()
        if cf and cf["teacher_id"] and cf["teacher_id"] != teacher_user["id"]:
            raise HTTPException(status_code=403, detail="Access denied: this file belongs to another teacher.")


def _serialize_teacher_question(row) -> dict:
    opts_raw = json.loads(row["options_json"])
    options = [str(o.get("label") or "") for o in opts_raw]
    misc_tag = next((o.get("misconception_id") for o in opts_raw if o.get("misconception_id")), "M1")
    return {
        "id": row["id"],
        "syllabus_file": row["syllabus_file"],
        "phase": row["phase"],
        "tier": row["tier"],
        "concept_id": row["concept_id"],
        "text_en": row["text_en"],
        "text_hi": row["text_hi"],
        "text_kn": row["text_kn"],
        "options": options,
        "correct_index": int(row["correct_index"]),
        "misconception_tag": misc_tag,
    }


@app.get("/teacher/questions")
def list_teacher_questions(
    syllabus_file: str,
    classroom_id: Optional[str] = None,
    authorization: Optional[str] = Header(default=None),
):
    teacher_user = _resolve_optional_user(authorization)
    conn = get_conn()
    try:
        _verify_teacher_file_scope(conn, syllabus_file, classroom_id, teacher_user)
        rows = conn.execute(
            """
            SELECT id, syllabus_file, phase, concept_id, tier, weight,
                   text_en, text_hi, text_kn, options_json, correct_index
            FROM questions
            WHERE syllabus_file = ?
            ORDER BY CASE WHEN phase = 'pre' THEN 0 ELSE 1 END ASC, id ASC
            """,
            (syllabus_file,),
        ).fetchall()
        return {
            "syllabus_file": syllabus_file,
            "questions": [_serialize_teacher_question(r) for r in rows],
            "chapters": list_file_chapters(syllabus_file),
        }
    finally:
        conn.close()


@app.post("/teacher/questions")
def create_teacher_question(
    req: TeacherQuestionCreateRequest,
    authorization: Optional[str] = Header(default=None),
):
    teacher_user = _resolve_optional_user(authorization)
    actor_id = teacher_user["id"] if teacher_user else "teacher"

    clean_opts = [o.strip() for o in req.options if o.strip()]
    if len(clean_opts) < 2:
        raise HTTPException(status_code=400, detail="At least 2 non-empty options are required.")
    while len(clean_opts) < 4:
        clean_opts.append(f"Option {len(clean_opts) + 1}")
    clean_opts = clean_opts[:4]
    correct_idx = max(0, min(len(clean_opts) - 1, req.correct_index))
    misc_tag = (req.misconception_tag or "M1").strip().upper()
    if misc_tag not in ("M1", "M2", "M3", "M4", "M5"):
        misc_tag = "M1"

    options_payload = [
        {
            "label": opt,
            "misconception_id": None if idx == correct_idx else misc_tag,
            "error_type": "NONE" if idx == correct_idx else "CONCEPT_GAP",
        }
        for idx, opt in enumerate(clean_opts)
    ]

    conn = get_conn()
    try:
        _verify_teacher_file_scope(conn, req.syllabus_file, req.classroom_id, teacher_user)
        sf_row = conn.execute(
            "SELECT filename FROM syllabus_files WHERE filename = ?",
            (req.syllabus_file,),
        ).fetchone()
        if not sf_row:
            raise HTTPException(status_code=404, detail="Syllabus file not found.")

        text_hi = req.text_en.strip()
        text_kn = None
        opts_hi_json = None
        opts_kn_json = None
        if get_router_status().get("online"):
            payload = [{"prompt": text_hi, "options": clean_opts}]
            hi_map = translate_questions_batch(payload, "hi")
            kn_map = translate_questions_batch(payload, "kn")
            if 0 in hi_map:
                text_hi = hi_map[0][0]
                opts_hi_json = json.dumps(hi_map[0][1], ensure_ascii=False)
            if 0 in kn_map:
                text_kn = kn_map[0][0]
                opts_kn_json = json.dumps(kn_map[0][1], ensure_ascii=False)

        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO questions (
                syllabus_file, phase, concept_id, tier, weight,
                text_en, text_hi, text_kn,
                options_json, options_hi_json, options_kn_json,
                correct_index
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req.syllabus_file,
                req.phase,
                (req.concept_id or "custom_concept").strip()[:60],
                req.tier,
                TIER_WEIGHT.get(req.tier, 1),
                req.text_en.strip(),
                text_hi,
                text_kn,
                json.dumps(options_payload, ensure_ascii=False),
                opts_hi_json,
                opts_kn_json,
                correct_idx,
            ),
        )
        new_id = cur.lastrowid
        q_count = cur.execute(
            "SELECT COUNT(*) FROM questions WHERE syllabus_file = ?",
            (req.syllabus_file,),
        ).fetchone()[0]
        cur.execute(
            "UPDATE syllabus_files SET question_count = ? WHERE filename = ?",
            (q_count, req.syllabus_file),
        )
        conn.commit()
        created_row = conn.execute("SELECT * FROM questions WHERE id = ?", (new_id,)).fetchone()
    finally:
        conn.close()

    log_decision(
        student_id=actor_id,
        step="teacher_add_question",
        rule_or_model="manual",
        input_summary=f"file={req.syllabus_file}, phase={req.phase}",
        output_summary=f"question_id={new_id}",
        route="teacher",
    )
    return {"question": _serialize_teacher_question(created_row)}


@app.put("/teacher/questions/{question_id}")
def update_teacher_question(
    question_id: int,
    req: TeacherQuestionUpdateRequest,
    authorization: Optional[str] = Header(default=None),
):
    teacher_user = _resolve_optional_user(authorization)
    actor_id = teacher_user["id"] if teacher_user else "teacher"

    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Question not found.")

        _verify_teacher_file_scope(conn, row["syllabus_file"], req.classroom_id, teacher_user)

        phase = req.phase or row["phase"]
        tier = req.tier or row["tier"]
        weight = TIER_WEIGHT.get(tier, int(row["weight"]))
        concept_id = (req.concept_id if req.concept_id is not None else row["concept_id"]).strip()[:60]
        text_en = (req.text_en if req.text_en is not None else row["text_en"]).strip()

        existing_opts = json.loads(row["options_json"])
        old_labels = [str(o.get("label") or "") for o in existing_opts]
        old_misc = next((o.get("misconception_id") for o in existing_opts if o.get("misconception_id")), "M1")
        misc_tag = (req.misconception_tag or old_misc).strip().upper()
        if misc_tag not in ("M1", "M2", "M3", "M4", "M5"):
            misc_tag = old_misc

        if req.options is not None:
            new_labels = [o.strip() for o in req.options if o.strip()]
            if len(new_labels) < 2:
                raise HTTPException(status_code=400, detail="At least 2 non-empty options are required.")
            while len(new_labels) < 4:
                new_labels.append(f"Option {len(new_labels) + 1}")
            new_labels = new_labels[:4]
        else:
            new_labels = old_labels

        correct_idx = req.correct_index if req.correct_index is not None else int(row["correct_index"])
        correct_idx = max(0, min(len(new_labels) - 1, correct_idx))

        options_payload = [
            {
                "label": opt,
                "misconception_id": None if idx == correct_idx else misc_tag,
                "error_type": "NONE" if idx == correct_idx else "CONCEPT_GAP",
            }
            for idx, opt in enumerate(new_labels)
        ]

        text_changed = (text_en != row["text_en"]) or (new_labels != old_labels)
        if text_changed:
            text_hi = text_en
            text_kn = None
            opts_hi_json = None
            opts_kn_json = None
            if get_router_status().get("online"):
                payload = [{"prompt": text_en, "options": new_labels}]
                hi_map = translate_questions_batch(payload, "hi")
                kn_map = translate_questions_batch(payload, "kn")
                if 0 in hi_map:
                    text_hi = hi_map[0][0]
                    opts_hi_json = json.dumps(hi_map[0][1], ensure_ascii=False)
                if 0 in kn_map:
                    text_kn = kn_map[0][0]
                    opts_kn_json = json.dumps(kn_map[0][1], ensure_ascii=False)
        else:
            text_hi = row["text_hi"]
            text_kn = row["text_kn"]
            opts_hi_json = row["options_hi_json"]
            opts_kn_json = row["options_kn_json"]

        conn.execute(
            """
            UPDATE questions
            SET phase = ?, concept_id = ?, tier = ?, weight = ?,
                text_en = ?, text_hi = ?, text_kn = ?,
                options_json = ?, options_hi_json = ?, options_kn_json = ?,
                correct_index = ?
            WHERE id = ?
            """,
            (
                phase,
                concept_id,
                tier,
                weight,
                text_en,
                text_hi,
                text_kn,
                json.dumps(options_payload, ensure_ascii=False),
                opts_hi_json,
                opts_kn_json,
                correct_idx,
                question_id,
            ),
        )
        conn.commit()
        updated_row = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
    finally:
        conn.close()

    log_decision(
        student_id=actor_id,
        step="teacher_edit_question",
        rule_or_model="manual",
        input_summary=f"question_id={question_id}",
        output_summary=f"phase={phase}, tier={tier}",
        route="teacher",
    )
    return {"question": _serialize_teacher_question(updated_row)}


@app.delete("/teacher/questions/{question_id}")
def delete_teacher_question(
    question_id: int,
    classroom_id: Optional[str] = None,
    authorization: Optional[str] = Header(default=None),
):
    teacher_user = _resolve_optional_user(authorization)
    actor_id = teacher_user["id"] if teacher_user else "teacher"

    conn = get_conn()
    try:
        row = conn.execute("SELECT id, syllabus_file FROM questions WHERE id = ?", (question_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Question not found.")
        _verify_teacher_file_scope(conn, row["syllabus_file"], classroom_id, teacher_user)
        conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
        q_count = conn.execute(
            "SELECT COUNT(*) FROM questions WHERE syllabus_file = ?",
            (row["syllabus_file"],),
        ).fetchone()[0]
        conn.execute(
            "UPDATE syllabus_files SET question_count = ? WHERE filename = ?",
            (q_count, row["syllabus_file"]),
        )
        conn.commit()
    finally:
        conn.close()

    log_decision(
        student_id=actor_id,
        step="teacher_delete_question",
        rule_or_model="manual",
        input_summary=f"question_id={question_id}",
        output_summary="deleted",
        route="teacher",
    )
    return {"status": "deleted", "id": question_id}


@app.get("/api/students")
def list_students():
    conn = get_conn()
    rows = conn.execute("SELECT id, display_name, avatar, language FROM students").fetchall()
    conn.close()
    return {"students": [dict(r) for r in rows]}


@app.post("/api/session/start")
def start_session(req: SessionStartRequest):
    syllabus_file = req.syllabus_file or DEFAULT_SYLLABUS
    clean_cls_id = req.classroom_id.strip() if req.classroom_id and req.classroom_id.strip() else None

    if clean_cls_id:
        if not req.syllabus_file:
            raise HTTPException(status_code=400, detail="Please select a study file from this classroom.")
        v_conn = get_conn()
        try:
            verify_classroom_access(
                v_conn,
                clean_cls_id,
                student_id=req.student_id,
                syllabus_file=syllabus_file,
            )
        finally:
            v_conn.close()

    try:
        gen_info = ensure_syllabus_questions(syllabus_file)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    if req.language in ("hi", "kn"):
        ensure_syllabus_questions_localized(syllabus_file, req.language)

    if gen_info.get("generated"):
        log_decision(
            student_id="system",
            step="auto_generate_questions",
            rule_or_model=gen_info["route"],
            input_summary=f"syllabus_file={syllabus_file}",
            output_summary=f"questions={gen_info['question_count']}",
            route=gen_info["route"],
            latency_ms=gen_info["latency_ms"],
        )

    conn = get_conn()
    student = conn.execute("SELECT id FROM students WHERE id = ?", (req.student_id,)).fetchone()
    if not student:
        conn.close()
        raise HTTPException(status_code=404, detail="Student not found.")

    conn.execute("UPDATE students SET language = ? WHERE id = ?", (req.language, req.student_id))
    conn.execute("UPDATE users SET language = ? WHERE id = ?", (req.language, req.student_id))
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO sessions (student_id, syllabus_file, phase, language) VALUES (?, ?, ?, ?)",
        (req.student_id, syllabus_file, req.phase, req.language),
    )
    session_id = cur.lastrowid
    if clean_cls_id:
        cur.execute(
            "INSERT OR IGNORE INTO classroom_sessions (session_id, classroom_id, syllabus_file) VALUES (?, ?, ?)",
            (session_id, clean_cls_id, syllabus_file),
        )

    questions = conn.execute(
        "SELECT id, concept_id, tier, weight, text_en, text_hi, text_kn, options_json, options_hi_json, options_kn_json "
        "FROM questions WHERE phase = ? AND syllabus_file = ? ORDER BY id ASC",
        (req.phase, syllabus_file),
    ).fetchall()
    conn.commit()
    conn.close()

    formatted_qs = [format_localized_question(q, req.language) for q in questions]
    return {
        "session_id": session_id,
        "student_id": req.student_id,
        "syllabus_file": syllabus_file,
        "classroom_id": clean_cls_id,
        "phase": req.phase,
        "questions": formatted_qs,
    }


@app.post("/api/answer")
def submit_answer(req: AnswerRequest):
    conn = get_conn()
    session = conn.execute("SELECT * FROM sessions WHERE id = ?", (req.session_id,)).fetchone()
    question = conn.execute("SELECT * FROM questions WHERE id = ?", (req.question_id,)).fetchone()
    if not session or not question:
        conn.close()
        raise HTTPException(status_code=404, detail="Session or question not found.")

    diag = evaluate_answer(dict(question), req.chosen_option_index)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO responses (session_id, question_id, chosen_option, correct, misconception_id, error_type, hints_used, is_adaptive)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            req.session_id,
            req.question_id,
            req.chosen_option_index,
            1 if diag["correct"] else 0,
            diag["misconception_id"],
            diag["error_type"],
            req.hints_used,
            1 if req.is_adaptive else 0,
        ),
    )
    conn.commit()

    answered_rows = cur.execute(
        "SELECT DISTINCT question_id FROM responses WHERE session_id = ?",
        (req.session_id,),
    ).fetchall()
    answered_ids = [int(r["question_id"]) for r in answered_rows]
    score = compute_weighted_score(req.session_id)
    cur.execute("UPDATE sessions SET score = ? WHERE id = ?", (score, req.session_id))
    conn.commit()
    conn.close()

    syllabus_file = session["syllabus_file"] or DEFAULT_SYLLABUS
    next_item = select_next_item(
        score=score,
        misconception_id=diag["misconception_id"],
        error_type=diag["error_type"],
        hints_used=req.hints_used,
        language=session["language"],
        syllabus_file=syllabus_file,
        exclude_question_ids=answered_ids,
    )

    log_decision(
        student_id=session["student_id"],
        step="diagnose_and_adapt",
        rule_or_model=f"deterministic_diag + {next_item['rule']}",
        input_summary=f"file={syllabus_file}, q={req.question_id}, opt={req.chosen_option_index}, score={score}",
        output_summary=f"err={diag['error_type']}, misc={diag['misconception_id']}, tier={next_item['tier']}",
        route="local",
    )

    return {
        "diagnosis": diag,
        "updated_score": score,
        "next_item": next_item,
    }


@app.post("/api/tutor/explain")
def tutor_explain(req: TutorExplainRequest):
    if req.classroom_id and req.classroom_id.strip():
        v_conn = get_conn()
        try:
            verify_classroom_access(
                v_conn,
                req.classroom_id.strip(),
                student_id=req.student_id,
                syllabus_file=req.source_filename or req.syllabus_file,
            )
        finally:
            v_conn.close()

    res = build_tutor_explanation(
        req.student_id,
        req.misconception_id,
        req.language,
        question_id=req.question_id,
        syllabus_file=req.syllabus_file,
        source_filename=req.source_filename,
        chunk_id=req.chunk_id,
        context_text=req.context_text,
        chosen_option_index=req.chosen_option_index,
    )
    log_decision(
        student_id=req.student_id,
        step="tutor_explain",
        rule_or_model=res["route"],
        input_summary=f"misc={req.misconception_id}, lang={req.language}, q={req.question_id}",
        output_summary=f"citation={res['citation']}, cached={res['cache_hit']}",
        route=res["route"],
        latency_ms=res["latency_ms"],
    )
    return res


@app.post("/api/tutor/followup", response_model=TutorFollowupResponse)
def tutor_followup(req: TutorFollowupRequest):
    clean_cls_id = req.classroom_id.strip() if req.classroom_id and req.classroom_id.strip() else None
    if clean_cls_id or req.session_id is not None:
        v_conn = get_conn()
        try:
            if not clean_cls_id and req.session_id is not None:
                cs_row = v_conn.execute(
                    "SELECT classroom_id FROM classroom_sessions WHERE session_id = ?",
                    (req.session_id,),
                ).fetchone()
                if cs_row:
                    clean_cls_id = cs_row["classroom_id"]
            if clean_cls_id:
                verify_classroom_access(
                    v_conn,
                    clean_cls_id,
                    student_id=req.student_id,
                    syllabus_file=req.source_filename,
                )
        finally:
            v_conn.close()

    try:
        res = answer_tutor_followup(
            student_id=req.student_id,
            question_id=req.question_id,
            user_message=req.user_message,
            session_id=req.session_id,
            chosen_option_index=req.chosen_option_index,
            misconception_id=req.misconception_id,
            language=req.language,
            source_filename=req.source_filename,
            history=req.history,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    log_decision(
        student_id=req.student_id,
        step="tutor_followup",
        rule_or_model=res["route"],
        input_summary=f"q={req.question_id}, lang={req.language}, msg={req.user_message[:60]}",
        output_summary=f"citation={res['citation']}, turns={len(req.history) + 1}",
        route=res["route"],
        latency_ms=res["latency_ms"],
    )
    return res


@app.post("/api/student/ask")
def student_ask_txt(req: StudentAskRequest):
    if req.classroom_id and req.classroom_id.strip():
        v_conn = get_conn()
        try:
            verify_classroom_access(
                v_conn,
                req.classroom_id.strip(),
                student_id=req.student_id,
                syllabus_file=req.syllabus_file,
            )
        finally:
            v_conn.close()

    try:
        res = answer_student_question(
            student_id=req.student_id,
            syllabus_file=req.syllabus_file,
            question=req.question,
            language=req.language,
            chunk_id=req.chunk_id,
            context_text=req.context_text,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    log_decision(
        student_id=req.student_id,
        step="student_ask_txt",
        rule_or_model=res["route"],
        input_summary=f"file={res['syllabus_file']}, lang={req.language}, q={req.question[:80]}",
        output_summary=f"citation={res['citation']}",
        route=res["route"],
        latency_ms=res["latency_ms"],
    )
    return res


@app.get("/api/next")
def get_next(student_id: str, session_id: int):
    conn = get_conn()
    session = conn.execute("SELECT * FROM sessions WHERE id = ? AND student_id = ?", (session_id, student_id)).fetchone()
    last_resp = conn.execute(
        "SELECT * FROM responses WHERE session_id = ? ORDER BY id DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    answered_rows = conn.execute(
        "SELECT DISTINCT question_id FROM responses WHERE session_id = ?",
        (session_id,),
    ).fetchall()
    conn.close()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    score = float(session["score"] or 0.0)
    misc_id = last_resp["misconception_id"] if last_resp else None
    err_type = last_resp["error_type"] if last_resp else "NONE"
    hints_used = int(last_resp["hints_used"]) if last_resp else 0
    syllabus_file = session["syllabus_file"] or DEFAULT_SYLLABUS
    answered_ids = [int(r["question_id"]) for r in answered_rows]

    return select_next_item(
        score,
        misc_id,
        err_type,
        hints_used,
        session["language"],
        syllabus_file=syllabus_file,
        exclude_question_ids=answered_ids,
    )


@app.get("/api/result/{student_id}")
def student_result(student_id: str, syllabus_file: Optional[str] = None, classroom_id: Optional[str] = None):
    conn = get_conn()
    clean_cls_id = classroom_id.strip() if classroom_id and classroom_id.strip() else None
    if clean_cls_id and syllabus_file:
        pre = conn.execute(
            """
            SELECT s.score FROM sessions s
            WHERE s.student_id = ? AND s.phase = 'pre' AND s.syllabus_file = ?
              AND (
                s.id IN (SELECT session_id FROM classroom_sessions WHERE classroom_id = ?)
                OR s.syllabus_file IN (SELECT syllabus_file FROM classroom_files WHERE classroom_id = ?)
              )
            ORDER BY s.id DESC LIMIT 1
            """,
            (student_id, syllabus_file, clean_cls_id, clean_cls_id),
        ).fetchone()
        post = conn.execute(
            """
            SELECT s.score FROM sessions s
            WHERE s.student_id = ? AND s.phase = 'post' AND s.syllabus_file = ?
              AND (
                s.id IN (SELECT session_id FROM classroom_sessions WHERE classroom_id = ?)
                OR s.syllabus_file IN (SELECT syllabus_file FROM classroom_files WHERE classroom_id = ?)
              )
            ORDER BY s.id DESC LIMIT 1
            """,
            (student_id, syllabus_file, clean_cls_id, clean_cls_id),
        ).fetchone()
    elif syllabus_file:
        pre = conn.execute(
            "SELECT score FROM sessions WHERE student_id = ? AND phase = 'pre' AND syllabus_file = ? ORDER BY id DESC LIMIT 1",
            (student_id, syllabus_file),
        ).fetchone()
        post = conn.execute(
            "SELECT score FROM sessions WHERE student_id = ? AND phase = 'post' AND syllabus_file = ? ORDER BY id DESC LIMIT 1",
            (student_id, syllabus_file),
        ).fetchone()
    else:
        pre = conn.execute(
            "SELECT score FROM sessions WHERE student_id = ? AND phase = 'pre' ORDER BY id DESC LIMIT 1",
            (student_id,),
        ).fetchone()
        post = conn.execute(
            "SELECT score FROM sessions WHERE student_id = ? AND phase = 'post' ORDER BY id DESC LIMIT 1",
            (student_id,),
        ).fetchone()
    conn.close()

    pre_score = float(pre["score"]) if pre and pre["score"] is not None else 0.0
    post_score = float(post["score"]) if post and post["score"] is not None else pre_score
    return {
        "student_id": student_id,
        "syllabus_file": syllabus_file,
        "pre_score": pre_score,
        "post_score": post_score,
        "delta": round(post_score - pre_score, 1),
    }


@app.get("/api/teacher/summary")
def teacher_summary(
    teacher_id: Optional[str] = None,
    classroom_id: Optional[str] = None,
):
    conn = get_conn()
    clean_tid = teacher_id.strip() if teacher_id and teacher_id.strip() else None
    clean_cid = classroom_id.strip() if classroom_id and classroom_id.strip() else None

    if clean_tid or clean_cid:
        if clean_cid:
            cls_ids = [clean_cid]
        else:
            cls_ids = [
                r["id"]
                for r in conn.execute(
                    "SELECT id FROM classrooms WHERE teacher_id = ?",
                    (clean_tid,),
                ).fetchall()
            ]

        if cls_ids:
            cls_ph = ",".join("?" for _ in cls_ids)
            enrolled_rows = conn.execute(
                f"""
                SELECT DISTINCT s.id, s.display_name, s.language
                FROM classroom_memberships m
                JOIN students s ON s.id = m.student_id
                WHERE m.classroom_id IN ({cls_ph})
                ORDER BY s.display_name ASC
                """,
                cls_ids,
            ).fetchall()
            enrolled_ids = [r["id"] for r in enrolled_rows]
            file_keys = [
                r["syllabus_file"]
                for r in conn.execute(
                    f"SELECT DISTINCT syllabus_file FROM classroom_files WHERE classroom_id IN ({cls_ph})",
                    cls_ids,
                ).fetchall()
            ]
            session_id_rows = [
                int(r["session_id"])
                for r in conn.execute(
                    f"SELECT session_id FROM classroom_sessions WHERE classroom_id IN ({cls_ph})",
                    cls_ids,
                ).fetchall()
            ]
            ws_ids = [
                int(r["worksheet_id"])
                for r in conn.execute(
                    f"SELECT worksheet_id FROM classroom_worksheets WHERE classroom_id IN ({cls_ph})",
                    cls_ids,
                ).fetchall()
            ]
        else:
            enrolled_rows = []
            enrolled_ids = []
            file_keys = []
            session_id_rows = []
            ws_ids = []

        # Scope misconceptions strictly to sessions in this teacher's classrooms AND enrolled students
        if (session_id_rows or file_keys) and enrolled_ids:
            cond_parts = []
            cond_params: list = []
            if session_id_rows:
                sp = ",".join("?" for _ in session_id_rows)
                cond_parts.append(f"s.id IN ({sp})")
                cond_params.extend(session_id_rows)
            if file_keys:
                fp = ",".join("?" for _ in file_keys)
                cond_parts.append(f"s.syllabus_file IN ({fp})")
                cond_params.extend(file_keys)
            scope_sql = " OR ".join(cond_parts)
            ep_misc = ",".join("?" for _ in enrolled_ids)

            misconception_rows = conn.execute(
                f"""
                SELECT r.misconception_id, COUNT(*) as count
                FROM responses r
                JOIN sessions s ON s.id = r.session_id
                WHERE r.misconception_id IS NOT NULL
                  AND s.student_id IN ({ep_misc})
                  AND ({scope_sql})
                GROUP BY r.misconception_id
                """,
                [*enrolled_ids, *cond_params],
            ).fetchall()
        else:
            scope_sql = ""
            cond_params = []
            misconception_rows = []

        deltas = []
        for s in enrolled_rows:
            if scope_sql:
                pre = conn.execute(
                    f"SELECT s.score FROM sessions s WHERE s.student_id = ? AND s.phase = 'pre' AND ({scope_sql}) ORDER BY s.id DESC LIMIT 1",
                    [s["id"], *cond_params],
                ).fetchone()
                post = conn.execute(
                    f"SELECT s.score FROM sessions s WHERE s.student_id = ? AND s.phase = 'post' AND ({scope_sql}) ORDER BY s.id DESC LIMIT 1",
                    [s["id"], *cond_params],
                ).fetchone()
            else:
                pre = None
                post = None
            p_val = float(pre["score"]) if pre and pre["score"] is not None else None
            po_val = float(post["score"]) if post and post["score"] is not None else None
            deltas.append({
                "student_id": s["id"],
                "name": s["display_name"],
                "pre_score": p_val,
                "post_score": po_val,
                "delta": round(po_val - p_val, 1) if p_val is not None and po_val is not None else None,
            })

        if enrolled_ids and file_keys:
            ep = ",".join("?" for _ in enrolled_ids)
            fp = ",".join("?" for _ in file_keys)
            pending_explanations = conn.execute(
                f"""
                SELECT e.*
                FROM explanations e
                LEFT JOIN chunks c ON c.id = e.chunk_id
                WHERE e.status = 'draft'
                  AND e.student_id IN ({ep})
                  AND c.syllabus_file IN ({fp})
                ORDER BY e.id DESC
                """,
                [*enrolled_ids, *file_keys],
            ).fetchall()
        elif enrolled_ids and not clean_cid:
            ep = ",".join("?" for _ in enrolled_ids)
            pending_explanations = conn.execute(
                f"SELECT * FROM explanations WHERE status = 'draft' AND student_id IN ({ep}) ORDER BY id DESC",
                enrolled_ids,
            ).fetchall()
        else:
            pending_explanations = []

        if ws_ids:
            wp = ",".join("?" for _ in ws_ids)
            pending_worksheets = conn.execute(
                f"SELECT * FROM worksheets WHERE status = 'pending' AND id IN ({wp}) ORDER BY id DESC",
                ws_ids,
            ).fetchall()
        else:
            pending_worksheets = []
    else:
        misconception_rows = conn.execute(
            """
            SELECT misconception_id, COUNT(*) as count
            FROM responses
            WHERE misconception_id IS NOT NULL
            GROUP BY misconception_id
            """
        ).fetchall()
        students = conn.execute("SELECT id, display_name, language FROM students").fetchall()

        deltas = []
        for s in students:
            pre = conn.execute(
                "SELECT score FROM sessions WHERE student_id = ? AND phase = 'pre' ORDER BY id DESC LIMIT 1",
                (s["id"],),
            ).fetchone()
            post = conn.execute(
                "SELECT score FROM sessions WHERE student_id = ? AND phase = 'post' ORDER BY id DESC LIMIT 1",
                (s["id"],),
            ).fetchone()
            p_val = float(pre["score"]) if pre and pre["score"] is not None else None
            po_val = float(post["score"]) if post and post["score"] is not None else p_val
            deltas.append({
                "student_id": s["id"],
                "name": s["display_name"],
                "pre_score": p_val,
                "post_score": po_val,
                "delta": round(po_val - p_val, 1) if p_val is not None and po_val is not None else None,
            })

        pending_explanations = conn.execute(
            "SELECT * FROM explanations WHERE status = 'draft' ORDER BY id DESC"
        ).fetchall()
        pending_worksheets = conn.execute(
            "SELECT * FROM worksheets WHERE status = 'pending' ORDER BY id DESC"
        ).fetchall()
    conn.close()

    chart = {r["misconception_id"]: r["count"] for r in misconception_rows}
    top_misc = max(chart, key=chart.get) if chart else "none"
    summary_text = (
        f"Top recorded misconception is {top_misc} ({chart.get(top_misc, 0)} occurrences). "
        "Review and approve suggested remediation before releasing to students."
        if chart
        else "No misconception responses recorded yet."
    )

    pending_exp_list = []
    for r in pending_explanations:
        item = dict(r)
        raw_vs = item.pop("visual_spec_json", None)
        if raw_vs:
            try:
                item["visual_spec"] = json.loads(raw_vs)
            except Exception:
                item["visual_spec"] = None
        else:
            item["visual_spec"] = None
        pending_exp_list.append(item)

    return {
        "class_summary": summary_text,
        "misconception_chart": chart,
        "student_deltas": deltas,
        "approval_queue": {
            "explanations": pending_exp_list,
            "worksheets": [dict(r) for r in pending_worksheets],
        },
    }


@app.post("/api/teacher/draft-worksheet")
def draft_worksheet(req: WorksheetDraftRequest, authorization: Optional[str] = Header(default=None)):
    teacher_user = _resolve_optional_user(authorization)
    actor_id = teacher_user["id"] if teacher_user else "teacher"
    prompt_sys = (
        "You are a helpful school and college teacher assistant for Indian students. "
        "Draft 3 concise remedial practice questions in plain text strictly focused on the given subject and topic."
    )
    prompt_usr = f"Topic: {req.topic}, Language: {req.language}, Focus Misconception: {req.target_misconception or 'General'}"
    draft_text, route, latency_ms = generate_with_fallback(
        prompt_sys,
        prompt_usr,
        max_tokens=500,
        groq_timeout=12.0,
        language=req.language,
    )

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO worksheets (topic, items_json, status) VALUES (?, ?, 'pending')",
        (req.topic, json.dumps({"language": req.language, "draft": draft_text})),
    )
    ws_id = cur.lastrowid
    if req.classroom_id and req.classroom_id.strip():
        cur.execute(
            """
            INSERT OR IGNORE INTO classroom_worksheets (id, classroom_id, worksheet_id, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                f"cw_{uuid.uuid4().hex[:12]}",
                req.classroom_id.strip(),
                ws_id,
                datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            ),
        )
    conn.commit()
    conn.close()

    log_decision(
        student_id=actor_id,
        step="draft_worksheet",
        rule_or_model=route,
        input_summary=f"topic={req.topic}, misc={req.target_misconception}",
        output_summary=f"worksheet_id={ws_id}, status=pending",
        route=route,
        latency_ms=latency_ms,
    )
    return {"worksheet_id": ws_id, "status": "pending", "draft": draft_text, "route": route}


@app.post("/api/teacher/approve")
def teacher_approve(req: ApproveRequest, authorization: Optional[str] = Header(default=None)):
    teacher_user = _resolve_optional_user(authorization)
    actor_id = teacher_user["id"] if teacher_user else "teacher"
    conn = get_conn()
    cur = conn.cursor()
    if req.target_type == "explanation":
        if req.edited_text:
            cur.execute(
                "UPDATE explanations SET status = ?, text = ? WHERE id = ?",
                (req.action, req.edited_text, req.target_id),
            )
        else:
            cur.execute("UPDATE explanations SET status = ? WHERE id = ?", (req.action, req.target_id))
    else:
        approved_at = datetime.utcnow().isoformat() if req.action in ("approved", "edited") else None
        if req.edited_text:
            cur.execute(
                "UPDATE worksheets SET status = ?, items_json = ?, teacher_note = ?, approved_at = ? WHERE id = ?",
                (req.action, json.dumps({"draft": req.edited_text}), req.teacher_note, approved_at, req.target_id),
            )
        else:
            cur.execute(
                "UPDATE worksheets SET status = ?, teacher_note = ?, approved_at = ? WHERE id = ?",
                (req.action, req.teacher_note, approved_at, req.target_id),
            )

    updated = cur.rowcount > 0
    conn.commit()
    conn.close()

    if not updated:
        raise HTTPException(status_code=404, detail="Target record not found.")

    log_decision(
        student_id=actor_id,
        step="teacher_approval_gate",
        rule_or_model="human_teacher_decision",
        input_summary=f"type={req.target_type}, id={req.target_id}",
        output_summary=f"action={req.action}",
        route="teacher",
    )
    return {"status": req.action, "target_type": req.target_type, "target_id": req.target_id}


@app.get("/api/health/llm")
def health_llm(force: bool = False):
    return get_router_status(force_check=force)


@app.post("/api/voice/transcribe", response_model=VoiceTranscribeResponse)
async def voice_transcribe(
    file: UploadFile = File(...),
    language: LanguageCode = Form(default="en"),
    student_id: Optional[str] = Form(default=None),
):
    raw_bytes = await file.read()
    res = transcribe_audio_bytes(
        audio_bytes=raw_bytes,
        filename=file.filename or "recording.webm",
        language=language,
    )
    if student_id:
        log_decision(
            student_id=student_id,
            step="voice_transcribe",
            rule_or_model=res["route"],
            input_summary=f"lang={language}, bytes={len(raw_bytes)}",
            output_summary=f"available={res['available']}, chars={len(res['text'])}",
            route=res["route"],
            latency_ms=res["latency_ms"],
        )
    return res


@app.post("/api/voice/speak")
def voice_speak(req: VoiceSpeakRequest):
    res = synthesize_speech_bytes(req.text, language=req.language)
    if req.student_id:
        log_decision(
            student_id=req.student_id,
            step="voice_speak",
            rule_or_model=res["route"],
            input_summary=f"lang={req.language}, chars={len(req.text)}",
            output_summary=f"available={res['available']}",
            route=res["route"],
        )
    if res["available"]:
        return Response(
            content=res["audio_bytes"],
            media_type=res["media_type"],
            headers={
                "X-Voice-Route": res["route"],
            },
        )
    return {
        "available": False,
        "language": res["language"],
        "route": res["route"],
        "cleaned_text": res.get("cleaned_text", ""),
        "fallback": res.get("fallback", "browser"),
        "reason": res["reason"],
    }


@app.get("/api/audit")
def get_audit(
    student_id: Optional[str] = None,
    step: Optional[str] = None,
    teacher_id: Optional[str] = None,
    classroom_id: Optional[str] = None,
):
    conn = get_conn()
    clean_tid = teacher_id.strip() if teacher_id and teacher_id.strip() else None
    clean_cid = classroom_id.strip() if classroom_id and classroom_id.strip() else None

    if clean_tid or clean_cid:
        if clean_cid:
            cls_ids = [clean_cid]
        else:
            cls_ids = [
                r["id"]
                for r in conn.execute(
                    "SELECT id FROM classrooms WHERE teacher_id = ?",
                    (clean_tid,),
                ).fetchall()
            ]
        actor_ids: list[str] = []
        if clean_tid and not clean_cid:
            actor_ids.append(clean_tid)
        file_keys: list[str] = []
        q_ids: list[int] = []
        ws_ids: list[int] = []
        if cls_ids:
            cp = ",".join("?" for _ in cls_ids)
            if not clean_cid:
                actor_ids.extend(
                    r["student_id"]
                    for r in conn.execute(
                        f"SELECT DISTINCT student_id FROM classroom_memberships WHERE classroom_id IN ({cp})",
                        cls_ids,
                    ).fetchall()
                )
            file_keys.extend(
                r["syllabus_file"]
                for r in conn.execute(
                    f"SELECT DISTINCT syllabus_file FROM classroom_files WHERE classroom_id IN ({cp})",
                    cls_ids,
                ).fetchall()
            )
            ws_ids.extend(
                int(r["worksheet_id"])
                for r in conn.execute(
                    f"SELECT worksheet_id FROM classroom_worksheets WHERE classroom_id IN ({cp})",
                    cls_ids,
                ).fetchall()
            )
            if file_keys:
                fp = ",".join("?" for _ in file_keys)
                q_ids.extend(
                    int(r["id"])
                    for r in conn.execute(
                        f"SELECT id FROM questions WHERE syllabus_file IN ({fp})",
                        file_keys,
                    ).fetchall()
                )

        if not actor_ids and not file_keys and not cls_ids:
            conn.close()
            return {"decisions": []}

        or_clauses = []
        params: list = []
        if actor_ids:
            ap = ",".join("?" for _ in actor_ids)
            or_clauses.append(f"student_id IN ({ap})")
            params.extend(actor_ids)
        for fk in file_keys:
            or_clauses.append("input_summary LIKE ?")
            params.append(f"%{fk}%")
        for qid in q_ids:
            or_clauses.append("input_summary LIKE ?")
            params.append(f"%question_id={qid}%")
            or_clauses.append("input_summary LIKE ?")
            params.append(f"%q={qid},%")
            or_clauses.append("input_summary LIKE ?")
            params.append(f"%q={qid}")
        for wid in ws_ids:
            or_clauses.append("output_summary LIKE ?")
            params.append(f"%worksheet_id={wid},%")
        for cid in cls_ids:
            or_clauses.append("input_summary LIKE ?")
            params.append(f"%{cid}%")

        if not or_clauses:
            conn.close()
            return {"decisions": []}

        query = f"SELECT * FROM decisions WHERE ({' OR '.join(or_clauses)})"
        if student_id:
            query += " AND student_id = ?"
            params.append(student_id)
        if step:
            query += " AND step = ?"
            params.append(step)
        query += " ORDER BY id DESC LIMIT 100"
        rows = conn.execute(query, params).fetchall()
        conn.close()
        return {"decisions": [dict(r) for r in rows]}

    query = "SELECT * FROM decisions WHERE 1=1"
    params = []
    if student_id:
        query += " AND student_id = ?"
        params.append(student_id)
    if step:
        query += " AND step = ?"
        params.append(step)
    query += " ORDER BY id DESC LIMIT 100"

    rows = conn.execute(query, params).fetchall()
    conn.close()
    return {"decisions": [dict(r) for r in rows]}


app.include_router(classroom_router)