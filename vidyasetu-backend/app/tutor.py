import json
import math
import re
from pathlib import Path
from typing import Any, Optional
from app.db import DEFAULT_SYLLABUS, SYLLABUS_DIR, get_conn, read_syllabus_file_text
from app.llm_router import (
    _offline_guidance_fallback,
    generate_with_fallback,
    get_cached_explanation,
    get_cached_visual,
    set_cached_explanation,
    set_cached_visual,
)
from app.question_gen import _extract_json_block, has_target_script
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
        if len(fracs) >= 2:
            ln, ld = fracs[0]
            rn, rd = fracs[1]
        elif len(fracs) == 1:
            ln, ld = fracs[0]
            rn, rd = ln * 2, ld * 2
        else:
            ln, ld, rn, rd = 1, 2, 2, 4
        return VisualSpec(
            template="fraction_compare",
            title=_lt(
                f"Equivalent Fractions: {ln}/{ld} and {rn}/{rd}",
                f"समतुल्य भिन्न: {ln}/{ld} और {rn}/{rd}",
                f"ಸಮಾನ ಭಿನ್ನರಾಶಿಗಳು: {ln}/{ld} ಮತ್ತು {rn}/{rd}",
            ),
            caption=_lt(
                "Multiplying top and bottom by the same number keeps the shaded portion equal.",
                "अंश और हर दोनों को एक ही संख्या से गुणा करने पर रंगा हुआ हिस्सा बराबर रहता है।",
                "ಅಂಶ ಮತ್ತು ಛೇದವನ್ನು ಒಂದೇ ಸಂಖ್ಯೆಯಿಂದ ಗುಣಿಸಿದಾಗ ಬಣ್ಣದ ಭಾಗ ಸಮಾನವಾಗಿರುತ್ತದೆ.",
            ),
            left_numerator=ln,
            left_denominator=ld,
            right_numerator=rn,
            right_denominator=rd,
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


def _clean_sentences_ranked(context_text: str, query_text: str) -> list[str]:
    raw_sents = [
        re.sub(r"^[*\-\d.\s]+", "", s).strip()
        for s in re.split(r"(?<=[.!?])\s+|\n+", context_text)
        if len(s.strip()) >= 18
    ]
    cleaned: list[str] = []
    for s in raw_sents:
        low = s.lower()
        if any(
            noise in low
            for noise in ("all rights reserved", "reprint", "isbn", "without the publisher")
        ):
            continue
        cleaned.append(s)
    if not cleaned:
        cleaned = raw_sents
    q_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", query_text)}
    if not q_tokens:
        return cleaned
    scored = []
    for idx, s in enumerate(cleaned):
        s_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", s)}
        overlap = len(q_tokens & s_tokens)
        scored.append((-overlap, idx, s))
    scored.sort()
    return [item[2] for item in scored]


def _extract_topic_focus(question_text: str, fallback: str = "Core Concept") -> str:
    q = re.sub(r"^(what is|what are|why is|why does|why do|how does|how do|which of the following|explain|define)\s+", "", question_text.strip(), flags=re.IGNORECASE)
    q = re.sub(r"\?$", "", q).strip()
    if len(q) >= 4:
        return q[:42]
    return fallback[:42]


def _deterministic_visual_from_text(
    context_text: str,
    topic_or_question: str = "",
    source_filename: str = "",
    options: Optional[list[str]] = None,
    correct_answer: str = "",
    chosen_answer: str = "",
    allow_reveal_answer: bool = True,
) -> dict:
    """Question-adaptive, answer-justifying VisualSpec extracted deterministically offline/locally."""
    q_text = topic_or_question.strip()
    q_low = q_text.lower()
    opts = [str(o).strip() for o in (options or []) if str(o).strip()]
    heading = q_text[:58] or source_filename or "Concept Breakdown"
    ranked_sents = _clean_sentences_ranked(context_text, f"{q_text} {correct_answer}")
    evidence_sent = ranked_sents[0] if ranked_sents else "Review the key rule in the syllabus excerpt."

    # 1. Explicit math fractions in the question
    fracs = [(int(n), int(d)) for n, d in re.findall(r"(\d+)\s*/\s*(\d+)", q_text) if int(d) > 0]
    if len(fracs) >= 2:
        misc_hint = "M2" if any(k in q_low for k in ("larger", "smaller", "compare", "greater", "less", "equivalent")) else "M1"
        return _deterministic_fraction_visual(misc_hint, q_text)

    # 2. Quantitative percentages / bar comparison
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
        is_ans = bool(correct_answer and clean_label.lower() in correct_answer.lower())
        bars.append(
            {
                "label": _lt(clean_label[:32]),
                "value": float(raw_val),
                "unit": "%",
                "color": "#059669" if is_ans else _BAR_COLORS[len(bars) % len(_BAR_COLORS)],
            }
        )
        if len(bars) >= 5:
            break

    if len(bars) >= 2:
        return VisualSpec(
            template="bar_breakdown",
            title=_lt(
                f"Breakdown: {heading}",
                f"विवरण: {heading}",
                f"ವಿವರಣೆ: {heading}",
            ),
            caption=_lt(
                evidence_sent[:140],
                f"{source_filename or 'पाठ'} से मुख्य आँकड़े: {evidence_sent[:110]}",
                f"{source_filename or 'ಪಠ್ಯ'} ದಿಂದ ಪ್ರಮುಖ ವಿವರಗಳು: {evidence_sent[:110]}",
            ),
            bars=bars,
        ).model_dump()

    # 3. Timeline / numeric scale questions
    is_scale_q = any(
        k in q_low
        for k in (
            "year", "date", "century", "when", "oldest", "earliest", "latest",
            "highest", "lowest", "largest", "smallest", "minimum", "maximum",
            "order", "range", "ph ", "temperature", "complexity", "speed",
        )
    )
    if is_scale_q:
        num_items: list[tuple[float, str, bool, str]] = []
        search_pool = opts if opts else ranked_sents[:4]
        for item in search_pool:
            m = re.search(r"(-?\d+(?:\.\d+)?)", item)
            if m:
                val = float(m.group(1))
                is_ans = bool(allow_reveal_answer and correct_answer and item == correct_answer)
                num_items.append((val, item[:28], is_ans, evidence_sent[:100] if is_ans else f"Value {m.group(1)} from context/options."))
        if len(num_items) >= 2:
            vals = [x[0] for x in num_items]
            lo, hi = min(vals), max(vals)
            span = (hi - lo) if hi > lo else 1.0
            markers = []
            for val, lbl, is_ans, det in sorted(num_items, key=lambda x: x[0])[:5]:
                pos = 10.0 + ((val - lo) / span) * 80.0
                markers.append(
                    {
                        "label": _lt(lbl),
                        "position": round(pos, 1),
                        "value_text": str(int(val) if val.is_integer() else val),
                        "is_answer": is_ans,
                        "detail": _lt(det),
                    }
                )
            return VisualSpec(
                template="timeline_axis",
                title=_lt(f"Scale & Position: {heading}", f"पैमाना और क्रम: {heading}", f"ಪ್ರಮಾಣ ಮತ್ತು ಕ್ರಮ: {heading}"),
                caption=_lt(evidence_sent[:140]),
                axis_min_label=_lt(str(int(lo) if lo.is_integer() else lo)),
                axis_max_label=_lt(str(int(hi) if hi.is_integer() else hi)),
                markers=markers,
                verdict=_lt(f"Correct value matches: {correct_answer[:70]}" if (allow_reveal_answer and correct_answer) else evidence_sent[:110]),
            ).model_dump()

    # 4. Comparison / Contrast OR Chosen wrong option vs Correct answer
    vs_match = re.search(r"between\s+([A-Za-z0-9\s-]{2,26})\s+and\s+([A-Za-z0-9\s-]{2,26})", q_text, re.IGNORECASE)
    is_compare_q = bool(
        vs_match
        or any(
            k in q_low
            for k in ("difference", "compare", "vs", "versus", "unlike", "whereas", "contrast", "instead of", "distinguish")
        )
    )
    if is_compare_q or (allow_reveal_answer and chosen_answer and correct_answer and chosen_answer != correct_answer and len(ranked_sents) >= 1):
        if vs_match:
            left_lbl = vs_match.group(1).strip()[:28]
            right_lbl = vs_match.group(2).strip()[:28]
        elif allow_reveal_answer and chosen_answer and correct_answer and chosen_answer != correct_answer:
            left_lbl = f"Chosen: {chosen_answer[:24]}"
            right_lbl = f"Answer: {correct_answer[:24]}"
        else:
            left_lbl = opts[0][:28] if len(opts) >= 1 else "Concept A"
            right_lbl = (correct_answer or (opts[1] if len(opts) >= 2 else "Concept B"))[:28]

        rows = [
            {
                "aspect": _lt("Key Fact", "मुख्य तथ्य", "ಪ್ರಮುಖ ಅಂಶ"),
                "left_val": _lt(chosen_answer[:60] if (allow_reveal_answer and chosen_answer) else (ranked_sents[1][:60] if len(ranked_sents) > 1 else left_lbl)),
                "right_val": _lt(correct_answer[:60] if (allow_reveal_answer and correct_answer) else evidence_sent[:60]),
                "winner": "right",
            },
            {
                "aspect": _lt("Syllabus Rule", "पाठ नियम", "ಪಠ್ಯ ನಿಯಮ"),
                "left_val": _lt("Does not satisfy all conditions asked" if (allow_reveal_answer and chosen_answer != correct_answer) else "Alternative case"),
                "right_val": _lt(evidence_sent[:78]),
                "winner": "right",
            },
        ]
        verdict_en = (
            f"'{correct_answer}' is justified because: {evidence_sent[:115]}"
            if (allow_reveal_answer and correct_answer)
            else evidence_sent[:120]
        )
        return VisualSpec(
            template="concept_compare",
            title=_lt(f"Compare & Justify: {heading}", f"तुलना और कारण: {heading}", f"ಹೋಲಿಕೆ ಮತ್ತು ಕಾರಣ: {heading}"),
            caption=_lt(evidence_sent[:140]),
            left_title=_lt(left_lbl),
            right_title=_lt(right_lbl),
            compare_rows=rows,
            verdict=_lt(verdict_en),
        ).model_dump()

    # 5. Sequence / Pipeline / Algorithm / Cycle
    is_sequence_q = any(
        k in q_low
        for k in (
            "step", "steps", "order", "sequence", "stage", "stages", "cycle", "flow",
            "process", "how does", "how do", "fifo", "lifo", "scheduling", "pipeline",
            "phase", "lifecycle", "before", "after", "first", "then", "next", "execution",
        )
    )
    if is_sequence_q:
        is_cycle = any(k in q_low for k in ("cycle", "loop", "circular", "round robin"))
        stage_sents = list(ranked_sents[:4])
        if len(stage_sents) < 2 and stage_sents:
            parts = [p.strip() for p in re.split(r"[,;]|\bthen\b|\band\b", stage_sents[0]) if len(p.strip()) >= 8]
            if len(parts) >= 2:
                stage_sents = parts[:4]
        if len(stage_sents) < 2:
            stage_sents = ["Analyze question input", evidence_sent[:100]]
        nodes = []
        for idx, s in enumerate(stage_sents):
            short_lbl = " ".join(s.split()[:4]).strip(".,;:") or f"Stage {idx + 1}"
            is_ans = bool(
                allow_reveal_answer
                and correct_answer
                and any(tok in s.lower() for tok in re.findall(r"[A-Za-z0-9]{4,}", correct_answer.lower()))
            )
            nodes.append(
                {
                    "label": _lt(short_lbl[:26]),
                    "badge": f"S{idx + 1}",
                    "detail": _lt(s[:110]),
                    "is_answer_step": is_ans,
                }
            )
        if nodes and not any(n["is_answer_step"] for n in nodes):
            nodes[-1]["is_answer_step"] = True
        return VisualSpec(
            template="sequence_flow",
            title=_lt(f"{'Cycle' if is_cycle else 'Flow'}: {heading}", f"क्रमबद्ध प्रक्रिया: {heading}", f"ಹಂತ ಹಂತದ ಹರಿವು: {heading}"),
            caption=_lt(evidence_sent[:140]),
            nodes=nodes,
            is_cycle=is_cycle,
            verdict=_lt(f"Outcome justified: {correct_answer[:70]}" if (allow_reveal_answer and correct_answer) else evidence_sent[:110]),
        ).model_dump()

    # 6. Answer Proof / Option Elimination when options + correct answer are known
    if allow_reveal_answer and len(opts) >= 2 and correct_answer:
        checks = []
        for opt in opts[:4]:
            is_valid = opt.strip().lower() == correct_answer.strip().lower()
            if is_valid:
                reason = f"Matches syllabus evidence: {evidence_sent[:95]}"
            elif chosen_answer and opt.strip().lower() == chosen_answer.strip().lower():
                reason = f"Chosen option conflicts with syllabus rule: {evidence_sent[:85]}"
            else:
                reason = f"Does not match key requirement ({_extract_topic_focus(q_text, 'syllabus rule')[:45]})."
            checks.append(
                {
                    "label": _lt(opt[:48]),
                    "is_valid": is_valid,
                    "reason": _lt(reason),
                }
            )
        return VisualSpec(
            template="answer_proof",
            title=_lt(f"Answer Verification: {heading}", f"उत्तर सत्यापन: {heading}", f"ಉತ್ತರ ಪರಿಶೀಲನೆ: {heading}"),
            caption=_lt(f"Click each option to inspect how the syllabus justifies '{correct_answer[:40]}'."),
            rule_text=_lt(evidence_sent[:150]),
            checks=checks,
        ).model_dump()

    # 7. Concept Map (Hub & Spoke Evidence Web)
    center = correct_answer[:32] if (allow_reveal_answer and correct_answer) else _extract_topic_focus(q_text, source_filename or "Key Concept")[:32]
    branch_sources = list(ranked_sents[:4])
    if len(branch_sources) < 2 and branch_sources:
        clauses = [c.strip() for c in re.split(r"[,;]|\band\b|\bwhile\b|\bthrough\b", branch_sources[0]) if len(c.strip()) >= 10]
        if len(clauses) >= 2:
            branch_sources = clauses[:4]
    if len(branch_sources) < 2:
        branch_sources = [evidence_sent, f"Focus: {_extract_topic_focus(q_text, 'Core rule')}"]
    map_nodes = []
    for idx, s in enumerate(branch_sources[:4]):
        short_lbl = " ".join(s.split()[:4]).strip(".,;:") or f"Clue {idx + 1}"
        map_nodes.append(
            {
                "label": _lt(short_lbl[:24]),
                "detail": _lt(s[:125]),
                "is_key": idx == 0,
            }
        )
    return VisualSpec(
        template="concept_map",
        title=_lt(f"Concept Web: {heading}", f"अवधारणा मानचित्र: {heading}", f"ಪರಿಕಲ್ಪನಾ ಜಾಲ: {heading}"),
        caption=_lt(f"Explore each connected branch to see how the syllabus supports the answer."),
        center_label=_lt(center),
        map_nodes=map_nodes,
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
        "concept_compare",
        "sequence_flow",
        "concept_map",
        "answer_proof",
        "timeline_axis",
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
    elif template == "concept_compare":
        data["left_title"] = _coerce_lt(raw.get("left_title"), "Option A")
        data["right_title"] = _coerce_lt(raw.get("right_title"), "Option B")
        norm_rows = []
        for r in (raw.get("compare_rows") or [])[:5]:
            if not isinstance(r, dict):
                continue
            w = str(r.get("winner") or "right").strip().lower()
            if w not in ("left", "right", "both"):
                w = "right"
            norm_rows.append(
                {
                    "aspect": _coerce_lt(r.get("aspect"), "Criteria"),
                    "left_val": _coerce_lt(r.get("left_val"), "-"),
                    "right_val": _coerce_lt(r.get("right_val"), "-"),
                    "winner": w,
                }
            )
        if not norm_rows:
            return None
        data["compare_rows"] = norm_rows
        if raw.get("verdict"):
            data["verdict"] = _coerce_lt(raw.get("verdict"))
    elif template == "sequence_flow":
        norm_nodes = []
        for idx, n in enumerate((raw.get("nodes") or [])[:5]):
            if not isinstance(n, dict):
                continue
            norm_nodes.append(
                {
                    "label": _coerce_lt(n.get("label"), f"Step {idx + 1}"),
                    "badge": str(n.get("badge") or f"S{idx + 1}")[:8],
                    "detail": _coerce_lt(n.get("detail"), ""),
                    "is_answer_step": bool(n.get("is_answer_step", False)),
                }
            )
        if not norm_nodes:
            return None
        data["nodes"] = norm_nodes
        data["is_cycle"] = bool(raw.get("is_cycle", False))
        if raw.get("verdict"):
            data["verdict"] = _coerce_lt(raw.get("verdict"))
    elif template == "concept_map":
        data["center_label"] = _coerce_lt(raw.get("center_label"), "Core Concept")
        norm_m = []
        for idx, m in enumerate((raw.get("map_nodes") or [])[:5]):
            if not isinstance(m, dict):
                continue
            norm_m.append(
                {
                    "label": _coerce_lt(m.get("label"), f"Point {idx + 1}"),
                    "detail": _coerce_lt(m.get("detail"), ""),
                    "is_key": bool(m.get("is_key", False)),
                }
            )
        if not norm_m:
            return None
        data["map_nodes"] = norm_m
    elif template == "answer_proof":
        data["rule_text"] = _coerce_lt(raw.get("rule_text"), "Key rule from the syllabus.")
        norm_c = []
        for idx, c in enumerate((raw.get("checks") or [])[:4]):
            if not isinstance(c, dict):
                continue
            norm_c.append(
                {
                    "label": _coerce_lt(c.get("label"), f"Option {idx + 1}"),
                    "is_valid": bool(c.get("is_valid", False)),
                    "reason": _coerce_lt(c.get("reason"), ""),
                }
            )
        if len(norm_c) < 2:
            return None
        data["checks"] = norm_c
    elif template == "timeline_axis":
        data["axis_min_label"] = _coerce_lt(raw.get("axis_min_label"), "Start")
        data["axis_max_label"] = _coerce_lt(raw.get("axis_max_label"), "End")
        norm_mk = []
        for idx, mk in enumerate((raw.get("markers") or [])[:6]):
            if not isinstance(mk, dict):
                continue
            try:
                pos = float(mk.get("position", (idx + 1) * 20))
            except (TypeError, ValueError):
                pos = float((idx + 1) * 20)
            norm_mk.append(
                {
                    "label": _coerce_lt(mk.get("label"), f"Point {idx + 1}"),
                    "position": max(4.0, min(96.0, pos)),
                    "value_text": str(mk.get("value_text") or "")[:18],
                    "is_answer": bool(mk.get("is_answer", False)),
                    "detail": _coerce_lt(mk.get("detail"), ""),
                }
            )
        if len(norm_mk) < 2:
            return None
        data["markers"] = norm_mk
        if raw.get("verdict"):
            data["verdict"] = _coerce_lt(raw.get("verdict"))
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
    options: Optional[list[str]] = None,
    correct_answer: str = "",
    chosen_answer: str = "",
    allow_reveal_answer: bool = True,
) -> dict | None:
    """
    Generates a trilingual (en, hi, kn), question-adaptive VisualSpec JSON that justifies the answer.
    Falls back cleanly to question-adaptive deterministic templates if LLM fails or is offline.
    """
    if not context_text.strip() and not topic_or_question.strip():
        return None

    if allow_llm:
        spoiler_instruction = (
            "Explicitly justify WHY the correct answer works (and why the chosen/wrong option differs if given)."
            if allow_reveal_answer
            else "The student has NOT answered yet: visually teach the underlying rule/mechanism WITHOUT spoiling which quiz option letter/choice is final."
        )
        sys_p = (
            "You design question-specific interactive SVG visual specs for Indian school students. "
            "Do NOT reuse the same template repeatedly — pick the ONE template that BEST matches this exact question and proves the answer:\n"
            "1) 'concept_compare': side-by-side comparison / chosen-vs-correct contrast. Fields: left_title, right_title, compare_rows:[{aspect,left_val,right_val,winner:'left'|'right'|'both'}], verdict.\n"
            "2) 'sequence_flow': 3-5 step execution/cycle/pipeline diagram. Fields: is_cycle (bool), nodes:[{label,badge,detail,is_answer_step:bool}], verdict.\n"
            "3) 'concept_map': central concept + 3-5 evidence branches. Fields: center_label, map_nodes:[{label,detail,is_key:bool}].\n"
            "4) 'answer_proof': rule + option/case verification cards (only when allow_reveal_answer is true and options exist). Fields: rule_text, checks:[{label,is_valid:bool,reason}].\n"
            "5) 'timeline_axis': number line / chronological timeline / scale. Fields: axis_min_label, axis_max_label, markers:[{label,position(5-95),value_text,is_answer:bool,detail}], verdict.\n"
            "6) 'bar_breakdown': quantitative % or metric bars. Fields: bars:[{label,value:number,unit,color}].\n\n"
            f"Rule: {spoiler_instruction}\n"
            "Every text field (title, caption, labels, details, verdict, rule_text, reason, etc.) MUST be {\"en\":\"...\",\"hi\":\"...\",\"kn\":\"...\"} "
            "with accurate English, Hindi (Devanagari), and Kannada (ಕನ್ನಡ script). Return ONLY valid JSON."
        )
        opts_block = (
            "Options: " + " | ".join(f"[{i}] {o}" for i, o in enumerate(options or []))
            if options
            else "Options: (open-ended Q&A)"
        )
        ans_block = (
            f"Correct Answer: {correct_answer}\nStudent Chosen: {chosen_answer or 'N/A'}\n"
            if allow_reveal_answer and correct_answer
            else "Mode: Concept hint only (do NOT reveal correct option)\n"
        )
        usr_p = (
            f"Source File: {source_filename}\n"
            f"Question: {topic_or_question[:320]}\n"
            f"{opts_block}\n"
            f"{ans_block}"
            f"Syllabus Excerpt:\n{context_text.strip()[:1600]}"
        )
        raw_text, route, _ = generate_with_fallback(
            sys_p,
            usr_p,
            max_tokens=1600,
            groq_timeout=12.0,
            json_mode=True,
            temperature=0.15,
        )
        if not route.startswith("offline_fallback"):
            try:
                parsed = _extract_json_block(raw_text)
                norm = _normalize_visual_spec(parsed)
                if norm:
                    return norm
            except Exception:
                pass

    return _deterministic_visual_from_text(
        context_text,
        topic_or_question,
        source_filename,
        options=options,
        correct_answer=correct_answer,
        chosen_answer=chosen_answer,
        allow_reveal_answer=allow_reveal_answer,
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
    if not row and syllabus_file == DEFAULT_SYLLABUS:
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


_LOCAL_VERIFIED_MISC_EXPLANATIONS: dict[str, dict[str, str]] = {
    "M1": {
        "hi": (
            "दो भिन्नों को जोड़ते समय सीधे अंश और हर दोनों को नहीं जोड़ा जाता। "
            "पहले दोनों भिन्नों के बराबर हिस्से (समान हर) बनाएं—जैसे एक रोटी को पहले 6 बराबर टुकड़ों में बाँटना। "
            "फिर समान हर को वैसे ही रखकर केवल ऊपर की संख्याएँ (अंश) जोड़ें और जांचें कि उत्तर कितना आता है।"
        ),
        "kn": (
            "ಎರಡು ಭಿನ್ನರಾಶಿಗಳನ್ನು ಕೂಡಿಸುವಾಗ ಅಂಶ ಮತ್ತು ಛೇದ ಎರಡನ್ನೂ ನೇರವಾಗಿ ಕೂಡಿಸಬಾರದು. "
            "ಮೊದಲು ಎರಡೂ ಭಿನ್ನರಾಶಿಗಳನ್ನು ಒಂದೇ ಸಮಾನ ಭಾಗಗಳಾಗಿ (ಸಮಾನ ಛೇದ) ಪರಿವರ್ತಿಸಿ—ಉದಾಹರಣೆಗೆ ಒಂದು ರೊಟ್ಟಿಯನ್ನು 6 ಸಮಾನ ತುಂಡುಗಳಾಗಿ ಮಾಡುವುದು. "
            "ನಂತರ ಕೆಳಗಿನ ಸಂಖ್ಯೆಯನ್ನು (ಛೇದ) ಹಾಗೆಯೇ ಇಟ್ಟು, ಮೇಲಿನ ಸಂಖ್ಯೆಗಳನ್ನು (ಅಂಶ) ಮಾತ್ರ ಕೂಡಿಸಿ ಉತ್ತರವನ್ನು ಪರಿಶೀಲಿಸಿ."
        ),
    },
    "M2": {
        "hi": (
            "जब हम एक ही पूरी रोटी को ज़्यादा बराबर टुकड़ों में बाँटते हैं, तो हर टुकड़ा छोटा हो जाता है। "
            "इसलिए नीचे की संख्या (हर) बड़ी होने का मतलब यह नहीं है कि हिस्सा बड़ा है। "
            "दोनों भिन्नों के प्रत्येक टुकड़े के आकार की तुलना करके देखें कि कौन-सा टुकड़ा बड़ा है।"
        ),
        "kn": (
            "ಒಂದೇ ಪೂರ್ಣ ರೊಟ್ಟಿಯನ್ನು ಹೆಚ್ಚು ಸಮಾನ ತುಂಡುಗಳಾಗಿ ಕತ್ತರಿಸಿದಾಗ, ಪ್ರತಿಯೊಂದು ತುಂಡು ಚಿಕ್ಕದಾಗುತ್ತದೆ. "
            "ಆದ್ದರಿಂದ ಕೆಳಗಿನ ಸಂಖ್ಯೆ (ಛೇದ) ದೊಡ್ಡದಾಗಿದ್ದರೆ ತುಂಡು ದೊಡ್ಡದಾಗುತ್ತದೆ ಎಂದರ್ಥವಲ್ಲ. "
            "ಎರಡೂ ಭಿನ್ನರಾಶಿಗಳ ಪ್ರತಿಯೊಂದು ತುಂಡಿನ ಗಾತ್ರವನ್ನು ಹೋಲಿಸಿ ಯಾವುದು ದೊಡ್ಡದು ಎಂದು ಪರಿಶೀಲಿಸಿ."
        ),
    },
    "M3": {
        "hi": (
            "मिश्रित भिन्न (जैसे 2 1/2) में दो भाग होते हैं: आगे लिखी पूरी संख्या (पूरे हिस्से) और उसके साथ का भिन्न भाग। "
            "इसे पढ़ते या संख्या रेखा पर रखते समय केवल भिन्न भाग को न देखें, पूरे भाग को भी गिनें। "
            "पहले पूरी इकाइयों को गिनें और फिर बचे हुए छोटे हिस्से को जोड़कर सोचें।"
        ),
        "kn": (
            "ಮಿಶ್ರ ಭಿನ್ನರಾಶಿಯಲ್ಲಿ (ಉದಾಹರಣೆಗೆ 2 1/2) ಎರಡು ಭಾಗಗಳಿರುತ್ತವೆ: ಮುಂದೆ ಇರುವ ಪೂರ್ಣ ಸಂಖ್ಯೆ ಮತ್ತು ಅದರ ಜೊತೆಗಿರುವ ಭಿನ್ನರಾಶಿ ಭಾಗ. "
            "ಓದುವಾಗ ಅಥವಾ ಲೆಕ್ಕ ಹಾಕುವಾಗ ಪೂರ್ಣ ಭಾಗವನ್ನು ಬಿಡಬೇಡಿ. "
            "ಮೊದಲು ಪೂರ್ಣ ಘಟಕಗಳನ್ನು ಎಣಿಸಿ, ನಂತರ ಉಳಿದ ಭಾಗವನ್ನು ಸೇರಿಸಿ ಯೋಚಿಸಿ."
        ),
    },
    "M4": {
        "hi": (
            "समतुल्य भिन्न बनाने के लिए अंश (ऊपर) और हर (नीचे) दोनों को एक ही संख्या से गुणा या भाग करना होता है। "
            "केवल ऊपर या केवल नीचे बदलाव करने से भिन्न का मान बदल जाता है। "
            "दोनों संख्याओं को समान गुणक से बदलकर जांचें कि दोनों हिस्से बराबर हैं या नहीं।"
        ),
        "kn": (
            "ಸಮಾನ ಭಿನ್ನರಾಶಿ ಪಡೆಯಲು ಅಂಶ (ಮೇಲಿನ ಸಂಖ್ಯೆ) ಮತ್ತು ಛೇದ (ಕೆಳಗಿನ ಸಂಖ್ಯೆ) ಎರಡನ್ನೂ ಒಂದೇ ಸಂಖ್ಯೆಯಿಂದ ಗುಣಿಸಬೇಕು ಅಥವಾ ಭಾಗಿಸಬೇಕು. "
            "ಕೇವಲ ಒಂದೇ ಸಂಖ್ಯೆಯನ್ನು ಬದಲಾಯಿಸಿದರೆ ಭಿನ್ನರಾಶಿಯ ಮೌಲ್ಯ ಬದಲಾಗುತ್ತದೆ. "
            "ಮೇಲೆ ಮತ್ತು ಕೆಳಗೆ ಎರಡನ್ನೂ ಒಂದೇ ಸಂಖ್ಯೆಯಿಂದ ಗುಣಿಸಿ ಮೌಲ್ಯ ಸಮಾನವಾಗಿದೆಯೇ ಎಂದು ಪರಿಶೀಲಿಸಿ."
        ),
    },
    "M5": {
        "hi": (
            "आपकी अवधारणा सही दिशा में है, बस बीच की गणना में एक छोटी सी चूक हो गई है। "
            "अंतिम उत्तर चुनने से पहले हर चरण को एक बार रफ़ में ध्यान से लिखकर जांच लें। "
            "समान हर और जोड़-घटाव के हर कदम को दोहराकर फिर प्रयास करें।"
        ),
        "kn": (
            "ನಿಮ್ಮ ಆಲೋಚನಾ ವಿಧಾನ ಸರಿಯಾಗಿದೆ, ಆದರೆ ಲೆಕ್ಕಾಚಾರದ ಹಂತದಲ್ಲಿ ಸಣ್ಣ ತಪ್ಪು ಸಂಭವಿಸಿದೆ. "
            "ಅಂತಿಮ ಉತ್ತರವನ್ನು ಆಯ್ಕೆ ಮಾಡುವ ಮೊದಲು ಪ್ರತಿಯೊಂದು ಹಂತವನ್ನು ಒಮ್ಮೆ ಬರೆದು ಪರಿಶೀಲಿಸಿ. "
            "ಸಮಾನ ಛೇದ ಮತ್ತು ಸಂಕಲನ-ವ್ಯವಕಲನವನ್ನು ಹಂತ ಹಂತವಾಗಿ ಮತ್ತೊಮ್ಮೆ ಪರಿಶೀಲಿಸಿ ಪ್ರಯತ್ನಿಸಿ."
        ),
    },
}


def _is_weak_local_indic_model(route: str) -> bool:
    """True when running locally on small English-centric models like llama3.2/llama3/phi."""
    low = (route or "").lower()
    if not low.startswith("ollama:"):
        return False
    strong_indic = ("gemma", "qwen", "aya", "mistral-large", "sarvam", "indic")
    return not any(tag in low for tag in strong_indic)


def build_tutor_explanation(
    student_id: str,
    misconception_id: str,
    language: str,
    question_id: Optional[int] = None,
    syllabus_file: Optional[str] = None,
    source_filename: Optional[str] = None,
    chunk_id: Optional[int] = None,
    context_text: Optional[str] = None,
    chosen_option_index: Optional[int] = None,
) -> dict:
    question_prompt = ""
    question_prompt_en = ""
    option_labels: list[str] = []
    correct_answer = ""
    chosen_answer = ""
    effective_file = source_filename or syllabus_file or DEFAULT_SYLLABUS

    if question_id is not None:
        conn = get_conn()
        q_row = conn.execute(
            "SELECT syllabus_file, text_en, text_hi, text_kn, options_json, correct_index FROM questions WHERE id = ?",
            (question_id,),
        ).fetchone()
        conn.close()
        if q_row:
            if not (source_filename or syllabus_file):
                effective_file = q_row["syllabus_file"] or DEFAULT_SYLLABUS
            question_prompt_en = str(q_row["text_en"] or "")
            if language == "hi" and q_row["text_hi"]:
                question_prompt = str(q_row["text_hi"])
            elif language == "kn" and q_row["text_kn"]:
                question_prompt = str(q_row["text_kn"])
            else:
                question_prompt = question_prompt_en
            try:
                opts_parsed = json.loads(q_row["options_json"] or "[]")
                option_labels = [str(o.get("label") or "") for o in opts_parsed if isinstance(o, dict)]
                c_idx = int(q_row["correct_index"])
                if 0 <= c_idx < len(option_labels):
                    correct_answer = option_labels[c_idx]
                if chosen_option_index is not None and 0 <= chosen_option_index < len(option_labels):
                    chosen_answer = option_labels[chosen_option_index]
                else:
                    for opt in opts_parsed:
                        if isinstance(opt, dict) and opt.get("misconception_id") == misconception_id:
                            chosen_answer = str(opt.get("label") or "")
                            break
            except Exception:
                pass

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
        chunk = get_grounded_chunk(misconception_id, effective_file, question_prompt_en or question_prompt)

    effective_context = (context_text or "").strip()
    has_distinct_context = bool(
        effective_context
        and effective_context != question_prompt.strip()
        and effective_context != question_prompt_en.strip()
    )
    cache_key = (
        "v2",
        effective_file,
        question_id,
        misconception_id,
        chosen_option_index,
        language,
        chunk["id"],
        effective_context[:120] if has_distinct_context else "",
    )
    cached = get_cached_explanation(cache_key)
    cached_visual = get_cached_visual(cache_key)

    citation = f"{chunk['source_label']}, p. {chunk['page']}"
    chunk_text_en = effective_context if has_distinct_context else chunk["text_en"]
    chunk_text = chunk["text_hi"] if (language == "hi" and not has_distinct_context) else chunk_text_en
    is_custom_txt = (
        effective_file != DEFAULT_SYLLABUS
        or chunk.get("concept_id") == "uploaded_syllabus"
        or has_distinct_context
    )

    if cached:
        if cached_visual is None:
            cached_visual = (
                _deterministic_visual_from_text(
                    chunk_text_en,
                    question_prompt_en or question_prompt or misconception_id,
                    effective_file,
                    options=option_labels,
                    correct_answer=correct_answer,
                    chosen_answer=chosen_answer,
                    allow_reveal_answer=True,
                )
                if is_custom_txt
                else _deterministic_fraction_visual(misconception_id, question_prompt_en or question_prompt)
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
    en_text_for_visual = ""
    if language in ("hi", "kn"):
        # Always generate conceptual guidance in accurate English first so reasoning stays crisp
        # (including on local Ollama), then handle Indic localization safely without hallucinations.
        en_sys = (
            "You are VidyaSetu, a warm Grade 6 math tutor for Indian students. "
            if not is_custom_txt
            else "You are VidyaSetu, a helpful school tutor for Indian students. "
        ) + (
            "Use ONLY the provided syllabus chunk to explain the concept behind the question. "
            "Give a clear conceptual hint in 2-3 short English sentences—NEVER reveal the exact correct option directly."
        )
        en_usr = (
            (f"Question: {question_prompt_en or question_prompt}\n" if (question_prompt_en or question_prompt) else "")
            + f"Misconception ID: {misconception_id}\n"
            + f"Syllabus Chunk ({citation}): {chunk_text_en}\n"
            + "Explain clearly in 2-3 short sentences."
        )
        en_text, route, latency_ms = generate_with_fallback(
            en_sys,
            en_usr,
            max_tokens=320,
            groq_timeout=12.0,
            language="en",
        )
        en_text_for_visual = en_text
        total_latency_ms += latency_ms

        curated_misc = (
            _LOCAL_VERIFIED_MISC_EXPLANATIONS.get(misconception_id, {}).get(language)
            if not is_custom_txt
            else None
        )

        if route.startswith("offline_fallback"):
            text = curated_misc or _offline_guidance_fallback("", language=language)
        elif _is_weak_local_indic_model(route):
            if curated_misc:
                text = curated_misc
            else:
                cached_chunk_tr = str(
                    (chunk.get("text_hi") if language == "hi" else chunk.get("text_kn")) or ""
                ).strip()
                header = (
                    "स्थानीय ऑफ़लाइन मोड (स्पष्ट अवधारणा मार्गदर्शन):"
                    if language == "hi"
                    else "ಸ್ಥಳೀಯ ಆಫ್‌ಲೈನ್ ಮೋಡ್ (ಸ್ಪಷ್ಟ ಪರಿಕಲ್ಪನಾ ಮಾರ್ಗದರ್ಶನ):"
                )
                parts = [header, en_text]
                if cached_chunk_tr and has_target_script(cached_chunk_tr, language):
                    excerpt_label = "पाठ अंश" if language == "hi" else "ಪಠ್ಯದ ಮುಖ್ಯ ಅಂಶ"
                    parts.append(f"{excerpt_label}: {cached_chunk_tr[:280]}")
                text = "\n\n".join(parts)
        else:
            tr_text, tr_route, tr_ms = _translate_grounded_answer(
                en_text,
                language,
                compact=route.startswith("ollama:"),
            )
            total_latency_ms += tr_ms
            if tr_route.startswith("offline_fallback") or not has_target_script(tr_text, language):
                text = curated_misc or en_text
            else:
                text = tr_text
                route = tr_route
    else:
        if not is_custom_txt:
            system_prompt = (
                "You are VidyaSetu, a warm Grade 6 math tutor for Indian students. Respond in English. "
                "Use ONLY the provided syllabus chunk. Include a relatable Indian everyday example (roti, laddoo, or idli). "
                "Give conceptual steps and a hint—NEVER give the final answer directly."
            )
        else:
            system_prompt = (
                "You are VidyaSetu, a helpful school tutor for Indian students. Respond in English. "
                "Use ONLY the provided syllabus chunk to explain the concept behind the question. "
                "Give a clear conceptual hint—NEVER reveal the exact correct option directly."
            )

        user_prompt = (
            f"Question: {question_prompt_en or question_prompt}\n" if (question_prompt_en or question_prompt) else ""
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
            language="en",
        )
        en_text_for_visual = text
        total_latency_ms += latency_ms

    if is_custom_txt:
        visual_context = (
            f"{en_text_for_visual}\n\n{chunk_text_en}"
            if en_text_for_visual and not route.startswith("offline_fallback")
            else chunk_text_en
        )
        visual_spec = generate_visual_spec_for_context(
            visual_context,
            question_prompt_en or question_prompt or misconception_id,
            effective_file,
            allow_llm=route.startswith("groq:"),
            options=option_labels,
            correct_answer=correct_answer,
            chosen_answer=chosen_answer,
            allow_reveal_answer=True,
        )
    else:
        visual_spec = _deterministic_fraction_visual(misconception_id, question_prompt_en or question_prompt)

    if not route.startswith("offline_fallback") and has_target_script(text, language):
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


_QUERY_TRANS_CACHE: dict[str, str] = {}
_QNA_CACHE: dict[tuple, dict] = {}


def _translate_query_to_english(question: str) -> tuple[str, int]:
    """Translates non-English student questions into concise English for accurate syllabus search."""
    if not any(ord(ch) > 127 for ch in question):
        return question, 0

    key = question.strip().lower()
    if key in _QUERY_TRANS_CACHE:
        return _QUERY_TRANS_CACHE[key], 0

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
    clean = translated.strip()
    _QUERY_TRANS_CACHE[key] = clean
    return clean, latency_ms


def _translate_grounded_answer(
    english_answer: str,
    language: str,
    compact: bool = False,
) -> tuple[str, str, int]:
    """Translates a verified English answer into accurate, natural Kannada or Hindi."""
    if compact:
        if language == "kn":
            sys_p = (
                "Translate the English answer accurately into natural Kannada (ಕನ್ನಡ script only). "
                "Use standard academic terms: numerator = ಅಂಶ, denominator = ಛೇದ, fraction = ಭಿನ್ನರಾಶಿ, "
                "equation = ಸಮೀಕರಣ, triangle = ತ್ರಿಭುಜ. Keep every fact exact and concise. Output ONLY the Kannada translation."
            )
        else:
            sys_p = (
                "Translate the English answer accurately into natural Hindi (Devanagari script only). "
                "Use standard academic terms: numerator = अंश, denominator = हर, fraction = भिन्न, "
                "equation = समीकरण, triangle = त्रिभुज. Keep every fact exact and concise. Output ONLY the Hindi translation."
            )
        return generate_with_fallback(
            sys_p,
            english_answer,
            max_tokens=220,
            groq_timeout=12.0,
            language=language,
            temperature=0.1,
        )

    if language == "kn":
        sys_p = (
            "You are an expert English-to-Kannada academic translator for Indian school students (NCERT curriculum). "
            "Translate the given English answer into accurate, natural, grammatically clean Kannada (ಕನ್ನಡ script only). "
            "Preserve EVERY fact, number, list item, and concept faithfully without omitting or altering meaning. "
            "Write fractions as plain 1/2, 1/3 (NEVER LaTeX like \\frac or \\(...\\)). "
            "Use natural, standard Kannada textbook vocabulary rather than literal word-by-word or phonetic guesses "
            "(for example: numerator = ಅಂಶ, denominator = ಛೇದ, common denominator = ಸಮಾನ ಛೇದ, fraction = ಭಿನ್ನರಾಶಿ, "
            "barren land = ಬಂಜರು ಭೂಮಿ, waste land = ವ್ಯರ್ಥ ಭೂಮಿ, cultivation = ಕೃಷಿ / ಬೆಳೆ ಬೆಳೆಯಲು, "
            "land degradation = ಭೂ ಅವನತಿ ಅಥವಾ ಭೂ ಸವಕಳಿ, afforestation = ಅರಣ್ಯೀಕರಣ, thorny bushes = ಮುಳ್ಳಿನ ಪೊದೆಗಳು, "
            "sand dunes = ಮರಳು ದಿಬ್ಬಗಳು, arid areas = ಶುಷ್ಕ ಪ್ರದೇಶಗಳು, waste treatment = ತ್ಯಾಜ್ಯ ಸಂಸ್ಕರಣೆ). "
            "Never phonetically transliterate ordinary English words like 'barren' as 'ಬರ್ನ್', and never mix Devanagari or other scripts into the Kannada text. "
            "Output ONLY the Kannada translation in pure Kannada script with no extra commentary."
        )
    else:
        sys_p = (
            "You are an expert English-to-Hindi academic translator for Indian school students (NCERT curriculum). "
            "Translate the given English answer into accurate, natural, grammatically correct Hindi (Devanagari script only). "
            "Write fractions as plain 1/2, 1/3 (NEVER LaTeX like \\frac or \\(...\\)). "
            "Preserve EVERY fact, number, list item, and concept faithfully without omitting or altering meaning. "
            "Output ONLY the Hindi translation with no extra commentary."
        )

    tr_text, tr_route, tr_ms = generate_with_fallback(
        sys_p,
        english_answer,
        max_tokens=900,
        groq_timeout=12.0,
        language=language,
        temperature=0.1,
    )
    if language in ("hi", "kn") and not tr_route.startswith("offline_fallback") and not has_target_script(tr_text, language):
        script_name = "Devanagari Hindi (हिन्दी)" if language == "hi" else "Kannada (ಕನ್ನಡ)"
        retry_sys = (
            f"CRITICAL INSTRUCTION: Output ONLY the translation in {script_name} script. "
            "Do NOT output English words or sentences."
        )
        tr2, r2, ms2 = generate_with_fallback(
            retry_sys,
            f"Translate into {script_name}:\n{english_answer}",
            max_tokens=900,
            groq_timeout=12.0,
            language=language,
            temperature=0.1,
        )
        tr_ms += ms2
        if not r2.startswith("offline_fallback") and has_target_script(tr2, language):
            return tr2, r2, tr_ms
    return tr_text, tr_route, tr_ms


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
        raw_text = read_syllabus_file_text(txt_path)
        label_prefix = "Uploaded PDF" if txt_path.suffix.lower() == ".pdf" else "Uploaded TXT"
        shown_name = safe_file.split("__", 1)[-1] if "__" in safe_file else safe_file
        return [
            {
                "id": None,
                "text_en": raw_text.strip()[:max_chars],
                "text_hi": raw_text.strip()[:max_chars],
                "source_label": f"{label_prefix}: {shown_name}",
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
    q_cache_key = (safe_file, question.strip().lower(), language, chunk_id, (context_text or "")[:120])
    if q_cache_key in _QNA_CACHE:
        cached_res = dict(_QNA_CACHE[q_cache_key])
        cached_res["route"] = f"cache({cached_res['route']})"
        cached_res["latency_ms"] = 0
        return cached_res

    conn = get_conn()
    explicit_chunk = (
        conn.execute(
            "SELECT * FROM chunks WHERE id = ? AND syllabus_file = ?",
            (chunk_id, safe_file),
        ).fetchone()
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

    ans_lead = english_answer.split(".")[0][:80] if not route.startswith("offline_fallback") else ""
    visual_spec = (
        _deterministic_visual_from_text(
            context_blob,
            search_question,
            safe_file,
            allow_reveal_answer=True,
        )
        if route.startswith("offline_fallback")
        else generate_visual_spec_for_context(
            english_answer + "\n\n" + context_blob[:1200],
            search_question,
            safe_file,
            allow_llm=route.startswith("groq:"),
            correct_answer=ans_lead,
            allow_reveal_answer=True,
        )
    )

    if language == "en":
        res_en = {
            "answer": english_answer,
            "citation": citation,
            "syllabus_file": safe_file,
            "language": language,
            "route": route,
            "latency_ms": total_latency_ms,
            "visual_spec": visual_spec,
        }
        if not route.startswith("offline_fallback"):
            _QNA_CACHE[q_cache_key] = dict(res_en)
        return res_en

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
    translated_answer, trans_route, trans_latency = _translate_grounded_answer(
        english_answer,
        language,
        compact=route.startswith("ollama:"),
    )
    total_latency_ms += trans_latency

    if trans_route.startswith("offline_fallback") or not has_target_script(translated_answer, language):
        final_answer = english_answer
        final_route = f"{route} (translation_fallback)"
    else:
        final_answer = translated_answer
        final_route = trans_route

    res_out = {
        "answer": final_answer,
        "citation": citation,
        "syllabus_file": safe_file,
        "language": language,
        "route": final_route,
        "latency_ms": total_latency_ms,
        "visual_spec": visual_spec,
    }
    if (
        not final_route.startswith("offline_fallback")
        and "(translation_fallback)" not in final_route
        and has_target_script(final_answer, language)
    ):
        _QNA_CACHE[q_cache_key] = dict(res_out)
    return res_out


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
        translated, tr_route, tr_ms = _translate_grounded_answer(
            english_reply,
            language,
            compact=route.startswith("ollama:"),
        )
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
    elif is_custom_txt and (wants_visual or len(turns) == 0 or answered):
        option_labels_fu = [str(o.get("label") or "") for o in options if isinstance(o, dict)]
        visual_spec = generate_visual_spec_for_context(
            f"{english_reply}\n\n{context_blob[:1200]}",
            f"{q_row['text_en']} — {search_msg}",
            safe_file,
            allow_llm=route.startswith("groq:") and not route.startswith("offline_fallback"),
            options=option_labels_fu,
            correct_answer=correct_label,
            chosen_answer=chosen_label,
            allow_reveal_answer=answered,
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