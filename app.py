"""Flask application. Start it with:  python app.py  or  flask --app app run"""

import os
import secrets

from dotenv import load_dotenv
from flask import Flask, current_app, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException

from models.errors import AppError, NotLoggedInError
from pipeline.run import OUTPUT_FOLDER
from routes.access import block_cross_site_writes, get_db
from routes.api import api
from routes.pages import pages
from scripts.seed import prepare_database
from services.accounts import LoginGuard
from services.database import ROOT, default_path


def create_app(overrides=None) -> Flask:
    load_dotenv(ROOT / ".env")
    app = Flask(__name__)
    app.config.update(
        # Without a SECRET_KEY, sign-ins simply end when the server restarts.
        SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
        INSTRUCTOR_SIGNUP_CODE=os.getenv("INSTRUCTOR_SIGNUP_CODE", ""),
        DATABASE=default_path(),
        OUTPUT_FOLDER=str(OUTPUT_FOLDER),
        CACHE_FOLDER=str(ROOT / "data" / "cache"),
        SEED=True,
        MAX_CONTENT_LENGTH=2_000_000,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE") == "1",
    )
    app.config.update(overrides or {})
    app.json.sort_keys = False
    app.extensions["login_guard"] = LoginGuard()
    prepare_database(app.config["DATABASE"], seed=app.config["SEED"])

    app.register_blueprint(api)
    app.register_blueprint(pages)
    app.before_request(block_cross_site_writes)
    app.before_request(load_user)
    app.teardown_appcontext(close_db)
    app.after_request(add_security_headers)
    app.register_error_handler(AppError, handle_app_error)
    app.register_error_handler(HTTPException, handle_http_error)
    app.register_error_handler(Exception, handle_crash)
    return app


def load_user() -> None:
    g.user = None
    if request.endpoint != "static" and "key" in session:
        row = get_db().execute("SELECT * FROM users WHERE session_key = ?", (session["key"],)).fetchone()
        g.user = dict(row) if row else None


def close_db(_error) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"  # grades must not stay in shared browsers
    return response


def error_response(message: str, status: int):
    """One error format: JSON for the API, a page for everything else."""
    if request.path.startswith("/api"):
        return jsonify(error=message), status
    return render_template("error.html", message=message, status=status), status


def handle_app_error(error: AppError):
    if isinstance(error, NotLoggedInError) and not request.path.startswith("/api"):
        return redirect(url_for("pages.home"))
    return error_response(str(error), error.status)


def handle_http_error(error: HTTPException):
    messages = {404: "That page does not exist.", 413: "The file is too large. The limit is 1 MB."}
    return error_response(messages.get(error.code, error.description), error.code)


def handle_crash(error: Exception):
    current_app.logger.exception("Unhandled error")
    return error_response("Something went wrong on our side. Please try again.", 500)


if __name__ == "__main__":
    application = create_app()  # also loads .env, so read the port after this line
    application.run(port=int(os.getenv("FLASK_RUN_PORT") or 5000), debug=os.getenv("FLASK_DEBUG") == "1")
