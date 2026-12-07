"""Grade distribution chart from QuickChart (https://quickchart.io), no key needed.

Only the number of students per grade is sent. Names, student numbers and
course details never leave this server.
"""

import hashlib
import json
from pathlib import Path

import requests

from models.errors import ChartServiceError

URL = "https://quickchart.io/chart"
TIMEOUT_SECONDS = 6
UNAVAILABLE = "The chart service is not available right now. The table below has the same numbers."


def chart_config(distribution: list) -> dict:
    """A Chart.js (version 2) configuration for a bar chart with one series."""
    return {
        "type": "bar",
        "data": {
            "labels": [row["point"] for row in distribution],
            "datasets": [{"label": "Students", "backgroundColor": "#1f6f54",
                          "data": [row["count"] for row in distribution]}],
        },
        "options": {
            "legend": {"display": False},
            "plugins": {"datalabels": {"anchor": "end", "align": "end", "color": "#16231d"}},
            "layout": {"padding": {"top": 22}},
            "scales": {
                "xAxes": [{"gridLines": {"display": False},
                           "scaleLabel": {"display": True, "labelString": "Final grade"}}],
                "yAxes": [{"ticks": {"beginAtZero": True, "precision": 0},
                           "gridLines": {"color": "#e1e8e3"},
                           "scaleLabel": {"display": True, "labelString": "Students"}}],
            },
        },
    }


def get_chart(distribution: list, cache_folder) -> bytes:
    """Return a PNG. The same numbers are requested from QuickChart only once."""
    config = json.dumps(chart_config(distribution), sort_keys=True)
    cached = Path(cache_folder) / f"{hashlib.sha256(config.encode()).hexdigest()}.png"
    if cached.exists():
        return cached.read_bytes()
    try:
        response = requests.get(URL, timeout=TIMEOUT_SECONDS, params={
            "c": config, "width": 640, "height": 300, "devicePixelRatio": 2,
            "backgroundColor": "white", "format": "png"})
        response.raise_for_status()
    except requests.RequestException as exc:
        raise ChartServiceError(UNAVAILABLE) from exc
    if not response.headers.get("Content-Type", "").startswith("image/png"):
        raise ChartServiceError(UNAVAILABLE)
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(response.content)
    return response.content
