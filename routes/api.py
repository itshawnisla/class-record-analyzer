"""The REST API. Every response is JSON except the CSV, Excel and PNG downloads."""

from flask import Blueprint, Response, current_app, g, jsonify, request, session, url_for

from models.errors import ConflictError, ForbiddenError, ValidationError
from models.statistics import summarize
from pipeline.clean import standard_student_no, tidy_name
from pipeline.run import import_scores
from pipeline.validate import check_student
from routes.access import get_db, json_body, own_class, require_user, visible_class
from services import accounts, charts, classes, excel, records, reports, runs

api = Blueprint("api", __name__, url_prefix="/api")


def csv_download(rows: list, filename: str) -> Response:
    # The first character tells Excel that the file is UTF-8.
    return Response("﻿" + reports.rows_to_csv(rows), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def xlsx_download(content: bytes, filename: str) -> Response:
    return Response(content, mimetype=excel.XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def start_session(user: dict) -> None:
    session.clear()
    session["key"] = user["session_key"]


def class_detail(class_id: int) -> dict:
    db = get_db()
    return {**records.get_class(db, class_id), "criteria": classes.get_setup(db, class_id)}


@api.get("/health")
def health():
    get_db().execute("SELECT 1")
    return jsonify(status="ok")


# ---- Accounts ----

@api.post("/users")
def create_user():
    user = accounts.register(get_db(), json_body(), current_app.config["INSTRUCTOR_SIGNUP_CODE"])
    start_session(user)
    return jsonify(accounts.public_user(user)), 201


@api.get("/users/me")
def show_me():
    return jsonify(accounts.public_user(require_user()))


@api.put("/users/me/password")
def update_password():
    user = require_user()
    data = json_body()
    key = accounts.change_password(get_db(), current_app.extensions["login_guard"], user,
                                   data.get("current_password"), data.get("new_password"))
    start_session({"session_key": key})
    return "", 204


@api.post("/session")
def create_session():
    data = json_body()
    user = accounts.login(get_db(), current_app.extensions["login_guard"],
                          data.get("username"), data.get("password"))
    start_session(user)
    return jsonify(accounts.public_user(user)), 201


@api.delete("/session")
def delete_session():
    session.clear()
    return "", 204


# ---- Classes ----

@api.get("/classes")
def list_classes():
    return jsonify(classes.list_classes(get_db(), require_user()))


@api.post("/classes")
def create_class():
    user = require_user("instructor")
    class_id = classes.create_class(get_db(), user["id"], json_body())
    return jsonify(class_detail(class_id)), 201, {"Location": url_for("api.show_class", class_id=class_id)}


@api.get("/classes/<int:class_id>")
def show_class(class_id):
    visible_class(class_id)
    detail = class_detail(class_id)
    if g.user["role"] == "student":
        del detail["join_code"]
    return jsonify(detail)


@api.put("/classes/<int:class_id>")
def update_class(class_id):
    own_class(class_id)
    classes.update_class(get_db(), class_id, json_body())
    return jsonify(class_detail(class_id))


@api.delete("/classes/<int:class_id>")
def delete_class(class_id):
    own_class(class_id)
    classes.delete_class(get_db(), class_id)
    return "", 204


@api.put("/classes/<int:class_id>/criteria")
def update_criteria(class_id):
    own_class(class_id)
    classes.save_criteria(get_db(), class_id, json_body().get("criteria"))
    return jsonify(class_detail(class_id))


# ---- Assessments ----

@api.post("/classes/<int:class_id>/assessments")
def create_assessment(class_id):
    own_class(class_id)
    assessment_id = classes.create_assessment(get_db(), class_id, json_body())
    return jsonify(classes.get_assessment(get_db(), assessment_id)), 201


@api.put("/assessments/<int:assessment_id>")
def update_assessment(assessment_id):
    require_user("instructor")
    assessment = classes.get_assessment(get_db(), assessment_id)
    own_class(assessment["class_id"])
    classes.update_assessment(get_db(), assessment, json_body())
    return jsonify(classes.get_assessment(get_db(), assessment_id))


@api.delete("/assessments/<int:assessment_id>")
def delete_assessment(assessment_id):
    require_user("instructor")
    assessment = classes.get_assessment(get_db(), assessment_id)
    own_class(assessment["class_id"])
    classes.delete_assessment(get_db(), assessment)
    return "", 204


# ---- Students and scores ----

@api.get("/classes/<int:class_id>/students")
def list_students(class_id):
    own_class(class_id)
    return jsonify(records.list_records(get_db(), class_id))


@api.post("/classes/<int:class_id>/students")
def add_student(class_id):
    own_class(class_id)
    data = json_body()
    values = [data.get(key) for key in ("student_no", "last_name", "first_name")]
    if not all(isinstance(value, str) for value in values):
        raise ValidationError("Student number, last name and first name are required.")
    values[0] = standard_student_no(values[0])
    check_student(*values)
    number, last_name, first_name = values[0], tidy_name(values[1]), tidy_name(values[2])
    db = get_db()
    with db:
        student_id = records.find_or_create_student(db, number, last_name, first_name)
        if not records.enroll(db, class_id, student_id):
            raise ConflictError("That student is already in this class.")
        records.recompute(db, class_id)
    return jsonify(records.student_breakdown(db, class_id, student_id)), 201


@api.get("/classes/<int:class_id>/students/<int:student_id>")
def show_student(class_id, student_id):
    visible_class(class_id)
    if g.user["role"] == "student" and g.user["student_id"] != student_id:
        raise ForbiddenError("You can only open your own grade.")
    return jsonify(records.student_breakdown(get_db(), class_id, student_id))


@api.put("/classes/<int:class_id>/students/<int:student_id>")
def update_student(class_id, student_id):
    own_class(class_id)
    records.update_scores(get_db(), class_id, student_id, json_body().get("scores"))
    return jsonify(records.student_breakdown(get_db(), class_id, student_id))


@api.delete("/classes/<int:class_id>/students/<int:student_id>")
def remove_student(class_id, student_id):
    own_class(class_id)
    records.remove_student(get_db(), class_id, student_id)
    return "", 204


@api.post("/enrollments")
def join_class():
    user = require_user("student")
    code = json_body().get("class_code")
    if not isinstance(code, str) or not code.strip():
        raise ValidationError("Enter the class code from your instructor.")
    db = get_db()
    class_id = records.find_class_by_code(db, code)
    with db:
        if not records.enroll(db, class_id, user["student_id"]):
            raise ConflictError("You are already in that class.")
        records.recompute(db, class_id)
    return jsonify(class_id=class_id), 201


# ---- Statistics, chart and downloads ----

def class_statistics(class_id: int) -> dict:
    rows = get_db().execute("SELECT percent, point, remark FROM grades WHERE class_id = ?", (class_id,))
    return summarize([(row["percent"], row["point"], row["remark"]) for row in rows])


@api.get("/classes/<int:class_id>/statistics")
def show_statistics(class_id):
    own_class(class_id)
    return jsonify(class_statistics(class_id))


@api.get("/classes/<int:class_id>/chart")
def show_chart(class_id):
    own_class(class_id)
    image = charts.get_chart(class_statistics(class_id)["distribution"], current_app.config["CACHE_FOLDER"])
    return Response(image, mimetype="image/png")


@api.get("/classes/<int:class_id>/report.csv")
def download_report(class_id):
    own_class(class_id)
    rows = reports.grade_rows(records.compute_class(get_db(), class_id))
    return csv_download(rows, f"class_{class_id}_grades.csv")


@api.get("/classes/<int:class_id>/template.csv")
def download_template(class_id):
    own_class(class_id)
    db = get_db()
    rows = reports.template_rows(records.load_assessments(db, class_id), records.load_students(db, class_id))
    return csv_download(rows, f"class_{class_id}_scores.csv")


@api.get("/classes/<int:class_id>/report.xlsx")
def download_report_excel(class_id):
    own_class(class_id)
    db = get_db()
    content = excel.class_record(records.get_class(db, class_id), records.load_assessments(db, class_id),
                                 records.compute_class(db, class_id))
    return xlsx_download(content, f"class_{class_id}_record.xlsx")


@api.get("/classes/<int:class_id>/template.xlsx")
def download_template_excel(class_id):
    own_class(class_id)
    db = get_db()
    content = excel.template(records.load_assessments(db, class_id), records.load_students(db, class_id))
    return xlsx_download(content, f"class_{class_id}_scores.xlsx")


# ---- Pipeline ----

@api.post("/classes/<int:class_id>/imports")
def create_import(class_id):
    """Run the pipeline on an uploaded file. A failed run answers 400 with its log."""
    own_class(class_id)
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        raise ValidationError("Choose a CSV or Excel file first.")
    if not upload.filename.lower().endswith((".csv", ".xlsx")):
        raise ValidationError("Only .csv and .xlsx files can be imported. An old .xls file must be saved again as .xlsx.")
    run = import_scores(get_db(), class_id, g.user["id"], upload.filename[:100], upload.read(),
                        current_app.config["OUTPUT_FOLDER"])
    if run["status"] == "failed":
        return jsonify(error=run["error"], run=run), 400
    return jsonify(run), 201


@api.get("/pipeline-runs")
def list_runs():
    return jsonify(runs.list_runs(get_db(), require_user("instructor")["id"]))


@api.get("/pipeline-runs/<int:run_id>")
def show_run(run_id):
    require_user("instructor")
    run = runs.get_run(get_db(), run_id)
    own_class(run["class_id"])
    return jsonify(run)
