"""School details printed on the grade sheet and the Excel class record.

The campus and college lines are read from .env so each campus can set its own.
A blank value leaves that line out.
"""

import os

from services.database import ROOT

SCHOOL_NAME = "PANGASINAN STATE UNIVERSITY"
LOGO_PATH = ROOT / "static" / "img" / "psu-logo.png"


def letterhead() -> dict:
    return {
        "country": "Republic of the Philippines",
        "name": SCHOOL_NAME,
        "campus": os.getenv("SCHOOL_CAMPUS", "").strip(),
        "college": os.getenv("SCHOOL_COLLEGE", "").strip(),
        "has_logo": LOGO_PATH.exists(),
    }
