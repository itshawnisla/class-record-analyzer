"""Stage 3. Put valid rows in one format and remove duplicate students."""

from pipeline.base import ImportContext, PipelineStage
from pipeline.validate import is_missing, parse_score


def tidy_name(text: str) -> str:
    """Collapse spaces. Fix names typed in all capitals or all small letters."""
    name = " ".join(text.split())
    if name.isupper() or name.islower():
        name = name.title()
    return name


def clean_row(row: dict, assessments: list) -> dict:
    scores = {}
    for assessment in assessments:
        if assessment.name not in row:
            continue  # the column is not in this file, so leave saved scores alone
        text = row[assessment.name]
        scores[assessment.id] = None if is_missing(text) else parse_score(text, assessment)
    return {
        "_row": row["_row"],
        "student_no": row["student_no"].strip().upper(),
        "last_name": tidy_name(row["last_name"]),
        "first_name": tidy_name(row["first_name"]),
        "scores": scores,
    }


class CleanStage(PipelineStage):
    name = "Clean"

    def run(self, context: ImportContext) -> str:
        seen = set()
        cleaned = []
        for row in context.rows:
            tidy = clean_row(row, context.assessments)
            if tidy["student_no"] in seen:
                context.reject(self.name, tidy, "Duplicate student number. The first row was kept.")
                continue
            seen.add(tidy["student_no"])
            cleaned.append(tidy)
        duplicates = len(context.rows) - len(cleaned)
        context.rows = cleaned
        return f"{len(cleaned)} students, {duplicates} duplicates removed"
