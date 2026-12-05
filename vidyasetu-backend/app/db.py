import io
import json
import sqlite3
import uuid
from datetime import datetime, timezone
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


def extract_pdf_text(raw_bytes: bytes) -> tuple[str, list[tuple[int, str]]]:
    """Extracts readable text and (page_number, page_text) pairs from a PDF offline via pypdf."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(raw_bytes))
    if getattr(reader, "is_encrypted", False):
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ValueError("PDF is password-protected/encrypted. Please upload an unlocked PDF.") from exc

    page_chunks: list[tuple[int, str]] = []
    for page_num, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        if txt:
            page_chunks.append((page_num, txt))

    combined = "\n\n".join(txt for _, txt in page_chunks).strip()
    if not combined:
        raise ValueError(
            "Could not extract readable text from this PDF (it may contain scanned images only). "
            "Please upload a text-based PDF or .txt file."
        )
    return combined, page_chunks


def read_syllabus_file_text(file_path: Path) -> str:
    """Reads text from a stored .pdf or .txt syllabus file cleanly."""
    if file_path.suffix.lower() == ".pdf":
        combined, _ = extract_pdf_text(file_path.read_bytes())
        return combined
    try:
        return file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return file_path.read_text(encoding="latin-1")


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    SYLLABUS_DIR.mkdir(parents=True, exist_ok=True)

    conn = get_conn()
    cur = conn.cursor()

    cur.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('student', 'teacher')),
            display_name TEXT NOT NULL,
            avatar TEXT NOT NULL DEFAULT '🎓',
            language TEXT NOT NULL DEFAULT 'en',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS students (
            id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            avatar TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'en',
            email TEXT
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
            text_kn TEXT,
            options_json TEXT NOT NULL,
            options_hi_json TEXT,
            options_kn_json TEXT,
            correct_index INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            syllabus_file TEXT NOT NULL DEFAULT 'default_fractions',
            concept_id TEXT NOT NULL,
            misconception_tag TEXT NOT NULL,
            text_en TEXT NOT NULL,
            text_hi TEXT NOT NULL,
            text_kn TEXT,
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
    _ensure_column(cur, "students", "email", "TEXT")
    _ensure_column(cur, "questions", "syllabus_file", "TEXT NOT NULL DEFAULT 'default_fractions'")
    _ensure_column(cur, "questions", "text_kn", "TEXT")
    _ensure_column(cur, "questions", "options_hi_json", "TEXT")
    _ensure_column(cur, "questions", "options_kn_json", "TEXT")
    _ensure_column(cur, "chunks", "syllabus_file", "TEXT NOT NULL DEFAULT 'default_fractions'")
    _ensure_column(cur, "chunks", "text_kn", "TEXT")
    _ensure_column(cur, "sessions", "syllabus_file", "TEXT NOT NULL DEFAULT 'default_fractions'")
    _ensure_column(cur, "responses", "is_adaptive", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "explanations", "visual_spec_json", "TEXT")

    # Remove legacy hardcoded demo students that have no registered account email
    cur.execute("DELETE FROM students WHERE email IS NULL OR TRIM(email) = ''")

    if cur.execute("SELECT COUNT(*) FROM settings").fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO settings (id, active_topic, languages_json, grounding_source) VALUES (1, ?, ?, ?)",
            (
                "Class 6 Mathematics - Fractions",
                json.dumps(["en", "hi"]),
                "NCERT Class 6 Mathematics, Chapter: Fractions",
            ),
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


def _index_chunks_for_file(
    cur: sqlite3.Cursor,
    safe_name: str,
    content: str,
    display_name: Optional[str] = None,
    page_chunks: Optional[list[tuple[int, str]]] = None,
) -> int:
    cur.execute("DELETE FROM chunks WHERE syllabus_file = ?", (safe_name,))
    label_name = display_name or safe_name
    is_pdf = label_name.lower().endswith(".pdf")
    source_prefix = "Uploaded PDF" if is_pdf else "Uploaded TXT"

    items: list[tuple[int, str]] = []
    if page_chunks:
        for page_num, page_text in page_chunks:
            paras = _split_paragraphs(page_text)
            if len(paras) == 1 and len(paras[0]) > 1200:
                text_block = paras[0]
                for offset in range(0, len(text_block), 1000):
                    part = text_block[offset : offset + 1000].strip()
                    if len(part) >= 20:
                        items.append((page_num, part))
            else:
                for p in paras:
                    items.append((page_num, p))
    else:
        for idx, para in enumerate(_split_paragraphs(content), start=1):
            items.append((idx, para))

    from app.question_gen import _BOILERPLATE_HINTS, is_boilerplate_block

    substantive_items = [
        (pg, para)
        for pg, para in items
        if not is_boilerplate_block(para)
        and not any(marker in para.lower() for marker in _BOILERPLATE_HINTS)
    ]
    if substantive_items:
        items = substantive_items

    max_chunks = 45
    if len(items) > max_chunks:
        step = len(items) / float(max_chunks)
        sampled = [items[min(len(items) - 1, int(i * step))] for i in range(max_chunks)]
    else:
        sampled = items

    inserted = 0
    for idx, (page_num, para) in enumerate(sampled, start=1):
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
                f"{source_prefix}: {label_name}",
                page_num,
            ),
        )
        inserted += 1
    return inserted


def _save_questions_for_file(cur: sqlite3.Cursor, safe_name: str, generated: list[dict]) -> int:
    cur.execute("DELETE FROM questions WHERE syllabus_file = ?", (safe_name,))
    for q in generated:
        cur.execute(
            """
            INSERT INTO questions (
                syllabus_file, phase, concept_id, tier, weight,
                text_en, text_hi, text_kn,
                options_json, options_hi_json, options_kn_json,
                correct_index
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                safe_name,
                q["phase"],
                q["concept_id"],
                q["tier"],
                q["weight"],
                q["text_en"],
                q["text_hi"],
                q.get("text_kn"),
                q["options_json"],
                q.get("options_hi_json"),
                q.get("options_kn_json"),
                q["correct_index"],
            ),
        )
    return len(generated)


def ingest_teacher_txt(
    filename: str,
    content: str,
    topic: Optional[str] = None,
    classroom_id: Optional[str] = None,
    uploaded_by: Optional[str] = None,
    raw_bytes: Optional[bytes] = None,
    page_chunks: Optional[list[tuple[int, str]]] = None,
    num_questions: int = 6,
) -> dict:
    from app.question_gen import generate_questions_from_text

    display_name = Path(filename).name
    clean_cls_id = (classroom_id or "").strip() or None
    storage_name = f"{clean_cls_id}__{display_name}" if clean_cls_id else display_name

    saved_path = SYLLABUS_DIR / storage_name
    if raw_bytes is not None and display_name.lower().endswith(".pdf"):
        saved_path.write_bytes(raw_bytes)
    else:
        saved_path.write_text(content, encoding="utf-8")

    first_line = next((ln.strip() for ln in content.splitlines() if ln.strip()), display_name)
    effective_topic = (topic or "").strip() or (first_line[:80] if len(first_line) <= 80 else display_name)

    generated_qs, route, latency_ms = generate_questions_from_text(
        display_name,
        effective_topic,
        content,
        num_questions=num_questions,
    )

    conn = get_conn()
    cur = conn.cursor()
    chunk_count = _index_chunks_for_file(
        cur,
        storage_name,
        content,
        display_name=display_name,
        page_chunks=page_chunks,
    )
    question_count = _save_questions_for_file(cur, storage_name, generated_qs)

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
        (storage_name, effective_topic, chunk_count, question_count, route),
    )

    if clean_cls_id:
        now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        cur.execute(
            """
            INSERT INTO classroom_files (id, classroom_id, syllabus_file, display_filename, topic, uploaded_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(classroom_id, syllabus_file) DO UPDATE SET
                display_filename = excluded.display_filename,
                topic = excluded.topic,
                uploaded_by = excluded.uploaded_by,
                created_at = excluded.created_at
            """,
            (
                f"cf_{uuid.uuid4().hex[:12]}",
                clean_cls_id,
                storage_name,
                display_name,
                effective_topic,
                uploaded_by,
                now_iso,
            ),
        )
    else:
        cur.execute("UPDATE settings SET active_topic = ?, grounding_source = ? WHERE id = 1", (effective_topic, storage_name))

    conn.commit()
    conn.close()
    return {
        "filename": storage_name,
        "display_filename": display_name,
        "classroom_id": clean_cls_id,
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

    content = read_syllabus_file_text(txt_path)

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


def list_file_chapters(syllabus_file: str) -> list[str]:
    """Returns detected chapters/sections for a stored syllabus file."""
    from app.question_gen import list_chapters_for_text

    safe_name = Path(syllabus_file).name if syllabus_file != DEFAULT_SYLLABUS else DEFAULT_SYLLABUS
    file_path = SYLLABUS_DIR / safe_name
    if not file_path.exists():
        return []
    try:
        content = read_syllabus_file_text(file_path)
        return list_chapters_for_text(content)
    except Exception:
        return []


def regenerate_questions_for_file(
    syllabus_file: str,
    num_questions: int = 6,
    topic: Optional[str] = None,
    chapter: Optional[str] = None,
) -> dict:
    """Re-indexes chunks (filtering boilerplate) and regenerates N concept questions for an existing file."""
    from app.question_gen import generate_questions_from_text

    safe_name = Path(syllabus_file).name if syllabus_file != DEFAULT_SYLLABUS else DEFAULT_SYLLABUS
    file_path = SYLLABUS_DIR / safe_name
    if not file_path.exists():
        raise FileNotFoundError(f"Syllabus file '{safe_name}' not found.")

    page_chunks = None
    if file_path.suffix.lower() == ".pdf":
        content, page_chunks = extract_pdf_text(file_path.read_bytes())
    else:
        content = read_syllabus_file_text(file_path)

    conn = get_conn()
    row = conn.execute("SELECT topic FROM syllabus_files WHERE filename = ?", (safe_name,)).fetchone()
    cf_row = conn.execute("SELECT display_filename FROM classroom_files WHERE syllabus_file = ?", (safe_name,)).fetchone()
    conn.close()

    display_name = cf_row["display_filename"] if cf_row and cf_row["display_filename"] else safe_name
    effective_topic = (topic or "").strip() or (row["topic"] if row else display_name)

    generated_qs, route, latency_ms = generate_questions_from_text(
        display_name,
        effective_topic,
        content,
        num_questions=num_questions,
        chapter_filter=chapter or "",
    )

    conn = get_conn()
    cur = conn.cursor()
    chunk_count = _index_chunks_for_file(
        cur,
        safe_name,
        content,
        display_name=display_name,
        page_chunks=page_chunks,
    )
    question_count = _save_questions_for_file(cur, safe_name, generated_qs)
    cur.execute(
        """
        UPDATE syllabus_files
        SET topic = ?, chunk_count = ?, question_count = ?, route = ?
        WHERE filename = ?
        """,
        (effective_topic, chunk_count, question_count, route, safe_name),
    )
    conn.commit()
    conn.close()
    return {
        "filename": safe_name,
        "display_filename": display_name,
        "topic": effective_topic,
        "chunks_created": chunk_count,
        "questions_created": question_count,
        "route": route,
        "latency_ms": latency_ms,
    }


def list_syllabus_files(
    classroom_id: Optional[str] = None,
    teacher_id: Optional[str] = None,
) -> list[dict]:
    conn = get_conn()
    try:
        if classroom_id and classroom_id.strip():
            rows = conn.execute(
                """
                SELECT sf.id, sf.filename,
                       COALESCE(cf.display_filename, sf.filename) AS display_filename,
                       sf.topic, sf.chunk_count, sf.question_count, sf.route, sf.created_at,
                       cf.classroom_id, c.join_code, c.subject_name
                FROM classroom_files cf
                JOIN syllabus_files sf ON sf.filename = cf.syllabus_file
                LEFT JOIN classrooms c ON c.id = cf.classroom_id
                WHERE cf.classroom_id = ?
                ORDER BY cf.created_at DESC, sf.id DESC
                """,
                (classroom_id.strip(),),
            ).fetchall()
            return [dict(r) for r in rows]

        if teacher_id and teacher_id.strip():
            rows = conn.execute(
                """
                SELECT sf.id, sf.filename,
                       COALESCE(cf.display_filename, sf.filename) AS display_filename,
                       sf.topic, sf.chunk_count, sf.question_count, sf.route, sf.created_at,
                       cf.classroom_id, c.join_code, c.subject_name
                FROM classroom_files cf
                JOIN syllabus_files sf ON sf.filename = cf.syllabus_file
                LEFT JOIN classrooms c ON c.id = cf.classroom_id
                WHERE cf.uploaded_by = ? OR c.teacher_id = ?
                ORDER BY cf.created_at DESC, sf.id DESC
                """,
                (teacher_id.strip(), teacher_id.strip()),
            ).fetchall()
            return [dict(r) for r in rows]

        rows = conn.execute(
            """
            SELECT sf.id, sf.filename,
                   COALESCE(cf.display_filename, sf.filename) AS display_filename,
                   sf.topic, sf.chunk_count, sf.question_count, sf.route, sf.created_at,
                   cf.classroom_id, c.join_code, c.subject_name
            FROM syllabus_files sf
            LEFT JOIN classroom_files cf ON cf.syllabus_file = sf.filename
            LEFT JOIN classrooms c ON c.id = cf.classroom_id
            ORDER BY CASE WHEN sf.filename = ? THEN 1 ELSE 0 END ASC, sf.id DESC
            """,
            (DEFAULT_SYLLABUS,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()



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