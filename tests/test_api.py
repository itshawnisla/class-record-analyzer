"""REST endpoints: status codes, JSON, validation and who may open what."""

import unittest
from unittest.mock import patch

from services import accounts, classes
from models.errors import TooManyAttemptsError
from tests.helpers import CLASS_FORM, CODE, HALF, HEADER, PASSWORD, PERFECT, AppTestCase


class TestAccounts(AppTestCase):
    def sign_up(self, **changes):
        return self.app.test_client().post("/api/users", json={
            "role": "student", "username": "isay", "password": PASSWORD, "first_name": "Isay",
            "last_name": "Ramos", "student_no": "23-LN-0001", **changes})

    def test_register_login_and_logout(self):
        self.assertEqual(self.sign_up().status_code, 201)
        client = self.app.test_client()
        self.assertEqual(client.get("/api/users/me").status_code, 401)
        self.assertEqual(client.post("/api/session", json={"username": "isay", "password": "wrong"}).status_code, 401)
        self.assertEqual(client.post("/api/session", json={"username": "ISAY", "password": PASSWORD}).status_code, 201)
        me = client.get("/api/users/me").get_json()
        self.assertEqual(me["role"], "student")
        self.assertNotIn("password_hash", me)
        self.assertEqual(client.delete("/api/session").status_code, 204)
        self.assertEqual(client.get("/api/users/me").status_code, 401)

    def test_password_is_hashed(self):
        self.sign_up()
        saved = self.open_db().execute("SELECT password_hash FROM users").fetchone()[0]
        self.assertNotIn(PASSWORD, saved)

    def test_invalid_sign_ups(self):
        for changes in ({"password": "short"}, {"username": "a b"}, {"role": "admin"}, {"student_no": "1"},
                        {"first_name": ""}, {"last_name": 5}, {"class_code": "NOPE"}):
            with self.subTest(changes=changes):
                response = self.sign_up(**changes)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(list(response.get_json()), ["error"])

    def test_student_number_typed_without_dashes_is_accepted(self):
        response = self.sign_up(student_no=" 23ln0007 ", username=" isay ")
        self.assertEqual(response.status_code, 201, response.get_json())
        saved = self.open_db().execute("SELECT student_no FROM students").fetchone()[0]
        self.assertEqual(saved, "23-LN-0007")

    def test_duplicates(self):
        self.sign_up()
        self.assertEqual(self.sign_up(student_no="23-LN-0002").status_code, 409)
        self.assertEqual(self.sign_up(username="other").status_code, 409)

    def test_instructor_code(self):
        self.assertEqual(self.sign_up(role="instructor").status_code, 403)
        self.assertEqual(self.sign_up(role="instructor", instructor_code=CODE).status_code, 201)
        self.app.config["INSTRUCTOR_SIGNUP_CODE"] = ""
        self.assertEqual(self.sign_up(role="instructor", username="second").status_code, 403)

    def test_imported_student_needs_the_class_code_to_claim(self):
        teacher = self.register("teacher")
        record = self.make_class(teacher)
        self.upload(teacher, record["id"], HEADER + PERFECT)
        self.assertEqual(self.sign_up().status_code, 403)
        self.assertEqual(self.sign_up(class_code=record["join_code"].lower()).status_code, 201)

    def test_login_guard_blocks_after_too_many_failures(self):
        guard = accounts.LoginGuard(limit=2)
        guard.record_failure("Isay")
        guard.check("isay")
        guard.record_failure("isay")
        with self.assertRaises(TooManyAttemptsError):
            guard.check("ISAY")
        guard.clear("isay")
        guard.check("isay")

    def test_change_password_signs_out_other_devices(self):
        phone = self.register("teacher")
        laptop = self.app.test_client()
        laptop.post("/api/session", json={"username": "teacher", "password": PASSWORD})
        url, new = "/api/users/me/password", "a-new-password"
        self.assertEqual(phone.get("/account").status_code, 200)
        response = phone.put(url, json={"current_password": PASSWORD, "new_password": new})
        self.assertEqual(response.status_code, 204)
        self.assertEqual(phone.get("/api/users/me").status_code, 200)
        self.assertEqual(laptop.get("/api/users/me").status_code, 401)
        for password, status in ((PASSWORD, 401), (new, 201)):
            with self.subTest(status=status):
                answer = laptop.post("/api/session", json={"username": "teacher", "password": password})
                self.assertEqual(answer.status_code, status)

    def test_change_password_errors(self):
        url = "/api/users/me/password"
        teacher = self.register("teacher")
        for current, new, status in (("wrong-password", "a-new-password", 403), (PASSWORD, "1234567", 400),
                                     (PASSWORD, PASSWORD, 400), (None, "a-new-password", 400),
                                     (PASSWORD, None, 400)):
            with self.subTest(current=current, new=new):
                response = teacher.put(url, json={"current_password": current, "new_password": new})
                self.assertEqual(response.status_code, status)
        self.assertEqual(self.app.test_client().put(url, json={}).status_code, 401)

    def test_requests_from_another_site_are_blocked(self):
        response = self.app.test_client().post("/api/session", json={}, headers={"Origin": "https://evil.example"})
        self.assertEqual(response.status_code, 403)


class TestClasses(AppTestCase):
    def setUp(self):
        super().setUp()
        self.teacher = self.register("teacher")
        self.record = self.make_class(self.teacher)
        self.url = f"/api/classes/{self.record['id']}"

    def test_create_read_update_delete(self):
        self.assertEqual(len(self.teacher.get("/api/classes").get_json()), 1)
        changed = self.teacher.put(self.url, json={**CLASS_FORM, "section": "4B"})
        self.assertEqual((changed.status_code, changed.get_json()["section"]), (200, "4B"))
        self.upload(self.teacher, self.record["id"], HEADER + PERFECT)
        self.assertEqual(self.teacher.delete(self.url).status_code, 204)
        self.assertEqual(self.teacher.get(self.url).status_code, 404)

    def test_validation_and_conflict(self):
        self.assertEqual(self.teacher.post("/api/classes", json=CLASS_FORM).status_code, 409)
        for body in ({}, [], {**CLASS_FORM, "title": ""}, {**CLASS_FORM, "transmutation": "x"}):
            with self.subTest(body=body):
                self.assertEqual(self.teacher.post("/api/classes", json=body).status_code, 400)

    def test_other_people_are_kept_out(self):
        other = self.register("teacher2")
        student = self.register("student", role="student", student_no="23-LN-0009")
        for client in (other, student):
            self.assertEqual(client.get(self.url).status_code, 403)
            self.assertEqual(client.delete(self.url).status_code, 403)
            self.assertEqual(client.get(self.url + "/report.csv").status_code, 403)
        self.assertEqual(self.app.test_client().get(self.url).status_code, 401)

    def test_criteria_update(self):
        tree = self.record["criteria"]
        tree[0]["weight"], tree[1]["weight"] = 40, 60
        tree[0]["name"] = "Prelim"
        response = self.teacher.put(self.url + "/criteria", json={"criteria": tree})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["criteria"][0]["name"], "Prelim")

    def test_criteria_errors_change_nothing(self):
        tree = self.record["criteria"]
        wrong_total = [{**tree[0], "weight": 10}]
        removes_used = [{"name": "New", "weight": 100}]
        foreign = [{"id": 9999, "name": "X", "weight": 100}]
        for nodes, status in ((wrong_total, 400), (removes_used, 409), (foreign, 400), (None, 400)):
            with self.subTest(status=status):
                self.assertEqual(self.teacher.put(self.url + "/criteria", json={"criteria": nodes}).status_code, status)
        self.assertEqual(self.teacher.get(self.url).get_json()["criteria"], tree)

    def test_assessments(self):
        leaf = self.record["criteria"][0]["children"][0]
        body = {"name": "Quiz 9", "max_score": 30, "criterion_id": leaf["id"]}
        created = self.teacher.post(self.url + "/assessments", json=body)
        self.assertEqual(created.status_code, 201)
        item = f"/api/assessments/{created.get_json()['id']}"
        self.assertEqual(self.teacher.post(self.url + "/assessments", json=body).status_code, 409)
        self.assertEqual(self.teacher.put(item, json={**body, "max_score": 0}).status_code, 400)
        self.assertEqual(self.teacher.put(item, json={**body, "max_score": 40}).get_json()["max_score"], 40)
        parent = {**body, "name": "Q", "criterion_id": self.record["criteria"][0]["id"]}
        self.assertEqual(self.teacher.post(self.url + "/assessments", json=parent).status_code, 400)
        self.assertEqual(self.teacher.delete(item).status_code, 204)
        self.assertEqual(self.teacher.delete(item).status_code, 404)

    def test_highest_score_cannot_go_below_a_saved_score(self):
        self.upload(self.teacher, self.record["id"], HEADER + PERFECT)
        leaf = self.record["criteria"][0]["children"][0]
        quiz = leaf["assessments"][0]
        response = self.teacher.put(f"/api/assessments/{quiz['id']}",
                                    json={"name": quiz["name"], "max_score": 19, "criterion_id": leaf["id"]})
        self.assertEqual(response.status_code, 409)


class TestStudentsAndGrades(AppTestCase):
    def setUp(self):
        super().setUp()
        self.teacher = self.register("teacher")
        self.record = self.make_class(self.teacher)
        self.url = f"/api/classes/{self.record['id']}"

    def test_import_endpoint(self):
        good = self.upload(self.teacher, self.record["id"], HEADER + PERFECT + HALF)
        self.assertEqual((good.status_code, good.get_json()["status"]), (201, "done"))
        grades = {row["student_no"]: row["percent"] for row in self.teacher.get(self.url + "/students").get_json()}
        self.assertEqual(grades, {"23-LN-0001": 100, "23-LN-0002": 75})
        bad = self.upload(self.teacher, self.record["id"], "a,b\n1,2\n")
        self.assertEqual((bad.status_code, bad.get_json()["run"]["status"]), (400, "failed"))
        self.assertEqual(self.upload(self.teacher, self.record["id"], "x", "scores.xlsx").status_code, 400)
        self.assertEqual(self.teacher.post(self.url + "/imports").status_code, 400)
        self.app.config["MAX_CONTENT_LENGTH"] = 100
        self.assertEqual(self.upload(self.teacher, self.record["id"], HEADER + PERFECT).status_code, 413)

    def test_run_log_is_private_to_the_owner(self):
        run = self.upload(self.teacher, self.record["id"], HEADER + PERFECT).get_json()
        self.assertEqual(len(self.teacher.get("/api/pipeline-runs").get_json()), 1)
        self.assertEqual(self.teacher.get(f"/api/pipeline-runs/{run['id']}").status_code, 200)
        self.assertEqual(self.register("other").get(f"/api/pipeline-runs/{run['id']}").status_code, 403)
        self.assertEqual(self.teacher.get("/api/pipeline-runs/999").status_code, 404)

    def test_add_edit_and_remove_student(self):
        body = {"student_no": "23-ln-0005", "last_name": "CRUZ", "first_name": "Ana"}
        added = self.teacher.post(self.url + "/students", json=body)
        self.assertEqual((added.status_code, added.get_json()["student"]["name"]), (201, "Cruz, Ana"))
        self.assertEqual(self.teacher.post(self.url + "/students", json=body).status_code, 409)
        self.assertEqual(self.teacher.post(self.url + "/students", json={**body, "student_no": "x"}).status_code, 400)
        student = f"{self.url}/students/{added.get_json()['student']['id']}"
        quiz = str(self.record["criteria"][0]["children"][0]["assessments"][0]["id"])
        self.assertEqual(self.teacher.put(student, json={"scores": {quiz: 10}}).get_json()["percent"], 75)
        for scores in ({quiz: 21}, {quiz: "10"}, {quiz: True}, {"999": 1}, {}, None):
            with self.subTest(scores=scores):
                self.assertEqual(self.teacher.put(student, json={"scores": scores}).status_code, 400)
        self.assertIsNone(self.teacher.put(student, json={"scores": {quiz: None}}).get_json()["percent"])
        self.assertEqual(self.teacher.delete(student).status_code, 204)
        self.assertEqual(self.teacher.get(student).status_code, 404)

    def test_student_joins_and_sees_only_their_own_grade(self):
        self.upload(self.teacher, self.record["id"], HEADER + PERFECT)
        student = self.register("student", role="student", student_no="23-LN-0002")
        self.assertEqual(student.post("/api/enrollments", json={"class_code": "WRONG1"}).status_code, 400)
        join = {"class_code": self.record["join_code"]}
        self.assertEqual(student.post("/api/enrollments", json=join).status_code, 201)
        self.assertEqual(student.post("/api/enrollments", json=join).status_code, 409)
        self.assertEqual(self.teacher.post("/api/enrollments", json=join).status_code, 403)
        ids = {row["student_no"]: row["id"] for row in self.teacher.get(self.url + "/students").get_json()}
        self.assertEqual(student.get(f"{self.url}/students/{ids['23-LN-0002']}").get_json()["percent"], 50)
        self.assertEqual(student.get(f"{self.url}/students/{ids['23-LN-0001']}").status_code, 403)
        self.assertEqual(student.get(self.url + "/students").status_code, 403)
        self.assertNotIn("join_code", student.get(self.url).get_json())
        self.assertEqual(student.get("/api/classes").get_json()[0]["remark"], "Failed")

    def test_statistics_and_downloads(self):
        self.upload(self.teacher, self.record["id"], HEADER + PERFECT + HALF)
        self.assertEqual(self.teacher.get(self.url + "/statistics").get_json()["mean"], 87.5)
        report = self.teacher.get(self.url + "/report.csv")
        self.assertIn("attachment", report.headers["Content-Disposition"])
        self.assertIn("23-LN-0001,Ramos,Isay,100.00,1.00,Passed,Final", report.get_data(as_text=True))
        template = self.teacher.get(self.url + "/template.csv").data
        self.assertEqual(self.upload(self.teacher, self.record["id"], template).status_code, 201)


class TestPagesAndErrors(AppTestCase):
    def test_public_pages(self):
        client = self.app.test_client()
        for path in ("/", "/register", "/pipeline", "/architecture", "/compare", "/api/health"):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                response.close()
        self.assertEqual(client.get("/classes").status_code, 302)
        self.assertEqual(client.get("/classes/1").status_code, 302)

    def test_signed_in_pages(self):
        teacher = self.register("teacher")
        record = self.make_class(teacher)
        self.upload(teacher, record["id"], HEADER + PERFECT)
        student = self.register("student", role="student", student_no="23-LN-0002", class_code=record["join_code"])
        for client in (teacher, student):
            for path in ("/classes", f"/classes/{record['id']}", "/pipeline"):
                with self.subTest(path=path):
                    self.assertEqual(client.get(path).status_code, 200)
        self.assertIn(b"scores.csv", teacher.get("/pipeline").data)
        self.assertNotIn(b"scores.csv", student.get("/pipeline").data)

    def test_error_formats(self):
        client = self.app.test_client()
        self.assertIn("error", client.get("/api/nothing").get_json())
        self.assertIn(b"<html", client.get("/nothing").data)
        self.assertEqual(client.patch("/api/session").status_code, 405)

    def test_crash_answers_500_without_details(self):
        teacher = self.register("teacher")
        self.app.config["PROPAGATE_EXCEPTIONS"] = False
        with patch.object(classes, "list_classes", side_effect=RuntimeError("secret")), self.assertLogs("app", "ERROR"):
            response = teacher.get("/api/classes")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("secret", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
