from app.db import get_conn
from app.llm_router import (
    generate_with_fallback,
    get_cached_explanation,
    set_cached_explanation,
)


def get_grounded_chunk(misconception_id: str) -> dict:
    conn = get_conn()
    cur = conn.cursor()
    row = cur.execute(
        "SELECT * FROM chunks WHERE enabled = 1 AND misconception_tag = ? ORDER BY id ASC LIMIT 1",
        (misconception_id,),
    ).fetchone()
    if not row:
        row = cur.execute("SELECT * FROM chunks WHERE enabled = 1 ORDER BY id ASC LIMIT 1").fetchone()
    conn.close()

    if not row:
        return {
            "id": None,
            "text_en": "Fractions represent parts of a whole.",
            "text_hi": "भिन्न किसी पूरे हिस्से के भाग को दर्शाती है।",
            "source_label": "Teacher Syllabus",
            "page": 1,
        }
    return dict(row)


def build_tutor_explanation(student_id: str, misconception_id: str, language: str) -> dict:
    chunk = get_grounded_chunk(misconception_id)
    cache_key = (misconception_id, language, chunk["id"])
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
    system_prompt = (
        f"You are VidyaSetu, a warm Grade 6 math tutor for Indian students. Respond in {lang_name}. "
        "Use ONLY the provided syllabus chunk. Include a relatable Indian everyday example (roti, laddoo, or idli). "
        "Give conceptual steps and a hint—NEVER give the final answer directly."
    )
    user_prompt = (
        f"Misconception ID: {misconception_id}\n"
        f"Syllabus Chunk ({citation}): {chunk_text}\n"
        "Explain clearly in 3-4 short sentences."
    )

    text, route, latency_ms = generate_with_fallback(system_prompt, user_prompt)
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