"""QuickChart is always replaced with a fake, so tests never use the internet."""

import unittest
from unittest.mock import Mock, patch

import requests

from models.errors import ChartServiceError
from services import charts
from tests.helpers import HEADER, PERFECT, AppTestCase

ROWS = [{"point": "1.00", "count": 3}, {"point": "5.00", "count": 1}]


def fake_response(content=b"\x89PNG", content_type="image/png", error=None):
    response = Mock(content=content, headers={"Content-Type": content_type})
    response.raise_for_status.side_effect = error
    return response


class TestCharts(AppTestCase):
    def test_returns_image_and_caches_it(self):
        with patch("services.charts.requests.get", return_value=fake_response()) as get:
            self.assertEqual(charts.get_chart(ROWS, self.folder), b"\x89PNG")
            charts.get_chart(ROWS, self.folder)
        get.assert_called_once()
        self.assertEqual(get.call_args.kwargs["timeout"], charts.TIMEOUT_SECONDS)

    def test_every_failure_becomes_one_friendly_error(self):
        cases = {"timeout": {"side_effect": requests.Timeout()},
                 "rate limit": {"return_value": fake_response(error=requests.HTTPError("429"))},
                 "not an image": {"return_value": fake_response(content_type="text/html")}}
        for name, behavior in cases.items():
            with self.subTest(name), patch("services.charts.requests.get", **behavior):
                with self.assertRaises(ChartServiceError):
                    charts.get_chart(ROWS, self.folder / "cache")

    def test_endpoint_sends_counts_only_and_survives_failure(self):
        teacher = self.register("teacher")
        class_id = self.make_class(teacher)["id"]
        self.upload(teacher, class_id, HEADER + PERFECT)
        with patch("services.charts.requests.get", side_effect=requests.ConnectionError()):
            response = teacher.get(f"/api/classes/{class_id}/chart")
        self.assertEqual(response.status_code, 503)
        self.assertIn("not available", response.get_json()["error"])
        with patch("services.charts.requests.get", return_value=fake_response()) as get:
            response = teacher.get(f"/api/classes/{class_id}/chart")
        self.assertEqual((response.status_code, response.mimetype), (200, "image/png"))
        self.assertNotIn("Ramos", str(get.call_args))
        self.assertNotIn("ELEC", str(get.call_args))


if __name__ == "__main__":
    unittest.main()
