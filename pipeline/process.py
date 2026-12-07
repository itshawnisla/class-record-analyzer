"""Stage 4. Compute every student's grade with the GradeBook."""

from models.grading import Student
from pipeline.base import ImportContext, PipelineStage


def merge_students(saved: list, rows: list, assessments: list) -> list:
    """Put imported scores on top of what the class already has."""
    by_number = {student.student_no: student for student in saved}
    by_id = {assessment.id: assessment for assessment in assessments}
    for row in rows:
        number = row["student_no"]
        if number not in by_number:
            by_number[number] = Student(number, row["last_name"], row["first_name"])
        for assessment_id, value in row["scores"].items():
            by_number[number].set_score(by_id[assessment_id], value)
    return list(by_number.values())


def given_assessments(students: list) -> set:
    """Ids of assessments that at least one student has a score in."""
    given = set()
    for student in students:
        given |= set(student.scores)
    return given


def compute_grades(students: list, gradebook) -> list:
    given = given_assessments(students)
    return [(student, gradebook.grade(student, given)) for student in students]


class ProcessStage(PipelineStage):
    name = "Process"

    def __init__(self, gradebook, saved_students=()):
        self._gradebook = gradebook
        self._saved = list(saved_students)

    def run(self, context: ImportContext) -> str:
        students = merge_students(self._saved, context.rows, context.assessments)
        context.results = compute_grades(students, self._gradebook)
        return f"Computed {len(context.results)} grades for the whole class"
