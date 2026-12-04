import json
import sqlite3
from pathlib import Path
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "vidyaloop.db"
SYLLABUS_DIR = BASE_DIR / "data" / "syllabus"
DEFAULT_SYLLABUS = "default_fractions"
MISC_TAGS = ["M1", "M2", "M3", "M4"]


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(cur: sqlite3.Cursor, table: str, column: str, definition: str) -> None:
    cols = {row["name"] for row in cur.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _split_paragraphs(content: str) -> list[str]:
    paragraphs = [p.strip() for p in content.split("\n\n") if len(p.strip()) >= 20]
    if not paragraphs:
        paragraphs = [line.strip() for line in content.splitlines() if len(line.strip()) >= 20]
    if not paragraphs and content.strip():
        paragraphs = [content.strip()]
    return paragraphs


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

        CREATE TABLE IF NOT EXISTS syllabus_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT UNIQUE NOT NULL,
            topic TEXT NOT NULL,
            chunk_count INTEGER NOT NULL DEFAULT 0,
            question_count INTEGER NOT NULL DEFAULT 0,
            route TEXT NOT NULL DEFAULT 'seed',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            syllabus_file TEXT NOT NULL DEFAULT 'default_fractions',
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
            syllabus_file TEXT NOT NULL DEFAULT 'default_fractions',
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
            syllabus_file TEXT NOT NULL DEFAULT 'default_fractions',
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
            is_adaptive INTEGER NOT NULL DEFAULT 0,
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
            visual_spec_json TEXT,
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

    # Safe migrations for pre-existing vidyaloop.db files
    _ensure_column(cur, "questions", "syllabus_file", "TEXT NOT NULL DEFAULT 'default_fractions'")
    _ensure_column(cur, "chunks", "syllabus_file", "TEXT NOT NULL DEFAULT 'default_fractions'")
    _ensure_column(cur, "sessions", "syllabus_file", "TEXT NOT NULL DEFAULT 'default_fractions'")
    _ensure_column(cur, "responses", "is_adaptive", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "explanations", "visual_spec_json", "TEXT")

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

    # Keep built-in default_fractions chunks active and registered
    cur.execute("UPDATE chunks SET enabled = 1 WHERE syllabus_file = ?", (DEFAULT_SYLLABUS,))
    default_chunks = cur.execute(
        "SELECT COUNT(*) FROM chunks WHERE syllabus_file = ?", (DEFAULT_SYLLABUS,)
    ).fetchone()[0]
    default_qs = cur.execute(
        "SELECT COUNT(*) FROM questions WHERE syllabus_file = ?", (DEFAULT_SYLLABUS,)
    ).fetchone()[0]
    cur.execute(
        """
        INSERT OR IGNORE INTO syllabus_files (filename, topic, chunk_count, question_count, route)
        VALUES (?, ?, ?, ?, 'seed')
        """,
        (DEFAULT_SYLLABUS, "Class 6 Mathematics - Fractions (Built-in)", default_chunks, default_qs),
    )

    # Register any pre-existing .txt files in SYLLABUS_DIR so students/teachers can see them
    for txt_path in sorted(SYLLABUS_DIR.glob("*.txt")):
        fname = txt_path.name
        exists = cur.execute("SELECT id FROM syllabus_files WHERE filename = ?", (fname,)).fetchone()
        if not exists:
            try:
                content = txt_path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                content = txt_path.read_text(encoding="latin-1")
            if content.strip():
                c_count = _index_chunks_for_file(cur, fname, content)
                first_line = next((ln.strip() for ln in content.splitlines() if ln.strip()), fname)
                inferred_topic = first_line[:80] if len(first_line) <= 80 else fname
                cur.execute(
                    """
                    INSERT INTO syllabus_files (filename, topic, chunk_count, question_count, route)
                    VALUES (?, ?, ?, 0, 'pending_gen')
                    """,
                    (fname, inferred_topic, c_count),
                )

    conn.commit()
    conn.close()


def _index_chunks_for_file(cur: sqlite3.Cursor, safe_name: str, content: str) -> int:
    cur.execute("DELETE FROM chunks WHERE syllabus_file = ?", (safe_name,))
    paragraphs = _split_paragraphs(content)
    inserted = 0
    for idx, para in enumerate(paragraphs[:20], start=1):
        misc_tag = MISC_TAGS[(idx - 1) % len(MISC_TAGS)]
        cur.execute(
            """
            INSERT INTO chunks (syllabus_file, concept_id, misconception_tag, text_en, text_hi, source_label, page, enabled)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                safe_name,
                "uploaded_syllabus",
                misc_tag,
                para[:1200],
                para[:1200],
                f"Uploaded TXT: {safe_name}",
                idx,
            ),
        )
        inserted += 1
    return inserted


def _save_questions_for_file(cur: sqlite3.Cursor, safe_name: str, generated: list[dict]) -> int:
    cur.execute("DELETE FROM questions WHERE syllabus_file = ?", (safe_name,))
    for q in generated:
        cur.execute(
            """
            INSERT INTO questions (syllabus_file, phase, concept_id, tier, weight, text_en, text_hi, options_json, correct_index)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                safe_name,
                q["phase"],
                q["concept_id"],
                q["tier"],
                q["weight"],
                q["text_en"],
                q["text_hi"],
                q["options_json"],
                q["correct_index"],
            ),
        )
    return len(generated)


def ingest_teacher_txt(filename: str, content: str, topic: Optional[str] = None) -> dict:
    from app.question_gen import generate_questions_from_text

    safe_name = Path(filename).name
    saved_path = SYLLABUS_DIR / safe_name
    saved_path.write_text(content, encoding="utf-8")

    first_line = next((ln.strip() for ln in content.splitlines() if ln.strip()), safe_name)
    effective_topic = (topic or "").strip() or (first_line[:80] if len(first_line) <= 80 else safe_name)

    generated_qs, route, latency_ms = generate_questions_from_text(safe_name, effective_topic, content)

    conn = get_conn()
    cur = conn.cursor()
    chunk_count = _index_chunks_for_file(cur, safe_name, content)
    question_count = _save_questions_for_file(cur, safe_name, generated_qs)

    cur.execute(
        """
        INSERT INTO syllabus_files (filename, topic, chunk_count, question_count, route, created_at)
        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(filename) DO UPDATE SET
            topic = excluded.topic,
            chunk_count = excluded.chunk_count,
            question_count = excluded.question_count,
            route = excluded.route,
            created_at = CURRENT_TIMESTAMP
        """,
        (safe_name, effective_topic, chunk_count, question_count, route),
    )
    cur.execute("UPDATE settings SET active_topic = ?, grounding_source = ? WHERE id = 1", (effective_topic, safe_name))

    conn.commit()
    conn.close()
    return {
        "filename": safe_name,
        "topic": effective_topic,
        "chunks_created": chunk_count,
        "questions_created": question_count,
        "route": route,
        "latency_ms": latency_ms,
    }


def ensure_syllabus_questions(filename: str) -> dict:
    from app.question_gen import generate_questions_from_text

    safe_name = Path(filename).name if filename != DEFAULT_SYLLABUS else DEFAULT_SYLLABUS
    conn = get_conn()
    cur = conn.cursor()
    q_count = cur.execute(
        "SELECT COUNT(*) FROM questions WHERE syllabus_file = ?", (safe_name,)
    ).fetchone()[0]
    if q_count > 0:
        conn.close()
        return {"question_count": q_count, "generated": False, "route": "existing", "latency_ms": 0}

    row = cur.execute("SELECT topic FROM syllabus_files WHERE filename = ?", (safe_name,)).fetchone()
    conn.close()

    txt_path = SYLLABUS_DIR / safe_name
    if not txt_path.exists():
        raise FileNotFoundError(f"Syllabus file '{safe_name}' not found.")

    try:
        content = txt_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        content = txt_path.read_text(encoding="latin-1")

    topic = row["topic"] if row else safe_name
    generated_qs, route, latency_ms = generate_questions_from_text(safe_name, topic, content)

    conn = get_conn()
    cur = conn.cursor()
    chunk_count = cur.execute(
        "SELECT COUNT(*) FROM chunks WHERE syllabus_file = ? AND enabled = 1", (safe_name,)
    ).fetchone()[0]
    if chunk_count == 0:
        chunk_count = _index_chunks_for_file(cur, safe_name, content)
    question_count = _save_questions_for_file(cur, safe_name, generated_qs)
    cur.execute(
        """
        INSERT INTO syllabus_files (filename, topic, chunk_count, question_count, route)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(filename) DO UPDATE SET
            chunk_count = excluded.chunk_count,
            question_count = excluded.question_count,
            route = excluded.route
        """,
        (safe_name, topic, chunk_count, question_count, route),
    )
    conn.commit()
    conn.close()
    return {
        "question_count": question_count,
        "generated": True,
        "route": route,
        "latency_ms": latency_ms,
    }


def list_syllabus_files() -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        """
        SELECT id, filename, topic, chunk_count, question_count, route, created_at
        FROM syllabus_files
        ORDER BY CASE WHEN filename = ? THEN 1 ELSE 0 END ASC, id DESC
        """,
        (DEFAULT_SYLLABUS,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]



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