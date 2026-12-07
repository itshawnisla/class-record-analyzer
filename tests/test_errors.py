"""Every custom exception is raised by the code that should raise it."""

import unittest

from models.errors import (AppError, ConflictError, ForbiddenError, NotFoundError, NotLoggedInError,
                           PipelineError, RowError, SchemaError, ValidationError)
from pipeline.validate import check_header, check_student
from services import accounts, classes, records, runs
from tests.helpers import CLASS_FORM, PASSWORD, AppTestCase


class TestServiceErrors(AppTestCase):
    def setUp(self):
        super().setUp()
        self.record = self.make_class(self.register("teacher"))
        self.db = self.open_db()
        self.teacher = dict(self.db.execute("SELECT * FROM users").fetchone())

    def test_not_logged_in_error_for_a_wrong_password(self):
        guard = accounts.LoginGuard()
        for username, password in (("teacher", "wrong-password"), ("nobody", PASSWORD)):
            with self.subTest(username=username), self.assertRaises(NotLoggedInError):
                accounts.login(self.db, guard, username, password)
        self.assertEqual(accounts.login(self.db, guard, "teacher", PASSWORD)["role"], "instructor")

    def test_forbidden_error_for_a_wrong_current_password(self):
        with self.assertRaises(ForbiddenError):
            accounts.change_password(self.db, accounts.LoginGuard(), self.teacher, "wrong", "a-new-password")

    def test_forbidden_error_for_a_wrong_instructor_code(self):
        form = {"role": "instructor", "username": "second", "password": PASSWORD, "first_name": "Ana",
                "last_name": "Cruz", "instructor_code": "guess"}
        with self.assertRaises(ForbiddenError):
            accounts.register(self.db, form, "the-real-code")

    def test_not_found_error(self):
        for name, search in (("class", lambda: records.get_class(self.db, 999)),
                             ("student", lambda: records.get_student(self.db, self.record["id"], 999)),
                             ("assessment", lambda: classes.get_assessment(self.db, 999)),
                             ("run", lambda: runs.get_run(self.db, 999))):
            with self.subTest(name), self.assertRaises(NotFoundError):
                search()

    def test_conflict_error_for_a_repeated_class(self):
        with self.assertRaises(ConflictError):
            classes.create_class(self.db, self.teacher["id"], CLASS_FORM)


class TestErrorFamily(unittest.TestCase):
    """Catching a base class also catches its subclasses."""

    def test_pipeline_error_catches_schema_and_row_errors(self):
        with self.assertRaises(PipelineError) as caught:
            check_header(["student_no"], [])
        self.assertIsInstance(caught.exception, SchemaError)
        with self.assertRaises(PipelineError) as caught:
            check_student("bad", "Ramos", "Isay")
        self.assertIsInstance(caught.exception, RowError)

    def test_app_error_catches_validation_error_and_gives_its_status(self):
        with self.assertRaises(AppError) as caught:
            classes.check_class_fields({})
        self.assertIsInstance(caught.exception, ValidationError)
        self.assertEqual(caught.exception.status, 400)


if __name__ == "__main__":
    unittest.main()
