"""Stage 1. Read the CSV or Excel (.xlsx) file into a list of dictionaries."""

import csv
import io
from pathlib import Path

from models.errors import FileReadError
from pipeline.base import ImportContext, PipelineStage

MAX_BYTES = 1_000_000
MAX_SHEET_ROWS = 5_000
ZIP_SIGNATURE = b"PK\x03\x04"  # every .xlsx file is a zip archive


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


def cell_text(value) -> str:
    """An Excel cell as the text a CSV file would have: 15.0 becomes 15."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def excel_to_csv(raw: bytes) -> str:
    """Turn the first sheet of an .xlsx workbook into CSV text, so the rest is the same."""
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:  # a damaged or password-protected workbook
        raise FileReadError("This Excel file cannot be opened. Save it again as .xlsx or CSV.") from exc
    try:
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        for number, values in enumerate(workbook.worksheets[0].iter_rows(values_only=True), start=1):
            if number > MAX_SHEET_ROWS:
                raise FileReadError(f"The sheet has more than {MAX_SHEET_ROWS} rows.")
            cells = [cell_text(value) for value in values]
            while cells and cells[-1] == "":
                cells.pop()  # Excel often reports empty columns after the data
            writer.writerow(cells)
        return buffer.getvalue()
    finally:
        workbook.close()


def read_csv(raw: bytes) -> tuple:
    """Return (header, rows). Each row remembers its line number in the file.

    An Excel workbook is accepted too: it is turned into CSV text first.
    """
    if not raw.strip():
        raise FileReadError("The file is empty.")
    if len(raw) > MAX_BYTES:
        raise FileReadError("The file is larger than 1 MB.")
    from_excel = raw.startswith(ZIP_SIGNATURE)
    text = excel_to_csv(raw) if from_excel else decode(raw)
    reader = csv.reader(io.StringIO(text, newline=""))
    rows = []
    try:
        header = [cell.strip() for cell in next(reader)]
        for cells in reader:
            if not any(cell.strip() for cell in cells):
                continue  # blank line
            if from_excel and len(cells) < len(header):
                cells += [""] * (len(header) - len(cells))  # blank cells at the end of the row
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
