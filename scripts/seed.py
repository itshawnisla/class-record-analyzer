"""Fill an empty database with made-up sample data.

    python -m scripts.seed           create the sample data if there is none
    python -m scripts.seed --reset   delete everything and create it again

Scores go in through the real pipeline, so every class also has a run log.
"""

import argparse
import csv
import io
import random
from pathlib import Path

from dotenv import load_dotenv

from pipeline.run import OUTPUT_FOLDER, SAMPLE_FILE, import_scores
from services import accounts, classes, database, records

SAMPLE_PASSWORD = "Sample!2026"  # for the made-up accounts only
INSTRUCTORS = 20
STUDENTS = 60
CLASS_SIZE = 24

FIRST_NAMES = ("Althea", "Benjo", "Carmela", "Dindo", "Elaiza", "Fermin", "Gwyneth", "Hernan", "Isay",
               "Jomar", "Katrina", "Lito", "Maricel", "Nilo", "Odessa", "Paolo", "Queenie", "Rodel",
               "Shaira", "Tonton")
LAST_NAMES = ("Abalos", "Bautista", "Cabrera", "Dela Peña", "Estrada", "Ferrer", "Galvez", "Hidalgo",
              "Ignacio", "Jacinto", "Lacson", "Manalo", "Navarro", "Ocampo", "Padilla", "Quinto",
              "Ramos", "Salazar", "Tolentino", "Villanueva")
COURSES = (("ELEC 4", "Python Programming"), ("IT 101", "Introduction to Computing"),
           ("IT 203", "Data Structures and Algorithms"), ("IT 205", "Information Management"),
           ("IT 301", "Web Systems and Technologies"), ("IT 303", "Networking 2"),
           ("IT 305", "Systems Integration"), ("IT 401", "Capstone Project 1"),
           ("GE 4", "Mathematics in the Modern World"), ("GE 7", "Science, Technology and Society"))
SECTIONS = ("BSIT 4A", "BSIT 1A", "BSIT 2A", "BSIT 2B", "BSIT 3A")
ASSESSMENTS = tuple((name, highest) for _, _, groups in classes.STANDARD_LAYOUT
                    for _, _, items in groups for name, highest in items)


def student_identity(index: int) -> tuple:
    """Made-up number and name; no two of the 60 students share a name."""
    last = LAST_NAMES[(index * 7) % len(LAST_NAMES)]
    first = FIRST_NAMES[(index + index // len(FIRST_NAMES) * 3) % len(FIRST_NAMES)]
    return f"23-LN-{index + 1:04d}", last, first


def build_scores_csv(members: list, assessments: tuple, rng: random.Random) -> bytes:
    """A realistic scores file, with a few mistakes for the pipeline to catch."""
    rows = []
    for index in members:
        ability = min(0.99, max(0.35, rng.gauss(0.76, 0.14)))
        scores = []
        for _, highest in assessments:
            ratio = min(1, max(0, rng.gauss(ability, 0.08)))
            scores.append(str(round(ratio * highest)) if rng.random() > 0.02 else "")
        rows.append([*student_identity(index), *scores])
    rows.append(list(rows[0]))                          # the same student twice
    typo = list(rows[1])
    typo[0], typo[3] = "23-LN-9001", str(assessments[0][1] + 5)  # above the highest score
    rows.append(typo)
    letters = list(rows[2])
    letters[0], letters[4] = "23-LN-9002", "l8"         # a letter l instead of 1
    rows.append(letters)
    rows[3][1] = rows[3][1].upper()                     # fixed by the Clean stage
    rows[4][2] = f"  {rows[4][2]} "
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["student_no", "last_name", "first_name", *(name for name, _ in assessments)])
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def add_sample_data(db) -> None:
    rng = random.Random(2026)  # a fixed seed gives the same data every time
    with db:
        for index in range(STUDENTS):
            number, last, first = student_identity(index)
            student_id = db.execute("INSERT INTO students (student_no, last_name, first_name)"
                                    " VALUES (?, ?, ?)", (number, last, first)).lastrowid
            accounts.create_user(db, f"student{index + 1:02d}", f"{first} {last}", "student",
                                 SAMPLE_PASSWORD, student_id)
        instructor_ids = [
            accounts.create_user(db, f"instructor{index + 1:02d}",
                                 f"{FIRST_NAMES[(index + 5) % 20]} {LAST_NAMES[(index * 3) % 20]}",
                                 "instructor", SAMPLE_PASSWORD)
            for index in range(INSTRUCTORS)]

    for index, instructor_id in enumerate(instructor_ids):
        code, title = COURSES[index % len(COURSES)]
        class_id = classes.create_class(db, instructor_id, {
            "course_code": code, "title": title, "section": SECTIONS[index % len(SECTIONS)],
            "term": "1st Sem 2026-2027", "transmutation": ("base50", "base60", "zero")[index % 3]})
        members = [(index * 11 + offset) % STUDENTS for offset in range(CLASS_SIZE)]
        # Every fourth class has midterm scores only, to show partial grades.
        given = ASSESSMENTS[:5] if index % 4 == 3 else ASSESSMENTS
        if index == 0:
            filename, source = SAMPLE_FILE.name, SAMPLE_FILE.read_bytes()
        else:
            filename, source = f"scores_class_{class_id}.csv", build_scores_csv(members, given, rng)
        run = import_scores(db, class_id, instructor_id, filename, source, OUTPUT_FOLDER)
        if run["status"] != "done":
            raise RuntimeError(f"Seeding class {class_id} failed: {run['error']}")


def refresh_grades(db) -> None:
    """Compute saved grades again, so they follow the current rules (such as INC)."""
    with db:
        for row in db.execute("SELECT id FROM classes").fetchall():
            records.recompute(db, row["id"])


def prepare_database(path: str, seed: bool = True) -> None:
    """Create the tables, and the sample data if there are no users yet."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = database.connect(path)
    try:
        database.create_tables(db)
        if seed and database.is_empty(db):
            add_sample_data(db)
        refresh_grades(db)
    finally:
        db.close()


def open_seeded_database():
    load_dotenv(database.ROOT / ".env")
    path = database.default_path()
    prepare_database(path)
    return database.connect(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the sample data.")
    parser.add_argument("--reset", action="store_true", help="delete the database first")
    options = parser.parse_args()
    load_dotenv(database.ROOT / ".env")
    if options.reset:
        Path(database.default_path()).unlink(missing_ok=True)
    db = open_seeded_database()
    try:
        for table in ("users", "students", "classes", "enrollments", "criteria", "assessments",
                      "scores", "grades", "pipeline_runs", "rejected_rows"):
            count = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"{table:<15}{count:>6}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
