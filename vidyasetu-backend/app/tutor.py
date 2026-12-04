import re
from pathlib import Path
from typing import Optional
from app.db import DEFAULT_SYLLABUS, SYLLABUS_DIR, get_conn
from app.llm_router import (
    generate_with_fallback,
    get_cached_explanation,
    set_cached_explanation,
)


def _best_matching_chunk(rows: list, query_text: str) -> dict:
    tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{4,}", query_text)}
    if not tokens or len(rows) == 1:
        return dict(rows[0])

    best_row = rows[0]
    best_score = -1
    for r in rows:
        chunk_words = {w.lower() for w in re.findall(r"[A-Za-z0-9]{4,}", r["text_en"])}
        overlap = len(tokens & chunk_words)
        if overlap > best_score:
            best_score = overlap
            best_row = r
    return dict(best_row)


def get_grounded_chunk(
    misconception_id: str,
    syllabus_file: str = DEFAULT_SYLLABUS,
    question_prompt: str = "",
) -> dict:
    conn = get_conn()
    cur = conn.cursor()

    rows = cur.execute(
        "SELECT * FROM chunks WHERE enabled = 1 AND syllabus_file = ? ORDER BY id ASC",
        (syllabus_file,),
    ).fetchall()

    if rows and question_prompt:
        conn.close()
        return _best_matching_chunk(rows, question_prompt)

    row = cur.execute(
        "SELECT * FROM chunks WHERE enabled = 1 AND syllabus_file = ? AND misconception_tag = ? ORDER BY id ASC LIMIT 1",
        (syllabus_file, misconception_id),
    ).fetchone()
    if not row and rows:
        row = rows[0]
    if not row:
        row = cur.execute("SELECT * FROM chunks WHERE enabled = 1 ORDER BY id ASC LIMIT 1").fetchone()
    conn.close()

    if not row:
        return {
            "id": None,
            "syllabus_file": syllabus_file,
            "text_en": "Review the key concept in the teacher syllabus carefully.",
            "text_hi": "शिक्षक द्वारा दिए गए पाठ की मुख्य अवधारणा को ध्यान से समझें।",
            "source_label": f"Teacher Syllabus ({syllabus_file})",
            "page": 1,
        }
    return dict(row)


def build_tutor_explanation(
    student_id: str,
    misconception_id: str,
    language: str,
    question_id: Optional[int] = None,
    syllabus_file: Optional[str] = None,
) -> dict:
    question_prompt = ""
    effective_file = syllabus_file or DEFAULT_SYLLABUS

    if question_id is not None:
        conn = get_conn()
        q_row = conn.execute(
            "SELECT syllabus_file, text_en, text_hi FROM questions WHERE id = ?",
            (question_id,),
        ).fetchone()
        conn.close()
        if q_row:
            if not syllabus_file:
                effective_file = q_row["syllabus_file"] or DEFAULT_SYLLABUS
            question_prompt = q_row["text_hi"] if language == "hi" else q_row["text_en"]

    chunk = get_grounded_chunk(misconception_id, effective_file, question_prompt)
    cache_key = (effective_file, question_id, misconception_id, language, chunk["id"])
    cached = get_cached_explanation(cache_key)

    citation = f"{chunk['source_label']}, p. {chunk['page']}"
    chunk_text = chunk["text_hi"] if language == "hi" else chunk["text_en"]

    if cached:
        return {
            "explanation": cached,
            "citation": citation,
            "chunk_id": chunk["id"],
            "route": "cache",
            "latency_ms": 0,
            "cache_hit": True,
        }

    lang_name = "Hindi (Devanagari)" if language == "hi" else "English"
    if effective_file == DEFAULT_SYLLABUS:
        system_prompt = (
            f"You are VidyaSetu, a warm Grade 6 math tutor for Indian students. Respond in {lang_name}. "
            "Use ONLY the provided syllabus chunk. Include a relatable Indian everyday example (roti, laddoo, or idli). "
            "Give conceptual steps and a hint—NEVER give the final answer directly."
        )
    else:
        system_prompt = (
            f"You are VidyaSetu, a helpful school tutor for Indian students. Respond in {lang_name}. "
            "Use ONLY the provided syllabus chunk to explain the concept behind the question. "
            "Give a clear conceptual hint—NEVER reveal the exact correct option directly."
        )

    user_prompt = (
        f"Question: {question_prompt}\n" if question_prompt else ""
    ) + (
        f"Misconception ID: {misconception_id}\n"
        f"Syllabus Chunk ({citation}): {chunk_text}\n"
        "Explain clearly in 3-4 short sentences."
    )

    text, route, latency_ms = generate_with_fallback(
        system_prompt,
        user_prompt,
        max_tokens=260,
        groq_timeout=6.0,
    )
    if not route.startswith("offline_fallback"):
        set_cached_explanation(cache_key, text)

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO explanations (student_id, misconception_id, language, text, citation, chunk_id, status)
        VALUES (?, ?, ?, ?, ?, ?, 'draft')
        """,
        (student_id, misconception_id, language, text, citation, chunk["id"]),
    )
    conn.commit()
    conn.close()

    return {
        "explanation": text,
        "citation": citation,
        "chunk_id": chunk["id"],
        "route": route,
        "latency_ms": latency_ms,
        "cache_hit": False,
    }


LANG_LABELS = {
    "en": "English",
    "hi": "Hindi using Devanagari script (हिन्दी)",
    "kn": "Kannada using Kannada script (ಕನ್ನಡ)",
}


def answer_student_question(
    student_id: str,
    syllabus_file: str,
    question: str,
    language: str = "en",
) -> dict:
    safe_file = DEFAULT_SYLLABUS if syllabus_file == DEFAULT_SYLLABUS else Path(syllabus_file).name

    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM chunks WHERE enabled = 1 AND syllabus_file = ? ORDER BY page ASC, id ASC",
        (safe_file,),
    ).fetchall()
    conn.close()

    selected_chunks: list[dict] = []
    if rows:
        stopwords = {
            "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
            "are", "was", "were", "have", "has", "had", "does", "did", "the", "and",
            "for", "from", "with", "that", "this", "into", "about", "there", "their",
            "they", "them", "these", "those", "will", "would", "can", "could",
            "should", "mentioned", "text", "file", "provide", "under", "main",
        }
        query_tokens = {
            w.lower()
            for w in re.findall(r"[A-Za-z0-9]{3,}", question)
            if w.lower() not in stopwords
        }
        scored = []
        for r in rows:
            d = dict(r)
            chunk_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", d["text_en"])}
            overlap = len(query_tokens & chunk_tokens) if query_tokens else 0
            scored.append((overlap, d))

        max_overlap = max(s[0] for s in scored)
        if max_overlap > 0:
            scored.sort(key=lambda x: (-x[0], x[1]["page"]))
        # Pack top chunks up to ~2600 chars so prefill + Indic generation stay fast on local AI
        total_chars = 0
        for _, d in scored:
            if total_chars + len(d["text_en"]) > 2600 and selected_chunks:
                break
            selected_chunks.append(d)
            total_chars += len(d["text_en"])
        selected_chunks.sort(key=lambda c: c["page"])
    else:
        txt_path = SYLLABUS_DIR / safe_file
        if not txt_path.exists():
            raise FileNotFoundError(f"Syllabus file '{safe_file}' not found.")
        try:
            raw_text = txt_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw_text = txt_path.read_text(encoding="latin-1")
        selected_chunks = [
            {
                "text_en": raw_text.strip()[:2600],
                "text_hi": raw_text.strip()[:2600],
                "source_label": f"Uploaded TXT: {safe_file}",
                "page": 1,
            }
        ]

    context_parts = []
    pages = []
    for ch in selected_chunks:
        ch_text = ch["text_hi"] if (language == "hi" and ch.get("text_hi")) else ch["text_en"]
        context_parts.append(f"[p. {ch['page']}] {ch_text}")
        pages.append(str(ch["page"]))

    source_label = selected_chunks[0]["source_label"]
    citation = f"{source_label} (p. {', '.join(pages)})"
    context_blob = "\n\n".join(context_parts)[:2800]

    lang_instruction = LANG_LABELS.get(language, "English")
    system_prompt = (
        f"You are VidyaSetu, a helpful school tutor for Indian students. "
        f"You MUST write your entire answer in {lang_instruction}. "
        "Answer the student's question strictly using ONLY the provided syllabus excerpts. "
        "Be clear, concise (2-3 short sentences), and helpful. "
        f"If the excerpts do not contain the answer, clearly say so in {lang_instruction}."
    )
    user_prompt = (
        f"Selected File: {safe_file}\n"
        f"Syllabus Excerpts:\n{context_blob}\n\n"
        f"Student Question: {question.strip()}\n"
        f"Answer in {lang_instruction}:"
    )

    answer_text, route, latency_ms = generate_with_fallback(
        system_prompt,
        user_prompt,
        max_tokens=240,
        groq_timeout=10.0,
    )

    return {
        "answer": answer_text,
        "citation": citation,
        "syllabus_file": safe_file,
        "language": language,
        "route": route,
        "latency_ms": latency_ms,
    }