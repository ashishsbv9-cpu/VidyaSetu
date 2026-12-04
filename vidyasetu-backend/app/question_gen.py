import json
import re
from typing import Any
from app.llm_router import generate_with_fallback

TIER_WEIGHT = {"Easy": 1, "Medium": 2, "Hard": 3}
MISC_TAGS = ["M1", "M2", "M3", "M4"]


def _extract_json_block(raw: str) -> Any:
    text = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    brace_idx = text.find("{")
    bracket_idx = text.find("[")
    if brace_idx != -1 and (bracket_idx == -1 or brace_idx < bracket_idx):
        pairs = (("{", "}"), ("[", "]"))
    else:
        pairs = (("[", "]"), ("{", "}"))

    for open_ch, close_ch in pairs:
        start = text.find(open_ch)
        end = text.rfind(close_ch)
        if start != -1 and end > start:
            candidate = text[start : end + 1]
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue
    return json.loads(text)


def _normalize_question(raw_q: dict, idx: int) -> dict | None:
    text_en = str(raw_q.get("text_en") or raw_q.get("question") or raw_q.get("prompt") or "").strip()
    if not text_en:
        return None
    text_hi = str(raw_q.get("text_hi") or "").strip() or text_en

    raw_opts = raw_q.get("options")
    if not isinstance(raw_opts, list) or len(raw_opts) < 2:
        return None
    clean_opts = [str(o).strip() for o in raw_opts if str(o).strip()]
    if len(clean_opts) < 2:
        return None

    try:
        correct_idx = int(raw_q.get("correct_index", 0))
    except (TypeError, ValueError):
        correct_idx = 0
    if correct_idx < 0 or correct_idx >= len(clean_opts):
        correct_idx = 0

    correct_text = clean_opts[correct_idx]
    deduped_opts: list[str] = []
    seen = set()
    for opt in clean_opts:
        key = opt.lower()
        if key not in seen:
            seen.add(key)
            deduped_opts.append(opt)
    while len(deduped_opts) < 4:
        filler = f"None of the above ({len(deduped_opts) + 1})" if len(deduped_opts) > 2 else "Not mentioned in the text"
        if filler.lower() in seen:
            filler = f"Option {len(deduped_opts) + 1}"
        seen.add(filler.lower())
        deduped_opts.append(filler)

    deduped_opts = deduped_opts[:4]
    if correct_text not in deduped_opts:
        deduped_opts[0] = correct_text
    new_correct_idx = deduped_opts.index(correct_text)

    phase = str(raw_q.get("phase") or "").strip().lower()
    if phase not in ("pre", "post"):
        phase = "pre" if idx < 3 else "post"

    tier = str(raw_q.get("tier") or "").strip().title()
    if tier not in TIER_WEIGHT:
        if phase == "pre":
            tier = "Easy" if idx < 2 else "Medium"
        else:
            tier = "Medium" if idx < 5 else "Hard"

    concept_raw = str(raw_q.get("concept_id") or f"concept_{idx + 1}").strip().lower()
    concept_id = re.sub(r"[^a-z0-9_]+", "_", concept_raw).strip("_") or f"concept_{idx + 1}"

    misc_tag = str(raw_q.get("misconception_tag") or MISC_TAGS[idx % len(MISC_TAGS)]).strip().upper()
    if misc_tag not in ("M1", "M2", "M3", "M4", "M5"):
        misc_tag = MISC_TAGS[idx % len(MISC_TAGS)]

    options_payload = []
    for opt_i, label in enumerate(deduped_opts):
        if opt_i == new_correct_idx:
            options_payload.append({"label": label, "misconception_id": None, "error_type": "NONE"})
        else:
            options_payload.append(
                {
                    "label": label,
                    "misconception_id": misc_tag,
                    "error_type": "CALCULATION_SLIP" if opt_i == 3 and misc_tag == "M5" else "CONCEPT_GAP",
                }
            )

    return {
        "phase": phase,
        "concept_id": concept_id[:40],
        "tier": tier,
        "weight": TIER_WEIGHT[tier],
        "text_en": text_en,
        "text_hi": text_hi,
        "options_json": json.dumps(options_payload, ensure_ascii=False),
        "correct_index": new_correct_idx,
    }


def _balance_phases(questions: list[dict]) -> list[dict]:
    pre_qs = [q for q in questions if q["phase"] == "pre"]
    post_qs = [q for q in questions if q["phase"] == "post"]
    all_qs = pre_qs + post_qs
    if not pre_qs or not post_qs:
        half = max(1, len(all_qs) // 2)
        for i, q in enumerate(all_qs):
            q["phase"] = "pre" if i < half else "post"
    return all_qs


def _deterministic_questions_from_text(content: str, topic: str) -> list[dict]:
    """Fallback MCQ generator using sentences/facts from the uploaded .txt when no LLM is reachable."""
    raw_lines = [
        re.sub(r"^[*\-\d.\s]+", "", line).strip()
        for line in content.splitlines()
        if len(line.strip()) >= 25 and not set(line.strip()) <= {"=", "-", "*"}
    ]
    sentences: list[str] = []
    for line in raw_lines:
        for part in re.split(r"(?<=[.!?])\s+", line):
            part = part.strip()
            if len(part) >= 25 and not part.endswith("?"):
                sentences.append(part)

    if not sentences:
        sentences = [content.strip()[:220]] if content.strip() else [f"Key concepts from {topic}."]

    # Pick up to 6 distinct sentences
    selected: list[str] = []
    for s in sentences:
        if s not in selected:
            selected.append(s)
        if len(selected) == 6:
            break
    while len(selected) < 4:
        selected.append(selected[len(selected) % len(selected)])

    # Extract candidate proper/important terms for fill-in-the-blank distractors
    words = re.findall(r"\b[A-Za-z0-9][A-Za-z0-9/%.-]{3,}\b", content)
    stopwords = {
        "that", "this", "with", "from", "have", "been", "were", "which", "their", "about",
        "there", "these", "those", "into", "more", "than", "other", "such", "also", "some",
        "only", "because", "under", "most", "both", "many", "each", "very", "used", "using",
    }
    key_terms: list[str] = []
    for w in words:
        if w.lower() not in stopwords and w not in key_terms:
            key_terms.append(w)

    questions: list[dict] = []
    half = len(selected) // 2
    for idx, sent in enumerate(selected):
        phase = "pre" if idx < half else "post"
        tier = "Easy" if idx < 2 else ("Medium" if idx < 4 else "Hard")
        misc_tag = MISC_TAGS[idx % len(MISC_TAGS)]

        # Try masking a meaningful key term from the sentence
        sent_words = [w for w in re.findall(r"\b[A-Za-z0-9][A-Za-z0-9/%.-]{3,}\b", sent) if w.lower() not in stopwords]
        target = sent_words[-1] if sent_words else None

        if target and len(key_terms) >= 4:
            masked = re.sub(rf"\b{re.escape(target)}\b", "_____", sent, count=1)
            distractors = [t for t in key_terms if t.lower() != target.lower()][:3]
            if len(distractors) == 3:
                options = [distractors[0], target, distractors[1], distractors[2]]
                correct_idx = 1
                prompt = f"According to {topic}, fill in the blank: {masked}"
            else:
                options = [
                    "Unrelated statement not in the text",
                    sent[:150],
                    "Opposite of what the text states",
                    "Not covered in this document",
                ]
                correct_idx = 1
                prompt = f"Which statement is directly supported by {topic}?"
        else:
            options = [
                "Unrelated statement not in the text",
                sent[:150],
                "Opposite of what the text states",
                "Not covered in this document",
            ]
            correct_idx = 1
            prompt = f"Which statement is directly supported by {topic}?"

        options_payload = [
            {
                "label": opt,
                "misconception_id": None if opt_i == correct_idx else misc_tag,
                "error_type": "NONE" if opt_i == correct_idx else "CONCEPT_GAP",
            }
            for opt_i, opt in enumerate(options)
        ]

        questions.append(
            {
                "phase": phase,
                "concept_id": f"section_{idx + 1}",
                "tier": tier,
                "weight": TIER_WEIGHT[tier],
                "text_en": prompt,
                "text_hi": prompt,
                "options_json": json.dumps(options_payload, ensure_ascii=False),
                "correct_index": correct_idx,
            }
        )

    return questions


def generate_questions_from_text(filename: str, topic: str, content: str) -> tuple[list[dict], str, int]:
    """
    Generates 6 grounded MCQs (3 pre-test, 3 post-test) strictly from the uploaded .txt content.
    Returns (questions, route_label, latency_ms).
    """
    excerpt = content.strip()[:4500]
    system_prompt = (
        "You are an assessment designer. Create 6 concise multiple-choice questions strictly from the provided text. "
        "Return ONLY valid JSON of the form {\"questions\": [...]} with 6 items (3 with phase \"pre\" and 3 with phase \"post\"). "
        "Each item must have keys: "
        "phase (\"pre\" or \"post\"), concept_id (short snake_case), tier (\"Easy\", \"Medium\", or \"Hard\"), "
        "text_en (1 concise question sentence), "
        "options (4 distinct short answer strings), correct_index (integer 0-3), "
        "misconception_tag (\"M1\", \"M2\", \"M3\", or \"M4\"). "
        "Vary correct_index across items."
    )
    user_prompt = f"Filename: {filename}\nTopic: {topic}\n\nSource Text:\n{excerpt}"

    raw_text, route, latency_ms = generate_with_fallback(
        system_prompt,
        user_prompt,
        max_tokens=1600,
        groq_timeout=15.0,
        json_mode=True,
    )

    if not route.startswith("offline_fallback"):
        try:
            parsed = _extract_json_block(raw_text)
            if isinstance(parsed, dict) and isinstance(parsed.get("questions"), list):
                parsed = parsed["questions"]
            if isinstance(parsed, list):
                normalized = []
                for idx, item in enumerate(parsed):
                    if isinstance(item, dict):
                        nq = _normalize_question(item, idx)
                        if nq:
                            normalized.append(nq)
                if len(normalized) >= 4:
                    return _balance_phases(normalized[:8]), route, latency_ms
        except Exception:
            pass

    fallback_qs = _deterministic_questions_from_text(content, topic)
    fallback_route = route if route.startswith("offline_fallback") else f"deterministic_fallback(after:{route})"
    return fallback_qs, fallback_route, latency_ms
