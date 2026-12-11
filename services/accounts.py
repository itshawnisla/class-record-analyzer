"""Registration, login and password checks."""

import hmac
import re
import secrets
import sqlite3
import time

from werkzeug.security import check_password_hash, generate_password_hash

from models.errors import (ConflictError, ForbiddenError, NotLoggedInError,
                           TooManyAttemptsError, ValidationError)
from pipeline.clean import standard_student_no, tidy_name
from pipeline.validate import check_student
from services import records

USERNAME = re.compile(r"[A-Za-z0-9._-]{4,30}")


class LoginGuard:
    """Blocks a username for a while after too many wrong passwords."""

    def __init__(self, limit=8, window_seconds=300):
        self._limit = limit
        self._window = window_seconds
        self.__failures = {}

    def check(self, username: str) -> None:
        recent = self._recent(username)
        if len(recent) >= self._limit:
            raise TooManyAttemptsError("Too many wrong passwords. Try again in 5 minutes.")

    def record_failure(self, username: str) -> None:
        self.__failures[username.lower()] = self._recent(username) + [time.monotonic()]

    def clear(self, username: str) -> None:
        self.__failures.pop(username.lower(), None)

    def _recent(self, username: str) -> list:
        oldest = time.monotonic() - self._window
        return [moment for moment in self.__failures.get(username.lower(), []) if moment > oldest]


def create_user(db, username, full_name, role, password, student_id=None) -> int:
    """Insert a user with a hashed password. The caller commits."""
    cursor = db.execute(
        "INSERT INTO users (username, full_name, role, password_hash, session_key, student_id)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (username, full_name, role, generate_password_hash(password), secrets.token_hex(16), student_id))
    return cursor.lastrowid


def check_new_password(password) -> None:
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise ValidationError("Password must be 8 to 128 characters long.")


def register(db, data: dict, instructor_code: str) -> dict:
    """Create an account from the sign-up form and return it."""
    fields = {key: data.get(key) or "" for key in
              ("role", "username", "password", "last_name", "first_name",
               "student_no", "class_code", "instructor_code")}
    if not all(isinstance(value, str) for value in fields.values()):
        raise ValidationError("Every field must be text.")
    fields["username"] = fields["username"].strip()
    if not USERNAME.fullmatch(fields["username"]):
        raise ValidationError("Username must be 4 to 30 letters, numbers, dots, dashes or underscores.")
    check_new_password(fields["password"])

    role = fields["role"]
    if role not in ("instructor", "student"):
        raise ValidationError("Choose a role: instructor or student.")
    # An instructor has no student number, so use one that always passes the check.
    number = standard_student_no(fields["student_no"]) if role == "student" else "00-XX-0000"
    check_student(number, fields["last_name"], fields["first_name"])
    last_name, first_name = tidy_name(fields["last_name"]), tidy_name(fields["first_name"])

    if role == "instructor":
        if not instructor_code:
            raise ForbiddenError("Instructor sign-up is closed on this server.")
        if not hmac.compare_digest(fields["instructor_code"].encode(), instructor_code.encode()):
            raise ForbiddenError("The instructor code is wrong.")
    try:
        with db:
            student_id = None
            if role == "student":
                student_id = _claim_student(db, number, last_name, first_name, fields["class_code"])
            user_id = create_user(db, fields["username"], f"{first_name} {last_name}",
                                  role, fields["password"], student_id)
    except sqlite3.IntegrityError as exc:
        raise ConflictError("That username is already taken.") from exc
    return dict(db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())


def _claim_student(db, number, last_name, first_name, class_code) -> int:
    """Find or create the student record that the new account will own.

    If an instructor already imported grades for this number, the person must
    also know the code of one of that student's classes. Otherwise anyone
    could read another student's grades by typing their number.
    """
    class_id = records.find_class_by_code(db, class_code) if class_code.strip() else None
    student = db.execute("SELECT id FROM students WHERE student_no = ?", (number,)).fetchone()
    if student:
        if db.execute("SELECT 1 FROM users WHERE student_id = ?", (student["id"],)).fetchone():
            raise ConflictError("That student number already has an account.")
        enrolled = db.execute("SELECT 1 FROM enrollments WHERE class_id = ? AND student_id = ?",
                              (class_id, student["id"])).fetchone()
        if not enrolled:
            raise ForbiddenError("This student number is already on a class list. "
                                 "Enter the class code from that instructor.")
        return student["id"]
    student_id = records.find_or_create_student(db, number, last_name, first_name)
    if class_id:
        records.enroll(db, class_id, student_id)
        records.recompute(db, class_id)
    return student_id


def login(db, guard: LoginGuard, username, password) -> dict:
    if not isinstance(username, str) or not isinstance(password, str) or not username or not password:
        raise ValidationError("Enter your username and password.")
    guard.check(username)
    user = db.execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        guard.record_failure(username)
        raise NotLoggedInError("Wrong username or password.")
    guard.clear(username)
    return dict(user)


def change_password(db, guard: LoginGuard, user: dict, current, new) -> str:
    """Save a new password and return a new session key.

    The old key stops working, so every other device is signed out.
    """
    if not isinstance(current, str) or not current:
        raise ValidationError("Enter your current password.")
    check_new_password(new)
    guard.check(user["username"])
    if not check_password_hash(user["password_hash"], current):
        guard.record_failure(user["username"])
        raise ForbiddenError("The current password is wrong.")
    if new == current:
        raise ValidationError("The new password must be different from the current one.")
    guard.clear(user["username"])
    session_key = secrets.token_hex(16)
    with db:
        db.execute("UPDATE users SET password_hash = ?, session_key = ? WHERE id = ?",
                   (generate_password_hash(new), session_key, user["id"]))
    return session_key


def public_user(user: dict) -> dict:
    """The fields that are safe to send to the browser."""
    return {key: user[key] for key in ("id", "username", "full_name", "role")}
