"""Every stage: a positive, a negative and a boundary case."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from models.errors import FileReadError, RowError, SchemaError, ValidationError
from models.grading import Assessment, AssessmentGroup, GradeBook, Student
from models.transmutation import get_transmuter
from pipeline import run as runner
from pipeline.acquire import MAX_BYTES, AcquireStage, read_bytes, read_csv
from pipeline.base import ImportContext, PipelineStage
from pipeline.clean import CleanStage, standard_student_no, tidy_name
from pipeline.process import ProcessStage, merge_students
from pipeline.serve import ServeStage
from pipeline.store import StoreStage
from pipeline.validate import ValidateStage, check_header, check_student, parse_score
from services import records, runs
from services.reports import rows_to_csv
from tests.helpers import HALF, HEADER, PERFECT, AppTestCase

QUIZ = Assessment(1, "Quiz", 20)


def context(text, assessments=(QUIZ,)):
    """A context that has already been through the Acquire stage."""
    result = ImportContext(1, "scores.csv", list(assessments), source=text.encode())
    AcquireStage().run(result)
    return result


class TestAcquire(unittest.TestCase):
    def test_reads_rows_and_line_numbers(self):
        header, rows = read_csv("﻿student_no, Quiz\nA,1\n\nB,2\n".encode())
        self.assertEqual(header, ["student_no", "Quiz"])
        self.assertEqual([(row["student_no"], row["_row"]) for row in rows], [("A", 2), ("B", 4)])

    def test_reads_excel_windows_encoding(self):
        self.assertEqual(read_csv("name\nPeña\n".encode("cp1252"))[1][0]["name"], "Peña")

    def test_rejects_unreadable_files(self):
        for raw in (b"", b"  \n", b"student_no,Quiz\n", b"PK\x03\x04\x00\x00"):
            with self.subTest(raw=raw), self.assertRaises(FileReadError):
                read_csv(raw)

    def test_missing_path(self):
        with self.assertRaises(FileReadError):
            read_bytes("no_such_file.csv")

    def test_size_boundary(self):
        start = b"a\n"
        self.assertEqual(len(read_csv(start + b"x" * 100_000)[1]), 1)
        with self.assertRaises(FileReadError):
            read_csv(start + b"x\n" * (MAX_BYTES // 2))


class TestValidate(unittest.TestCase):
    def test_splits_valid_and_rejected(self):
        ctx = context("student_no,last_name,first_name,Quiz\n23-LN-0001,Ramos,Isay,18\n"
                      "bad,Ramos,Isay,18\n23-LN-0003,Ramos,,18\n23-LN-0004,Ramos,Isay\n")
        ValidateStage().run(ctx)
        self.assertEqual(len(ctx.rows), 1)
        self.assertEqual([row["row_number"] for row in ctx.rejected], [3, 4, 5])

    def test_score_boundaries(self):
        self.assertEqual(parse_score("0", QUIZ), 0)
        self.assertEqual(parse_score(" 20 ", QUIZ), 20)
        for text in ("20.01", "-0.5", "abc", "nan", "inf"):
            with self.subTest(text=text), self.assertRaises(RowError):
                parse_score(text, QUIZ)

    def test_student_number_format(self):
        check_student("23-ln-0001", "Dela Peña", "Ma. Isay-Ann")
        for number in ("23-LN-001", "23-LN-00011", "2023-LN-0001", ""):
            with self.subTest(number=number), self.assertRaises(RowError):
                check_student(number, "Ramos", "Isay")

    def test_wrong_headers_stop_the_run(self):
        names = ["student_no", "last_name", "first_name"]
        for header in (names, names[:2] + ["Quiz"], names + ["Quiz", "Quiz"], names + ["Quiz", "Other"],
                       names + ["Quiz", ""]):
            with self.subTest(header=header), self.assertRaises(SchemaError):
                check_header(header, [QUIZ])

    def test_all_rows_rejected(self):
        with self.assertRaises(RowError):
            ValidateStage().run(context("student_no,last_name,first_name,Quiz\nx,y,z,1\n"))


class TestClean(unittest.TestCase):
    def clean(self, rows):
        ctx = context("student_no,last_name,first_name,Quiz\n" + rows)
        CleanStage().run(ctx)
        return ctx

    def test_tidies_text_and_numbers(self):
        row = self.clean(" 23-ln-0001 ,RAMOS,  isay   mae ,18.5\n").rows[0]
        self.assertEqual((row["student_no"], row["last_name"], row["first_name"], row["scores"]),
                         ("23-LN-0001", "Ramos", "Isay Mae", {1: 18.5}))
        self.assertEqual(tidy_name("McArthur"), "McArthur")

    def test_standard_student_no(self):
        # positive: missing dashes and small letters are fixed
        self.assertEqual(standard_student_no("23ln0001"), "23-LN-0001")
        self.assertEqual(standard_student_no(" 23 LN 0001 "), "23-LN-0001")
        # boundary: an already correct number stays the same
        self.assertEqual(standard_student_no("23-LN-0001"), "23-LN-0001")
        # negative: a wrong length is left for Validate to reject
        self.assertEqual(standard_student_no("23-ln-00011"), "23-LN-00011")

    def test_removes_duplicates_and_keeps_the_first(self):
        ctx = self.clean("23-LN-0001,Ramos,Isay,18\n23-ln-0001,Ramos,Isay,5\n")
        self.assertEqual([row["scores"] for row in ctx.rows], [{1: 18}])
        self.assertEqual(ctx.rejected[0]["stage"], "Clean")

    def test_blank_and_absent_become_missing_but_zero_stays(self):
        ctx = self.clean("23-LN-0001,A,B,\n23-LN-0002,A,B,ABS\n23-LN-0003,A,B,0\n")
        self.assertEqual([row["scores"][1] for row in ctx.rows], [None, None, 0])


class TestProcess(unittest.TestCase):
    def setUp(self):
        self.book = GradeBook([AssessmentGroup("Quizzes", 100, [QUIZ])], get_transmuter("base50"))
        self.row = {"student_no": "23-LN-0001", "last_name": "Ramos", "first_name": "Isay", "scores": {1: 10}}

    def test_computes_grades(self):
        ctx = ImportContext(1, "f", [QUIZ], rows=[self.row])
        ProcessStage(self.book).run(ctx)
        self.assertEqual(ctx.results[0][1]["percent"], 75)

    def test_import_changes_saved_student_and_keeps_others(self):
        saved = [Student("23-LN-0001", "Ramos", "Isay", {1: 20}), Student("23-LN-0002", "Cruz", "Ana", {1: 5})]
        merged = merge_students(saved, [self.row], [QUIZ])
        self.assertEqual([student.scores for student in merged], [{1: 10}, {1: 5}])

    def test_rejects_a_score_above_the_highest(self):
        ctx = ImportContext(1, "f", [QUIZ], rows=[{**self.row, "scores": {1: 21}}])
        with self.assertRaises(ValidationError):
            ProcessStage(self.book).run(ctx)

    def test_only_blank_scores_gives_no_grade(self):
        ctx = ImportContext(1, "f", [QUIZ], rows=[{**self.row, "scores": {1: None}}])
        ProcessStage(self.book).run(ctx)
        self.assertIsNone(ctx.results[0][1]["percent"])


class TestServe(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.grade = {"percent": 74.5, "point": 3.0, "remark": "Passed", "complete": True}

    def test_writes_the_report_file(self):
        results = [(Student("23-LN-0001", "Dela Peña", "Isay"), self.grade)]
        ServeStage(self.folder / "new").run(ImportContext(7, "f", [], results=results))
        text = (self.folder / "new" / "class_7_grades.csv").read_text(encoding="utf-8-sig")
        self.assertIn("23-LN-0001,Dela Peña,Isay,74.50,3.00,Passed,Final", text)

    def test_fails_when_the_folder_cannot_be_made(self):
        blocker = self.folder / "file.txt"
        blocker.write_text("a file, not a folder")
        with self.assertRaises(OSError):
            ServeStage(blocker).run(ImportContext(7, "f", []))

    def test_no_results_writes_header_only(self):
        ServeStage(self.folder).run(ImportContext(7, "f", []))
        text = (self.folder / "class_7_grades.csv").read_text(encoding="utf-8-sig")
        self.assertEqual(len(text.splitlines()), 1)

    def test_formulas_are_made_harmless(self):
        self.assertEqual(rows_to_csv([["=1+1", "+x", "ok"]]).strip(), "'=1+1,'+x,ok")


class TestRunner(unittest.TestCase):
    def test_stage_base_class_is_abstract(self):
        with self.assertRaises(TypeError):
            PipelineStage()

    def test_failure_skips_the_rest(self):
        ctx = ImportContext(1, "f.csv", [QUIZ], source=b"")
        entries, error = runner.run_stages([AcquireStage(), ValidateStage(), CleanStage()], ctx)
        self.assertEqual([entry["status"] for entry in entries], ["failed", "skipped", "skipped"])
        self.assertEqual(error, "The file is empty.")

    def test_unexpected_crash_is_hidden_from_the_user(self):
        with patch.object(AcquireStage, "run", side_effect=ZeroDivisionError("secret")):
            with self.assertLogs("pipeline", "ERROR"):
                _, error = runner.run_stages([AcquireStage()], ImportContext(1, "f", []))
        self.assertNotIn("secret", error)

    def test_command_line_prompt_asks_again(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE classes (id INTEGER)")
        db.execute("INSERT INTO classes VALUES (3)")
        with patch("builtins.input", side_effect=["x", "9", "3"]), patch("builtins.print"):
            self.assertEqual(runner.ask_for_class(db), 3)


class TestStoreAndWholeRun(AppTestCase):
    def setUp(self):
        super().setUp()
        self.class_id = self.make_class(self.register("teacher"))["id"]
        self.db = self.open_db()

    def run_import(self, text):
        return runner.import_scores(self.db, self.class_id, None, "f.csv", text.encode(), self.folder)

    def count(self, table):
        return self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_full_run_saves_everything_and_the_log(self):
        run = self.run_import(HEADER + PERFECT + HALF + "bad,row,x,1,1,1,1,1,1,1,1,1,1\n")
        self.assertEqual(run["status"], "done")
        self.assertEqual([stage["name"] for stage in run["stages"]],
                         ["Acquire", "Validate", "Clean", "Process", "Store", "Serve"])
        self.assertEqual((run["stages"][1]["records_in"], run["stages"][1]["records_out"],
                          run["stages"][1]["errors"]), (3, 2, 1))
        self.assertEqual((self.count("students"), self.count("scores"), self.count("grades")), (2, 20, 2))
        self.assertEqual(runs.latest_run_id(self.db), run["id"])

    def test_importing_twice_does_not_duplicate(self):
        self.run_import(HEADER + PERFECT)
        self.run_import(HEADER + PERFECT)
        self.assertEqual((self.count("enrollments"), self.count("scores")), (1, 10))

    def test_failed_run_saves_only_the_log(self):
        run = self.run_import("student_no,last_name,first_name,Nope\n23-LN-0001,A,B,1\n")
        self.assertEqual((run["status"], self.count("students"), self.count("pipeline_runs")), ("failed", 0, 1))

    def test_store_rolls_back_when_one_statement_fails(self):
        row = {"student_no": "23-LN-0001", "last_name": "A", "first_name": "B", "scores": {}}
        with patch.object(records, "save_grades", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                StoreStage(self.db).run(ImportContext(self.class_id, "f", [], rows=[row]))
        self.assertEqual(self.count("students"), 0)

    def test_store_with_no_rows_saves_nothing(self):
        StoreStage(self.db).run(ImportContext(self.class_id, "f", []))
        self.assertEqual((self.count("students"), self.count("grades")), (0, 0))

    def test_file_without_a_column_keeps_saved_scores(self):
        self.run_import(HEADER + PERFECT)
        self.run_import("student_no,last_name,first_name,Quiz 1\n23-LN-0001,Ramos,Isay,5\n")
        self.assertEqual(self.count("scores"), 10)


if __name__ == "__main__":
    unittest.main()
