import sqlite3


def run_classroom_migrations(conn: sqlite3.Connection) -> None:
    """Additive-only migrations for classrooms and classroom encapsulation tables."""
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS classrooms (
          id TEXT PRIMARY KEY,
          subject_name TEXT NOT NULL,
          topic TEXT NOT NULL,
          grade TEXT,
          section TEXT,
          join_code TEXT UNIQUE NOT NULL,
          teacher_id TEXT,
          teacher_name TEXT,
          created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS classroom_memberships (
          id TEXT PRIMARY KEY,
          classroom_id TEXT NOT NULL,
          student_id TEXT NOT NULL,
          joined_at TEXT NOT NULL,
          UNIQUE(classroom_id, student_id)
        );

        CREATE TABLE IF NOT EXISTS classroom_files (
          id TEXT PRIMARY KEY,
          classroom_id TEXT NOT NULL,
          syllabus_file TEXT NOT NULL,
          display_filename TEXT NOT NULL,
          topic TEXT NOT NULL,
          uploaded_by TEXT,
          created_at TEXT NOT NULL,
          UNIQUE(classroom_id, syllabus_file)
        );

        CREATE TABLE IF NOT EXISTS classroom_sessions (
          session_id INTEGER PRIMARY KEY,
          classroom_id TEXT NOT NULL,
          syllabus_file TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS classroom_worksheets (
          id TEXT PRIMARY KEY,
          classroom_id TEXT NOT NULL,
          worksheet_id INTEGER NOT NULL,
          created_at TEXT NOT NULL,
          UNIQUE(classroom_id, worksheet_id)
        );

        CREATE INDEX IF NOT EXISTS idx_cm_classroom ON classroom_memberships(classroom_id);
        CREATE INDEX IF NOT EXISTS idx_cm_student ON classroom_memberships(student_id);
        CREATE INDEX IF NOT EXISTS idx_cf_classroom ON classroom_files(classroom_id);
        CREATE INDEX IF NOT EXISTS idx_cf_file ON classroom_files(syllabus_file);
        CREATE INDEX IF NOT EXISTS idx_cs_classroom ON classroom_sessions(classroom_id);
        CREATE INDEX IF NOT EXISTS idx_cw_classroom ON classroom_worksheets(classroom_id);
        """
    )

    cols = {row["name"] for row in cur.execute("PRAGMA table_info(classrooms)").fetchall()}
    if "teacher_id" not in cols:
        cur.execute("ALTER TABLE classrooms ADD COLUMN teacher_id TEXT")
    if "teacher_name" not in cols:
        cur.execute("ALTER TABLE classrooms ADD COLUMN teacher_name TEXT")

    conn.commit()
