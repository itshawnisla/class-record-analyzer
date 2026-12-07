"""Shared setup: a temporary database and small helper functions."""

import io
import tempfile
import unittest
from pathlib import Path

from app import create_app
from services import database

CODE = "test-instructor-code"
PASSWORD = "longenough1"
HEADER = ("student_no,last_name,first_name,Quiz 1,Quiz 2,Activity 1,Activity 2,Midterm Exam,"
          "Quiz 3,Quiz 4,Activity 3,Activity 4,Final Exam\n")
PERFECT = "23-LN-0001,Ramos,Isay,20,25,50,50,100,20,25,50,50,100\n"
HALF = "23-LN-0002,Manalo,Lito,10,12.5,25,25,50,10,12.5,25,25,50\n"
CLASS_FORM = {"course_code": "ELEC 4", "title": "Python", "section": "4A", "term": "1st Sem",
              "transmutation": "base50"}


class AppTestCase(unittest.TestCase):
    """Starts the app on an empty database that is deleted after each test."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.app = create_app({
            "TESTING": True, "SEED": False, "SECRET_KEY": "test", "INSTRUCTOR_SIGNUP_CODE": CODE,
            "DATABASE": str(self.folder / "test.db"), "OUTPUT_FOLDER": str(self.folder / "out"),
            "CACHE_FOLDER": str(self.folder / "cache"), "SESSION_COOKIE_SECURE": False})

    def open_db(self):
        db = database.connect(self.app.config["DATABASE"])
        self.addCleanup(db.close)
        return db

    def register(self, username, role="instructor", **extra):
        """Create an account and return a client that is signed in to it."""
        client = self.app.test_client()
        response = client.post("/api/users", json={
            "role": role, "username": username, "password": PASSWORD, "first_name": "Test",
            "last_name": "Person", "instructor_code": CODE, **extra})
        self.assertEqual(response.status_code, 201, response.get_json())
        return client

    def make_class(self, client, **changes):
        response = client.post("/api/classes", json={**CLASS_FORM, **changes})
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()

    def upload(self, client, class_id, text, filename="scores.csv"):
        data = text if isinstance(text, bytes) else text.encode()
        return client.post(f"/api/classes/{class_id}/imports", data={"file": (io.BytesIO(data), filename)})
