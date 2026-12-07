"""What every pipeline stage has in common."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ImportContext:
    """Carries the data from one stage to the next."""

    class_id: int
    filename: str
    assessments: list                       # Assessment objects of the class
    source: object = None                   # a file path or the uploaded bytes
    header: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    rejected: list = field(default_factory=list)
    results: list = field(default_factory=list)  # (Student, grade dictionary) tuples

    def reject(self, stage: str, row: dict, reason: str) -> None:
        self.rejected.append({
            "stage": stage,
            "row_number": row["_row"],
            "student_no": str(row.get("student_no", "")).strip()[:30],
            "reason": reason,
        })


class PipelineStage(ABC):
    """Base class. Each stage overrides run(); run.py calls them all the same way."""

    name = ""

    @abstractmethod
    def run(self, context: ImportContext) -> str:
        """Do the work on context and return a one-line message for the log."""

    def count(self, context: ImportContext) -> int:
        """How many records the stage is holding. A stage may override this."""
        return len(context.rows)
