"""Run the same ten checks on the slop version and on the engineered version.

    python ai-slop/compare_tests.py

The slop version is expected to fail most of them; that is the point. These
checks are outside tests/ so that the real test suite stays green.
"""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from models.errors import AppError
from models.grading import Assessment, AssessmentGroup, GradeBook
from models.transmutation import get_transmuter
from pipeline.acquire import AcquireStage
from pipeline.base import ImportContext
from pipeline.clean import CleanStage
from pipeline.process import ProcessStage
from pipeline.serve import ServeStage
from pipeline.validate import ValidateStage

HEADER = "student_no,last_name,first_name,Quiz 1,Exam\n"
GOOD = "23-LN-0001,Ramos,Isay,20,90\n"


def run_slop(path, folder):
    spec = importlib.util.spec_from_file_location("slop_grades", HERE / "grades.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output = Path(folder) / "report.csv"
    return module.process(str(path), str(output)), output.read_text()


def run_engineered(path, folder):
    quiz, exam = Assessment(1, "Quiz 1", 20), Assessment(2, "Exam", 100)
    gradebook = GradeBook([AssessmentGroup("Quizzes", 40, [quiz]), AssessmentGroup("Exam", 60, [exam])],
                          get_transmuter("base50"))
    context = ImportContext(1, path.name, [quiz, exam], source=path)
    for stage in (AcquireStage(), ValidateStage(), CleanStage(), ProcessStage(gradebook), ServeStage(folder)):
        stage.run(context)
    results = [{"student_no": student.student_no, "percent": grade["percent"], "remark": grade["remark"]}
               for student, grade in context.results]
    return results, (Path(folder) / "class_1_grades.csv").read_text(encoding="utf-8-sig")


class Checks:
    """The checks. Each subclass sets the version to run."""

    version = None

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)

    def grade(self, text, encoding="utf-8"):
        path = Path(self._temp.name) / "scores.csv"
        path.write_text(text, encoding=encoding)
        return type(self).version(path, self._temp.name)

    def numbers(self, text):
        return [row["student_no"] for row in self.grade(text)[0]]

    def test_01_computes_a_correct_file(self):
        results, _ = self.grade(HEADER + GOOD)
        self.assertAlmostEqual(results[0]["percent"], 97.0)

    def test_02_rejects_a_score_above_the_highest(self):
        self.assertEqual(self.numbers(HEADER + GOOD + "23-LN-0002,Manalo,Lito,25,90\n"), ["23-LN-0001"])

    def test_03_rejects_a_negative_score(self):
        self.assertEqual(self.numbers(HEADER + GOOD + "23-LN-0002,Manalo,Lito,-5,90\n"), ["23-LN-0001"])

    def test_04_one_bad_cell_does_not_stop_the_file(self):
        self.assertEqual(self.numbers(HEADER + "23-LN-0002,Manalo,Lito,l8,90\n" + GOOD), ["23-LN-0001"])

    def test_05_blank_score_is_missing(self):
        results, _ = self.grade(HEADER + GOOD + "23-LN-0002,Manalo,Lito,,90\n")
        self.assertAlmostEqual(results[1]["percent"], 77.0)

    def test_06_keeps_one_row_per_student(self):
        self.assertEqual(self.numbers(HEADER + GOOD + GOOD), ["23-LN-0001"])

    def test_07_rounds_74_5_up_to_passing(self):
        results, _ = self.grade(HEADER + "23-LN-0001,Ramos,Isay,8,55\n")
        self.assertAlmostEqual(results[0]["percent"], 74.5)
        self.assertEqual(results[0]["remark"], "Passed")

    def test_08_reads_a_file_saved_by_excel(self):
        results, _ = self.grade(HEADER + GOOD, encoding="utf-8-sig")
        self.assertEqual(results[0]["student_no"], "23-LN-0001")

    def test_09_explains_a_missing_column(self):
        with self.assertRaisesRegex(AppError, "Missing column: first_name"):
            self.grade("student_no,last_name,Quiz 1,Exam\n23-LN-0001,Ramos,20,90\n")

    def test_10_formula_name_is_not_exported(self):
        _, report = self.grade(HEADER + GOOD + "23-LN-0002,=1+1,Lito,20,90\n")
        self.assertNotIn(",=1+1", report)


class SlopVersion(Checks, unittest.TestCase):
    version = staticmethod(run_slop)


class EngineeredVersion(Checks, unittest.TestCase):
    version = staticmethod(run_engineered)


def main():
    for case in (SlopVersion, EngineeredVersion):
        print(f"\n{case.__name__}")
        passed = 0
        for test in unittest.defaultTestLoader.loadTestsFromTestCase(case):
            result = unittest.TestResult()
            test.run(result)
            passed += result.wasSuccessful()
            name = test.id().split("test_")[-1].replace("_", " ")
            print(f"  {'PASS' if result.wasSuccessful() else 'FAIL'}  {name}")
        print(f"  {passed} of 10 checks passed")


if __name__ == "__main__":
    main()
