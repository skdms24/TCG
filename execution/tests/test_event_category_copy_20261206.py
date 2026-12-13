"""Verify official release/show copy without network or device access."""
import datetime as dt
import unittest
from unittest.mock import patch

import update_promo_events as promo


class PromoCategoryWordingTests(unittest.TestCase):
    def test_discovered_product_movie_and_tournament_use_distinct_copy(self):
        root = 'https://world.digimoncard.com/'
        labels = (
            ('STARTER DECK DIGIMON ALYSION Yukinamon [ST-26]', 'release', '출시'),
            ('DIGIMON Movie Screening', 'movie', '영화'),
            ('DIGIMON Trading Card Tournament', 'tournament', '행사'),
        )
        for label, category, wording in labels:
            with self.subTest(category=category), patch.object(
                    promo, 'event_today', return_value=dt.date(2026, 12, 1)), patch.object(
                    promo, 'safe_read_text', return_value='{}'), patch.object(
                    promo, 'fetch', return_value=f'<a href="/news/test">{label} 2026-12-04</a>'):
                rows, errors = promo.discover(('GLOBAL', '디지몬 카드게임', root))
                self.assertEqual(errors, [])
                self.assertEqual(len(rows), 1)
                row = rows[0]
                self.assertEqual(row['category'], category)
                self.assertIn(wording, row['name_ko'])
                self.assertTrue(promo.valid(row))
                if category != 'tournament':
                    for key in ('name_ko', 'reward', 'condition', 'location'):
                        self.assertNotIn('참가', row[key])
                        self.assertNotIn('개최', row[key])
                        self.assertNotIn('공식 행사', row[key])
