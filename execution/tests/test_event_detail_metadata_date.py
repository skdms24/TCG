"""Publication metadata cannot authorize discovery of a dated event."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import update_promo_events as promo


class EventDetailMetadataDateTests(unittest.TestCase):
    def test_metadata_labels_do_not_provide_event_evidence(self):
        for label in ("Publication Date", "Published Date", "Post Date",
                      "Last Updated Date", "Announcement Date", "Article Date"):
            for separator in (": ", " "):
                with self.subTest(label=label, separator=separator):
                    self.assertIsNone(promo.detail_date_range(
                        f"<p>{label}{separator}December 14, 2026</p>"))

    def test_real_date_after_publication_is_used(self):
        self.assertEqual(("2026-12-30", "2026-12-30"),
                         promo.detail_date_range("Publication Date December 14, 2026 "
                                                 "Event Date: December 30, 2026"))
        self.assertEqual(("2026-12-20", "2026-12-22"),
                         promo.detail_date_range("Date December 20-22, 2026"))
        self.assertEqual(("2026-12-29", "2026-12-29"),
                         promo.detail_date_range("Distribution Period December 29, 2026"))
        self.assertEqual(("2026-12-31", "2027-01-02"),
                         promo.detail_date_range("2026.12.31 ~ 2027.01.02"))

    def test_discovery_does_not_publish_article_with_only_post_date(self):
        index = ("US", "포켓몬 카드", "https://www.pokemon.com/us/news")
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "promo_events.json"
            data.write_text('{"items": [], "archive_items": []}')
            responses = ('<a href="/us/news/sample">Pokemon tournament event</a>',
                         '<time>Publication Date December 16, 2026</time>')
            with patch.object(promo, "DATA", data), \
                 patch.object(promo, "event_today", return_value=dt.date(2026, 12, 15)), \
                 patch.object(promo, "fetch", side_effect=responses) as fetch:
                rows, errors = promo.discover(index)
            self.assertEqual(2, fetch.call_count)
            self.assertEqual([], rows)
            self.assertEqual(1, len(errors))
            self.assertIn("event date evidence missing", errors[0])
