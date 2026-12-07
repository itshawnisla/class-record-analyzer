CREATE TABLE IF NOT EXISTS students (
    id         INTEGER PRIMARY KEY,
    student_no TEXT NOT NULL UNIQUE,
    last_name  TEXT NOT NULL,
    first_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('instructor', 'student')),
    password_hash TEXT NOT NULL,
    session_key   TEXT NOT NULL UNIQUE,
    student_id    INTEGER UNIQUE REFERENCES students (id)
);

CREATE TABLE IF NOT EXISTS classes (
    id            INTEGER PRIMARY KEY,
    instructor_id INTEGER NOT NULL REFERENCES users (id),
    course_code   TEXT NOT NULL,
    title         TEXT NOT NULL,
    section       TEXT NOT NULL,
    term          TEXT NOT NULL,
    transmutation TEXT NOT NULL,
    join_code     TEXT NOT NULL UNIQUE,
    UNIQUE (instructor_id, course_code, section, term)
);

CREATE TABLE IF NOT EXISTS enrollments (
    class_id   INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students (id),
    PRIMARY KEY (class_id, student_id)
);

-- A criterion whose parent_id is NULL is at the top level (Midterm, Finals).
CREATE TABLE IF NOT EXISTS criteria (
    id        INTEGER PRIMARY KEY,
    class_id  INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES criteria (id) ON DELETE CASCADE,
    name      TEXT NOT NULL,
    weight    REAL NOT NULL CHECK (weight > 0 AND weight <= 100),
    position  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS assessments (
    id           INTEGER PRIMARY KEY,
    class_id     INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    criterion_id INTEGER NOT NULL REFERENCES criteria (id),
    name         TEXT NOT NULL COLLATE NOCASE,
    max_score    REAL NOT NULL CHECK (max_score > 0),
    UNIQUE (class_id, name)
);

-- No row means the student has no score yet.
CREATE TABLE IF NOT EXISTS scores (
    assessment_id INTEGER NOT NULL REFERENCES assessments (id) ON DELETE CASCADE,
    student_id    INTEGER NOT NULL REFERENCES students (id),
    value         REAL NOT NULL CHECK (value >= 0),
    PRIMARY KEY (assessment_id, student_id)
);

CREATE TABLE IF NOT EXISTS grades (
    class_id   INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students (id),
    percent    REAL,
    point      REAL,
    remark     TEXT NOT NULL,
    complete   INTEGER NOT NULL,
    PRIMARY KEY (class_id, student_id)
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id         INTEGER PRIMARY KEY,
    class_id   INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    user_id    INTEGER REFERENCES users (id),
    filename   TEXT NOT NULL,
    started_at TEXT NOT NULL,
    status     TEXT NOT NULL CHECK (status IN ('done', 'failed')),
    error      TEXT
);

CREATE TABLE IF NOT EXISTS pipeline_stages (
    run_id      INTEGER NOT NULL REFERENCES pipeline_runs (id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    name        TEXT NOT NULL,
    status      TEXT NOT NULL,
    records_in  INTEGER NOT NULL,
    records_out INTEGER NOT NULL,
    errors      INTEGER NOT NULL,
    duration_ms REAL NOT NULL,
    message     TEXT NOT NULL,
    PRIMARY KEY (run_id, position)
);

CREATE TABLE IF NOT EXISTS rejected_rows (
    run_id     INTEGER NOT NULL REFERENCES pipeline_runs (id) ON DELETE CASCADE,
    row_number INTEGER NOT NULL,
    stage      TEXT NOT NULL,
    student_no TEXT NOT NULL,
    reason     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_enrollments_student ON enrollments (student_id);
CREATE INDEX IF NOT EXISTS idx_criteria_class ON criteria (class_id);
CREATE INDEX IF NOT EXISTS idx_runs_class ON pipeline_runs (class_id);
CREATE INDEX IF NOT EXISTS idx_rejected_run ON rejected_rows (run_id);
