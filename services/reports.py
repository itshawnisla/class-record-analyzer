"""CSV text for the grade report and the import template."""

import csv
import io

from models.scale import INCOMPLETE, grade_label
from pipeline.validate import REQUIRED_COLUMNS

REPORT_HEADER = ["student_no", "last_name", "first_name", "percentage", "grade", "remark", "status"]


def safe_cell(value) -> str:
    """Stop Excel from running a cell that starts like a formula."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def rows_to_csv(rows: list) -> str:
    buffer = io.StringIO(newline="")
    csv.writer(buffer).writerows([safe_cell(cell) for cell in row] for row in rows)
    return buffer.getvalue()


def grade_rows(results: list) -> list:
    """results is the list of (Student, grade) tuples from the Process stage."""
    rows = [REPORT_HEADER]
    for student, grade in sorted(results, key=lambda pair: pair[0].full_name):
        graded = grade["percent"] is not None
        rows.append([
            student.student_no, student.last_name, student.first_name,
            f"{grade['percent']:.2f}" if graded else "",
            grade_label(grade["point"], grade["remark"]) if graded else "",
            "INC" if grade["remark"] == INCOMPLETE else grade["remark"],
            "Final" if grade["complete"] else "Partial",
        ])
    return rows


def template_rows(assessments: list, students: list) -> list:
    """The columns an import needs, with the class list and saved scores filled in."""
    rows = [[*REQUIRED_COLUMNS, *(item.name for item in assessments)]]
    for student in students:
        scores = student.scores
        rows.append([student.student_no, student.last_name, student.first_name,
                     *(f"{scores[item.id]:g}" if item.id in scores else "" for item in assessments)])
    return rows
