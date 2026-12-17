import datetime as dt
import hashlib
import unittest
import urllib.error
from unittest.mock import patch
import update_promo_events as promo


class PromoFailureAttributionTests(unittest.TestCase):
    root = "https://onepiece-cardgame.kr/events.do"
    target = "https://onepiece-cardgame.kr/a?private=not-in-output"

    def replay(self, detail):
        html = f'<a href="{self.target}">원피스 카드 공식 행사 안내</a>'
        def fetch(url):
            if url == self.root:
                return html
            self.assertEqual(url, self.target)
            if isinstance(detail, BaseException):
                raise detail
            return detail
        with patch.object(promo, 'safe_read_text', return_value='{}'), patch.object(
                promo, 'event_today', return_value=dt.date(2026, 12, 17)), patch.object(promo, 'fetch', side_effect=fetch):
            return promo.discover(("KR", "원피스 카드", self.root))

    def test_fetch_error_not_a_second_missing_date_error(self):
        rows, errors = self.replay(urllib.error.HTTPError(self.target, 503, "Unavailable", None, None))
        self.assertEqual([], rows)
        self.assertEqual(1, len(errors))
        self.assertIn('503', errors[0])
        self.assertNotIn('event date evidence missing', errors[0])
        self.assertNotIn('not-in-output', errors[0])

    def test_successful_fetch_distinguishes_missing_and_out_of_window(self):
        for content, reason in (("행사 공지 준비 중", "date_not_found"),
                                ("2026.11.01 ~ 2026.11.30", "date_out_of_window")):
            with self.subTest(reason=reason):
                rows, errors = self.replay(content)
                self.assertEqual([], rows)
                self.assertEqual(1, len(errors))
                self.assertIn(reason, errors[0])
                source_key = hashlib.sha256(self.target.encode()).hexdigest()[:16]
                self.assertIn(f'notice={source_key}', errors[0])
                self.assertNotIn('not-in-output', errors[0])

    def test_valid_date_is_still_discovered(self):
        rows, errors = self.replay('2026.12.20 ~ 2026.12.23')
        self.assertEqual([], errors)
        self.assertEqual([('2026-12-20', '2026-12-23', self.target)],
                         [(r['start_date'], r['end_date'], r['source']) for r in rows])
