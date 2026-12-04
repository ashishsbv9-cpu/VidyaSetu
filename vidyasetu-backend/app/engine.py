import json
from app.db import get_conn

WHY_MESSAGES = {
    "M1": {
        "en": "You added the denominators directly, so we're starting with an equal-parts visual check.",
        "hi": "आपने हर (denominator) को सीधे जोड़ दिया, इसलिए हम बराबर हिस्सों के आसान उदाहरण से शुरू कर रहे हैं।",
    },
    "M2": {
        "en": "More equal pieces make each piece smaller—let's compare fraction sizes step by step.",
        "hi": "ज़्यादा बराबर हिस्से होने पर हर टुकड़ा छोटा होता है—आइए भिन्न की तुलना आसानी से समझें।",
    },
    "M3": {
        "en": "Let's keep the whole part and fraction part clear together.",
        "hi": "आइए पूरे भाग और भिन्न के भाग दोनों को साथ में स्पष्ट समझें।",
    },
    "M4": {
        "en": "Equivalent fractions scale both top and bottom equally—let's practice one step at a time.",
        "hi": "समतुल्य भिन्न में ऊपर और नीचे दोनों को बराबर संख्या से गुणा करते हैं—आइए एक कदम आगे बढ़ें।",
    },
    "M5": {
        "en": "Your idea was right and a small slip crept in. Try again with a step checklist.",
        "hi": "आपका तरीका सही था और छोटी गणना की चूक हुई। चरण-दर-चरण जांच के साथ फिर प्रयास करें।",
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


def compute_weighted_score(session_id: int) -> float:
    conn = get_conn()
    cur = conn.cursor()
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
) -> dict:
    conn = get_conn()
    cur = conn.cursor()

    if error_type == "CALCULATION_SLIP":
        tier = "Medium"
        why = WHY_MESSAGES["M5"][language]
        rule = "RULE_CALCULATION_SLIP_CHECKLIST"
    elif misconception_id and misconception_id in WHY_MESSAGES and score < 80:
        tier = "Easy" if score < 60 else "Medium"
        why = WHY_MESSAGES[misconception_id][language]
        rule = f"RULE_MISCONCEPTION_{misconception_id}"
    elif score < 60:
        tier = "Easy"
        why = (
            "Let's take a smaller step first."
            if language == "en"
            else "आइए पहले एक छोटा और आसान कदम लें।"
        )
        rule = "RULE_SCORE_LT_60"
    elif score < 80:
        tier = "Medium"
        why = (
            "Almost there. One more like this."
            if language == "en"
            else "लगभग तैयार हैं। एक और ऐसा ही प्रश्न करें।"
        )
        rule = "RULE_SCORE_60_TO_79"
    else:
        tier = "Hard"
        why = (
            "You've got this. Let's try a real-life problem."
            if language == "en"
            else "बहुत बढ़िया! आइए अब एक व्यावहारिक प्रश्न हल करें।"
        )
        rule = "RULE_SCORE_GTE_80"

    q = cur.execute(
        "SELECT id, concept_id, tier, text_en, text_hi, options_json FROM questions WHERE tier = ? ORDER BY id ASC LIMIT 1",
        (tier,),
    ).fetchone()
    if not q:
        q = cur.execute("SELECT id, concept_id, tier, text_en, text_hi, options_json FROM questions ORDER BY id ASC LIMIT 1").fetchone()
    conn.close()

    return {
        "rule": rule,
        "tier": tier,
        "why_this_question": why,
        "hints_remaining": max(0, 3 - hints_used),
        "question": {
            "id": q["id"],
            "concept_id": q["concept_id"],
            "tier": q["tier"],
            "prompt": q["text_hi"] if language == "hi" else q["text_en"],
            "options": [opt["label"] for opt in json.loads(q["options_json"])],
        },
    }