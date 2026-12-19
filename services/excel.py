"""Formatted Excel (.xlsx) files: the class record and the scores template.

A CSV file cannot hold formatting, so these downloads are real workbooks with
column widths, frozen headers, colors for Failed and INC, and print settings.
"""

import io
from datetime import date

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from models.scale import INCOMPLETE
from pipeline.validate import REQUIRED_COLUMNS
from services.reports import safe_cell
from services.school import LOGO_PATH, letterhead

GREEN = "1F6F54"
BAND = "E6EFE9"
RED_FILL = PatternFill("solid", fgColor="FBE9E7")
INC_FILL = PatternFill("solid", fgColor="FFF4D6")
HEADER_FILL = PatternFill("solid", fgColor=GREEN)
THIN = Side(style="thin", color="9DB3A6")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def to_bytes(workbook: Workbook) -> bytes:
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def text(value):
    """Keep a typed name from turning into a formula when the file is opened."""
    return safe_cell(value) if isinstance(value, str) else value


def add_logo(sheet, anchor: str) -> None:
    if not LOGO_PATH.exists():
        return
    from openpyxl.drawing.image import Image  # needs Pillow

    logo = Image(str(LOGO_PATH))
    logo.width = logo.height = 64
    sheet.add_image(logo, anchor)


def write_letterhead(sheet, record: dict, last_column: int) -> int:
    """School and class details on top. Returns the next free row."""
    school = letterhead()
    lines = [(school["country"], Font(size=10)), (school["name"], Font(size=14, bold=True, color=GREEN))]
    lines += [(line, Font(size=10)) for line in (school["campus"], school["college"]) if line]
    lines.append(("CLASS RECORD", Font(size=12, bold=True)))
    end = get_column_letter(last_column)
    for row, (value, font) in enumerate(lines, start=1):
        sheet.merge_cells(f"A{row}:{end}{row}")
        cell = sheet.cell(row=row, column=1, value=value)
        cell.font, cell.alignment = font, Alignment(horizontal="center")
    add_logo(sheet, "A1")
    row = len(lines) + 2
    details = (("Course", f"{record['course_code']} {record['title']}"), ("Section", record["section"]),
               ("Term", record["term"]), ("Instructor", record["instructor"]),
               ("Date", date.today().strftime("%B %d, %Y")))
    for label, value in details:
        sheet.cell(row=row, column=2, value=f"{label}:").font = Font(bold=True)
        sheet.cell(row=row, column=3, value=text(value))
        row += 1
    return row + 1


def class_record(record: dict, assessments: list, results: list) -> bytes:
    """The whole class record: every score, the percentage, the grade and the remark.

    results is the list of (Student, grade) tuples from records.compute_class().
    """
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Class Record"
    headers = ["No.", "Student No.", "Name", *(f"{item.name}\n/ {item.max_score:g}" for item in assessments),
               "Percentage", "Final Grade", "Remarks"]
    top = write_letterhead(sheet, record, len(headers))

    for column, title in enumerate(headers, start=1):
        cell = sheet.cell(row=top, column=column, value=title)
        cell.font, cell.fill, cell.alignment, cell.border = Font(bold=True, color="FFFFFF"), HEADER_FILL, CENTER, BOX
    sheet.row_dimensions[top].height = 34

    taken = set()
    for student, _ in results:
        taken |= set(student.scores)
    ordered = sorted(results, key=lambda pair: pair[0].full_name)
    counts = {"Passed": 0, "Failed": 0, INCOMPLETE: 0}
    for number, (student, grade) in enumerate(ordered, start=1):
        row = top + number
        scores = student.scores
        values = [number, student.student_no, text(student.full_name)]
        values += [scores.get(item.id) for item in assessments]
        incomplete = grade["remark"] == INCOMPLETE
        values += [grade["percent"], "INC" if incomplete else grade["point"],
                   "INC" if incomplete else grade["remark"]]
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=row, column=column, value=value)
            cell.border = BOX
            if column > 3:
                cell.alignment = Alignment(horizontal="center")
        for offset, item in enumerate(assessments):
            if item.id not in scores and item.id in taken:
                sheet.cell(row=row, column=4 + offset).fill = RED_FILL  # missing, counted as 0
        sheet.cell(row=row, column=len(headers) - 2).number_format = "0.00"
        sheet.cell(row=row, column=len(headers) - 1).number_format = "0.00"
        if grade["remark"] in counts:
            counts[grade["remark"]] += 1
        fill = {"Failed": RED_FILL, INCOMPLETE: INC_FILL}.get(grade["remark"])
        if fill:
            for column in (len(headers) - 1, len(headers)):
                sheet.cell(row=row, column=column).fill = fill
                sheet.cell(row=row, column=column).font = Font(bold=True)

    row = top + len(ordered) + 2
    for label, key in (("Passed", "Passed"), ("Failed", "Failed"), ("Incomplete (INC)", INCOMPLETE)):
        sheet.cell(row=row, column=2, value=label).font = Font(bold=True)
        sheet.cell(row=row, column=3, value=counts[key])
        row += 1
    sheet.cell(row=row + 1, column=2,
               value="Red score cell: missing, counted as 0. INC: requirements missing, but the work "
                     "submitted so far is passing.").font = Font(italic=True, size=9)

    sheet.column_dimensions["A"].width = 6
    sheet.column_dimensions["B"].width = 14
    sheet.column_dimensions["C"].width = 30
    for column in range(4, len(headers) + 1):
        sheet.column_dimensions[get_column_letter(column)].width = 12
    sheet.freeze_panes = sheet.cell(row=top + 1, column=4)
    sheet.print_title_rows = f"{top}:{top}"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_LEGAL
    sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    return to_bytes(workbook)


def template(assessments: list, students: list) -> bytes:
    """The import template: the exact column names, the class list and saved scores."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Scores"
    headers = [*REQUIRED_COLUMNS, *(item.name for item in assessments)]
    for column, title in enumerate(headers, start=1):
        cell = sheet.cell(row=1, column=column, value=title)
        cell.font, cell.fill, cell.alignment, cell.border = Font(bold=True, color="FFFFFF"), HEADER_FILL, CENTER, BOX
    for offset, item in enumerate(assessments):
        note = f"Highest score: {item.max_score:g}. Leave blank or type INC if not yet submitted."
        sheet.cell(row=1, column=4 + offset).comment = Comment(note, "Class Record Analyzer")
    for row, student in enumerate(students, start=2):
        scores = student.scores
        values = [student.student_no, text(student.last_name), text(student.first_name),
                  *(scores.get(item.id) for item in assessments)]
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=row, column=column, value=value)
            cell.border = BOX
        sheet.cell(row=row, column=1).number_format = "@"  # keep 23-LN-0001 as text
    widths = [14, 18, 18] + [max(10, len(item.name) + 3) for item in assessments]
    for column, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = "D2"
    return to_bytes(workbook)
