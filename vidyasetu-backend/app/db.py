import json
import sqlite3
from pathlib import Path
from typing import Optional

DB_PATH = Path("data/vidyaloop.db")
SYLLABUS_DIR = Path("data/syllabus")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    SYLLABUS_DIR.mkdir(parents=True, exist_ok=True)

    conn = get_conn()
    cur = conn.cursor()

    cur.executescript("""
        CREATE TABLE IF NOT EXISTS students (
            id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            avatar TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'en'
        );

        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phase TEXT NOT NULL,
            concept_id TEXT NOT NULL,
            tier TEXT NOT NULL,
            weight INTEGER NOT NULL DEFAULT 1,
            text_en TEXT NOT NULL,
            text_hi TEXT NOT NULL,
            options_json TEXT NOT NULL,
            correct_index INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            concept_id TEXT NOT NULL,
            misconception_tag TEXT NOT NULL,
            text_en TEXT NOT NULL,
            text_hi TEXT NOT NULL,
            source_label TEXT NOT NULL,
            page INTEGER NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            phase TEXT NOT NULL,
            language TEXT NOT NULL,
            score REAL,
            started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            question_id INTEGER NOT NULL,
            chosen_option INTEGER NOT NULL,
            correct INTEGER NOT NULL,
            misconception_id TEXT,
            error_type TEXT NOT NULL,
            hints_used INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            step TEXT NOT NULL,
            rule_or_model TEXT NOT NULL,
            input_summary TEXT NOT NULL,
            output_summary TEXT NOT NULL,
            route TEXT NOT NULL,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS explanations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            misconception_id TEXT NOT NULL,
            language TEXT NOT NULL,
            text TEXT NOT NULL,
            citation TEXT NOT NULL,
            chunk_id INTEGER,
            status TEXT NOT NULL DEFAULT 'draft',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS worksheets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            items_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            teacher_note TEXT DEFAULT '',
            approved_at TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            active_topic TEXT NOT NULL,
            languages_json TEXT NOT NULL,
            grounding_source TEXT NOT NULL
        );
    """)

    if cur.execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO settings (id, active_topic, languages_json, grounding_source) VALUES (1, ?, ?, ?)",
            (
                "Class 6 Mathematics - Fractions",
                json.dumps(["en", "hi"]),
                "NCERT Class 6 Mathematics, Chapter: Fractions",
            ),
        )

    if cur.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
        seed_students = [
            ("asha", "Asha", "👧🏽", "hi"),
            ("rahul", "Rahul", "👦🏽", "en"),
            ("kavya", "Kavya", "👩🏽‍🎓", "hi"),
            ("rohan", "Rohan", "🧑🏽‍🎓", "en"),
        ]
        cur.executemany(
            "INSERT INTO students (id, display_name, avatar, language) VALUES (?, ?, ?, ?)",
            seed_students,
        )

    if cur.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 0:
        seed_chunks = [
            (
                "adding_fractions",
                "M1",
                "When adding fractions with the same denominator, combine the numerators while keeping the denominator unchanged. With different denominators, first express them with a common denominator representing equal parts.",
                "समान हर (denominator) वाली भिन्नों को जोड़ते समय अंश (numerator) जोड़ें और हर वैसा ही रखें। अलग हर होने पर पहले बराबर हिस्सों के लिए समान हर बनाएं।",
                "NCERT-aligned, Class 6, Fractions",
                142,
                1,
            ),
            (
                "comparing_fractions",
                "M2",
                "If a whole is divided into more equal parts, each single piece becomes smaller. Therefore, 1/8 of a roti is smaller than 1/4 of the same roti.",
                "जब किसी एक चीज़ को ज़्यादा बराबर हिस्सों में बाँटा जाता है, तो हर हिस्सा छोटा होता है। इसलिए एक ही रोटी का 1/8 हिस्सा 1/4 हिस्से से छोटा होता है।",
                "NCERT-aligned, Class 6, Fractions",
                138,
                1,
            ),
            (
                "mixed_numbers",
                "M3",
                "A mixed fraction like 2 1/2 has two parts: 2 whole units plus an additional 1/2 unit. Do not drop the whole number part when reading or placing it.",
                "मिश्रित भिन्न जैसे 2 1/2 में दो भाग होते हैं: 2 पूरे हिस्से और साथ में 1/2 हिस्सा। पढ़ते या संख्या रेखा पर रखते समय पूरे भाग को न छोड़ें।",
                "NCERT-aligned, Class 6, Fractions",
                146,
                1,
            ),
            (
                "equivalent_fractions",
                "M4",
                "To find an equivalent fraction, multiply or divide both the numerator and the denominator by the same non-zero number so the value stays equal.",
                "समतुल्य भिन्न (equivalent fraction) बनाने के लिए अंश और हर दोनों को एक ही शून्य-भिन्न संख्या से गुणा या भाग करें ताकि मान समान रहे।",
                "NCERT-aligned, Class 6, Fractions",
                135,
                1,
            ),
            (
                "arithmetic_check",
                "M5",
                "Check each arithmetic step carefully on a scratch line before writing the final fraction or simplifying.",
                "अंतिम भिन्न लिखने या सरल करने से पहले प्रत्येक अंकगणितीय चरण को ध्यान से जांचें।",
                "NCERT-aligned, Class 6, Fractions",
                144,
                1,
            ),
        ]
        cur.executemany(
            """
            INSERT INTO chunks (concept_id, misconception_tag, text_en, text_hi, source_label, page, enabled)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            seed_chunks,
        )

    if cur.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 0:
        seed_questions = [
            (
                "pre",
                "adding_fractions",
                "Easy",
                1,
                "What is 1/2 + 1/3?",
                "1/2 + 1/3 कितना होगा?",
                json.dumps([
                    {"label": "2/5", "misconception_id": "M1", "error_type": "CONCEPT_GAP"},
                    {"label": "5/6", "misconception_id": None, "error_type": "NONE"},
                    {"label": "1/6", "misconception_id": "M5", "error_type": "CALCULATION_SLIP"},
                    {"label": "2/6", "misconception_id": "M4", "error_type": "CONCEPT_GAP"},
                ]),
                1,
            ),
            (
                "pre",
                "comparing_fractions",
                "Easy",
                1,
                "A roti is cut into 4 equal pieces or 8 equal pieces. Which piece is larger?",
                "एक रोटी को 4 बराबर टुकड़ों या 8 बराबर टुकड़ों में काटा गया है। कौन-सा टुकड़ा बड़ा है?",
                json.dumps([
                    {"label": "1/8 is larger because 8 > 4", "misconception_id": "M2", "error_type": "CONCEPT_GAP"},
                    {"label": "1/4 is larger", "misconception_id": None, "error_type": "NONE"},
                    {"label": "Both are equal", "misconception_id": "M4", "error_type": "CONCEPT_GAP"},
                    {"label": "Cannot compare", "misconception_id": "M5", "error_type": "CALCULATION_SLIP"},
                ]),
                1,
            ),
            (
                "pre",
                "mixed_numbers",
                "Medium",
                2,
                "How many whole rotis are in 2 1/2 rotis?",
                "2 1/2 रोटियों में कितनी पूरी रोटियाँ हैं?",
                json.dumps([
                    {"label": "1/2 roti only", "misconception_id": "M3", "error_type": "CONCEPT_GAP"},
                    {"label": "2 whole rotis", "misconception_id": None, "error_type": "NONE"},
                    {"label": "3 whole rotis", "misconception_id": "M5", "error_type": "CALCULATION_SLIP"},
                    {"label": "1 whole roti", "misconception_id": "M3", "error_type": "CONCEPT_GAP"},
                ]),
                1,
            ),
            (
                "post",
                "adding_fractions",
                "Medium",
                2,
                "What is 1/4 + 2/4?",
                "1/4 + 2/4 कितना होगा?",
                json.dumps([
                    {"label": "3/8", "misconception_id": "M1", "error_type": "CONCEPT_GAP"},
                    {"label": "3/4", "misconception_id": None, "error_type": "NONE"},
                    {"label": "1/2", "misconception_id": "M4", "error_type": "CONCEPT_GAP"},
                    {"label": "2/4", "misconception_id": "M5", "error_type": "CALCULATION_SLIP"},
                ]),
                1,
            ),
            (
                "post",
                "comparing_fractions",
                "Medium",
                2,
                "Which fraction is greater: 1/3 or 1/6?",
                "कौन-सी भिन्न बड़ी है: 1/3 या 1/6?",
                json.dumps([
                    {"label": "1/6", "misconception_id": "M2", "error_type": "CONCEPT_GAP"},
                    {"label": "1/3", "misconception_id": None, "error_type": "NONE"},
                    {"label": "Both are equal", "misconception_id": "M4", "error_type": "CONCEPT_GAP"},
                    {"label": "1/9", "misconception_id": "M5", "error_type": "CALCULATION_SLIP"},
                ]),
                1,
            ),
            (
                "post",
                "mixed_numbers",
                "Hard",
                3,
                "Rohan has 3 1/2 laddoos and gives away 1/2 laddoo. How many laddoos remain?",
                "रोहन के पास 3 1/2 लड्डू हैं और वह 1/2 लड्डू दे देता है। कितने लड्डू बचेंगे?",
                json.dumps([
                    {"label": "1/2 laddoo", "misconception_id": "M3", "error_type": "CONCEPT_GAP"},
                    {"label": "3 laddoos", "misconception_id": None, "error_type": "NONE"},
                    {"label": "4 laddoos", "misconception_id": "M1", "error_type": "CONCEPT_GAP"},
                    {"label": "2 laddoos", "misconception_id": "M5", "error_type": "CALCULATION_SLIP"},
                ]),
                1,
            ),
        ]
        cur.executemany(
            """
            INSERT INTO questions (phase, concept_id, tier, weight, text_en, text_hi, options_json, correct_index)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            seed_questions,
        )

    conn.commit()
    conn.close()


def ingest_teacher_txt(filename: str, content: str, topic: Optional[str] = None) -> int:
    saved_path = SYLLABUS_DIR / filename
    saved_path.write_text(content, encoding="utf-8")

    paragraphs = [p.strip() for p in content.split("\n\n") if len(p.strip()) >= 20]
    if not paragraphs:
        paragraphs = [line.strip() for line in content.splitlines() if len(line.strip()) >= 20]
    if not paragraphs and content.strip():
        paragraphs = [content.strip()]

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("UPDATE chunks SET enabled = 0")

    inserted = 0
    for idx, para in enumerate(paragraphs[:20], start=1):
        cur.execute(
            """
            INSERT INTO chunks (concept_id, misconception_tag, text_en, text_hi, source_label, page, enabled)
            VALUES (?, ?, ?, ?, ?, ?, 1)
            """,
            (
                "uploaded_syllabus",
                "M1",
                para[:1200],
                para[:1200],
                f"Uploaded TXT: {filename}",
                idx,
            ),
        )
        inserted += 1

    if topic:
        cur.execute("UPDATE settings SET active_topic = ?, grounding_source = ? WHERE id = 1", (topic, filename))
    else:
        cur.execute("UPDATE settings SET grounding_source = ? WHERE id = 1", (filename,))

    conn.commit()
    conn.close()
    return inserted


def log_decision(
    student_id: str,
    step: str,
    rule_or_model: str,
    input_summary: str,
    output_summary: str,
    route: str,
    latency_ms: int = 0,
) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO decisions (student_id, step, rule_or_model, input_summary, output_summary, route, latency_ms)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (student_id, step, rule_or_model, input_summary[:300], output_summary[:300], route, latency_ms),
    )
    conn.commit()
    conn.close()