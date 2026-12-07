"""Stage 1. Read the CSV file into a list of dictionaries."""

import csv
import io
from pathlib import Path

from models.errors import FileReadError
from pipeline.base import ImportContext, PipelineStage

MAX_BYTES = 1_000_000


def read_bytes(source) -> bytes:
    """Accept uploaded bytes, or a path when run from the command line."""
    if isinstance(source, bytes):
        return source
    try:
        with open(source, "rb") as file:
            return file.read()
    except OSError as exc:
        raise FileReadError(f"Cannot open {Path(source).name}.") from exc


def decode(raw: bytes) -> str:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # "CSV (Comma delimited)" in Excel on Windows saves ñ in this encoding.
        text = raw.decode("cp1252", errors="replace")
    if "\x00" in text:
        raise FileReadError("This is not a CSV file. In Excel, use Save As and choose CSV.")
    return text


def read_csv(raw: bytes) -> tuple:
    """Return (header, rows). Each row remembers its line number in the file."""
    if not raw.strip():
        raise FileReadError("The file is empty.")
    if len(raw) > MAX_BYTES:
        raise FileReadError("The file is larger than 1 MB.")
    reader = csv.reader(io.StringIO(decode(raw), newline=""))
    rows = []
    try:
        header = [cell.strip() for cell in next(reader)]
        for cells in reader:
            if not any(cell.strip() for cell in cells):
                continue  # blank line
            row = dict(zip(header, cells))
            row["_row"] = reader.line_num
            row["_cells"] = len(cells)
            rows.append(row)
    except csv.Error as exc:
        raise FileReadError(f"The CSV cannot be read: {exc}.") from exc
    if not rows:
        raise FileReadError("The file has a header but no student rows.")
    return header, rows


class AcquireStage(PipelineStage):
    name = "Acquire"

    def run(self, context: ImportContext) -> str:
        context.header, context.rows = read_csv(read_bytes(context.source))
        return f"Read {len(context.rows)} rows from {context.filename}"
