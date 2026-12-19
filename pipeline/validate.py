"""Stage 2. Reject wrong columns (stops the run) and wrong rows (skips the row)."""

import math
import re

from models.errors import RowError, SchemaError
from pipeline.base import ImportContext, PipelineStage

REQUIRED_COLUMNS = ("student_no", "last_name", "first_name")
STUDENT_NO = re.compile(r"[0-9]{2}-[A-Z]{2}-[0-9]{4}")
NAME = re.compile(r"[^\W\d_][^\d_,;<>=+@]{0,59}")
# "inc" lets a scores file mark a requirement the student still has to submit.
MISSING_MARKS = {"", "-", "na", "n/a", "abs", "absent", "missed", "inc"}


def check_header(header: list, assessments: list) -> None:
    present = set(header)
    if len(present) != len(header):
        raise SchemaError("Two columns in the file have the same name.")
    if "" in present:
        raise SchemaError("A column in the file has no name.")
    missing = [column for column in REQUIRED_COLUMNS if column not in present]
    if missing:
        raise SchemaError(f"Missing column: {', '.join(missing)}.")
    known = {assessment.name for assessment in assessments}
    unknown = present - known - set(REQUIRED_COLUMNS)
    if unknown:
        raise SchemaError(f"Not in this class's setup: {', '.join(sorted(unknown))}. "
                          "Rename the column, or add the assessment in Setup.")
    if not present & known:
        raise SchemaError("The file has no score columns.")


def is_missing(text: str) -> bool:
    return text.strip().lower() in MISSING_MARKS


def parse_score(text: str, assessment) -> float:
    """Return the score as a number, or raise RowError with the reason."""
    text = text.strip()
    try:
        value = float(text)
    except ValueError:
        raise RowError(f'{assessment.name}: "{text[:20]}" is not a number.') from None
    if not math.isfinite(value):  # float() accepts "nan" and "inf"
        raise RowError(f'{assessment.name}: "{text[:20]}" is not a number.')
    if value < 0:
        raise RowError(f"{assessment.name}: {value:g} is negative.")
    if value > assessment.max_score:
        raise RowError(f"{assessment.name}: {value:g} is higher than {assessment.max_score:g}.")
    return value


def check_student(student_no: str, last_name: str, first_name: str) -> None:
    if not STUDENT_NO.fullmatch(student_no.strip().upper()):
        raise RowError("Student number must look like 23-LN-0001.")
    for label, name in (("Last name", last_name), ("First name", first_name)):
        if not NAME.fullmatch(name.strip()):
            raise RowError(f"{label} is blank or has characters that are not allowed.")


def check_row(row: dict, header: list, assessments: list) -> None:
    if row["_cells"] != len(header):
        raise RowError(f"Has {row['_cells']} columns; expected {len(header)}.")
    check_student(row["student_no"], row["last_name"], row["first_name"])
    for assessment in assessments:
        text = row.get(assessment.name, "")
        if not is_missing(text):
            parse_score(text, assessment)


class ValidateStage(PipelineStage):
    name = "Validate"

    def run(self, context: ImportContext) -> str:
        check_header(context.header, context.assessments)
        valid = []
        for row in context.rows:
            try:
                check_row(row, context.header, context.assessments)
            except RowError as exc:
                context.reject(self.name, row, str(exc))
            else:
                valid.append(row)
        rejected = len(context.rows) - len(valid)
        context.rows = valid
        if not valid:
            raise RowError("Every row in the file was rejected. Nothing was saved.")
        return f"{len(valid)} valid, {rejected} rejected"
