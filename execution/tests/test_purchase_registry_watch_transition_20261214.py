"""Replay the actual offline registry's promotion change against the current purchase collector."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import auto_update_all
import social_stock_discovery
import tcg_game_registry as registry
import update_purchase_sources as purchase

ROOT = Path(__file__).resolve().parents[2]
FILES = ('tcg_game_registry.json', 'purchase_sources.json', 'releases.json',
         'promo_events.json', 'market_watch.json', 'market_prices.json')
GAME = 'GUNDAM CARD GAME'


def gundam(result):
    return [r for r in result['sources'] if GAME in r.get('games', []) and r.get('registry_generated') is True]


class PurchaseRegistryWatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in FILES:
            (self.root / name).write_bytes((ROOT / name).read_bytes())
        self.data = self.root / 'purchase_sources.json'
        self.initial = json.loads(self.data.read_bytes())
        self.active = (self.root / 'tcg_game_registry.json').read_bytes()
        self.addCleanup(patch.stopall)
        patch.object(purchase, 'ROOT', self.root).start()
        patch.object(purchase, 'DATA', self.data).start()
        patch.object(purchase, 'probe_official_sources', return_value=({}, [])).start()
        patch.object(social_stock_discovery, 'main', return_value={}).start()
        report = registry.review_registry(self.root,
                  now=datetime(2026, 12, 14, 1, 21, tzinfo=timezone.utc), persist=True)
        observed = next(row for row in report['reviewed'] if row['canonical'] == GAME)
        self.assertEqual('watch', observed['state'])
        self.assertFalse(observed['catalog_ok'])
        self.assertEqual(6, len(gundam(self.initial)))
        # Match the real subprocess loading the already-reviewed registry.
        patch.object(purchase, 'GAMES', purchase.current_validation_games(self.root)).start()

    def test_watch_transition_and_repromotion_keep_generic_records_and_no_stock_claim(self):
        before = {r['name']: r for r in self.initial['sources'] if r.get('registry_generated') is not True}
        updated = purchase.main()
        self.assertEqual([], gundam(updated))
        self.assertEqual([], updated['collection_errors'])
        self.assertGreaterEqual(updated['retired_registry_generated_count'], 6)
        after = {r['name']: r for r in updated['sources'] if r.get('registry_generated') is not True}
        self.assertTrue(set(before) <= set(after))
        self.assertTrue(all(after[name]['games'] == old['games'] for name, old in before.items()))
        auto_update_all.validate_json('purchase_sources.json', updated, root=self.root)
        self.assertEqual(0, purchase.main()['retired_registry_generated_count'])
        (self.root / 'tcg_game_registry.json').write_bytes(self.active)
        again = purchase.main()
        self.assertEqual(6, len(gundam(again)))
        self.assertTrue(all(r.get('inventory_verified') is False for r in gundam(again)))
        self.assertEqual([], again['collection_errors'])

    def test_manual_fields_or_confirmed_inventory_are_never_discarded(self):
        for fields in ({'review_note': 'owner note'}, {'inventory_verified': True},
                       {'note': 'curated note'}, {'registry_generated': False}):
            with self.subTest(fields=fields):
                altered = deepcopy(self.initial)
                gundam(altered)[0].update(fields)
                raw = json.dumps(altered).encode()
                self.data.write_bytes(raw)
                with self.assertRaisesRegex(ValueError, '기존 목록 유지'):
                    purchase.main()
                self.assertEqual(raw, self.data.read_bytes())

    def test_invalid_registry_fails_closed_without_overwriting_existing_data(self):
        raw = self.data.read_bytes()
        (self.root / 'tcg_game_registry.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'TCG_GAME_REGISTRY_INVALID'):
            purchase.main()
        self.assertEqual(raw, self.data.read_bytes())


class PurchaseScopeTests(unittest.TestCase):
    def test_category_contract_and_explicit_empty_scope(self):
        from feature_contract import audit_feature_contract
        self.assertNotIn('autonomous_tcg_category_discovery', audit_feature_contract(ROOT)['missing'])
        args = ('demo', 'demo', 'demo')
        self.assertEqual(sorted(purchase.GAMES), purchase._retail_row(*args)['games'])
        self.assertEqual([], purchase._retail_row(*args, allowed_games=frozenset())['games'])
        self.assertEqual(['A', 'B'], purchase._retail_row(*args, allowed_games={'B','A'})['games'])
