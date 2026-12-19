"""Classes and their setup: criteria and assessments."""

import math
import secrets
import sqlite3

from models.errors import ConflictError, NotFoundError, ValidationError
from models.grading import validate_criteria
from models.transmutation import get_transmuter
from pipeline.validate import REQUIRED_COLUMNS
from services import records

CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no O/0, I/1 or L, which look alike
CLASS_FIELDS = {"course_code": 20, "title": 80, "section": 20, "term": 40}

# (criterion, weight, [(assessment, highest score)]) inside each grading period.
STANDARD_LAYOUT = (
    ("Midterm", 50, (
        ("Quizzes", 30, (("Quiz 1", 20), ("Quiz 2", 25))),
        ("Activities", 30, (("Activity 1", 50), ("Activity 2", 50))),
        ("Exam", 40, (("Midterm Exam", 100),)),
    )),
    ("Finals", 50, (
        ("Quizzes", 30, (("Quiz 3", 20), ("Quiz 4", 25))),
        ("Activities", 30, (("Activity 3", 50), ("Activity 4", 50))),
        ("Exam", 40, (("Final Exam", 100),)),
    )),
)


def check_class_fields(data: dict) -> dict:
    values = {}
    for field, longest in CLASS_FIELDS.items():
        text = data.get(field)
        label = field.replace("_", " ").capitalize()
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= longest:
            raise ValidationError(f"{label} is required, up to {longest} characters.")
        values[field] = " ".join(text.split())
    values["transmutation"] = get_transmuter(data.get("transmutation")).key
    return values


def new_join_code(db) -> str:
    """Make random codes until one is not used by another class."""
    while True:
        code = "".join(secrets.choice(CODE_LETTERS) for _ in range(6))
        if not db.execute("SELECT 1 FROM classes WHERE join_code = ?", (code,)).fetchone():
            return code


def create_class(db, instructor_id: int, data: dict) -> int:
    """Create a class that starts with the standard midterm and finals layout."""
    values = check_class_fields(data)
    try:
        with db:
            class_id = db.execute(
                "INSERT INTO classes (instructor_id, course_code, title, section, term, transmutation,"
                " join_code) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (instructor_id, *values.values(), new_join_code(db))).lastrowid
            for position, (period, weight, groups) in enumerate(STANDARD_LAYOUT):
                period_id = _insert_criterion(db, class_id, None, period, weight, position)
                for order, (name, share, items) in enumerate(groups):
                    group_id = _insert_criterion(db, class_id, period_id, name, share, order)
                    for item, max_score in items:
                        db.execute("INSERT INTO assessments (class_id, criterion_id, name, max_score)"
                                   " VALUES (?, ?, ?, ?)", (class_id, group_id, item, max_score))
    except sqlite3.IntegrityError as exc:
        raise ConflictError("You already have this course, section and term.") from exc
    return class_id


def _insert_criterion(db, class_id, parent_id, name, weight, position) -> int:
    return db.execute("INSERT INTO criteria (class_id, parent_id, name, weight, position)"
                      " VALUES (?, ?, ?, ?, ?)", (class_id, parent_id, name, weight, position)).lastrowid


def update_class(db, class_id: int, data: dict) -> None:
    values = check_class_fields(data)
    try:
        with db:
            db.execute("UPDATE classes SET course_code = ?, title = ?, section = ?, term = ?,"
                       " transmutation = ? WHERE id = ?", (*values.values(), class_id))
            records.recompute(db, class_id)
    except sqlite3.IntegrityError as exc:
        raise ConflictError("You already have this course, section and term.") from exc


def delete_class(db, class_id: int) -> None:
    with db:
        db.execute("DELETE FROM classes WHERE id = ?", (class_id,))


def list_classes(db, user: dict) -> list:
    """An instructor gets the classes they teach; a student gets the ones they take."""
    if user["role"] == "instructor":
        rows = db.execute(
            "SELECT c.*, u.full_name AS instructor,"
            " (SELECT COUNT(*) FROM enrollments e WHERE e.class_id = c.id) AS students,"
            " (SELECT AVG(percent) FROM grades g WHERE g.class_id = c.id) AS average,"
            " (SELECT COUNT(*) FROM grades g WHERE g.class_id = c.id AND g.remark = 'Failed') AS failed,"
            " (SELECT COUNT(*) FROM grades g WHERE g.class_id = c.id AND g.remark = 'Incomplete') AS incomplete"
            " FROM classes c JOIN users u ON u.id = c.instructor_id"
            " WHERE c.instructor_id = ? ORDER BY c.id DESC", (user["id"],))
        return [dict(row) for row in rows]
    rows = db.execute(
        "SELECT c.id, c.course_code, c.title, c.section, c.term, u.full_name AS instructor,"
        " g.percent, g.point, g.remark, g.complete"
        " FROM classes c JOIN users u ON u.id = c.instructor_id"
        " JOIN grades g ON g.class_id = c.id WHERE g.student_id = ? ORDER BY c.course_code, c.id",
        (user["student_id"],))
    return [{**dict(row), "complete": bool(row["complete"])} for row in rows]


def get_setup(db, class_id: int) -> list:
    """The criteria tree with ids, in the shape the setup form edits."""
    items, children = {}, {}
    for row in db.execute("SELECT * FROM assessments WHERE class_id = ? ORDER BY id", (class_id,)):
        items.setdefault(row["criterion_id"], []).append(
            {"id": row["id"], "name": row["name"], "max_score": row["max_score"]})
    for row in db.execute("SELECT * FROM criteria WHERE class_id = ? ORDER BY position", (class_id,)):
        children.setdefault(row["parent_id"], []).append(row)

    def build(parent_id):
        return [{"id": row["id"], "name": row["name"], "weight": row["weight"],
                 "children": build(row["id"]), "assessments": items.get(row["id"], [])}
                for row in children.get(parent_id, [])]

    return build(None)


def save_criteria(db, class_id: int, nodes) -> None:
    """Replace the criteria tree. Nodes with an id are updated, others are added."""
    validate_criteria(nodes)
    existing = {row["id"] for row in
                db.execute("SELECT id FROM criteria WHERE class_id = ?", (class_id,))}
    in_use = {row["criterion_id"] for row in
              db.execute("SELECT criterion_id FROM assessments WHERE class_id = ?", (class_id,))}
    kept = set()

    def save(level, parent_id):
        for position, node in enumerate(level):
            node_id, name, children = node.get("id"), node["name"].strip(), node.get("children") or []
            if node_id is None:
                node_id = _insert_criterion(db, class_id, parent_id, name, node["weight"], position)
            elif not isinstance(node_id, int) or node_id not in existing or node_id in kept:
                raise ValidationError(f'"{name}" does not belong to this class.')
            else:
                db.execute("UPDATE criteria SET parent_id = ?, name = ?, weight = ?, position = ?"
                           " WHERE id = ?", (parent_id, name, node["weight"], position, node_id))
            kept.add(node_id)
            if children and node_id in in_use:
                raise ConflictError(f'"{name}" has assessments, so it cannot also have sub-criteria.')
            save(children, node_id)

    with db:
        save(nodes, None)
        removed = existing - kept
        if removed & in_use:
            raise ConflictError("Delete or move the assessments of a criterion before removing it.")
        db.executemany("DELETE FROM criteria WHERE id = ?", [(node_id,) for node_id in removed])
        records.recompute(db, class_id)


def check_assessment(db, class_id: int, data: dict) -> tuple:
    name = data.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40 or "," in name:
        raise ValidationError("Assessment name is required, up to 40 characters, without commas.")
    name = " ".join(name.split())
    if name.lower() in REQUIRED_COLUMNS:
        raise ValidationError(f'"{name}" is used for a student column. Choose another name.')
    max_score = data.get("max_score")
    if (isinstance(max_score, bool) or not isinstance(max_score, (int, float))
            or not math.isfinite(max_score) or not 0 < max_score <= 1000):
        raise ValidationError("Highest score must be a number from 1 to 1000.")
    criterion_id = data.get("criterion_id")
    valid = isinstance(criterion_id, int) and db.execute(
        "SELECT 1 FROM criteria c WHERE c.id = ? AND c.class_id = ?"
        " AND NOT EXISTS (SELECT 1 FROM criteria k WHERE k.parent_id = c.id)",
        (criterion_id, class_id)).fetchone()
    if not valid:
        raise ValidationError("Choose a criterion of this class that has no sub-criteria.")
    return criterion_id, name, max_score


def create_assessment(db, class_id: int, data: dict) -> int:
    values = check_assessment(db, class_id, data)
    try:
        with db:
            assessment_id = db.execute(
                "INSERT INTO assessments (class_id, criterion_id, name, max_score) VALUES (?, ?, ?, ?)",
                (class_id, *values)).lastrowid
            records.recompute(db, class_id)
    except sqlite3.IntegrityError as exc:
        raise ConflictError("This class already has an assessment with that name.") from exc
    return assessment_id


def get_assessment(db, assessment_id: int) -> dict:
    row = db.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
    if row is None:
        raise NotFoundError("Assessment not found.")
    return dict(row)


def update_assessment(db, assessment: dict, data: dict) -> None:
    criterion_id, name, max_score = check_assessment(db, assessment["class_id"], data)
    highest = db.execute("SELECT MAX(value) AS value FROM scores WHERE assessment_id = ?",
                         (assessment["id"],)).fetchone()["value"]
    if highest is not None and highest > max_score:
        raise ConflictError(f"A student already has {highest:g} in {name}, above the new highest score.")
    try:
        with db:
            db.execute("UPDATE assessments SET criterion_id = ?, name = ?, max_score = ? WHERE id = ?",
                       (criterion_id, name, max_score, assessment["id"]))
            records.recompute(db, assessment["class_id"])
    except sqlite3.IntegrityError as exc:
        raise ConflictError("This class already has an assessment with that name.") from exc


def delete_assessment(db, assessment: dict) -> None:
    with db:
        db.execute("DELETE FROM assessments WHERE id = ?", (assessment["id"],))
        records.recompute(db, assessment["class_id"])
