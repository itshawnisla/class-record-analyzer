"""Who is asking, and what they may open."""

from flask import abort, current_app, g, request

from models.errors import ForbiddenError, NotLoggedInError, ValidationError
from services import database, records


def get_db():
    """One database connection per request. app.py closes it."""
    if "db" not in g:
        g.db = database.connect(current_app.config["DATABASE"])
    return g.db


def require_user(role=None) -> dict:
    if g.user is None:
        raise NotLoggedInError("Sign in first.")
    if role and g.user["role"] != role:
        raise ForbiddenError(f"Only {role}s can do this.")
    return g.user


def own_class(class_id: int) -> dict:
    """The class, if the signed-in user is the instructor who teaches it."""
    user = require_user("instructor")
    record = records.get_class(get_db(), class_id)
    if record["instructor_id"] != user["id"]:
        raise ForbiddenError("This class belongs to another instructor.")
    return record


def visible_class(class_id: int) -> dict:
    """The class, if the user teaches it or is enrolled in it."""
    user = require_user()
    if user["role"] == "instructor":
        return own_class(class_id)
    record = records.get_class(get_db(), class_id)
    enrolled = get_db().execute("SELECT 1 FROM enrollments WHERE class_id = ? AND student_id = ?",
                                (class_id, user["student_id"])).fetchone()
    if not enrolled:
        raise ForbiddenError("You are not enrolled in this class.")
    return record


def json_body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("Send a JSON object.")
    return data


def block_cross_site_writes() -> None:
    """Browsers send Origin with every write. It must be this site."""
    origin = request.headers.get("Origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
        if origin.split("://")[-1] != request.host:
            abort(403, "Requests from other sites are not allowed.")
