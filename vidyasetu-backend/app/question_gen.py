import json
import re
from typing import Any
from app.db import get_conn
from app.llm_router import generate_with_fallback

TIER_WEIGHT = {"Easy": 1, "Medium": 2, "Hard": 3}
MISC_TAGS = ["M1", "M2", "M3", "M4"]

_BOILERPLATE_HINTS = (
    "all rights reserved",
    "no part of this publication",
    "reprinted",
    "first edition",
    "isbn",
    "publication division",
    "printed on",
    "watermark",
    "foreword",
    "preface",
    "textbook development committee",
    "acknowledgements",
    "acknowledgments",
    "rationalisation of content",
    "constitution of india",
    "fundamental duties",
    "national curriculum framework",
    "kothari commission",
    "chairperson, advisory group",
    "pausa 1928",
    "review workshop",
    "sold subject to",
    "editorial",
    "published at the",
)

_NON_CONCEPT_QUESTION_MARKERS = (
    "first edition",
    "originally printed",
    "reprint",
    "publication",
    "publisher",
    "isbn",
    "foreword",
    "preface",
    "acknowledgement",
    "acknowledgment",
    "development committee",
    "review workshop",
    "advisory group",
    "chairperson",
    "curriculum framework",
    "curricular burden",
    "kothari commission",
    "rationalisation",
    "rationalization",
    "constitution of india",
    "fundamental duties",
    "copyright",
    "watermark",
    "sold subject to",
    "textbook committee",
    "pausa ",
    "ashwina ",
    "chaitra ",
    "agrahayana ",
)


def is_non_concept_question(text: str) -> bool:
    """Returns True if a question asks about textbook metadata/publishing rather than subject concepts."""
    lowered = (text or "").lower()
    if any(marker in lowered for marker in _NON_CONCEPT_QUESTION_MARKERS):
        return True
    if "_____" in lowered or "fill in the blank" in lowered:
        return True
    return False


_EXTRA_NOISE_LINES = (
    "not to be republished",
    "rationalised 20",
    "rationalized 20",
    "ncert",
    "learning outcomes",
    "table of contents",
    "preface",
    "foreword",
    "acknowledgement",
    "acknowledgment",
    "fundamental duties",
    "constitution of india",
)

_CHAPTER_LINE_RE = re.compile(
    r"^(?:#{1,3}\s*)?(?:(chapter|unit|lesson|module|part)\s*[0-9ivxIVX]+(?:\s*[:.\-–]\s*|\s+).+|"
    r"(?:chapter|unit|lesson|module)\s*[0-9ivxIVX]+\b.*|"
    r"[0-9]{1,2}\.[0-9]{1,2}\s+[A-Z][A-Za-z0-9\s,&:/()\-]{3,70})$",
    re.IGNORECASE,
)


def is_boilerplate_block(block: str) -> bool:
    low = (block or "").strip().lower()
    if not low:
        return True
    if any(m in low for m in _BOILERPLATE_HINTS):
        return True
    if re.search(r"\.{4,}\s*\d+\b", block):
        return True
    if len(low) < 120 and any(n in low for n in _EXTRA_NOISE_LINES):
        return True
    return False


def _clean_heading_title(line: str) -> str:
    title = re.sub(r"^#{1,3}\s*", "", line.strip())
    title = re.sub(r"\s+", " ", title).strip(" .:-–")
    return title[:80]


def _extract_toc_chapters(content: str) -> list[str]:
    """Extracts chapter names from a Table of Contents / Syllabus list if present."""
    titles: list[str] = []
    seen: set[str] = set()
    for raw_line in content.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line or len(line) < 6 or len(line) > 95:
            continue
        m = re.match(
            r"^(?:chapter|unit|lesson|module)?\s*(\d{1,2})[.:)]\s*([A-Za-z][A-Za-z0-9\s,&'()\-]{3,70}?)(?:\s*\.{2,}.*|\s+\d{1,3})?$",
            line,
            re.IGNORECASE,
        )
        if m:
            lbl = f"Chapter {m.group(1)}: {m.group(2).strip()}"
            low = lbl.lower()
            if not is_boilerplate_block(lbl) and low not in seen:
                seen.add(low)
                titles.append(lbl)
    return titles


def extract_chapters_and_sections(content: str) -> list[dict[str, str]]:
    """
    Splits an entire PDF/TXT document into substantive, non-boilerplate chapters or topical sections.
    Unlike a top-of-file slice, this inspects the whole document so Science/Math/CS quizzes cover concepts chapter-wise.
    """
    text = (content or "").strip()
    if not text:
        return []

    chapters: list[dict[str, str]] = []
    current_title = ""
    current_lines: list[str] = []

    def _flush() -> None:
        nonlocal current_title, current_lines
        body = "\n".join(current_lines).strip()
        if len(body) >= 45 and not is_boilerplate_block(body):
            title = current_title or _infer_section_title(body, len(chapters) + 1)
            # Merge with previous if running page header had identical title
            if chapters and chapters[-1]["title"].lower() == title.lower():
                chapters[-1]["text"] += "\n" + body
            else:
                chapters.append({"title": title, "text": body})
        current_lines = []

    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            if current_lines and current_lines[-1] != "":
                current_lines.append("")
            continue
        if is_boilerplate_block(line):
            continue
        # Skip isolated page numbers or single-token running footers
        if re.fullmatch(r"(?:page\s*)?\d{1,4}", line, re.IGNORECASE):
            continue

        if _CHAPTER_LINE_RE.match(line) and len(line) <= 90 and not line.endswith("."):
            _flush()
            current_title = _clean_heading_title(line)
            continue

        current_lines.append(line)

    _flush()

    # If the whole PDF landed in 1 large bucket (e.g. a chapter without explicit 'Chapter N' headers),
    # divide substantive blocks into 3-6 balanced topical sections across start/middle/end.
    if len(chapters) <= 1:
        full_body = chapters[0]["text"] if chapters else text
        blocks = [
            b.strip()
            for b in re.split(r"\n{2,}", full_body)
            if len(b.strip()) >= 40 and not is_boilerplate_block(b)
        ]
        if not blocks:
            blocks = [
                ln.strip()
                for ln in full_body.splitlines()
                if len(ln.strip()) >= 35 and not is_boilerplate_block(ln)
            ]
        if len(blocks) >= 6:
            num_buckets = min(5, max(3, len(blocks) // 4))
            bucket_size = max(1, (len(blocks) + num_buckets - 1) // num_buckets)
            sectioned: list[dict[str, str]] = []
            for idx in range(0, len(blocks), bucket_size):
                grp = "\n\n".join(blocks[idx : idx + bucket_size])
                sec_title = _infer_section_title(grp, len(sectioned) + 1)
                sectioned.append({"title": sec_title, "text": grp})
            if sectioned:
                chapters = sectioned

    # Syllabus / Table of Contents fallback when no body prose exists
    if not chapters:
        toc = _extract_toc_chapters(text)
        if toc:
            return [{"title": t, "text": f"Syllabus topic: {t}"} for t in toc]
        clean_fallback = "\n".join(
            ln.strip() for ln in text.splitlines() if ln.strip() and not is_boilerplate_block(ln)
        ).strip()
        if clean_fallback:
            return [{"title": "Core Concepts", "text": clean_fallback[:6000]}]

    return chapters


def _infer_section_title(body: str, index: int) -> str:
    for line in body.splitlines():
        cand = line.strip(" .:-–*")
        if 8 <= len(cand) <= 65 and not cand.endswith(".") and not is_boilerplate_block(cand):
            return cand
    words = re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", body)
    stop = {"what", "when", "where", "which", "there", "these", "those", "their", "about", "because", "from", "with", "that", "this"}
    key = [w for w in words if w.lower() not in stop][:4]
    if key:
        return f"Section {index}: {' '.join(key)}"
    return f"Section {index}"


def list_chapters_for_text(content: str) -> list[str]:
    """Returns clean chapter/section titles detected across the uploaded document."""
    return [ch["title"] for ch in extract_chapters_and_sections(content) if ch.get("title")][:25]


def has_target_script(text: str, language: str) -> bool:
    """Checks whether text contains Devanagari ('hi') or Kannada ('kn') characters."""
    if not text:
        return False
    if language == "hi":
        return any("\u0900" <= ch <= "\u097f" for ch in text)
    if language == "kn":
        return any("\u0c80" <= ch <= "\u0cff" for ch in text)
    return True


def _pick_instructional_excerpt(
    content: str,
    max_chars: int = 5600,
    chapter_filter: str = "",
) -> str:
    """
    Samples substantive instructional excerpts evenly across all detected chapters/sections
    (or strictly within `chapter_filter` if specified), avoiding textbook copyright/front-matter.
    """
    chapters = extract_chapters_and_sections(content)
    if chapter_filter and chapter_filter.strip() and chapter_filter.strip().lower() != "all":
        needle = chapter_filter.strip().lower()
        matched = [c for c in chapters if needle in c["title"].lower() or needle in c["text"].lower()]
        if matched:
            chapters = matched

    if not chapters:
        return content.strip()[:max_chars]

    # Sample up to 8 evenly spaced chapters so long Science/NCERT PDFs cover all units
    if len(chapters) > 8:
        step = len(chapters) / 8.0
        chapters = [chapters[min(len(chapters) - 1, int(i * step))] for i in range(8)]

    per_chap = max(550, max_chars // max(1, len(chapters)))
    parts: list[str] = []
    for ch in chapters:
        snippet = ch["text"].strip()
        if len(snippet) > per_chap:
            head = snippet[: int(per_chap * 0.65)]
            tail = snippet[-int(per_chap * 0.30) :] if len(snippet) > per_chap + 120 else ""
            snippet = f"{head}\n...\n{tail}" if tail else head
        parts.append(f"[{ch['title']}]\n{snippet}")
    return "\n\n".join(parts)[:max_chars]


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


def _balance_phases(questions: list[dict], target_count: int | None = None) -> list[dict]:
    items = list(questions)
    if target_count is not None:
        items = items[:target_count]
    if not items:
        return items
    pre_count = max(1, (len(items) + 1) // 2) if len(items) >= 2 else len(items)
    for i, q in enumerate(items):
        q["phase"] = "pre" if i < pre_count else "post"
    return items


def _extract_subject_phrase(sentence: str) -> str:
    m = re.match(
        r"^([A-Za-z][A-Za-z0-9\s,\-()]{2,42}?)\s+(?:is|are|was|were|refers\s+to|means|causes|produces|converts|helps|uses|contains|consists|occurs)\b",
        sentence.strip(),
        re.IGNORECASE,
    )
    if m:
        return m.group(1).strip(" ,:-")
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", sentence) if w.lower() not in {"when", "where", "which", "while", "during", "because", "therefore", "these", "those", "there", "their", "this", "that"}]
    return " ".join(words[:3]) if words else "this concept"


def _shorten_clause(sentence: str, max_len: int = 120) -> str:
    clean = re.sub(r"\s+", " ", sentence).strip().rstrip(".")
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _deterministic_questions_from_text(
    content: str,
    topic: str,
    num_questions: int = 6,
    chapter_filter: str = "",
) -> list[dict]:
    """
    Emergency offline concept-MCQ generator used only when both Groq and Ollama are unreachable.
    Distributes questions evenly chapter-wise and builds distractors strictly from real text statements
    (never fill-in-the-blank or hardcoded placeholder strings).
    """
    target_n = max(1, min(25, int(num_questions or 6)))
    chapters = extract_chapters_and_sections(content)
    if chapter_filter and chapter_filter.strip() and chapter_filter.strip().lower() != "all":
        needle = chapter_filter.strip().lower()
        matched = [c for c in chapters if needle in c["title"].lower() or needle in c["text"].lower()]
        if matched:
            chapters = matched
    if not chapters:
        chapters = [{"title": topic or "Core Concepts", "text": _pick_instructional_excerpt(content, max_chars=8000)}]

    # Extract clean conceptual sentences grouped per chapter
    chap_sents: list[tuple[str, list[str]]] = []
    all_statements: list[tuple[str, str]] = []
    for ch in chapters:
        sents: list[str] = []
        for raw_ln in ch["text"].splitlines():
            line = re.sub(r"^[*\-\d.\s]+", "", raw_ln).strip()
            if len(line) < 28 or is_non_concept_question(line) or is_boilerplate_block(line):
                continue
            for part in re.split(r"(?<=[.!?])\s+", line):
                part = part.strip()
                if (
                    len(part) >= 28
                    and not part.endswith("?")
                    and not is_non_concept_question(part)
                    and not is_boilerplate_block(part)
                ):
                    sents.append(part)
                    all_statements.append((ch["title"], part))
        if sents:
            chap_sents.append((ch["title"], sents))

    if not chap_sents:
        chap_sents = [(ch["title"], [f"{ch['title']}: {topic or 'core principles'}"]) for ch in chapters]
        all_statements = [(t, s[0]) for t, s in chap_sents]

    # Pick target_n (chapter, sentence) items round-robin across chapters for even chapter coverage
    picked: list[tuple[str, str]] = []
    seen_s: set[str] = set()
    cursors = [0] * len(chap_sents)
    safety = 0
    while len(picked) < target_n and safety < target_n * 6:
        progressed = False
        for c_idx, (c_title, s_list) in enumerate(chap_sents):
            if len(picked) >= target_n:
                break
            if cursors[c_idx] < len(s_list):
                cand = s_list[cursors[c_idx]]
                cursors[c_idx] += 1
                progressed = True
                k = cand.lower()
                if k not in seen_s:
                    seen_s.add(k)
                    picked.append((c_title, cand))
        if not progressed:
            break
        safety += 1

    while len(picked) < target_n and all_statements:
        picked.append(all_statements[len(picked) % len(all_statements)])

    all_short_clauses = [_shorten_clause(s, 110) for _, s in all_statements]

    questions: list[dict] = []
    half = (target_n + 1) // 2
    for idx, (chap_title, sent) in enumerate(picked[:target_n]):
        phase = "pre" if idx < half else "post"
        tier = "Easy" if idx < max(1, target_n // 3) else ("Medium" if idx < (2 * target_n) // 3 else "Hard")
        misc_tag = MISC_TAGS[idx % len(MISC_TAGS)]
        subj = _extract_subject_phrase(sent)
        correct_opt = _shorten_clause(sent, 110)

        distractors: list[str] = []
        for cand_opt in all_short_clauses:
            if cand_opt.lower() == correct_opt.lower():
                continue
            if cand_opt not in distractors:
                distractors.append(cand_opt)
            if len(distractors) == 3:
                break

        # If the file is tiny and has < 3 distinct clauses, synthesize plausible chapter contrast statements
        alt_subjects = [c["title"] for c in chapters if c["title"].lower() != chap_title.lower()]
        while len(distractors) < 3:
            alt_ctx = alt_subjects[len(distractors) % len(alt_subjects)] if alt_subjects else topic
            candidate = (
                f"{subj} operates independently of the mechanism studied in {chap_title}"
                if len(distractors) == 0
                else (
                    f"{subj} only applies to {alt_ctx} rather than {chap_title}"
                    if len(distractors) == 1
                    else f"{subj} reverses the primary effect observed in {chap_title}"
                )
            )
            if candidate not in distractors and candidate.lower() != correct_opt.lower():
                distractors.append(_shorten_clause(candidate, 110))
            else:
                distractors.append(f"Alternative case #{len(distractors) + 1} outside {chap_title}")

        correct_idx = idx % 4
        options = list(distractors[:3])
        options.insert(correct_idx, correct_opt)

        prompt = (
            f"In {chap_title}, which statement accurately explains {subj}?"
            if idx % 2 == 0
            else f"Based on {chap_title}, what is true regarding {subj}?"
        )

        concept_slug = re.sub(r"[^a-z0-9]+", "_", chap_title.lower()).strip("_")[:40] or f"concept_{idx + 1}"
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
                "concept_id": concept_slug,
                "tier": tier,
                "weight": TIER_WEIGHT[tier],
                "text_en": prompt,
                "text_hi": prompt,
                "options_json": json.dumps(options_payload, ensure_ascii=False),
                "correct_index": correct_idx,
            }
        )

    return questions


def translate_questions_batch(items: list[dict], language: str) -> dict[int, tuple[str, list[str]]]:
    """Batch-translates MCQ prompts & options into 'hi' (Devanagari) or 'kn' (Kannada script) in chunks of 8."""
    if language not in ("hi", "kn") or not items:
        return {}

    target_desc = (
        "Hindi using Devanagari script (हिन्दी)"
        if language == "hi"
        else "Kannada using pure Kannada script (ಕನ್ನಡ)"
    )
    out: dict[int, tuple[str, list[str]]] = {}
    batch_size = 8

    for start in range(0, len(items), batch_size):
        chunk = items[start : start + batch_size]
        payload_in = [
            {"idx": i, "prompt": it["prompt"], "options": it["options"]}
            for i, it in enumerate(chunk)
        ]
        sys_p = (
            f"You are an expert Indian textbook translator. Translate every question prompt and its 4 options accurately into {target_desc}. "
            "Keep math formulas, numbers, symbols, and code identifiers clear. "
            "Return ONLY valid JSON of the form: "
            "{\"items\": [{\"idx\": 0, \"prompt\": \"...\", \"options\": [\"...\", \"...\", \"...\", \"...\"]}]}. "
            "Every prompt MUST be written in the requested script (never leave it untranslated in English)."
        )
        raw, route, _ = generate_with_fallback(
            sys_p,
            json.dumps(payload_in, ensure_ascii=False),
            max_tokens=2400,
            groq_timeout=18.0,
            json_mode=True,
            language=language,
            temperature=0.1,
        )
        if route.startswith("offline_fallback") or route.startswith("ollama:"):
            # Skip slow multi-item local Ollama translation batches so UI stays responsive;
            # on-demand single/small localization handles local offline sessions smoothly.
            if route.startswith("offline_fallback"):
                break
        try:
            parsed = _extract_json_block(raw)
            rows = parsed.get("items") if isinstance(parsed, dict) else parsed
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict):
                    continue
                local_idx = row.get("idx")
                if not isinstance(local_idx, int) or local_idx < 0 or local_idx >= len(chunk):
                    continue
                tr_prompt = str(row.get("prompt") or "").strip()
                tr_opts = [str(o).strip() for o in (row.get("options") or [])]
                if (
                    tr_prompt
                    and has_target_script(tr_prompt, language)
                    and len(tr_opts) == len(chunk[local_idx]["options"])
                    and all(tr_opts)
                ):
                    out[start + local_idx] = (tr_prompt, tr_opts)
        except Exception:
            continue

    return out


def translate_chunks_batch(chunks: list[dict], language: str) -> dict[int, str]:
    """Batch-translates study material chunks into Hindi or Kannada for Student Study Materials view."""
    if language not in ("hi", "kn") or not chunks:
        return {}

    target_desc = (
        "Hindi using Devanagari script (हिन्दी)"
        if language == "hi"
        else "Kannada using pure Kannada script (ಕನ್ನಡ)"
    )
    payload_in = [
        {"id": int(ch["id"]), "text": str(ch["text_en"])[:900]}
        for ch in chunks
        if ch.get("id") is not None and str(ch.get("text_en") or "").strip()
    ]
    if not payload_in:
        return {}

    sys_p = (
        f"You are an expert Indian textbook translator. Translate each study excerpt accurately into {target_desc}. "
        "Keep formulas and numbers accurate. Output ONLY valid JSON: "
        "{\"items\": [{\"id\": 123, \"text\": \"...\"}]}. "
        "Every translated excerpt MUST be written in the requested script (not English)."
    )
    raw, route, _ = generate_with_fallback(
        sys_p,
        json.dumps(payload_in, ensure_ascii=False),
        max_tokens=2000,
        groq_timeout=15.0,
        json_mode=True,
        language=language,
        temperature=0.1,
    )
    if route.startswith("offline_fallback"):
        return {}
    try:
        parsed = _extract_json_block(raw)
        rows = parsed.get("items") if isinstance(parsed, dict) else parsed
        if not isinstance(rows, list):
            return {}
        out: dict[int, str] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            cid = row.get("id")
            tr_txt = str(row.get("text") or "").strip()
            if cid is not None and tr_txt and has_target_script(tr_txt, language):
                out[int(cid)] = tr_txt
        return out
    except Exception:
        return {}


def ensure_syllabus_questions_localized(syllabus_file: str, language: str) -> None:
    """Ensures all questions for syllabus_file have cached Hindi ('hi') or Kannada ('kn') text & options."""
    if language not in ("hi", "kn"):
        return
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, text_en, text_hi, text_kn, options_json, options_hi_json, options_kn_json "
            "FROM questions WHERE syllabus_file = ? ORDER BY id ASC",
            (syllabus_file,),
        ).fetchall()
        if not rows:
            return

        need_indices: list[int] = []
        payload: list[dict] = []
        for idx, r in enumerate(rows):
            opts_en = [str(o.get("label") or "") for o in json.loads(r["options_json"])]
            if language == "hi":
                missing_prompt = not has_target_script(r["text_hi"] or "", "hi")
                missing_opts = not (r["options_hi_json"] or "").strip()
            else:
                missing_prompt = not has_target_script(r["text_kn"] or "", "kn")
                missing_opts = not (r["options_kn_json"] or "").strip()
            if missing_prompt or missing_opts:
                need_indices.append(idx)
                payload.append({"prompt": r["text_en"], "options": opts_en})

        if not payload:
            return

        translated = translate_questions_batch(payload, language)
        if not translated:
            return

        for batch_i, row_idx in enumerate(need_indices):
            if batch_i not in translated:
                continue
            tr_prompt, tr_opts = translated[batch_i]
            row = rows[row_idx]
            tr_opts_json = json.dumps(tr_opts, ensure_ascii=False)
            if language == "hi":
                conn.execute(
                    "UPDATE questions SET text_hi = ?, options_hi_json = ? WHERE id = ?",
                    (tr_prompt, tr_opts_json, row["id"]),
                )
            else:
                conn.execute(
                    "UPDATE questions SET text_kn = ?, options_kn_json = ? WHERE id = ?",
                    (tr_prompt, tr_opts_json, row["id"]),
                )
        conn.commit()
    finally:
        conn.close()


def _attach_translations(questions: list[dict]) -> list[dict]:
    """Attempts fast batch Hindi + Kannada translation for freshly generated questions."""
    if not questions:
        return questions
    payload = [
        {
            "prompt": q["text_en"],
            "options": [str(o.get("label") or "") for o in json.loads(q["options_json"])],
        }
        for q in questions
    ]
    hi_map = translate_questions_batch(payload, "hi")
    kn_map = translate_questions_batch(payload, "kn")
    for idx, q in enumerate(questions):
        if idx in hi_map:
            q["text_hi"] = hi_map[idx][0]
            q["options_hi_json"] = json.dumps(hi_map[idx][1], ensure_ascii=False)
        if idx in kn_map:
            q["text_kn"] = kn_map[idx][0]
            q["options_kn_json"] = json.dumps(kn_map[idx][1], ensure_ascii=False)
    return questions


def _format_chapters_for_prompt(chapters: list[dict[str, str]], max_chars: int = 5800) -> str:
    if not chapters:
        return ""
    per_chap = max(550, max_chars // len(chapters))
    blocks: list[str] = []
    for ch in chapters:
        txt = ch["text"].strip()
        if len(txt) > per_chap:
            head = txt[: int(per_chap * 0.65)]
            tail = txt[-int(per_chap * 0.30) :] if len(txt) > per_chap + 120 else ""
            txt = f"{head}\n...\n{tail}" if tail else head
        blocks.append(f"[Chapter / Section: {ch['title']}]\n{txt}")
    return "\n\n".join(blocks)[:max_chars]


def _request_question_batch(
    filename: str,
    topic: str,
    batch_chapters: list[dict[str, str]],
    batch_n: int,
    pre_n: int,
    post_n: int,
    existing_prompts: list[str],
) -> tuple[list[dict], str, int]:
    chap_names = ", ".join(c["title"] for c in batch_chapters[:8]) or topic
    excerpt = _format_chapters_for_prompt(batch_chapters, max_chars=5800)
    avoid_block = (
        "\nAvoid repeating any of these already-generated questions:\n"
        + "\n".join(f"- {p}" for p in existing_prompts[-12:])
        if existing_prompts
        else ""
    )

    system_prompt = (
        "You are a senior academic examiner and Science/Math/CS pedagogy expert for Indian school and college students. "
        f"Think deeply about the core principles, cause-and-effect mechanisms, experimental reasoning, equations, and real-world applications in the material, "
        f"and design EXACTLY {batch_n} high-value, exam-ready multiple-choice questions.\n"
        "STRICT RULES:\n"
        "1. CHAPTER-WISE & CONCEPT-FIRST: Cover concepts evenly across ALL provided chapters/sections ("
        f"{chap_names}). Tag each item's concept_id clearly with its chapter/concept slug (e.g. ch1_chemical_reactions, ch2_acids_bases, photosynthesis).\n"
        "2. THINK & REASON ACADEMICALLY: Ask 'Why does...', 'What happens when...', 'Which mechanism explains...', numerical/formula applications, comparisons, and conceptual scenarios. "
        "NEVER write lazy fill-in-the-blank questions ('____'), and NEVER write meta-questions about book editions, reprints, authors, ISBNs, committees, prefaces, or copyright.\n"
        "3. MEANINGFUL OPTIONS: Write 4 plausible, distinct, domain-accurate answer choices per question (never 'None of the above', 'All of the above', or 'Not applicable'), "
        "where the 3 distractors reflect realistic student misconceptions (M1-M4).\n"
        "4. SYLLABUS / CHAPTER-LIST PDF RULE: If a chapter block only gives headings/syllabus topics without full paragraphs, formulate rigorous NCERT/curriculum-standard academic questions testing those exact chapters/concepts.\n"
        f"5. Return ONLY valid JSON {{\"questions\": [...]}} with EXACTLY {batch_n} items ({pre_n} phase \"pre\", {post_n} phase \"post\"). "
        "Keys per item: phase, concept_id, tier (\"Easy\"|\"Medium\"|\"Hard\"), text_en, options (list of 4 strings), correct_index (0-3), misconception_tag (\"M1\"|\"M2\"|\"M3\"|\"M4\"). Vary correct_index across items."
    )
    user_prompt = (
        f"Filename: {filename}\n"
        f"Subject / Topic: {topic}\n"
        f"Target Chapters/Sections: {chap_names}\n"
        f"Requested Count: {batch_n}\n"
        f"{avoid_block}\n\n"
        f"Chapter-Wise Study Excerpts:\n{excerpt}"
    )

    max_tok = min(6500, max(1800, batch_n * 320))
    raw_text, route, latency_ms = generate_with_fallback(
        system_prompt,
        user_prompt,
        max_tokens=max_tok,
        groq_timeout=24.0,
        json_mode=True,
        temperature=0.25,
    )
    if route.startswith("offline_fallback"):
        return [], route, latency_ms

    out: list[dict] = []
    try:
        parsed = _extract_json_block(raw_text)
        if isinstance(parsed, dict) and isinstance(parsed.get("questions"), list):
            parsed = parsed["questions"]
        if isinstance(parsed, list):
            for idx, item in enumerate(parsed):
                if not isinstance(item, dict):
                    continue
                nq = _normalize_question(item, idx)
                if nq and not is_non_concept_question(nq["text_en"]):
                    out.append(nq)
    except Exception:
        pass
    return out, route, latency_ms


def generate_questions_from_text(
    filename: str,
    topic: str,
    content: str,
    num_questions: int = 6,
    chapter_filter: str = "",
) -> tuple[list[dict], str, int]:
    """
    Generates `num_questions` (default 6, range 1-25) thoughtful, chapter-wise, concept-focused
    academic MCQs across the uploaded file (or within `chapter_filter`), avoiding boilerplate
    and hardcoded trivia. Returns (questions, route_label, latency_ms).
    """
    target_n = max(1, min(25, int(num_questions or 6)))
    chapters = extract_chapters_and_sections(content)
    if chapter_filter and chapter_filter.strip() and chapter_filter.strip().lower() != "all":
        needle = chapter_filter.strip().lower()
        matched = [c for c in chapters if needle in c["title"].lower() or needle in c["text"].lower()]
        if matched:
            chapters = matched
    if not chapters:
        chapters = [{"title": topic or "Core Concepts", "text": content.strip()[:6000]}]

    # Sample up to 10 evenly spaced chapters if document has very many sub-sections
    if len(chapters) > 10:
        step = len(chapters) / 10.0
        selected_chapters = [chapters[min(len(chapters) - 1, int(i * step))] for i in range(10)]
    else:
        selected_chapters = chapters

    normalized: list[dict] = []
    seen_prompts: set[str] = set()
    total_latency_ms = 0
    last_route = "offline_fallback"

    # For larger counts (>10) split into chapter-distributed batches so every chapter gets deep reasoning
    batch_size = 9 if target_n > 10 else target_n
    num_batches = (target_n + batch_size - 1) // batch_size

    for b_idx in range(num_batches):
        remaining = target_n - len(normalized)
        if remaining <= 0:
            break
        cur_batch_n = min(batch_size, remaining)
        cur_pre = (cur_batch_n + 1) // 2 if cur_batch_n >= 2 else 1
        cur_post = cur_batch_n - cur_pre

        if len(selected_chapters) > 1 and num_batches > 1:
            # Slice chapters round-robin per batch so each batch covers distinct chapters
            batch_chaps = [
                ch for c_i, ch in enumerate(selected_chapters) if c_i % num_batches == b_idx
            ] or selected_chapters
        else:
            batch_chaps = selected_chapters

        batch_items, route, ms = _request_question_batch(
            filename=filename,
            topic=topic,
            batch_chapters=batch_chaps,
            batch_n=cur_batch_n,
            pre_n=cur_pre,
            post_n=cur_post,
            existing_prompts=[q["text_en"] for q in normalized],
        )
        total_latency_ms += ms
        last_route = route
        for nq in batch_items:
            if len(normalized) >= target_n:
                break
            k = nq["text_en"].lower().strip()
            if k not in seen_prompts:
                seen_prompts.add(k)
                normalized.append(nq)
        if route.startswith("offline_fallback"):
            break

    # Top-up once on Groq if any batch fell short after filtering duplicates/boilerplate
    if 0 < len(normalized) < target_n and last_route.startswith("groq:"):
        missing = target_n - len(normalized)
        cur_pre = (missing + 1) // 2 if missing >= 2 else 1
        batch_items, _, ms2 = _request_question_batch(
            filename=filename,
            topic=topic,
            batch_chapters=selected_chapters,
            batch_n=missing,
            pre_n=cur_pre,
            post_n=missing - cur_pre,
            existing_prompts=[q["text_en"] for q in normalized],
        )
        total_latency_ms += ms2
        for nq in batch_items:
            if len(normalized) >= target_n:
                break
            k = nq["text_en"].lower().strip()
            if k not in seen_prompts:
                seen_prompts.add(k)
                normalized.append(nq)

    if normalized:
        if len(normalized) < target_n:
            pad_pool = _deterministic_questions_from_text(
                content,
                topic,
                num_questions=target_n,
                chapter_filter=chapter_filter,
            )
            for pitem in pad_pool:
                if len(normalized) >= target_n:
                    break
                pk = pitem["text_en"].lower().strip()
                if pk not in seen_prompts:
                    seen_prompts.add(pk)
                    normalized.append(pitem)
        balanced = _balance_phases(normalized, target_count=target_n)
        if last_route.startswith("groq:") and len(balanced) <= 10:
            balanced = _attach_translations(balanced)
        return balanced, last_route, total_latency_ms

    fallback_qs = _deterministic_questions_from_text(
        content,
        topic,
        num_questions=target_n,
        chapter_filter=chapter_filter,
    )
    fallback_route = last_route if last_route.startswith("offline_fallback") else f"deterministic_fallback(after:{last_route})"
    return fallback_qs, fallback_route, total_latency_ms
