"""Transmutation, point scale, criteria tree, students and statistics."""

import unittest

from models.errors import ValidationError
from models.grading import (Assessment, AssessmentGroup, CriteriaGroup, GradeBook, Student,
                            validate_criteria)
from models.scale import remark_for, round_half_up, to_point
from models.statistics import median, standard_deviation, summarize
from models.transmutation import Base50, Base60, Transmuter, ZeroBased, get_transmuter


class TestTransmutation(unittest.TestCase):
    def test_each_subclass_uses_its_own_formula(self):
        expected = {"zero": 80, "base50": 90, "base60": 92}
        for key, grade in expected.items():
            with self.subTest(rule=key):
                self.assertAlmostEqual(get_transmuter(key).apply(40, 50), grade)

    def test_boundaries_zero_and_perfect(self):
        self.assertEqual(Base50().apply(0, 20), 50)
        self.assertEqual(Base60().apply(0, 20), 60)
        self.assertEqual(ZeroBased().apply(20, 20), 100)

    def test_inherited_check_rejects_impossible_scores(self):
        for earned, possible in ((21, 20), (-1, 20), (0, 0)):
            with self.subTest(earned=earned), self.assertRaises(ValidationError):
                Base50().apply(earned, possible)

    def test_base_class_cannot_be_created(self):
        with self.assertRaises(TypeError):
            Transmuter()

    def test_formula_text(self):
        self.assertEqual(Base50().formula(38, 45), "38 / 45 × 50 + 50")

    def test_unknown_rule(self):
        with self.assertRaises(ValidationError):
            get_transmuter("curve")


class TestScale(unittest.TestCase):
    def test_boundaries(self):
        for percent, point in ((100, 1.0), (97, 1.0), (96.5, 1.0), (96.49, 1.25), (75, 3.0),
                               (74.5, 3.0), (74.49, 5.0), (0, 5.0)):
            with self.subTest(percent=percent):
                self.assertEqual(to_point(percent), point)

    def test_rounds_half_up_and_removes_float_noise(self):
        self.assertEqual(round_half_up(84.5), 85)
        self.assertEqual(round_half_up(2.675, 2), 2.68)
        self.assertEqual(round_half_up(74.49999999999999), 75)

    def test_remark(self):
        self.assertEqual(remark_for(3.0), "Passed")
        self.assertEqual(remark_for(5.0), "Failed")


class TestGrading(unittest.TestCase):
    def setUp(self):
        self.quiz = Assessment(1, "Quiz", 20)
        self.exam = Assessment(2, "Exam", 100)
        self.final = Assessment(3, "Final", 100)
        midterm = CriteriaGroup("Midterm", 50, [AssessmentGroup("Quizzes", 40, [self.quiz]),
                                                AssessmentGroup("Exam", 60, [self.exam])])
        self.book = GradeBook([midterm, AssessmentGroup("Finals", 50, [self.final])], get_transmuter("base50"))

    def grade(self, scores, given=frozenset({1, 2, 3})):
        return self.book.grade(Student("23-LN-0001", "Ramos", "Isay", scores), given)

    def test_nested_weights(self):
        # Midterm = 100 × 40% + 95 × 60% = 97. Final = 97 × 50% + 80 × 50% = 88.5.
        result = self.grade({1: 20, 2: 90, 3: 60})
        self.assertEqual((result["percent"], result["point"], result["remark"]), (88.5, 1.75, "Passed"))
        self.assertAlmostEqual(result["breakdown"]["children"][0]["percent"], 97)
        self.assertTrue(result["complete"])

    def test_missing_score_counts_as_zero(self):
        result = self.grade({1: 20, 2: 90})
        self.assertEqual(result["percent"], 73.5)
        self.assertIsNone(result["breakdown"]["children"][1]["items"][0]["score"])

    def test_assessment_nobody_took_is_left_out(self):
        result = self.grade({1: 20, 2: 90}, given={1, 2})
        self.assertEqual(result["percent"], 97)
        self.assertFalse(result["complete"])

    def test_no_scores_yet(self):
        result = self.grade({}, given=set())
        self.assertIsNone(result["percent"])
        self.assertEqual(result["remark"], "No grade yet")

    def test_private_scores_change_only_through_set_score(self):
        student = Student("23-LN-0001", "Ramos", "Isay", {1: 10})
        student.scores[1] = 99
        self.assertEqual(student.scores, {1: 10})
        self.assertFalse(hasattr(student, "__scores"))
        student.set_score(self.quiz, 20)
        self.assertEqual(student.scores, {1: 20})
        student.set_score(self.quiz, None)
        self.assertEqual(student.scores, {})
        with self.assertRaises(ValidationError):
            student.set_score(self.quiz, 20.5)
        self.assertEqual(student.full_name, "Ramos, Isay")


class TestValidateCriteria(unittest.TestCase):
    def test_accepts_nested_tree(self):
        validate_criteria([{"name": "All", "weight": 100, "children": [
            {"name": "A", "weight": 33.3}, {"name": "B", "weight": 66.7}]}])

    def test_rejects_bad_trees(self):
        leaf = {"name": "A", "weight": 100}
        deep = {"name": "1", "weight": 100, "children": [{"name": "2", "weight": 100, "children": [
            {"name": "3", "weight": 100, "children": [leaf]}]}]}
        bad = {"not a list": "x", "empty": [], "not 100": [{"name": "A", "weight": 99}],
               "no name": [{"name": " ", "weight": 100}], "text weight": [{"name": "A", "weight": "100"}],
               "nan weight": [{"name": "A", "weight": float("nan")}],
               "same name": [{"name": "A", "weight": 50}, {"name": "a", "weight": 50}],
               "nested not 100": [{**leaf, "children": [{"name": "B", "weight": 10}]}], "too deep": [deep]}
        for reason, tree in bad.items():
            with self.subTest(reason), self.assertRaises(ValidationError):
                validate_criteria(tree)


class TestStatistics(unittest.TestCase):
    def test_median_odd_and_even(self):
        self.assertEqual(median([3, 1, 2]), 2)
        self.assertEqual(median([4, 1, 3, 2]), 2.5)

    def test_standard_deviation(self):
        self.assertEqual(standard_deviation([2, 4, 4, 4, 5, 5, 7, 9]), 2)

    def test_summary(self):
        result = summarize([(98, 1.0), (75, 3.0), (60, 5.0), (None, None)])
        self.assertEqual((result["students"], result["graded"], result["passed"], result["failed"]), (4, 3, 2, 1))
        self.assertEqual(result["passing_rate"], 66.7)
        self.assertEqual(sum(row["count"] for row in result["distribution"]), 3)

    def test_empty_class(self):
        self.assertIsNone(summarize([])["mean"])


if __name__ == "__main__":
    unittest.main()
