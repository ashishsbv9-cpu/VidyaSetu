import json
import math
import re
from pathlib import Path
from typing import Any, Optional
from app.db import DEFAULT_SYLLABUS, SYLLABUS_DIR, get_conn
from app.llm_router import (
    _offline_guidance_fallback,
    generate_with_fallback,
    get_cached_explanation,
    get_cached_visual,
    set_cached_explanation,
    set_cached_visual,
)
from app.question_gen import _extract_json_block
from app.schemas import VisualSpec


_BAR_COLORS = ["#4f46e5", "#059669", "#d97706", "#0284c7", "#be123c"]


def _lt(en: str, hi: str = "", kn: str = "") -> dict[str, str]:
    return {"en": en, "hi": hi or en, "kn": kn or en}


def _coerce_lt(val: Any, fallback: str = "") -> dict[str, str]:
    if isinstance(val, dict):
        en = str(val.get("en") or val.get("hi") or val.get("kn") or fallback).strip()
        hi = str(val.get("hi") or en).strip()
        kn = str(val.get("kn") or en).strip()
        return {"en": en, "hi": hi, "kn": kn}
    text = str(val or fallback).strip()
    return {"en": text, "hi": text, "kn": text}


def _deterministic_fraction_visual(misconception_id: str, question_prompt: str = "") -> dict:
    """Fast, offline-safe deterministic VisualSpec for built-in misconceptions M1-M5."""
    fracs = [(int(n), int(d)) for n, d in re.findall(r"(\d+)\s*/\s*(\d+)", question_prompt) if int(d) > 0]
    mixed = re.search(r"(\d+)\s+(\d+)\s*/\s*(\d+)", question_prompt)
    is_laddoo = ("laddoo" in question_prompt.lower()) or ("लड्डू" in question_prompt) or ("ಲಾಡು" in question_prompt)

    if misconception_id == "M2":
        if len(fracs) >= 2:
            ln, ld = fracs[0]
            rn, rd = fracs[1]
        else:
            ln, ld, rn, rd = 1, 4, 1, 8
        return VisualSpec(
            template="fraction_compare",
            title=_lt(
                f"Comparing {ln}/{ld} and {rn}/{rd}",
                f"{ln}/{ld} और {rn}/{rd} की तुलना",
                f"{ln}/{ld} ಮತ್ತು {rn}/{rd} ಹೋಲಿಕೆ",
            ),
            caption=_lt(
                "More equal slices make each single piece smaller. Slide the slice count to test!",
                "ज़्यादा बराबर टुकड़े करने पर हर हिस्सा छोटा हो जाता है। स्लाइडर से बदलकर देखें!",
                "ಹೆಚ್ಚು ಸಮಾನ ಭಾಗಗಳಾದಂತೆ ಪ್ರತಿಯೊಂದು ತುಂಡು ಚಿಕ್ಕದಾಗುತ್ತದೆ. ಸ್ಲೈಡರ್ ಬದಲಾಯಿಸಿ ನೋಡಿ!",
            ),
            left_numerator=ln,
            left_denominator=ld,
            right_numerator=rn,
            right_denominator=rd,
        ).model_dump()

    if misconception_id == "M3":
        if mixed:
            whole, p_num, p_den = int(mixed.group(1)), int(mixed.group(2)), max(1, int(mixed.group(3)))
        else:
            whole, p_num, p_den = 2, 1, 2
        unit_lt = (
            _lt("laddoo", "लड्डू", "ಲಾಡು")
            if is_laddoo
            else _lt("roti", "रोटी", "ರೊಟ್ಟಿ")
        )
        return VisualSpec(
            template="mixed_number",
            title=_lt(
                f"Understanding Mixed Number {whole} {p_num}/{p_den}",
                f"मिश्रित भिन्न {whole} {p_num}/{p_den} को समझें",
                f"ಮಿಶ್ರ ಭಿನ್ನರಾಶಿ {whole} {p_num}/{p_den} ಅರ್ಥಮಾಡಿಕೊಳ್ಳಿ",
            ),
            caption=_lt(
                f"A mixed number has {whole} full units plus {p_num}/{p_den} of the next unit.",
                f"मिश्रित भिन्न में {whole} पूरे हिस्से और साथ में {p_num}/{p_den} हिस्सा होता है।",
                f"ಮಿಶ್ರ ಭಿನ್ನರಾಶಿಯಲ್ಲಿ {whole} ಪೂರ್ಣ ಭಾಗಗಳು ಮತ್ತು {p_num}/{p_den} ಭಾಗ ಸೇರಿರುತ್ತವೆ.",
            ),
            whole_units=whole,
            part_numerator=p_num,
            part_denominator=p_den,
            unit_name=unit_lt,
        ).model_dump()

    if misconception_id == "M4":
        return VisualSpec(
            template="fraction_compare",
            title=_lt(
                "Equivalent Fractions: 1/2 and 2/4",
                "समतुल्य भिन्न: 1/2 और 2/4",
                "ಸಮಾನ ಭಿನ್ನರಾಶಿಗಳು: 1/2 ಮತ್ತು 2/4",
            ),
            caption=_lt(
                "Multiplying top and bottom by the same number keeps the shaded portion equal.",
                "अंश और हर दोनों को एक ही संख्या से गुणा करने पर रंगा हुआ हिस्सा बराबर रहता है।",
                "ಅಂಶ ಮತ್ತು ಛೇದವನ್ನು ಒಂದೇ ಸಂಖ್ಯೆಯಿಂದ ಗುಣಿಸಿದಾಗ ಬಣ್ಣದ ಭಾಗ ಸಮಾನವಾಗಿರುತ್ತದೆ.",
            ),
            left_numerator=1,
            left_denominator=2,
            right_numerator=2,
            right_denominator=4,
        ).model_dump()

    # M1 or M5: fraction_add
    if len(fracs) >= 2:
        an, ad = fracs[0]
        bn, bd = fracs[1]
    else:
        an, ad, bn, bd = 1, 2, 1, 3
    lcm = math.lcm(ad, bd)
    res_n = an * (lcm // ad) + bn * (lcm // bd)
    return VisualSpec(
        template="fraction_add",
        title=_lt(
            f"Adding Fractions: {an}/{ad} + {bn}/{bd}",
            f"भिन्नों का जोड़: {an}/{ad} + {bn}/{bd}",
            f"ಭಿನ್ನರಾಶಿಗಳ ಸಂಕಲನ: {an}/{ad} + {bn}/{bd}",
        ),
        caption=_lt(
            f"First split into {lcm} equal parts, then add the numerators ({res_n}/{lcm}) without adding denominators.",
            f"पहले {lcm} बराबर हिस्से बनाएं, फिर हर को बदले बिना अंश जोड़ें ({res_n}/{lcm})।",
            f"ಮೊದಲು {lcm} ಸಮಾನ ಭಾಗಗಳಾಗಿ ವಿಭಜಿಸಿ, ನಂತರ ಛೇದ ಬದಲಾಯಿಸದೆ ಅಂಶಗಳನ್ನು ಕೂಡಿಸಿ ({res_n}/{lcm}).",
        ),
        add_a_num=an,
        add_a_den=ad,
        add_b_num=bn,
        add_b_den=bd,
        common_denominator=lcm,
        result_num=res_n,
    ).model_dump()


def _deterministic_visual_from_text(
    context_text: str,
    topic_or_question: str = "",
    source_filename: str = "",
) -> dict:
    """Offline fallback VisualSpec extracted deterministically from any uploaded .txt context."""
    pct_matches = re.findall(
        r"([A-Za-z][A-Za-z0-9\s/-]{2,28}?)\s*(?:\(|[:\-–])\s*(\d+(?:\.\d+)?)\s*%",
        context_text,
    )
    bars = []
    seen_labels: set[str] = set()
    for raw_label, raw_val in pct_matches:
        clean_label = re.sub(r"^[*\-\d.\s]+", "", raw_label).strip(" :-–(")
        if not clean_label or clean_label.lower() in seen_labels:
            continue
        seen_labels.add(clean_label.lower())
        bars.append(
            {
                "label": _lt(clean_label[:32]),
                "value": float(raw_val),
                "unit": "%",
                "color": _BAR_COLORS[len(bars) % len(_BAR_COLORS)],
            }
        )
        if len(bars) >= 5:
            break

    heading = topic_or_question.strip()[:55] or source_filename or "Key Concept Breakdown"
    if len(bars) >= 2:
        return VisualSpec(
            template="bar_breakdown",
            title=_lt(
                f"Breakdown: {heading}",
                f"विवरण: {heading}",
                f"ವಿವರಣೆ: {heading}",
            ),
            caption=_lt(
                f"Key percentages extracted from {source_filename or 'the uploaded text'}.",
                f"{source_filename or 'पाठ'} से मुख्य प्रतिशत आँकड़े।",
                f"{source_filename or 'ಪಠ್ಯ'} ದಿಂದ ಪಡೆದ ಪ್ರಮುಖ ಶೇಕಡಾವಾರು ವಿವರಗಳು.",
            ),
            bars=bars,
        ).model_dump()

    sentences = [
        re.sub(r"^[*\-\d.\s]+", "", s).strip()
        for s in re.split(r"(?<=[.!?])\s+|\n+", context_text)
        if len(s.strip()) >= 18
    ]
    steps = [_lt(s[:75]) for s in sentences[:3]]
    from_txt = (sentences[0][:38] if sentences else "Source Concept")
    to_txt = (sentences[1][:38] if len(sentences) > 1 else "Key Outcome")
    return VisualSpec(
        template="process_transfer",
        title=_lt(
            f"Concept Flow: {heading}",
            f"अवधारणा प्रवाह: {heading}",
            f"ಪರಿಕಲ್ಪನಾ ಹರಿವು: {heading}",
        ),
        caption=_lt(
            f"Step-by-step concept summary from {source_filename or 'the syllabus text'}.",
            f"{source_filename or 'पाठ'} से चरण-दर-चरण अवधारणा सारांश।",
            f"{source_filename or 'ಪಠ್ಯ'} ದಿಂದ ಹಂತ ಹಂತದ ಪರಿಕಲ್ಪನಾ ಸಾರಾಂಶ.",
        ),
        from_node=_lt(from_txt),
        to_node=_lt(to_txt),
        transfer_label=_lt("Leads to", "परिणाम", "ಫಲಿತಾಂಶ"),
        steps=steps,
    ).model_dump()


def _normalize_visual_spec(raw: Any) -> dict | None:
    if not isinstance(raw, dict):
        return None
    template = str(raw.get("template") or "").strip()
    if template not in (
        "fraction_compare",
        "fraction_add",
        "mixed_number",
        "bar_breakdown",
        "process_transfer",
    ):
        return None

    data: dict[str, Any] = {
        "template": template,
        "title": _coerce_lt(raw.get("title"), "Concept Visual"),
        "caption": _coerce_lt(raw.get("caption"), "Interactive concept diagram."),
    }

    if template == "bar_breakdown":
        norm_bars = []
        for idx, b in enumerate(raw.get("bars") or []):
            if not isinstance(b, dict):
                continue
            try:
                val = float(b.get("value", 0))
            except (TypeError, ValueError):
                continue
            norm_bars.append(
                {
                    "label": _coerce_lt(b.get("label"), f"Item {idx + 1}"),
                    "value": val,
                    "unit": str(b.get("unit") or "%")[:8],
                    "color": str(b.get("color") or _BAR_COLORS[idx % len(_BAR_COLORS)]),
                }
            )
        if not norm_bars:
            return None
        data["bars"] = norm_bars[:6]
    elif template == "process_transfer":
        data["from_node"] = _coerce_lt(raw.get("from_node"), "Input / Cause")
        data["to_node"] = _coerce_lt(raw.get("to_node"), "Result / Effect")
        data["transfer_label"] = _coerce_lt(raw.get("transfer_label"), "Transfer")
        raw_steps = raw.get("steps") or []
        data["steps"] = [_coerce_lt(s) for s in raw_steps[:4] if s]
    elif template == "fraction_compare":
        data["left_numerator"] = max(1, int(raw.get("left_numerator") or 1))
        data["left_denominator"] = max(1, int(raw.get("left_denominator") or 4))
        data["right_numerator"] = max(1, int(raw.get("right_numerator") or 1))
        data["right_denominator"] = max(1, int(raw.get("right_denominator") or 8))
    elif template == "fraction_add":
        an = max(1, int(raw.get("add_a_num") or 1))
        ad = max(1, int(raw.get("add_a_den") or 2))
        bn = max(1, int(raw.get("add_b_num") or 1))
        bd = max(1, int(raw.get("add_b_den") or 3))
        lcm = int(raw.get("common_denominator") or math.lcm(ad, bd))
        res_n = int(raw.get("result_num") or (an * (lcm // ad) + bn * (lcm // bd)))
        data.update(
            {
                "add_a_num": an,
                "add_a_den": ad,
                "add_b_num": bn,
                "add_b_den": bd,
                "common_denominator": max(1, lcm),
                "result_num": max(1, res_n),
            }
        )
    elif template == "mixed_number":
        data["whole_units"] = max(0, int(raw.get("whole_units") or 2))
        data["part_numerator"] = max(0, int(raw.get("part_numerator") or 1))
        data["part_denominator"] = max(1, int(raw.get("part_denominator") or 2))
        data["unit_name"] = _coerce_lt(raw.get("unit_name"), "unit")

    try:
        return VisualSpec.model_validate(data).model_dump()
    except Exception:
        return None


def generate_visual_spec_for_context(
    context_text: str,
    topic_or_question: str = "",
    source_filename: str = "",
    allow_llm: bool = True,
) -> dict | None:
    """
    Generates a trilingual (en, hi, kn) VisualSpec JSON for an uploaded .txt context.
    Falls back cleanly to a deterministic visual if LLM fails or is offline.
    """
    if not context_text.strip():
        return None

    if allow_llm:
        sys_p = (
            "You design compact educational SVG visual specs for Indian students. "
            "Return ONLY valid JSON for ONE visual choosing the best template from: "
            "'bar_breakdown' (for percentages/quantities/comparisons) or "
            "'process_transfer' (for cause-effect, cycles, flows, definitions, conservation steps). "
            "Every text field MUST be an object {\"en\": \"...\", \"hi\": \"...\", \"kn\": \"...\"} "
            "with accurate English, Hindi (Devanagari), and Kannada (ಕನ್ನಡ script). Keep labels short (<= 5 words).\n"
            "Schema for bar_breakdown: {\"template\": \"bar_breakdown\", \"title\": {\"en\",\"hi\",\"kn\"}, "
            "\"caption\": {\"en\",\"hi\",\"kn\"}, \"bars\": [{\"label\": {\"en\",\"hi\",\"kn\"}, \"value\": number, \"unit\": \"%\"}]}.\n"
            "Schema for process_transfer: {\"template\": \"process_transfer\", \"title\": {\"en\",\"hi\",\"kn\"}, "
            "\"caption\": {\"en\",\"hi\",\"kn\"}, \"from_node\": {\"en\",\"hi\",\"kn\"}, \"to_node\": {\"en\",\"hi\",\"kn\"}, "
            "\"transfer_label\": {\"en\",\"hi\",\"kn\"}, \"steps\": [{\"en\",\"hi\",\"kn\"}]}."
        )
        usr_p = (
            f"Source File: {source_filename}\n"
            f"Question/Topic: {topic_or_question[:220]}\n"
            f"Syllabus Excerpt:\n{context_text.strip()[:1800]}"
        )
        raw_text, route, _ = generate_with_fallback(
            sys_p,
            usr_p,
            max_tokens=1400,
            groq_timeout=12.0,
            json_mode=True,
            temperature=0.1,
        )
        if not route.startswith("offline_fallback"):
            try:
                parsed = _extract_json_block(raw_text)
                norm = _normalize_visual_spec(parsed)
                if norm:
                    return norm
            except Exception:
                pass

    return _deterministic_visual_from_text(context_text, topic_or_question, source_filename)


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
    source_filename: Optional[str] = None,
    chunk_id: Optional[int] = None,
    context_text: Optional[str] = None,
) -> dict:
    question_prompt = ""
    effective_file = source_filename or syllabus_file or DEFAULT_SYLLABUS

    if question_id is not None:
        conn = get_conn()
        q_row = conn.execute(
            "SELECT syllabus_file, text_en, text_hi FROM questions WHERE id = ?",
            (question_id,),
        ).fetchone()
        conn.close()
        if q_row:
            if not (source_filename or syllabus_file):
                effective_file = q_row["syllabus_file"] or DEFAULT_SYLLABUS
            question_prompt = q_row["text_hi"] if language == "hi" else q_row["text_en"]

    chunk: dict | None = None
    if chunk_id is not None:
        conn = get_conn()
        c_row = conn.execute("SELECT * FROM chunks WHERE id = ?", (chunk_id,)).fetchone()
        conn.close()
        if c_row:
            chunk = dict(c_row)
            if not (source_filename or syllabus_file):
                effective_file = chunk.get("syllabus_file") or effective_file

    if chunk is None:
        chunk = get_grounded_chunk(misconception_id, effective_file, question_prompt)

    effective_context = (context_text or "").strip()
    cache_key = (effective_file, question_id, misconception_id, language, chunk["id"], effective_context[:120])
    cached = get_cached_explanation(cache_key)
    cached_visual = get_cached_visual(cache_key)

    citation = f"{chunk['source_label']}, p. {chunk['page']}"
    chunk_text_en = effective_context or chunk["text_en"]
    chunk_text = chunk["text_hi"] if (language == "hi" and not effective_context) else chunk_text_en
    is_custom_txt = (
        effective_file != DEFAULT_SYLLABUS
        or chunk.get("concept_id") == "uploaded_syllabus"
        or bool(effective_context)
    )

    if cached:
        if cached_visual is None:
            cached_visual = (
                _deterministic_visual_from_text(chunk_text_en, question_prompt, effective_file)
                if is_custom_txt
                else _deterministic_fraction_visual(misconception_id, question_prompt)
            )
        return {
            "explanation": cached,
            "citation": citation,
            "chunk_id": chunk["id"],
            "route": "cache",
            "latency_ms": 0,
            "cache_hit": True,
            "visual_spec": cached_visual,
        }

    total_latency_ms = 0
    if language == "kn":
        en_sys = (
            "You are VidyaSetu, a warm Grade 6 math tutor for Indian students. "
            if not is_custom_txt
            else "You are VidyaSetu, a helpful school tutor for Indian students. "
        ) + (
            "Use ONLY the provided syllabus chunk to explain the concept behind the question. "
            "Give a clear conceptual hint in 3-4 short English sentences—NEVER reveal the exact correct option directly."
        )
        en_usr = (
            (f"Question: {question_prompt}\n" if question_prompt else "")
            + f"Misconception ID: {misconception_id}\n"
            + f"Syllabus Chunk ({citation}): {chunk_text_en}\n"
            + "Explain clearly in 3-4 short sentences."
        )
        en_text, route, latency_ms = generate_with_fallback(
            en_sys,
            en_usr,
            max_tokens=360,
            groq_timeout=12.0,
            language="en",
        )
        total_latency_ms += latency_ms
        if route.startswith("offline_fallback"):
            text = _offline_guidance_fallback("", language="kn")
        else:
            tr_text, tr_route, tr_ms = _translate_grounded_answer(en_text, "kn")
            total_latency_ms += tr_ms
            if tr_route.startswith("offline_fallback"):
                text = en_text
            else:
                text = tr_text
                route = tr_route
    else:
        lang_name = "Hindi (Devanagari)" if language == "hi" else "English"
        if not is_custom_txt:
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
            max_tokens=320,
            groq_timeout=12.0,
            language=language,
        )
        total_latency_ms += latency_ms

    if is_custom_txt:
        visual_spec = generate_visual_spec_for_context(
            chunk_text_en,
            question_prompt or misconception_id,
            effective_file,
            allow_llm=route.startswith("groq:"),
        )
    else:
        visual_spec = _deterministic_fraction_visual(misconception_id, question_prompt)

    if not route.startswith("offline_fallback"):
        set_cached_explanation(cache_key, text)
        set_cached_visual(cache_key, visual_spec)

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO explanations (student_id, misconception_id, language, text, citation, chunk_id, visual_spec_json, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'draft')
        """,
        (
            student_id,
            misconception_id,
            language,
            text,
            citation,
            chunk["id"],
            json.dumps(visual_spec, ensure_ascii=False) if visual_spec else None,
        ),
    )
    conn.commit()
    conn.close()

    return {
        "explanation": text,
        "citation": citation,
        "chunk_id": chunk["id"],
        "route": route,
        "latency_ms": total_latency_ms,
        "cache_hit": False,
        "visual_spec": visual_spec,
    }


LANG_LABELS = {
    "en": "English",
    "hi": "Hindi using Devanagari script (हिन्दी)",
    "kn": "Kannada using Kannada script (ಕನ್ನಡ)",
}

_SEARCH_STOPWORDS = {
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "are", "was", "were", "have", "has", "had", "does", "did", "the", "and",
    "for", "from", "with", "that", "this", "into", "about", "there", "their",
    "they", "them", "these", "those", "will", "would", "can", "could",
    "should", "mentioned", "text", "file", "provide", "under", "main", "explain",
}


def _extract_ascii_tokens(text: str) -> set[str]:
    return {
        w.lower()
        for w in re.findall(r"[A-Za-z0-9]{3,}", text)
        if w.lower() not in _SEARCH_STOPWORDS
    }


def _translate_query_to_english(question: str) -> tuple[str, int]:
    """Translates non-English student questions into concise English for accurate syllabus search."""
    if not any(ord(ch) > 127 for ch in question):
        return question, 0

    sys_p = (
        "Translate the student's question into clear, concise English. "
        "Output ONLY the English question, nothing else."
    )
    translated, route, latency_ms = generate_with_fallback(
        sys_p,
        question.strip(),
        max_tokens=100,
        groq_timeout=8.0,
        language="en",
        temperature=0.0,
    )
    if route.startswith("offline_fallback") or not translated.strip():
        return question, latency_ms
    return translated.strip(), latency_ms


def _translate_grounded_answer(english_answer: str, language: str) -> tuple[str, str, int]:
    """Translates a verified English answer into accurate, natural Kannada or Hindi."""
    if language == "kn":
        sys_p = (
            "You are an expert English-to-Kannada academic translator for Indian school students (NCERT curriculum). "
            "Translate the given English answer into accurate, natural, grammatically clean Kannada (ಕನ್ನಡ script only). "
            "Preserve EVERY fact, number, list item, and concept faithfully without omitting or altering meaning. "
            "Use natural, standard Kannada textbook vocabulary rather than literal word-by-word or phonetic guesses "
            "(for example: barren land = ಬಂಜರು ಭೂಮಿ, waste land = ವ್ಯರ್ಥ ಭೂಮಿ, cultivation = ಕೃಷಿ / ಬೆಳೆ ಬೆಳೆಯಲು, "
            "land degradation = ಭೂ ಅವನತಿ ಅಥವಾ ಭೂ ಸವಕಳಿ, afforestation = ಅರಣ್ಯೀಕರಣ, thorny bushes = ಮುಳ್ಳಿನ ಪೊದೆಗಳು, "
            "sand dunes = ಮರಳು ದಿಬ್ಬಗಳು, arid areas = ಶುಷ್ಕ ಪ್ರದೇಶಗಳು, waste treatment = ತ್ಯಾಜ್ಯ ಸಂಸ್ಕರಣೆ). "
            "Never phonetically transliterate ordinary English words like 'barren' as 'ಬರ್ನ್', and never mix Devanagari or other scripts into the Kannada text. "
            "Output ONLY the Kannada translation in pure Kannada script with no extra commentary."
        )
    else:
        sys_p = (
            "You are an expert English-to-Hindi academic translator for Indian school students (NCERT curriculum). "
            "Translate the given English answer into accurate, natural, grammatically correct Hindi (Devanagari script only). "
            "Preserve EVERY fact, number, list item, and concept faithfully without omitting or altering meaning. "
            "Output ONLY the Hindi translation with no extra commentary."
        )

    return generate_with_fallback(
        sys_p,
        english_answer,
        max_tokens=900,
        groq_timeout=12.0,
        language=language,
        temperature=0.1,
    )


def _select_relevant_chunks(
    safe_file: str,
    query_text: str,
    max_chars: int = 3200,
    fallback_misc_id: str | None = None,
) -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM chunks WHERE enabled = 1 AND syllabus_file = ? ORDER BY page ASC, id ASC",
        (safe_file,),
    ).fetchall()
    conn.close()

    selected_chunks: list[dict] = []
    if rows:
        query_tokens = _extract_ascii_tokens(query_text)
        scored = []
        for r in rows:
            d = dict(r)
            chunk_tokens = _extract_ascii_tokens(d["text_en"])
            overlap = len(query_tokens & chunk_tokens) if query_tokens else 0
            if fallback_misc_id and d.get("misconception_tag") == fallback_misc_id:
                overlap += 2
            scored.append((overlap, d))

        max_overlap = max(s[0] for s in scored)
        if max_overlap > 0:
            scored.sort(key=lambda x: (-x[0], x[1]["page"]))
        total_chars = 0
        for _, d in scored:
            if total_chars + len(d["text_en"]) > max_chars and selected_chunks:
                break
            selected_chunks.append(d)
            total_chars += len(d["text_en"])
        selected_chunks.sort(key=lambda c: c["page"])
        return selected_chunks

    txt_path = SYLLABUS_DIR / safe_file
    if txt_path.exists():
        try:
            raw_text = txt_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw_text = txt_path.read_text(encoding="latin-1")
        return [
            {
                "id": None,
                "text_en": raw_text.strip()[:max_chars],
                "text_hi": raw_text.strip()[:max_chars],
                "source_label": f"Uploaded TXT: {safe_file}",
                "page": 1,
                "concept_id": "uploaded_syllabus",
            }
        ]

    return [get_grounded_chunk(fallback_misc_id or "M1", safe_file, query_text)]


def answer_student_question(
    student_id: str,
    syllabus_file: str,
    question: str,
    language: str = "en",
    chunk_id: Optional[int] = None,
    context_text: Optional[str] = None,
) -> dict:
    safe_file = DEFAULT_SYLLABUS if syllabus_file == DEFAULT_SYLLABUS else Path(syllabus_file).name

    conn = get_conn()
    explicit_chunk = (
        conn.execute("SELECT * FROM chunks WHERE id = ?", (chunk_id,)).fetchone()
        if chunk_id is not None
        else None
    )
    conn.close()

    search_question, query_latency_ms = _translate_query_to_english(question)

    if context_text and context_text.strip():
        selected_chunks = [
            {
                "text_en": context_text.strip()[:3200],
                "text_hi": context_text.strip()[:3200],
                "source_label": f"Uploaded TXT: {safe_file}",
                "page": 1,
            }
        ]
    elif explicit_chunk is not None:
        selected_chunks = [dict(explicit_chunk)]
    else:
        txt_path = SYLLABUS_DIR / safe_file
        conn = get_conn()
        has_chunks = conn.execute(
            "SELECT 1 FROM chunks WHERE enabled = 1 AND syllabus_file = ? LIMIT 1",
            (safe_file,),
        ).fetchone()
        conn.close()
        if not has_chunks and not txt_path.exists():
            raise FileNotFoundError(f"Syllabus file '{safe_file}' not found.")
        selected_chunks = _select_relevant_chunks(
            safe_file, f"{question} {search_question}", max_chars=3200
        )

    context_parts = []
    pages = []
    for ch in selected_chunks:
        context_parts.append(f"[p. {ch['page']}] {ch['text_en']}")
        pages.append(str(ch["page"]))

    source_label = selected_chunks[0]["source_label"]
    citation = f"{source_label} (p. {', '.join(pages)})"
    context_blob = "\n\n".join(context_parts)[:3400]

    # Step 1: Always ground and verify the exact answer in English first so factual accuracy
    # is identical regardless of the requested output language.
    en_system_prompt = (
        "You are VidyaSetu, a helpful school tutor for Indian students. "
        "Answer the student's question in clear, accurate English strictly using ONLY the provided syllabus excerpts. "
        "Include all relevant facts or points from the excerpts concisely (2-4 short sentences). "
        "If the excerpts do not contain the answer, clearly say so."
    )
    en_user_prompt = (
        f"Selected File: {safe_file}\n"
        f"Syllabus Excerpts:\n{context_blob}\n\n"
        f"Student Question: {search_question.strip()}\n"
        "Answer in English:"
    )

    english_answer, route, latency_ms = generate_with_fallback(
        en_system_prompt,
        en_user_prompt,
        max_tokens=450,
        groq_timeout=12.0,
        language="en",
    )
    total_latency_ms = query_latency_ms + latency_ms

    visual_spec = (
        _deterministic_visual_from_text(context_blob, search_question, safe_file)
        if route.startswith("offline_fallback")
        else generate_visual_spec_for_context(
            english_answer + "\n\n" + context_blob[:1200],
            search_question,
            safe_file,
            allow_llm=route.startswith("groq:"),
        )
    )

    if language == "en":
        return {
            "answer": english_answer,
            "citation": citation,
            "syllabus_file": safe_file,
            "language": language,
            "route": route,
            "latency_ms": total_latency_ms,
            "visual_spec": visual_spec,
        }

    if route.startswith("offline_fallback"):
        return {
            "answer": _offline_guidance_fallback("", language=language),
            "citation": citation,
            "syllabus_file": safe_file,
            "language": language,
            "route": route,
            "latency_ms": total_latency_ms,
            "visual_spec": visual_spec,
        }

    # Step 2: Translate the verified English answer accurately into Kannada / Hindi.
    translated_answer, trans_route, trans_latency = _translate_grounded_answer(english_answer, language)
    total_latency_ms += trans_latency

    if trans_route.startswith("offline_fallback"):
        final_answer = english_answer
        final_route = f"{route} (translation_fallback)"
    else:
        final_answer = translated_answer
        final_route = trans_route

    return {
        "answer": final_answer,
        "citation": citation,
        "syllabus_file": safe_file,
        "language": language,
        "route": final_route,
        "latency_ms": total_latency_ms,
        "visual_spec": visual_spec,
    }


_FOLLOWUP_CHIP_BANKS: dict[str, dict[str, list[str]]] = {
    "unanswered": {
        "en": [
            "Give me a hint",
            "Explain this concept simply",
            "Show me a real-life example",
            "What does the syllabus say?",
        ],
        "hi": [
            "मुझे एक संकेत दें",
            "इस अवधारणा को सरलता से समझाएँ",
            "रोज़मर्रा का उदाहरण दिखाएँ",
            "पाठ में इसके बारे में क्या लिखा है?",
        ],
        "kn": [
            "ಒಂದು ಸುಳಿವು ನೀಡಿ",
            "ಈ ಪರಿಕಲ್ಪನೆಯನ್ನು ಸರಳವಾಗಿ ವಿವರಿಸಿ",
            "ನಿಜ ಜೀವನದ ಉದಾಹರಣೆ ತೋರಿಸಿ",
            "ಪಠ್ಯದಲ್ಲಿ ಇದರ ಬಗ್ಗೆ ಏನಿದೆ?",
        ],
    },
    "incorrect": {
        "en": [
            "Why is my answer wrong?",
            "Show me a real-life example",
            "Explain step-by-step",
            "How does the syllabus explain this?",
        ],
        "hi": [
            "मेरा उत्तर गलत क्यों है?",
            "रोज़मर्रा का उदाहरण दिखाएँ",
            "चरण-दर-चरण समझाएँ",
            "पाठ में यह कैसे समझाया गया है?",
        ],
        "kn": [
            "ನನ್ನ ಉತ್ತರ ಏಕೆ ತಪ್ಪಾಗಿದೆ?",
            "ನಿಜ ಜೀವನದ ಉದಾಹರಣೆ ತೋರಿಸಿ",
            "ಹಂತ ಹಂತವಾಗಿ ವಿವರಿಸಿ",
            "ಪಠ್ಯದಲ್ಲಿ ಇದನ್ನು ಹೇಗೆ ವಿವರಿಸಲಾಗಿದೆ?",
        ],
    },
    "correct": {
        "en": [
            "Why does this work?",
            "Show me a real-life example",
            "Give me a quick recap",
            "How does this connect to the syllabus?",
        ],
        "hi": [
            "यह उत्तर सही क्यों है?",
            "रोज़मर्रा का उदाहरण दिखाएँ",
            "संक्षेप में दोहराएँ",
            "यह पाठ से कैसे जुड़ता है?",
        ],
        "kn": [
            "ಈ ಉತ್ತರ ಏಕೆ ಸರಿಯಾಗಿದೆ?",
            "ನಿಜ ಜೀವನದ ಉದಾಹರಣೆ ತೋರಿಸಿ",
            "ಸಂಕ್ಷಿಪ್ತ ಸಾರಾಂಶ ನೀಡಿ",
            "ಇದು ಪಠ್ಯಕ್ಕೆ ಹೇಗೆ ಸಂಬಂಧಿಸಿದೆ?",
        ],
    },
}


def _build_suggested_followups(
    language: str,
    answered: bool,
    is_correct: Optional[bool],
    user_message: str,
    history: list[dict[str, str]],
) -> list[str]:
    lang = language if language in ("en", "hi", "kn") else "en"
    bucket = "unanswered" if not answered else ("correct" if is_correct else "incorrect")
    candidates = _FOLLOWUP_CHIP_BANKS[bucket][lang]

    asked = {user_message.strip().lower()}
    for turn in history:
        role = str(turn.get("role") or "").lower()
        txt = str(turn.get("content") or turn.get("text") or turn.get("user") or "").strip().lower()
        if txt and role in ("student", "user", ""):
            asked.add(txt)

    filtered = [c for c in candidates if c.lower() not in asked]
    if len(filtered) < 2:
        filtered = candidates
    return filtered[:3]


def _offline_followup_reply(
    language: str,
    answered: bool,
    is_correct: Optional[bool],
    chosen_label: str,
    chunk_text: str,
    citation: str,
) -> str:
    snippet = chunk_text.strip()[:180]
    if language == "kn":
        if answered and not is_correct and chosen_label:
            return (
                f"ಸ್ಥಳೀಯ AI ಪ್ರಸ್ತುತ ಲಭ್ಯವಿಲ್ಲ, ಆದರೆ ಪಠ್ಯ ({citation}) ಪ್ರಕಾರ ಮುಖ್ಯ ಅಂಶ ಹೀಗಿದೆ: {snippet}. "
                f"ನೀವು ಆಯ್ಕೆ ಮಾಡಿದ '{chosen_label}' ಉತ್ತರವನ್ನು ಈ ಪಠ್ಯದೊಂದಿಗೆ ಹಂತ ಹಂತವಾಗಿ ಹೋಲಿಸಿ ನೋಡಿ."
            )
        return (
            f"ಸ್ಥಳೀಯ AI ಪ್ರಸ್ತುತ ಲಭ್ಯವಿಲ್ಲ. ಪಠ್ಯ ({citation}) ರಲ್ಲಿನ ಮುಖ್ಯ ಅಂಶ: {snippet}. "
            "ದಯವಿಟ್ಟು ಈ ಅಂಶವನ್ನು ಗಮನದಲ್ಲಿಟ್ಟುಕೊಂಡು ಹಂತ ಹಂತವಾಗಿ ಯೋಚಿಸಿ."
        )
    if language == "hi":
        if answered and not is_correct and chosen_label:
            return (
                f"स्थानीय AI अभी उपलब्ध नहीं है, लेकिन पाठ ({citation}) का मुख्य बिंदु यह है: {snippet}। "
                f"अपने चुने हुए उत्तर '{chosen_label}' को इस नियम से चरण-दर-चरण मिलाकर देखें।"
            )
        return (
            f"स्थानीय AI अभी उपलब्ध नहीं है। पाठ ({citation}) का मुख्य बिंदु: {snippet}। "
            "इसे ध्यान में रखकर चरण-दर-चरण सोचें।"
        )
    if answered and not is_correct and chosen_label:
        return (
            f"Local AI is currently unavailable, but based on {citation}: {snippet}. "
            f"Compare your choice '{chosen_label}' against this step by step."
        )
    return (
        f"Local AI is currently unavailable. Key takeaway from {citation}: {snippet}. "
        "Work through this concept one step at a time."
    )


def answer_tutor_followup(
    student_id: str,
    question_id: int,
    user_message: str,
    session_id: Optional[int] = None,
    chosen_option_index: Optional[int] = None,
    misconception_id: Optional[str] = None,
    language: str = "en",
    source_filename: Optional[str] = None,
    history: Optional[list[dict[str, str]]] = None,
) -> dict:
    conn = get_conn()
    q_row = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
    sess_row = (
        conn.execute("SELECT syllabus_file FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if session_id is not None
        else None
    )
    conn.close()

    if not q_row:
        raise ValueError(f"Question {question_id} not found.")

    effective_file = (
        source_filename
        or (sess_row["syllabus_file"] if sess_row and sess_row["syllabus_file"] else None)
        or q_row["syllabus_file"]
        or DEFAULT_SYLLABUS
    )
    safe_file = DEFAULT_SYLLABUS if effective_file == DEFAULT_SYLLABUS else Path(effective_file).name

    options = json.loads(q_row["options_json"])
    correct_idx = int(q_row["correct_index"])
    correct_label = options[correct_idx]["label"] if 0 <= correct_idx < len(options) else ""
    chosen_label = ""
    is_correct: Optional[bool] = None
    diag_misc = misconception_id

    if chosen_option_index is not None and 0 <= chosen_option_index < len(options):
        chosen_opt = options[chosen_option_index]
        chosen_label = str(chosen_opt.get("label") or "")
        is_correct = chosen_option_index == correct_idx
        if not is_correct and not diag_misc:
            diag_misc = chosen_opt.get("misconception_id") or "M5"

    search_msg, q_ms = _translate_query_to_english(user_message)
    chunks = _select_relevant_chunks(
        safe_file,
        f"{search_msg} {search_msg} {q_row['text_en']}",
        max_chars=3200,
        fallback_misc_id=diag_misc,
    )

    context_parts = []
    pages = []
    for ch in chunks:
        context_parts.append(f"[p. {ch['page']}] {ch['text_en']}")
        pages.append(str(ch["page"]))
    source_label = chunks[0]["source_label"]
    citation = f"{source_label} (p. {', '.join(pages)})"
    context_blob = "\n\n".join(context_parts)[:3000]

    turns = history or []
    formatted_history: list[str] = []
    for turn in turns[-6:]:
        role_raw = str(turn.get("role") or "student").strip().lower()
        text_raw = str(turn.get("content") or turn.get("text") or "").strip()
        if text_raw:
            speaker = "Tutor" if role_raw in ("tutor", "assistant") else "Student"
            formatted_history.append(f"{speaker}: {text_raw[:320]}")
    history_block = "\n".join(formatted_history) if formatted_history else "(No prior follow-up turns yet)"

    answered = chosen_option_index is not None
    options_summary = ", ".join(f"[{i}] {o.get('label', '')}" for i, o in enumerate(options))

    if answered:
        answer_state = (
            f"Student's Chosen Option: '{chosen_label}' (Result: {'CORRECT' if is_correct else 'INCORRECT'}). "
            f"Correct Option: '{correct_label}'. "
            f"Diagnosed Misconception: {diag_misc or 'None'}."
        )
        spoiler_rule = (
            "Explain clearly why the student's chosen option was right or reflects the misconception, "
            "using the syllabus excerpts and a relatable everyday Indian example if helpful. "
            "NEVER reveal answers to any other or upcoming quiz questions."
        )
    else:
        answer_state = "Student has NOT submitted an answer to this question yet."
        spoiler_rule = (
            "Guide the student with a clear conceptual hint, step-by-step thinking, or everyday example—NEVER "
            "directly state which option is the final answer for this question or any other quiz question."
        )

    en_sys = (
        "You are VidyaSetu, a warm, encouraging school tutor for Indian students. "
        "Answer the student's question strictly using the provided syllabus excerpts, active quiz context, and recent thread. "
        f"{spoiler_rule} "
        "If the student asks specifically about another topic or term from the uploaded syllabus excerpts, answer it strictly using ONLY facts present in the excerpts without adding outside facts. "
        "Respond in clear, encouraging English in 2-4 concise sentences."
    )
    en_usr = (
        f"Active Question: {q_row['text_en']}\n"
        f"Options: {options_summary}\n"
        f"{answer_state}\n"
        f"Syllabus Excerpts ({citation}):\n{context_blob}\n\n"
        f"Recent Follow-up Thread:\n{history_block}\n\n"
        f"Student's New Follow-up: {search_msg.strip()}\n"
        "Tutor Reply in English:"
    )

    english_reply, route, reply_ms = generate_with_fallback(
        en_sys,
        en_usr,
        max_tokens=420,
        groq_timeout=12.0,
        language="en",
    )
    total_ms = q_ms + reply_ms

    if route.startswith("offline_fallback"):
        final_reply = _offline_followup_reply(
            language=language,
            answered=answered,
            is_correct=is_correct,
            chosen_label=chosen_label,
            chunk_text=chunks[0]["text_en"] if chunks else "",
            citation=citation,
        )
    elif language in ("hi", "kn"):
        translated, tr_route, tr_ms = _translate_grounded_answer(english_reply, language)
        total_ms += tr_ms
        if tr_route.startswith("offline_fallback"):
            final_reply = english_reply
        else:
            final_reply = translated
            route = tr_route
    else:
        final_reply = english_reply

    is_custom_txt = (
        safe_file != DEFAULT_SYLLABUS
        or (chunks and chunks[0].get("concept_id") == "uploaded_syllabus")
    )
    wants_visual = any(
        kw in search_msg.lower()
        for kw in ("visual", "diagram", "example", "step", "show", "chart", "compare", "why", "explain")
    )
    visual_spec: dict | None = None
    if not is_custom_txt and (diag_misc or wants_visual):
        visual_spec = _deterministic_fraction_visual(diag_misc or "M1", q_row["text_en"])
    elif is_custom_txt and (wants_visual or len(turns) == 0):
        visual_spec = generate_visual_spec_for_context(
            f"{english_reply}\n\n{context_blob[:1200]}",
            f"{q_row['text_en']} — {search_msg}",
            safe_file,
            allow_llm=route.startswith("groq:") and not route.startswith("offline_fallback"),
        )

    suggested = _build_suggested_followups(
        language=language,
        answered=answered,
        is_correct=is_correct,
        user_message=user_message,
        history=turns,
    )

    if not route.startswith("offline_fallback"):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO explanations (student_id, misconception_id, language, text, citation, chunk_id, visual_spec_json, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'draft')
            """,
            (
                student_id,
                diag_misc or "FOLLOWUP",
                language,
                final_reply,
                citation,
                chunks[0].get("id") if chunks else None,
                json.dumps(visual_spec, ensure_ascii=False) if visual_spec else None,
            ),
        )
        conn.commit()
        conn.close()

    return {
        "reply": final_reply,
        "citation": citation,
        "route": route,
        "latency_ms": total_ms,
        "suggested_followups": suggested,
        "visual_spec": visual_spec,
    }