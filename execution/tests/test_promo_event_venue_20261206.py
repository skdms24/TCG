"""Offline regression for reviewed venues outside the current regional feed."""
import datetime as dt
import json
import unittest
from unittest.mock import patch

import update_promo_events as promo


class ReviewedPromoVenueTests(unittest.TestCase):
    def test_reviewed_events_are_not_inferred_from_the_source_region(self):
        for region in ("US", "JP", "ASIA"):
            for title in ("Manga Barcelona Official Event",
                          "Official Event: CCXP 26",
                          "ブラジルで12月開催イベント「CCXP26」で展示企画"):
                with self.subTest(region=region, title=title):
                    self.assertIsNone(promo.event_region(
                        region, title, "https://en.onepiece-cardgame.com/events/"))

    def test_unrelated_venues_and_editions_keep_existing_behavior(self):
        for region, title, expected in (
            ("US", "New York Comic Con", "US"),
            ("US", "BANDAI CARD GAMES Fest UTRECHT", None),
            ("ASIA", "Official Event Manila", "ASIA"),
            ("JP", "Official Event: CCXP Mexico", "JP"),
            ("US", "Manga Fan Event in New York", "US"),
        ):
            with self.subTest(title=title):
                self.assertEqual(promo.event_region(region, title), expected)

    def test_english_listing_does_not_publish_reviewed_out_of_scope_events(self):
        root = "https://en.onepiece-cardgame.com/events/"
        listing = (
            '<a href="/events/barcelona/">Manga Barcelona Official Event 2026.12.05 ~ 2026.12.08</a>'
            '<a href="/events/ccxp/">CCXP26 Official Event 2026.12.03 ~ 2026.12.06</a>'
            '<a href="/events/new-york/">Official Event New York 2026.12.05 ~ 2026.12.08</a>'
        )
        with patch.object(promo, "event_today", return_value=dt.date(2026, 12, 5)), \
             patch.object(promo, "safe_read_text", return_value="{}"), \
             patch.object(promo, "fetch", return_value=listing):
            rows, errors = promo.discover(("US", "원피스 카드", root))
        self.assertEqual([(r["region"], r["source"]) for r in rows],
                         [("US", root + "new-york/")])
        self.assertEqual(errors, [])


    def test_refresh_cleans_previously_stored_current_and_archived_rows(self):
        def row(title, path):
            return {
                "game": "원피스 카드", "region": "US", "category": "event",
                "name_ko": f"미국 공식 행사 · {title}", "name_native": title,
                "start_date": "2026-12-03", "end_date": "2026-12-06",
                "reward": "공식 행사 안내", "condition": "공식 안내 확인",
                "location": "미국 공식 개최점",
                "source": f"https://en.onepiece-cardgame.com/events/{path}/",
            }

        payload = {
            "items": [row("CCXP26", "regression-brazil"),
                      row("New York Comic Con", "regression-new-york")],
            "archive_items": [row("Manga Barcelona", "regression-spain")],
        }
        with patch.object(promo, "safe_read_text", return_value=json.dumps(payload)), \
             patch.object(promo, "event_today", return_value=dt.date(2026, 12, 5)), \
             patch.object(promo, "INDEXES", ()), \
             patch.object(promo, "check_existing", side_effect=lambda item: (item, None)), \
             patch.object(promo, "fetch", side_effect=OSError("offline")), \
             patch.object(promo, "refresh_auxiliary_coverage_metadata", side_effect=lambda data, **_: data), \
             patch.object(promo, "atomic_write_json") as write:
            result = promo.main()
        write.assert_called_once()
        retained = {item["source"].rstrip("/").split("/")[-1]
                    for section in ("items", "archive_items") for item in result[section]}
        self.assertIn("regression-new-york", retained)
        self.assertNotIn("regression-spain", retained)
        self.assertNotIn("regression-brazil", retained)
        self.assertEqual(result["excluded_outside_region_count"], 2)


if __name__ == "__main__":
    unittest.main()
