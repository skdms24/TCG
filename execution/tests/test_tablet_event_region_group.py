"""Offline coverage for the existing event list on the tablet GET route."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urlencode

from execution import tablet_menu_shell_v903 as shell
from execution.tablet_event_filters_20261122 import filter_view
from execution.tablet_unified_runtime_v889 import make_handler


ROOT = Path(__file__).resolve().parents[2]


def sample():
    def row(name, region, category, **extra):
        return dict(name=name, region=region, category=category, game="원피스 카드",
                    lifecycle="CURRENT", evidence_state="STALE_OFFICIAL", **extra)
    return {"ok": True, "rows": [
        row("CN movie", "CN", "movie", media_type="theatrical_film"),
        row("CN-S movie", "CN-S", "movie", media_type="theatrical_film"),
        row("CN-T collab", "CN-T", "collab"),
        row("CN-T series", "CN-T", "movie", media_type="streaming_series"),
        row("TW movie", "TW", "movie"),
        row("HK collab", "HK", "collaboration"),
        row("JP collab", "JP", "collaboration"),
    ]}


class HandlerFixture:
    def _require_request_host(self):
        return True

    def send_response(self, status):
        self.status = status

    def send_header(self, key, value):
        pass

    def end_headers(self):
        pass

    def json(self, payload, code=200):
        self.status = code

    def do_GET(self):
        raise AssertionError("Tablet event request fell through")


class TabletEventRegionGroupTests(TestCase):
    def test_group_matches_original_codes_and_does_not_mutate(self):
        data = sample()
        original = deepcopy(data)
        view = filter_view(data, {"event_region": ["CN_GROUP"]})
        self.assertFalse(view["invalid"])
        self.assertEqual([r["region"] for r in view["rows"]], ["CN", "CN-S", "CN-T", "CN-T"])
        self.assertEqual(data, original)

    def test_exact_regions_and_invalid_combined_parameters_keep_existing_behavior(self):
        for region, count in [("CN", 1), ("CN-S", 1), ("CN-T", 2), ("TW", 1), ("HK", 1)]:
            with self.subTest(region=region):
                rows = filter_view(sample(), {"event_region": [region]})["rows"]
                self.assertEqual([r["region"] for r in rows], [region] * count)
        invalid = filter_view(sample(), {"event_region": ["CN_GROUP", "JP"]})
        self.assertTrue(invalid["invalid"])
        self.assertEqual(invalid["rows"], [])

    def test_loopback_event_get_roundtrips_across_movie_collab_and_streaming(self):
        handler = make_handler(HandlerFixture)()
        handler.directory = str(ROOT)
        handler.client_address = ("127.0.0.1", 1234)
        data = dict(state="COMPLETE", count=0, cards="", options="", events="", event_data=sample())
        for category, expected in [("movie", {"CN movie", "CN-S movie"}),
                                   ("collaboration", {"CN-T collab"}),
                                   ("streaming", {"CN-T series"})]:
            with self.subTest(category=category), patch.object(shell, "gallery", return_value=data), \
                    patch.object(shell, "event_fragment", return_value="<p>DISCOVERY</p>"):
                handler.path = "/index.html?" + urlencode(dict(pane="events", event_region="CN_GROUP",
                                                                event_category=category))
                handler.wfile = BytesIO()
                handler.do_GET()
                self.assertEqual(handler.status, 200)
                html = handler.wfile.getvalue().decode()
                self.assertIn('value="CN_GROUP" selected>중판 전체', html)
                self.assertIn('value="events"', html)
                self.assertIn("필터 초기화", html)
                for row in sample()["rows"]:
                    item = "<h2>" + row["name"] + "</h2>"
                    self.assertEqual(item in html, row["name"] in expected)
