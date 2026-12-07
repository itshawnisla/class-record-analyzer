"""Stage 5. Save students, scores and grades in one database transaction."""

from pipeline.base import ImportContext, PipelineStage
from services import records


class StoreStage(PipelineStage):
    name = "Store"

    def __init__(self, db):
        self._db = db

    def run(self, context: ImportContext) -> str:
        with self._db:  # commits if every statement works, rolls back if one fails
            for row in context.rows:
                student_id = records.find_or_create_student(
                    self._db, row["student_no"], row["last_name"], row["first_name"])
                records.enroll(self._db, context.class_id, student_id)
                records.save_scores(self._db, student_id, row["scores"])
            records.save_grades(self._db, context.class_id, context.results)
        return f"Saved {len(context.rows)} students, refreshed {len(context.results)} grades"
