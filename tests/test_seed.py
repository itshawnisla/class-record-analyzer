"""The sample data meets the required minimum counts."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import seed
from services import database


class TestSeed(unittest.TestCase):
    def test_counts_and_running_twice(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "seed.db")
            # Real password hashing is slow on purpose, so skip it here.
            with patch("services.accounts.generate_password_hash", return_value="x"), \
                    patch.object(seed, "OUTPUT_FOLDER", folder):
                seed.prepare_database(path)
                seed.prepare_database(path)
            db = database.connect(path)
            try:
                roles = dict(db.execute("SELECT role, COUNT(*) FROM users GROUP BY role").fetchall())
                self.assertEqual(roles, {"instructor": 20, "student": 60})
                for table in ("classes", "enrollments", "criteria", "assessments", "scores", "grades",
                              "pipeline_runs", "rejected_rows"):
                    with self.subTest(table=table):
                        self.assertGreaterEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 20)
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
