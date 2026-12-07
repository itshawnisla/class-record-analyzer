"""Stage 6. Write the grade report file. The API and pages read the same results."""

from pathlib import Path

from pipeline.base import ImportContext, PipelineStage
from services.reports import grade_rows, rows_to_csv


class ServeStage(PipelineStage):
    name = "Serve"

    def __init__(self, output_folder):
        self._folder = Path(output_folder)

    def count(self, context: ImportContext) -> int:
        return len(context.results)

    def run(self, context: ImportContext) -> str:
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / f"class_{context.class_id}_grades.csv"
        with open(path, "w", encoding="utf-8-sig", newline="") as file:
            file.write(rows_to_csv(grade_rows(context.results)))
        return f"Wrote {path.name}; results are live in the API"
