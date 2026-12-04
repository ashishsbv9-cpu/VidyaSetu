import json
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from app.db import (
    DEFAULT_SYLLABUS,
    ensure_syllabus_questions,
    get_conn,
    ingest_teacher_txt,
    init_db,
    list_syllabus_files,
    log_decision,
)
from app.engine import compute_weighted_score, evaluate_answer, select_next_item
from app.llm_router import generate_with_fallback, get_router_status
from app.schemas import (
    AnswerRequest,
    ApproveRequest,
    LanguageCode,
    SessionStartRequest,
    StudentAskRequest,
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
from app.voice import synthesize_speech_bytes, transcribe_audio_bytes
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="VidyaLoop AI / VidyaSetu Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.post("/teacher/upload-txt")
async def upload_txt(
    file: UploadFile = File(...),
    topic: Optional[str] = Form(default=None),
):
    if not file.filename or not file.filename.lower().endswith(".txt"):
        raise HTTPException(status_code=400, detail="Only .txt files are supported.")
    raw = await file.read()
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        content = raw.decode("latin-1")
    if not content.strip():
        raise HTTPException(status_code=400, detail="Uploaded .txt file is empty.")

    res = ingest_teacher_txt(file.filename, content, topic=topic)
    log_decision(
        student_id="teacher",
        step="teacher_upload_txt",
        rule_or_model=res["route"],
        input_summary=f"filename={res['filename']}, chars={len(content)}",
        output_summary=f"chunks={res['chunks_created']}, questions={res['questions_created']}",
        route=res["route"],
        latency_ms=res["latency_ms"],
    )
    return {
        "status": "uploaded",
        "filename": res["filename"],
        "topic": res["topic"],
        "chunks_created": res["chunks_created"],
        "questions_created": res["questions_created"],
        "route": res["route"],
    }


@app.get("/api/syllabi")
def get_syllabi():
    return {"syllabi": list_syllabus_files()}


@app.get("/api/students")
def list_students():
    conn = get_conn()
    rows = conn.execute("SELECT id, display_name, avatar, language FROM students").fetchall()
    conn.close()
    return {"students": [dict(r) for r in rows]}


@app.post("/api/session/start")
def start_session(req: SessionStartRequest):
    syllabus_file = req.syllabus_file or DEFAULT_SYLLABUS
    try:
        gen_info = ensure_syllabus_questions(syllabus_file)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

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
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO sessions (student_id, syllabus_file, phase, language) VALUES (?, ?, ?, ?)",
        (req.student_id, syllabus_file, req.phase, req.language),
    )
    session_id = cur.lastrowid

    questions = conn.execute(
        "SELECT id, concept_id, tier, weight, text_en, text_hi, options_json FROM questions "
        "WHERE phase = ? AND syllabus_file = ? ORDER BY id ASC",
        (req.phase, syllabus_file),
    ).fetchall()
    conn.commit()
    conn.close()

    formatted_qs = [
        {
            "id": q["id"],
            "concept_id": q["concept_id"],
            "tier": q["tier"],
            "prompt": q["text_hi"] if req.language == "hi" else q["text_en"],
            "options": [o["label"] for o in json.loads(q["options_json"])],
        }
        for q in questions
    ]
    return {
        "session_id": session_id,
        "student_id": req.student_id,
        "syllabus_file": syllabus_file,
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
    res = build_tutor_explanation(
        req.student_id,
        req.misconception_id,
        req.language,
        question_id=req.question_id,
        syllabus_file=req.syllabus_file,
        source_filename=req.source_filename,
        chunk_id=req.chunk_id,
        context_text=req.context_text,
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
def student_result(student_id: str, syllabus_file: Optional[str] = None):
    conn = get_conn()
    if syllabus_file:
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
def teacher_summary():
    conn = get_conn()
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
def draft_worksheet(req: WorksheetDraftRequest):
    prompt_sys = "You are a helpful Indian Grade 6 teacher assistant. Draft 3 concise practice questions in plain text."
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
    conn.commit()
    conn.close()

    log_decision(
        student_id="teacher",
        step="draft_worksheet",
        rule_or_model=route,
        input_summary=f"topic={req.topic}, misc={req.target_misconception}",
        output_summary=f"worksheet_id={ws_id}, status=pending",
        route=route,
        latency_ms=latency_ms,
    )
    return {"worksheet_id": ws_id, "status": "pending", "draft": draft_text, "route": route}


@app.post("/api/teacher/approve")
def teacher_approve(req: ApproveRequest):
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
        student_id="teacher",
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
def get_audit(student_id: Optional[str] = None, step: Optional[str] = None):
    query = "SELECT * FROM decisions WHERE 1=1"
    params = []
    if student_id:
        query += " AND student_id = ?"
        params.append(student_id)
    if step:
        query += " AND step = ?"
        params.append(step)
    query += " ORDER BY id DESC LIMIT 100"

    conn = get_conn()
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return {"decisions": [dict(r) for r in rows]}