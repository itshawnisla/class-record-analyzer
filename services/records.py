"""Students, scores and grades in the database."""

from models.errors import NotFoundError, ValidationError
from models.grading import Assessment, AssessmentGroup, CriteriaGroup, GradeBook, Student
from models.transmutation import get_transmuter
from pipeline.process import compute_grades, given_assessments


def get_class(db, class_id: int) -> dict:
    row = db.execute("SELECT c.*, u.full_name AS instructor FROM classes c"
                     " JOIN users u ON u.id = c.instructor_id WHERE c.id = ?", (class_id,)).fetchone()
    if row is None:
        raise NotFoundError("Class not found.")
    return dict(row)


def find_class_by_code(db, code: str) -> int:
    row = db.execute("SELECT id FROM classes WHERE join_code = ?", (code.strip().upper(),)).fetchone()
    if row is None:
        raise ValidationError("No class has that class code.")
    return row["id"]


# ---- Loading domain objects ----

def load_assessments(db, class_id: int) -> list:
    rows = db.execute("SELECT id, name, max_score FROM assessments WHERE class_id = ? ORDER BY id",
                      (class_id,))
    return [Assessment(row["id"], row["name"], row["max_score"]) for row in rows]


def load_criteria(db, class_id: int) -> list:
    """Return the criteria tree as nested GradeComponent objects."""
    assessments = {}
    for row in db.execute("SELECT * FROM assessments WHERE class_id = ? ORDER BY id", (class_id,)):
        item = Assessment(row["id"], row["name"], row["max_score"])
        assessments.setdefault(row["criterion_id"], []).append(item)
    children = {}
    for row in db.execute("SELECT * FROM criteria WHERE class_id = ? ORDER BY position", (class_id,)):
        children.setdefault(row["parent_id"], []).append(row)

    def build(parent_id):
        nodes = []
        for row in children.get(parent_id, []):
            if row["id"] in children:
                node = CriteriaGroup(row["name"], row["weight"], build(row["id"]))
            else:
                node = AssessmentGroup(row["name"], row["weight"], assessments.get(row["id"], []))
            nodes.append(node)
        return nodes

    return build(None)


def load_gradebook(db, class_id: int) -> GradeBook:
    rule = get_transmuter(get_class(db, class_id)["transmutation"])
    return GradeBook(load_criteria(db, class_id), rule)


def load_students(db, class_id: int) -> list:
    """Every enrolled student with their scores in this class, by name."""
    scores = {}
    for row in db.execute("SELECT s.* FROM scores s JOIN assessments a ON a.id = s.assessment_id"
                          " WHERE a.class_id = ?", (class_id,)):
        scores.setdefault(row["student_id"], {})[row["assessment_id"]] = row["value"]
    rows = db.execute("SELECT s.* FROM students s JOIN enrollments e ON e.student_id = s.id"
                      " WHERE e.class_id = ? ORDER BY s.last_name, s.first_name, s.student_no", (class_id,))
    return [Student(row["student_no"], row["last_name"], row["first_name"], scores.get(row["id"]))
            for row in rows]


# ---- Saving. The caller opens the transaction with "with db:". ----

def find_or_create_student(db, student_no, last_name, first_name) -> int:
    """A name already on record is kept; a file cannot rename a student."""
    db.execute("INSERT INTO students (student_no, last_name, first_name) VALUES (?, ?, ?)"
               " ON CONFLICT (student_no) DO NOTHING", (student_no, last_name, first_name))
    return db.execute("SELECT id FROM students WHERE student_no = ?", (student_no,)).fetchone()["id"]


def enroll(db, class_id: int, student_id: int) -> bool:
    """Return False when the student is already in the class."""
    cursor = db.execute("INSERT INTO enrollments (class_id, student_id) VALUES (?, ?)"
                        " ON CONFLICT DO NOTHING", (class_id, student_id))
    return cursor.rowcount == 1


def save_scores(db, student_id: int, scores: dict) -> None:
    for assessment_id, value in scores.items():
        if value is None:
            db.execute("DELETE FROM scores WHERE assessment_id = ? AND student_id = ?",
                       (assessment_id, student_id))
        else:
            db.execute("INSERT INTO scores (assessment_id, student_id, value) VALUES (?, ?, ?)"
                       " ON CONFLICT (assessment_id, student_id) DO UPDATE SET value = excluded.value",
                       (assessment_id, student_id, value))


def save_grades(db, class_id: int, results: list) -> None:
    db.execute("DELETE FROM grades WHERE class_id = ?", (class_id,))
    db.executemany(
        "INSERT INTO grades (class_id, student_id, percent, point, remark, complete)"
        " VALUES (?, (SELECT id FROM students WHERE student_no = ?), ?, ?, ?, ?)",
        [(class_id, student.student_no, grade["percent"], grade["point"], grade["remark"],
          grade["complete"]) for student, grade in results])


def compute_class(db, class_id: int) -> list:
    """(Student, grade) tuples for the whole class, computed from saved scores."""
    return compute_grades(load_students(db, class_id), load_gradebook(db, class_id))


def recompute(db, class_id: int) -> None:
    """Refresh stored grades after the setup, a score or the class list changes."""
    save_grades(db, class_id, compute_class(db, class_id))


# ---- Reading for the API ----

def list_records(db, class_id: int) -> list:
    """One dictionary per student: name, scores by assessment id, and grade."""
    ids = {row["student_no"]: row["id"] for row in db.execute(
        "SELECT s.id, s.student_no FROM students s JOIN enrollments e ON e.student_id = s.id"
        " WHERE e.class_id = ?", (class_id,))}
    grades = {row["student_id"]: row for row in
              db.execute("SELECT * FROM grades WHERE class_id = ?", (class_id,))}
    records = []
    for student in load_students(db, class_id):
        student_id = ids[student.student_no]
        grade = grades[student_id]
        records.append({
            "id": student_id, "student_no": student.student_no, "name": student.full_name,
            "scores": student.scores, "percent": grade["percent"], "point": grade["point"],
            "remark": grade["remark"], "complete": bool(grade["complete"]),
        })
    return records


def get_student(db, class_id: int, student_id: int) -> dict:
    row = db.execute("SELECT s.* FROM students s JOIN enrollments e ON e.student_id = s.id"
                     " WHERE e.class_id = ? AND s.id = ?", (class_id, student_id)).fetchone()
    if row is None:
        raise NotFoundError("That student is not in this class.")
    return dict(row)


def student_breakdown(db, class_id: int, student_id: int) -> dict:
    """One student's grade with every step of the computation."""
    student_no = get_student(db, class_id, student_id)["student_no"]
    students = load_students(db, class_id)
    student = next(one for one in students if one.student_no == student_no)
    grade = load_gradebook(db, class_id).grade(student, given_assessments(students))
    return {"student": {"id": student_id, "student_no": student_no, "name": student.full_name}, **grade}


def update_scores(db, class_id: int, student_id: int, changes) -> None:
    """Apply {assessment id: score or null} from the edit form."""
    student = get_student(db, class_id, student_id)
    if not isinstance(changes, dict) or not changes:
        raise ValidationError("Send at least one score to change.")
    assessments = {str(item.id): item for item in load_assessments(db, class_id)}
    checked = Student(student["student_no"], student["last_name"], student["first_name"])
    values = {}
    for key, value in changes.items():
        if key not in assessments:
            raise ValidationError("One of the assessments is not part of this class.")
        item = assessments[key]
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            raise ValidationError(f"{item.name} must be a number, or blank for no score.")
        checked.set_score(item, value)
        values[item.id] = value
    with db:
        save_scores(db, student_id, values)
        recompute(db, class_id)


def remove_student(db, class_id: int, student_id: int) -> None:
    get_student(db, class_id, student_id)
    with db:
        db.execute("DELETE FROM scores WHERE student_id = ? AND assessment_id IN"
                   " (SELECT id FROM assessments WHERE class_id = ?)", (student_id, class_id))
        db.execute("DELETE FROM enrollments WHERE class_id = ? AND student_id = ?", (class_id, student_id))
        recompute(db, class_id)
