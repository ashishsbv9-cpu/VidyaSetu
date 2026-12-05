import sqlite3
import tempfile
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.classroom_migrations import run_classroom_migrations
from app.classroom_routes import router as classroom_router
from app.classroom_routes import set_connection_provider


def _build_temp_app(db_path: Path) -> TestClient:
    def _connect() -> sqlite3.Connection:
        conn = sqlite3.connect(db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    conn = _connect()
    conn.executescript(
        """
        CREATE TABLE students (
            id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            avatar TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'en',
            email TEXT
        );
        CREATE TABLE sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            syllabus_file TEXT NOT NULL DEFAULT 'default_fractions',
            phase TEXT NOT NULL,
            language TEXT NOT NULL,
            score REAL,
            started_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            question_id INTEGER NOT NULL,
            chosen_option INTEGER NOT NULL,
            correct INTEGER NOT NULL,
            misconception_id TEXT,
            error_type TEXT NOT NULL,
            hints_used INTEGER NOT NULL DEFAULT 0,
            is_adaptive INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            step TEXT NOT NULL,
            rule_or_model TEXT NOT NULL,
            input_summary TEXT NOT NULL,
            output_summary TEXT NOT NULL,
            route TEXT NOT NULL,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            ts TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE chunks (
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
        CREATE TABLE worksheets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            items_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            teacher_note TEXT DEFAULT '',
            approved_at TEXT
        );
        """
    )
    run_classroom_migrations(conn)

    # Seed two students: stud_enrolled and stud_outsider
    conn.execute(
        "INSERT INTO students (id, display_name, avatar, language, email) VALUES ('stud_enrolled', 'Ananya', '🎓', 'kn', 'ananya@test.edu')"
    )
    conn.execute(
        "INSERT INTO students (id, display_name, avatar, language, email) VALUES ('stud_outsider', 'Outsider', '🎓', 'en', 'out@test.edu')"
    )
    # Seed activity for both students so monitor filter is strictly tested
    conn.execute("INSERT INTO sessions (id, student_id, phase, language, score) VALUES (1, 'stud_enrolled', 'pre', 'kn', 40.0)")
    conn.execute("INSERT INTO sessions (id, student_id, phase, language, score) VALUES (2, 'stud_enrolled', 'post', 'kn', 30.0)")
    conn.execute("INSERT INTO sessions (id, student_id, phase, language, score) VALUES (3, 'stud_outsider', 'pre', 'en', 90.0)")
    conn.execute("INSERT INTO responses (session_id, question_id, chosen_option, correct, misconception_id, error_type) VALUES (1, 1, 0, 0, 'M1', 'CONCEPT_GAP')")
    conn.execute("INSERT INTO responses (session_id, question_id, chosen_option, correct, misconception_id, error_type) VALUES (2, 1, 0, 0, 'M1', 'CONCEPT_GAP')")
    conn.execute("INSERT INTO responses (session_id, question_id, chosen_option, correct, misconception_id, error_type) VALUES (3, 1, 0, 0, 'M4', 'CONCEPT_GAP')")
    conn.execute("INSERT INTO decisions (student_id, step, rule_or_model, input_summary, output_summary, route, latency_ms) VALUES ('stud_enrolled', 'tutor_explain', 'groq:test', 'x', 'y', 'groq:test', 120)")
    conn.execute("INSERT INTO decisions (student_id, step, rule_or_model, input_summary, output_summary, route, latency_ms) VALUES ('stud_outsider', 'tutor_explain', 'ollama:test', 'x', 'y', 'ollama:test', 5000)")
    conn.execute("INSERT INTO chunks (concept_id, misconception_tag, text_en, text_hi, source_label, page, enabled) VALUES ('adding_fractions', 'M1', 'Adding fractions requires common denominator.', 'समान हर बनाएं', 'Class 6 Fractions', 142, 1)")
    conn.execute("INSERT INTO worksheets (topic, items_json, status) VALUES ('Fractions Practice', '{\"draft\":\"Q1\"}', 'approved')")
    conn.commit()
    conn.close()

    set_connection_provider(_connect)
    test_app = FastAPI()
    test_app.include_router(classroom_router)
    return TestClient(test_app)


def test_classroom_lifecycle_and_strict_filtering():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "test_classroom.db"
        client = _build_temp_app(db_file)

        # 1. Create classroom
        r_create = client.post(
            "/api/classrooms/create",
            json={"subject_name": "Mathematics", "topic": "Fractions", "grade": "6", "section": "A"},
        )
        assert r_create.status_code == 200, r_create.text
        cls = r_create.json()
        code = cls["join_code"]
        assert len(code) == 6 and code.isupper()

        # 2. Join & idempotent duplicate join (case-insensitive)
        r_join1 = client.post("/api/classrooms/join", json={"student_id": "stud_enrolled", "join_code": code.lower()})
        assert r_join1.status_code == 200
        assert r_join1.json()["already_joined"] is False

        r_join2 = client.post("/api/classrooms/join", json={"student_id": "stud_enrolled", "join_code": code})
        assert r_join2.status_code == 200
        assert r_join2.json()["already_joined"] is True
        assert r_join2.json()["classroom"]["student_count"] == 1

        # 3. Invalid join code returns 404
        assert client.post("/api/classrooms/join", json={"student_id": "stud_enrolled", "join_code": "NOPE99"}).status_code == 404
        assert client.get("/api/classrooms/NOPE99/monitor").status_code == 404

        # 4. Monitor filters strictly to enrolled students (ignores stud_outsider)
        r_mon = client.get(f"/api/classrooms/{code}/monitor")
        assert r_mon.status_code == 200
        mon = r_mon.json()
        assert mon["summary"]["enrolled_count"] == 1
        assert [s["student_id"] for s in mon["students"]] == ["stud_enrolled"]
        assert mon["summary"]["misconception_distribution"]["M4"] == 0
        assert mon["summary"]["misconception_distribution"]["M1"] == 2
        assert mon["summary"]["routes_used"].get("ollama", 0) == 0

        # 5. Insights & materials & CSV export
        r_ins = client.get(f"/api/classrooms/{code}/insights")
        assert r_ins.status_code == 200
        ins = r_ins.json()
        assert len(ins["who_needs_help_now"]) == 1
        assert ins["teach_tomorrow"][0]["misconception_id"] == "M1"
        assert len(ins["summary_lines"]) == 3

        r_mat = client.get(f"/api/classrooms/{code}/materials")
        assert r_mat.status_code == 200
        assert len(r_mat.json()["chunks"]) >= 1
        assert len(r_mat.json()["worksheets"]) >= 1

        r_csv = client.get(f"/api/classrooms/{code}/export.csv")
        assert r_csv.status_code == 200
        assert r_csv.content.startswith(b"\xef\xbb\xbf")
        assert b"stud_enrolled" in r_csv.content
        assert b"stud_outsider" not in r_csv.content


def test_classroom_materials_encapsulation():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "test_encap.db"
        client = _build_temp_app(db_file)

        os_cls = client.post(
            "/api/classrooms/create",
            json={"subject_name": "OS", "topic": "Multiprocessing", "teacher_id": "t_os", "teacher_name": "OS Mam"},
        ).json()
        dsa_cls = client.post(
            "/api/classrooms/create",
            json={"subject_name": "DSA", "topic": "Queues", "teacher_id": "t_dsa", "teacher_name": "DSA Sir"},
        ).json()

        # Bind private files & chunks directly to each classroom
        conn = sqlite3.connect(db_file)
        conn.execute(
            "INSERT INTO classroom_files (id, classroom_id, syllabus_file, display_filename, topic, uploaded_by, created_at) "
            "VALUES ('cf_os', ?, ? || '__notes.txt', 'multiprocessing.txt', 'OS Multiprocessing', 't_os', '2026-01-01T00:00:00Z')",
            (os_cls["id"], os_cls["id"]),
        )
        conn.execute(
            "INSERT INTO classroom_files (id, classroom_id, syllabus_file, display_filename, topic, uploaded_by, created_at) "
            "VALUES ('cf_dsa', ?, ? || '__notes.txt', 'queue_notes.txt', 'DSA Queues', 't_dsa', '2026-01-01T00:00:00Z')",
            (dsa_cls["id"], dsa_cls["id"]),
        )
        conn.execute(
            "INSERT INTO chunks (syllabus_file, concept_id, misconception_tag, text_en, text_hi, source_label, page, enabled) "
            "VALUES (? || '__notes.txt', 'os', 'M1', 'Multiprocessing uses multiple CPUs.', 'मल्टीप्रोसेसिंग', 'Uploaded TXT: multiprocessing.txt', 1, 1)",
            (os_cls["id"],),
        )
        conn.execute(
            "INSERT INTO chunks (syllabus_file, concept_id, misconception_tag, text_en, text_hi, source_label, page, enabled) "
            "VALUES (? || '__notes.txt', 'dsa', 'M1', 'Queue is FIFO data structure.', 'क्यू FIFO है', 'Uploaded TXT: queue_notes.txt', 1, 1)",
            (dsa_cls["id"],),
        )
        conn.commit()
        conn.close()

        # Student joins BOTH OS and DSA
        client.post("/api/classrooms/join", json={"student_id": "stud_enrolled", "join_code": os_cls["join_code"]})
        client.post("/api/classrooms/join", json={"student_id": "stud_enrolled", "join_code": dsa_cls["join_code"]})

        # Unenrolled outsider must get 403
        assert client.get(f"/api/classrooms/{os_cls['join_code']}/materials?student_id=stud_outsider&strict=true").status_code == 403

        # Inside OS class -> ONLY multiprocessing.txt, NEVER queue_notes.txt
        os_mat = client.get(f"/api/classrooms/{os_cls['join_code']}/materials?student_id=stud_enrolled&strict=true").json()
        assert [f["display_filename"] for f in os_mat["files"]] == ["multiprocessing.txt"]
        assert all("Multiprocessing" in ch["text_en"] for ch in os_mat["chunks"])
        assert all("FIFO" not in ch["text_en"] for ch in os_mat["chunks"])

        # Inside DSA class -> ONLY queue_notes.txt, NEVER multiprocessing.txt
        dsa_mat = client.get(f"/api/classrooms/{dsa_cls['join_code']}/materials?student_id=stud_enrolled&strict=true").json()
        assert [f["display_filename"] for f in dsa_mat["files"]] == ["queue_notes.txt"]
        assert all("FIFO" in ch["text_en"] for ch in dsa_mat["chunks"])
        assert all("Multiprocessing" not in ch["text_en"] for ch in dsa_mat["chunks"])


if __name__ == "__main__":
    test_classroom_lifecycle_and_strict_filtering()
    test_classroom_materials_encapsulation()
    print("test_classroom_routes PASSED!")
