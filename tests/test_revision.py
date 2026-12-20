"""ELEC 4 revision: INC grades, Excel files and the printable report of grades."""

import io
import unittest

from openpyxl import Workbook, load_workbook

from models.errors import FileReadError
from models.grading import Assessment, AssessmentGroup, GradeBook, Student
from models.scale import INCOMPLETE, grade_label
from models.statistics import summarize
from models.transmutation import get_transmuter
from pipeline.acquire import read_csv
from pipeline.validate import is_missing
from tests.helpers import HALF, HEADER, PERFECT, AppTestCase

# Everything submitted except the final exam: passing so far, so INC.
INC_ROW = "23-LN-0003,Cruz,Ana,20,25,50,50,100,20,25,50,50,INC\n"
# Final exam missing and the rest are zeros: failing even without it, so Failed.
FAIL_ROW = "23-LN-0004,Lim,Ben,0,0,0,0,0,0,0,0,0,\n"


def workbook_bytes(rows) -> bytes:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


class TestIncomplete(unittest.TestCase):
    def setUp(self):
        self.quiz = Assessment(1, "Quiz", 20)
        self.exam = Assessment(2, "Exam", 100)
        self.book = GradeBook([AssessmentGroup("Quizzes", 50, [self.quiz]),
                               AssessmentGroup("Exam", 50, [self.exam])], get_transmuter("base50"))

    def grade(self, scores):
        return self.book.grade(Student("23-LN-0001", "Ramos", "Isay", scores), {1, 2})

    def test_missing_work_with_passing_standing_is_inc(self):
        result = self.grade({1: 18})
        self.assertEqual(result["remark"], INCOMPLETE)
        self.assertEqual(result["missing"], ["Exam"])
        self.assertEqual(result["standing"], 95)  # 18 / 20 × 50 + 50
        self.assertEqual(result["percent"], 72.5)  # the exam counted as 0
        self.assertEqual(grade_label(result["point"], result["remark"]), "INC")

    def test_missing_work_with_failing_standing_is_failed(self):
        result = self.grade({1: 0})
        self.assertEqual(result["remark"], "Failed")
        self.assertEqual(grade_label(result["point"], result["remark"]), "5.00")

    def test_passing_before_every_requirement_is_given_is_inc(self):
        # Nobody has taken the exam yet: the grade so far is passing, so INC, not "Passed".
        result = self.book.grade(Student("23-LN-0001", "Ramos", "Isay", {1: 18}), {1})
        self.assertFalse(result["complete"])
        self.assertEqual((result["remark"], result["missing"], result["pending"]), (INCOMPLETE, [], ["Exam"]))

    def test_failing_before_every_requirement_is_given_stays_failed(self):
        result = self.book.grade(Student("23-LN-0001", "Ramos", "Isay", {1: 0}), {1})
        self.assertEqual(result["remark"], "Failed")

    def test_complete_work_is_never_inc(self):
        result = self.grade({1: 18, 2: 0})
        self.assertEqual((result["remark"], result["missing"], result["standing"]), ("Failed", [], None))

    def test_boundary_standing_of_exactly_75_is_inc(self):
        result = self.grade({1: 10})  # 10 / 20 × 50 + 50 = 75
        self.assertEqual((result["standing"], result["remark"]), (75, INCOMPLETE))

    def test_inc_is_a_missing_mark_in_files(self):
        self.assertTrue(is_missing(" INC "))
        self.assertFalse(is_missing("0"))

    def test_statistics_count_inc_on_its_own(self):
        result = summarize([(98, 1.0, "Passed"), (60, 5.0, "Failed"), (72.5, 5.0, INCOMPLETE)])
        self.assertEqual((result["graded"], result["passed"], result["failed"], result["incomplete"]), (2, 1, 1, 1))
        self.assertEqual(result["mean"], 79)
        self.assertEqual(result["distribution"][-1], {"point": "INC", "count": 1})


class TestExcelImport(unittest.TestCase):
    def test_reads_the_first_sheet(self):
        raw = workbook_bytes([["student_no", "last_name", "Quiz"], ["23-LN-0001", "Ramos", 15.0],
                              [None, None, None], ["23-LN-0002", "Cruz"]])
        header, rows = read_csv(raw)
        self.assertEqual(header, ["student_no", "last_name", "Quiz"])
        self.assertEqual(rows[0]["Quiz"], "15")  # 15.0 is written as 15
        self.assertEqual((rows[1]["Quiz"], rows[1]["_cells"]), ("", 3))  # blank last cell kept

    def test_damaged_workbook_is_rejected(self):
        with self.assertRaises(FileReadError):
            read_csv(b"PK\x03\x04 this is not really a workbook")


class TestRevisionApi(AppTestCase):
    def setUp(self):
        super().setUp()
        self.teacher = self.register("teacher")
        self.record = self.make_class(self.teacher)
        self.url = f"/api/classes/{self.record['id']}"

    def test_import_marks_inc_and_failed(self):
        response = self.upload(self.teacher, self.record["id"], HEADER + PERFECT + INC_ROW + FAIL_ROW)
        self.assertEqual(response.status_code, 201, response.get_json())
        remarks = {row["student_no"]: row["remark"] for row in self.teacher.get(self.url + "/students").get_json()}
        self.assertEqual(remarks, {"23-LN-0001": "Passed", "23-LN-0003": INCOMPLETE, "23-LN-0004": "Failed"})
        stats = self.teacher.get(self.url + "/statistics").get_json()
        self.assertEqual((stats["incomplete"], stats["passed"], stats["failed"]), (1, 1, 1))
        report = self.teacher.get(self.url + "/report.csv").get_data(as_text=True)
        self.assertIn("23-LN-0003,Cruz,Ana,", report)
        self.assertIn(",INC,INC,Final", report)
        self.assertEqual(self.teacher.get("/api/classes").get_json()[0]["incomplete"], 1)

    def test_excel_file_can_be_imported(self):
        rows = [line.split(",") for line in (HEADER + PERFECT + HALF).strip().split("\n")]
        response = self.upload(self.teacher, self.record["id"], workbook_bytes(rows), filename="scores.xlsx")
        self.assertEqual(response.status_code, 201, response.get_json())
        self.assertEqual(len(self.teacher.get(self.url + "/students").get_json()), 2)

    def test_other_file_types_are_refused(self):
        response = self.upload(self.teacher, self.record["id"], b"x", filename="scores.xls")
        self.assertEqual(response.status_code, 400)
        self.assertIn(".xlsx", response.get_json()["error"])

    def test_excel_class_record_is_formatted(self):
        self.upload(self.teacher, self.record["id"], HEADER + PERFECT + INC_ROW)
        response = self.teacher.get(self.url + "/report.xlsx")
        self.assertEqual(response.status_code, 200)
        self.assertIn("spreadsheetml", response.mimetype)
        sheet = load_workbook(io.BytesIO(response.data)).active
        values = [cell for row in sheet.iter_rows(values_only=True) for cell in row]
        self.assertIn("PANGASINAN STATE UNIVERSITY", values)
        self.assertIn("CLASS RECORD", values)
        self.assertIn("Cruz, Ana", values)
        self.assertIn("INC", values)
        self.assertIsNotNone(sheet.freeze_panes)
        self.assertEqual(sheet.page_setup.orientation, "landscape")

    def test_excel_template_round_trips(self):
        self.upload(self.teacher, self.record["id"], HEADER + PERFECT)
        template = self.teacher.get(self.url + "/template.xlsx")
        self.assertEqual(template.status_code, 200)
        again = self.upload(self.teacher, self.record["id"], template.data, filename="template.xlsx")
        self.assertEqual(again.status_code, 201, again.get_json())

    def test_print_page_is_for_the_owner_only(self):
        self.upload(self.teacher, self.record["id"], HEADER + PERFECT + INC_ROW)
        page = self.teacher.get(f"/classes/{self.record['id']}/print")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        for text in ("PANGASINAN STATE UNIVERSITY", "REPORT OF GRADES", "Cruz, Ana", "Missing: Final Exam", "Program Chair"):
            self.assertIn(text, html)
        other = self.register("other")
        self.assertEqual(other.get(f"/classes/{self.record['id']}/print").status_code, 403)
        self.assertEqual(self.teacher.get(self.url.replace("/api", "") + "/print").status_code, 200)
        self.assertEqual(self.app.test_client().get(f"/classes/{self.record['id']}/print").status_code, 302)
        for path in ("/report.xlsx", "/template.xlsx"):
            self.assertEqual(other.get(self.url + path).status_code, 403)


if __name__ == "__main__":
    unittest.main()
