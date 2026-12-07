"""HTML pages. They load their data from /api with JavaScript."""

from flask import Blueprint, current_app, g, redirect, render_template, send_from_directory, url_for

from models.scale import POINT_SCALE
from models.transmutation import TRANSMUTERS
from routes.access import get_db, visible_class
from services import runs

pages = Blueprint("pages", __name__)

STAGES = (
    ("Acquire", "Reads the uploaded CSV", "CSV file", "rows"),
    ("Validate", "Checks columns, student numbers and score limits", "rows", "valid rows"),
    ("Clean", "Fixes names and removes duplicate students", "valid rows", "one row per student"),
    ("Process", "Transmutes scores and computes grades", "students and scores", "grades"),
    ("Store", "Saves everything in one transaction", "grades", "SQLite"),
    ("Serve", "Writes the report; the API and charts read the results", "grades", "report, API"),
)


@pages.get("/")
def home():
    if g.user:
        return redirect(url_for("pages.class_list"))
    return render_template("login.html")


@pages.get("/register")
def register():
    return render_template("register.html")


@pages.get("/account")
def account():
    if g.user is None:
        return redirect(url_for("pages.home"))
    return render_template("account.html")


@pages.get("/classes")
def class_list():
    if g.user is None:
        return redirect(url_for("pages.home"))
    return render_template(f"classes_{g.user['role']}.html", transmuters=TRANSMUTERS.values())


@pages.get("/classes/<int:class_id>")
def class_page(class_id):
    if g.user is None:
        return redirect(url_for("pages.home"))
    record = visible_class(class_id)
    if g.user["role"] == "student":
        return render_template("grade.html", record=record, scale=POINT_SCALE)
    return render_template("class.html", record=record, transmuters=TRANSMUTERS.values())


@pages.get("/pipeline")
def pipeline_page():
    """Anyone can see the stage counts. Rejected rows are for the class owner only."""
    db = get_db()
    run_id = runs.latest_run_id(db)
    if g.user and g.user["role"] == "instructor":
        own = runs.list_runs(db, g.user["id"])
        run_id = own[0]["id"] if own else run_id
    run = runs.get_run(db, run_id) if run_id else None
    is_owner = bool(run and g.user and g.user["id"] == run["instructor_id"])
    return render_template("pipeline.html", run=run, stages=STAGES, is_owner=is_owner)


@pages.get("/architecture")
def architecture():
    return send_from_directory(current_app.root_path, "docs/architecture.html")


@pages.get("/compare")
def compare():
    return render_template("compare.html")
