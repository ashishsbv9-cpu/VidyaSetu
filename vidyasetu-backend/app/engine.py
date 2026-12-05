import json
from app.db import get_conn

WHY_MESSAGES = {
    "M1": {
        "en": "You added the denominators directly, so we're starting with an equal-parts visual check.",
        "hi": "आपने हर (denominator) को सीधे जोड़ दिया, इसलिए हम बराबर हिस्सों के आसान उदाहरण से शुरू कर रहे हैं।",
        "kn": "ನೀವು ಛೇದಗಳನ್ನು (denominators) ನೇರವಾಗಿ ಕೂಡಿಸಿದ್ದೀರಿ, ಆದ್ದರಿಂದ ನಾವು ಸಮಾನ ಭಾಗಗಳ ದೃಶ್ಯ ಉದಾಹರಣೆಯೊಂದಿಗೆ ಪ್ರಾರಂಭಿಸುತ್ತಿದ್ದೇವೆ.",
    },
    "M2": {
        "en": "More equal pieces make each piece smaller—let's compare fraction sizes step by step.",
        "hi": "ज़्यादा बराबर हिस्से होने पर हर टुकड़ा छोटा होता है—आइए भिन्न की तुलना आसानी से समझें।",
        "kn": "ಹೆಚ್ಚು ಸಮಾನ ಭಾಗಗಳಾದಂತೆ ಪ್ರತಿಯೊಂದು ತುಂಡು ಚಿಕ್ಕದಾಗುತ್ತದೆ—ಹಂತ ಹಂತವಾಗಿ ಭಿನ್ನರಾಶಿಗಳನ್ನು ಹೋಲಿಸೋಣ.",
    },
    "M3": {
        "en": "Let's keep the whole part and fraction part clear together.",
        "hi": "आइए पूरे भाग और भिन्न के भाग दोनों को साथ में स्पष्ट समझें।",
        "kn": "ಪೂರ್ಣ ಭಾಗ ಮತ್ತು ಭಿನ್ನರಾಶಿ ಭಾಗವನ್ನು ಒಟ್ಟಿಗೆ ಸ್ಪಷ್ಟವಾಗಿ ಅರ್ಥಮಾಡಿಕೊಳ್ಳೋಣ.",
    },
    "M4": {
        "en": "Equivalent fractions scale both top and bottom equally—let's practice one step at a time.",
        "hi": "समतुल्य भिन्न में ऊपर और नीचे दोनों को बराबर संख्या से गुणा करते हैं—आइए एक कदम आगे बढ़ें।",
        "kn": "ಸಮಾನ ಭಿನ್ನರಾಶಿಯಲ್ಲಿ ಅಂಶ ಮತ್ತು ಛೇದ ಎರಡನ್ನೂ ಒಂದೇ ಸಂಖ್ಯೆಯಿಂದ ಗುಣಿಸಲಾಗುತ್ತದೆ—ಒಂದೊಂದೇ ಹಂತ ಅಭ್ಯಾಸ ಮಾಡೋಣ.",
    },
    "M5": {
        "en": "Your idea was right and a small slip crept in. Try again with a step checklist.",
        "hi": "आपका तरीका सही था और छोटी गणना की चूक हुई। चरण-दर-चरण जांच के साथ फिर प्रयास करें।",
        "kn": "ನಿಮ್ಮ ವಿಧಾನ ಸರಿಯಾಗಿತ್ತು, ಸಣ್ಣ ಲೆಕ್ಕಾಚಾರದ ತಪ್ಪು ಆಗಿದೆ. ಹಂತ ಹಂತವಾಗಿ ಪರಿಶೀಲಿಸಿ ಮತ್ತೊಮ್ಮೆ ಪ್ರಯತ್ನಿಸಿ.",
    },
}


GENERAL_WHY_MESSAGES = {
    "M1": {
        "en": "Let's revisit this core concept from the reading with a focused check.",
        "hi": "आइए पाठ की इस मुख्य अवधारणा को एक सरल प्रश्न से फिर समझें।",
        "kn": "ಪಠ್ಯದ ಈ ಮುಖ್ಯ ಪರಿಕಲ್ಪನೆಯನ್ನು ಮತ್ತೊಂದು ಸರಳ ಪ್ರಶ್ನೆಯ ಮೂಲಕ ಪುನಃ ಪರಿಶೀಲಿಸೋಣ.",
    },
    "M2": {
        "en": "Let's compare the key details in the text step by step.",
        "hi": "आइए पाठ के मुख्य तथ्यों की तुलना चरण-दर-चरण करें।",
        "kn": "ಪಠ್ಯದ ಪ್ರಮುಖ ವಿವರಗಳನ್ನು ಹಂತ ಹಂತವಾಗಿ ಹೋಲಿಸಿ ನೋಡೋಣ.",
    },
    "M3": {
        "en": "Let's review the full idea carefully without skipping details.",
        "hi": "आइए बिना कोई विवरण छोड़े पूरी बात ध्यान से समझें।",
        "kn": "ಯಾವುದೇ ವಿವರವನ್ನು ಬಿಡದೆ ಪೂರ್ಣ ವಿಷಯವನ್ನು ಎಚ್ಚರಿಕೆಯಿಂದ ಪರಿಶೀಲಿಸೋಣ.",
    },
    "M4": {
        "en": "Let's practice applying this concept one step at a time.",
        "hi": "आइए इस अवधारणा को एक-एक कदम करके अभ्यास करें।",
        "kn": "ಈ ಪರಿಕಲ್ಪನೆಯನ್ನು ಒಂದೊಂದೇ ಹಂತದಲ್ಲಿ ಅನ್ವಯಿಸಿ ಅಭ್ಯಾಸ ಮಾಡೋಣ.",
    },
    "M5": {
        "en": "Close! Let's double-check the detail carefully with another item.",
        "hi": "लगभग सही! आइए एक और प्रश्न से विवरण को ध्यान से जांचें।",
        "kn": "ಬಹಳ ಹತ್ತಿರದಲ್ಲಿದ್ದೀರಿ! ಇನ್ನೊಂದು ಪ್ರಶ್ನೆಯೊಂದಿಗೆ ವಿವರವನ್ನು ಮತ್ತೊಮ್ಮೆ ಪರಿಶೀಲಿಸೋಣ.",
    },
}


def evaluate_answer(question_row: dict, chosen_index: int) -> dict:
    options = json.loads(question_row["options_json"])
    selected = options[chosen_index]
    is_correct = chosen_index == question_row["correct_index"]

    if is_correct:
        return {
            "correct": True,
            "misconception_id": None,
            "error_type": "NONE",
            "rationale": "Answered accurately.",
        }

    return {
        "correct": False,
        "misconception_id": selected.get("misconception_id") or "M5",
        "error_type": selected.get("error_type") or "CONCEPT_GAP",
        "rationale": f"Selected '{selected.get('label')}' -> mapped to {selected.get('misconception_id')}.",
    }


def format_localized_question(q, language: str) -> dict:
    """Formats a question row cleanly into 'en', 'hi', or 'kn' prompt + options."""
    keys = q.keys() if hasattr(q, "keys") else ()
    raw_opts = [opt["label"] for opt in json.loads(q["options_json"])]
    prompt = q["text_en"]
    options = raw_opts

    if language == "hi":
        if "text_hi" in keys and q["text_hi"]:
            prompt = q["text_hi"]
        if "options_hi_json" in keys and q["options_hi_json"]:
            try:
                hi_opts = json.loads(q["options_hi_json"])
                if isinstance(hi_opts, list) and len(hi_opts) == len(raw_opts):
                    options = [str(x) for x in hi_opts]
            except Exception:
                pass
    elif language == "kn":
        if "text_kn" in keys and q["text_kn"]:
            prompt = q["text_kn"]
        if "options_kn_json" in keys and q["options_kn_json"]:
            try:
                kn_opts = json.loads(q["options_kn_json"])
                if isinstance(kn_opts, list) and len(kn_opts) == len(raw_opts):
                    options = [str(x) for x in kn_opts]
            except Exception:
                pass

    return {
        "id": q["id"],
        "concept_id": q["concept_id"],
        "tier": q["tier"],
        "prompt": prompt,
        "options": options,
    }


def compute_weighted_score(session_id: int) -> float:
    conn = get_conn()
    cur = conn.cursor()
    rows = cur.execute(
        """
        SELECT r.correct, q.weight
        FROM responses r
        JOIN questions q ON r.question_id = q.id
        WHERE r.session_id = ? AND r.is_adaptive = 0
        """,
        (session_id,),
    ).fetchall()
    if not rows:
        rows = cur.execute(
            """
            SELECT r.correct, q.weight
            FROM responses r
            JOIN questions q ON r.question_id = q.id
            WHERE r.session_id = ?
            """,
            (session_id,),
        ).fetchall()
    conn.close()

    total_weight = sum(int(r["weight"]) for r in rows)
    if total_weight == 0:
        return 0.0
    earned = sum(int(r["weight"]) for r in rows if int(r["correct"]) == 1)
    return round((earned / total_weight) * 100.0, 1)


def select_next_item(
    score: float,
    misconception_id: str | None,
    error_type: str,
    hints_used: int,
    language: str,
    syllabus_file: str = "default_fractions",
    exclude_question_ids: list[int] | None = None,
) -> dict:
    lang = language if language in ("en", "hi", "kn") else "en"
    msg_bank = WHY_MESSAGES if syllabus_file == "default_fractions" else GENERAL_WHY_MESSAGES

    if error_type == "CALCULATION_SLIP":
        tier = "Medium"
        why = msg_bank["M5"][lang]
        rule = "RULE_CALCULATION_SLIP_CHECKLIST"
    elif misconception_id and misconception_id in msg_bank and score < 80:
        tier = "Easy" if score < 60 else "Medium"
        why = msg_bank[misconception_id][lang]
        rule = f"RULE_MISCONCEPTION_{misconception_id}"
    elif score < 60:
        tier = "Easy"
        why = {
            "en": "Let's take a smaller step first.",
            "hi": "आइए पहले एक छोटा और आसान कदम लें।",
            "kn": "ಮೊದಲು ಒಂದು ಚಿಕ್ಕ ಮತ್ತು ಸುಲಭ ಹಂತವನ್ನು ತೆಗೆದುಕೊಳ್ಳೋಣ.",
        }[lang]
        rule = "RULE_SCORE_LT_60"
    elif score < 80:
        tier = "Medium"
        why = {
            "en": "Almost there. One more like this.",
            "hi": "लगभग तैयार हैं। एक और ऐसा ही प्रश्न करें।",
            "kn": "ಬಹುತೇಕ ಸಿದ್ಧರಾಗಿದ್ದೀರಿ. ಇದೇ ರೀತಿಯ ಇನ್ನೊಂದು ಪ್ರಶ್ನೆ ಪ್ರಯತ್ನಿಸಿ.",
        }[lang]
        rule = "RULE_SCORE_60_TO_79"
    else:
        tier = "Hard"
        why = {
            "en": "You've got this. Let's try a deeper check.",
            "hi": "बहुत बढ़िया! आइए अब एक थोड़ा कठिन प्रश्न हल करें।",
            "kn": "ಅದ್ಭುತ! ಈಗ ಸ್ವಲ್ಪ ಆಳವಾದ ಪ್ರಶ್ನೆಯನ್ನು ಪ್ರಯತ್ನಿಸೋಣ.",
        }[lang]
        rule = "RULE_SCORE_GTE_80"

    conn = get_conn()
    cur = conn.cursor()
    excluded = [int(qid) for qid in (exclude_question_ids or [])]
    q = None

    if excluded:
        placeholders = ",".join("?" for _ in excluded)
        q = cur.execute(
            f"SELECT id, concept_id, tier, text_en, text_hi, text_kn, options_json, options_hi_json, options_kn_json FROM questions "
            f"WHERE syllabus_file = ? AND tier = ? AND id NOT IN ({placeholders}) ORDER BY id ASC LIMIT 1",
            (syllabus_file, tier, *excluded),
        ).fetchone()
        if not q:
            q = cur.execute(
                f"SELECT id, concept_id, tier, text_en, text_hi, text_kn, options_json, options_hi_json, options_kn_json FROM questions "
                f"WHERE syllabus_file = ? AND id NOT IN ({placeholders}) ORDER BY id ASC LIMIT 1",
                (syllabus_file, *excluded),
            ).fetchone()

    if not q:
        q = cur.execute(
            "SELECT id, concept_id, tier, text_en, text_hi, text_kn, options_json, options_hi_json, options_kn_json FROM questions "
            "WHERE syllabus_file = ? AND tier = ? ORDER BY id ASC LIMIT 1",
            (syllabus_file, tier),
        ).fetchone()
    if not q:
        q = cur.execute(
            "SELECT id, concept_id, tier, text_en, text_hi, text_kn, options_json, options_hi_json, options_kn_json FROM questions "
            "WHERE syllabus_file = ? ORDER BY id ASC LIMIT 1",
            (syllabus_file,),
        ).fetchone()
    if not q and syllabus_file == "default_fractions":
        q = cur.execute(
            "SELECT id, concept_id, tier, text_en, text_hi, text_kn, options_json, options_hi_json, options_kn_json FROM questions ORDER BY id ASC LIMIT 1"
        ).fetchone()
    conn.close()

    if not q:
        raise ValueError(f"No questions found for syllabus '{syllabus_file}'.")

    return {
        "rule": rule,
        "tier": tier,
        "why_this_question": why,
        "hints_remaining": max(0, 3 - hints_used),
        "question": format_localized_question(q, lang),
    }