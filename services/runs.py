"""The pipeline run log in the database."""

from models.errors import NotFoundError

STAGE_FIELDS = ("name", "status", "records_in", "records_out", "errors", "duration_ms", "message")


def save_run(db, class_id, user_id, filename, started_at, error, stages, rejected) -> int:
    with db:
        run_id = db.execute(
            "INSERT INTO pipeline_runs (class_id, user_id, filename, started_at, status, error)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (class_id, user_id, filename, started_at, "failed" if error else "done", error)).lastrowid
        db.executemany(
            "INSERT INTO pipeline_stages VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(run_id, position, *(stage[field] for field in STAGE_FIELDS))
             for position, stage in enumerate(stages, start=1)])
        db.executemany(
            "INSERT INTO rejected_rows (run_id, row_number, stage, student_no, reason)"
            " VALUES (?, ?, ?, ?, ?)",
            [(run_id, row["row_number"], row["stage"], row["student_no"], row["reason"])
             for row in rejected])
    return run_id


def get_run(db, run_id: int) -> dict:
    run = db.execute("SELECT r.*, c.course_code, c.section, c.instructor_id FROM pipeline_runs r"
                     " JOIN classes c ON c.id = r.class_id WHERE r.id = ?", (run_id,)).fetchone()
    if run is None:
        raise NotFoundError("Pipeline run not found.")
    stages = db.execute("SELECT * FROM pipeline_stages WHERE run_id = ? ORDER BY position", (run_id,))
    rejected = db.execute("SELECT row_number, stage, student_no, reason FROM rejected_rows"
                          " WHERE run_id = ? ORDER BY row_number", (run_id,))
    return {**dict(run),
            "stages": [{field: stage[field] for field in STAGE_FIELDS} for stage in stages],
            "rejected": [dict(row) for row in rejected]}


def list_runs(db, instructor_id: int) -> list:
    rows = db.execute(
        "SELECT r.id, r.class_id, r.filename, r.started_at, r.status, r.error, c.course_code, c.section,"
        " (SELECT COUNT(*) FROM rejected_rows x WHERE x.run_id = r.id) AS rejected"
        " FROM pipeline_runs r JOIN classes c ON c.id = r.class_id"
        " WHERE c.instructor_id = ? ORDER BY r.id DESC LIMIT 50", (instructor_id,))
    return [dict(row) for row in rows]


def latest_run_id(db):
    """The newest run of any class, or None."""
    return db.execute("SELECT MAX(id) AS id FROM pipeline_runs").fetchone()["id"]
