"""Grading criteria as a tree, and the computation that walks it.

A class can be graded as  Midterm 50% (Quizzes 30%, Activities 30%, Exam 40%)
and Finals 50% (...). Criteria can contain criteria, so compute() is recursive.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from models.errors import ValidationError
from models.scale import INCOMPLETE, PASSING_POINT, remark_for, round_half_up, to_point
from models.transmutation import Transmuter

MAX_DEPTH = 3


@dataclass(frozen=True)
class Assessment:
    id: int
    name: str
    max_score: float


class GradeComponent(ABC):
    """Anything that has a name, a weight and can compute its own grade."""

    def __init__(self, name: str, weight: float):
        self.name = name
        self.weight = weight

    @abstractmethod
    def compute(self, scores: dict, given: set, rule: Transmuter) -> dict:
        """Return a breakdown dictionary; 'percent' is None when not yet graded.

        scores maps assessment id to the student's score (missing = no entry).
        given holds the ids of assessments that at least one student has taken.
        """


class AssessmentGroup(GradeComponent):
    """A criterion that directly holds quizzes, exams and so on (a leaf)."""

    def __init__(self, name, weight, assessments=()):
        super().__init__(name, weight)
        self.assessments = list(assessments)

    def compute(self, scores, given, rule):
        items, earned, possible = [], 0, 0
        for assessment in self.assessments:
            if assessment.id not in given:
                continue  # nobody has taken it yet, so it must not pull grades down
            score = scores.get(assessment.id)
            items.append({"name": assessment.name, "score": score,
                          "max_score": assessment.max_score})
            earned += score or 0  # a missing score counts as zero
            possible += assessment.max_score
        result = {"name": self.name, "weight": self.weight, "items": items,
                  "children": [], "percent": None, "formula": None,
                  "complete": bool(items) and len(items) == len(self.assessments)}
        if items:
            result["percent"] = rule.apply(earned, possible)
            result["formula"] = rule.formula(earned, possible)
        return result


class CriteriaGroup(GradeComponent):
    """A criterion made of smaller criteria, such as Midterm."""

    def __init__(self, name, weight, children=()):
        super().__init__(name, weight)
        self.children = list(children)

    def compute(self, scores, given, rule):
        # Recursive case: ask every child for its grade. A child may be another
        # CriteriaGroup. The base case is AssessmentGroup.compute().
        parts = [child.compute(scores, given, rule) for child in self.children]
        graded = [part for part in parts if part["percent"] is not None]
        total_weight = sum(part["weight"] for part in graded)
        percent = formula = None
        if total_weight > 0:
            percent = sum(part["percent"] * part["weight"] for part in graded) / total_weight
            terms = " + ".join(
                f"{round_half_up(part['percent'], 2):g} × {part['weight']:g}%" for part in graded)
            formula = terms if abs(total_weight - 100) < 0.001 else f"({terms}) / {total_weight:g}%"
        return {"name": self.name, "weight": self.weight, "items": [],
                "children": parts, "percent": percent, "formula": formula,
                "complete": bool(parts) and all(part["complete"] for part in parts)}


class Student:
    """A student on the class list together with their scores."""

    def __init__(self, student_no: str, last_name: str, first_name: str, scores=None):
        self.student_no = student_no
        self.last_name = last_name
        self.first_name = first_name
        self.__scores = dict(scores or {})  # private: change it only with set_score()

    @property
    def full_name(self) -> str:
        return f"{self.last_name}, {self.first_name}"

    @property
    def scores(self) -> dict:
        return dict(self.__scores)

    def set_score(self, assessment: Assessment, value) -> None:
        if value is None:
            self.__scores.pop(assessment.id, None)
            return
        if not 0 <= value <= assessment.max_score:
            raise ValidationError(f"{assessment.name} must be from 0 to {assessment.max_score:g}.")
        self.__scores[assessment.id] = value


class GradeBook:
    """Computes grades for one class using its criteria and transmutation rule."""

    def __init__(self, criteria: list, rule: Transmuter):
        self._root = CriteriaGroup("Final grade", 100, criteria)
        self._rule = rule

    def grade(self, student: Student, given: set) -> dict:
        scores = student.scores
        breakdown = self._root.compute(scores, given, self._rule)
        missing = sorted(missing_items(breakdown))
        result = {"percent": None, "point": None, "remark": "No grade yet",
                  "complete": breakdown["complete"], "breakdown": breakdown,
                  "missing": missing, "standing": None, "pending": []}
        if breakdown["percent"] is None:
            return result
        # The point comes from the 2-decimal value, so it agrees with what is shown.
        result["percent"] = round_half_up(breakdown["percent"], 2)
        result["point"] = to_point(result["percent"])
        result["remark"] = remark_for(result["point"])
        if missing:
            # Class standing: the same computation with this student's missing work left out.
            submitted = {item for item in given if item in scores}
            standing = self._root.compute(scores, submitted, self._rule)["percent"]
            if standing is not None:
                result["standing"] = round_half_up(standing, 2)
                if to_point(result["standing"]) <= PASSING_POINT:
                    result["remark"] = INCOMPLETE
        elif not result["complete"] and result["point"] <= PASSING_POINT:
            # Requirements not given yet (e.g. no final exam yet): passing so far is INC.
            result["standing"] = result["percent"]
            result["remark"] = INCOMPLETE
        result["pending"] = sorted(pending_items(self._root, given))
        return result


def pending_items(component, given: set) -> set:
    """Names of the assessments nobody has taken yet. Recursive, like the tree."""
    if isinstance(component, AssessmentGroup):
        return {item.name for item in component.assessments if item.id not in given}
    names = set()
    for child in component.children:
        names |= pending_items(child, given)
    return names


def missing_items(node: dict) -> set:
    """Names of the assessments this student has no score in. Recursive, like the tree."""
    names = {item["name"] for item in node["items"] if item["score"] is None}
    for child in node["children"]:
        names |= missing_items(child)
    return names


def validate_criteria(nodes, depth: int = 1) -> None:
    """Check a criteria tree sent by the browser. Recursive, like the tree."""
    if not isinstance(nodes, list) or not nodes:
        raise ValidationError("Add at least one criterion.")
    if depth > MAX_DEPTH:
        raise ValidationError(f"Criteria can be nested up to {MAX_DEPTH} levels only.")
    names = set()
    total = 0
    for node in nodes:
        name = node.get("name") if isinstance(node, dict) else None
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
            raise ValidationError("Each criterion needs a name of 1 to 40 characters.")
        name = name.strip()
        if name.lower() in names:
            raise ValidationError(f'"{name}" is listed twice in the same group.')
        names.add(name.lower())
        weight = node.get("weight")
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not 0 < weight <= 100:
            raise ValidationError(f'The weight of "{name}" must be more than 0, up to 100.')
        total += weight
        if node.get("children"):
            validate_criteria(node["children"], depth + 1)
    if abs(total - 100) > 0.001:
        raise ValidationError(
            f"Weights in the same group must add up to 100%. They add up to {total:g}%.")
