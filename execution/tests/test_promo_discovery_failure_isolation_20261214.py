"""Replay the bounded official notice index without real network or data writes."""
import datetime as dt
import unittest
import urllib.error
from unittest.mock import patch

import update_promo_events as promo


class PromoDiscoveryFailureIsolation(unittest.TestCase):
    root = "https://onepiece-cardgame.kr/events.do"

    def replay(self, notices, details, budget):
        body = "".join(f'<a href="/fixture/{key}">{name}</a>' for key, name in notices)
        def fetch(url):
            if url == self.root:
                return body
            fixture = details[url.rsplit("/", 1)[-1]]
            if isinstance(fixture, BaseException):
                raise fixture
            return fixture
        with patch.object(promo, "fetch", side_effect=fetch) as client, patch.object(
            promo, "safe_read_text", return_value="{}"
        ), patch.object(promo, "event_today", return_value=dt.date(2026, 12, 14)), patch.object(
            promo, "MAX_DETAIL_REQUESTS_PER_INDEX", budget
        ):
            rows, errors = promo.discover(("KR", "원피스 카드", self.root))
        return rows, errors, client.call_count

    def test_budget_does_not_skip_already_dated_next_notice(self):
        rows, errors, requests = self.replay([
            ("empty", "원피스 카드 공식 첫 행사"),
            ("deferred", "원피스 카드 공식 둘째 행사"),
            ("dated", "원피스 카드 공식 셋째 행사 2026.12.20"),
            ("more", "원피스 카드 공식 넷째 행사"),
        ], {"empty": "공식 날짜 미정"}, 1)
        self.assertEqual(["2026-12-20"], [row["start_date"] for row in rows])
        self.assertEqual(2, requests)
        self.assertEqual(1, sum("detail request budget reached" in error for error in errors))
        self.assertEqual(1, sum("event date evidence missing" in error for error in errors))

    def test_http_error_does_not_claim_that_fetched_page_had_no_date(self):
        blocked = urllib.error.HTTPError(self.root, 403, "Forbidden", {}, None)
        rows, errors, requests = self.replay([
            ("blocked", "원피스 카드 공식 첫 행사"),
            ("empty", "원피스 카드 공식 둘째 행사"),
            ("ok", "원피스 카드 공식 셋째 행사"),
        ], {"blocked": blocked, "empty": "공식 날짜 미정",
            "ok": "Event Period December 20–21, 2026"}, 3)
        self.assertEqual(["2026-12-21"], [row["end_date"] for row in rows])
        self.assertEqual(4, requests)
        self.assertEqual(1, sum("403" in error for error in errors))
        self.assertEqual(1, sum("event date evidence missing" in error for error in errors))
