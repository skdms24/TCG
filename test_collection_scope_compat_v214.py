from __future__ import annotations

import os
import sys
import unittest
from unittest.mock import patch

import auto_update_all

import feature_contract
import multi_route_event_discovery
import social_event_discovery
import update_promo_events
import update_purchase_sources
import validate_external_links


class CollectionScopeCompatV214Tests(unittest.TestCase):
    def test_collector_child_respects_parent_http_budget(self):
        for inherited, planned, expected in (("30", "60", "30"), ("30", "10", "10"),
                                             (None, "60", "60"), ("invalid", "25", "25")):
            with self.subTest(inherited=inherited, planned=planned), patch.dict(os.environ):
                if inherited is None:
                    os.environ.pop("TCG_HTTP_TIMEOUT", None)
                else:
                    os.environ["TCG_HTTP_TIMEOUT"] = inherited
                child = dict(os.environ, TCG_HTTP_TIMEOUT=planned)
                proc = auto_update_all._run_managed_process(
                    [sys.executable, "-c", "import os; print(os.environ['TCG_HTTP_TIMEOUT'])"],
                    cwd=auto_update_all.ROOT, timeout=10, env=child,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.strip(), expected)
                self.assertEqual(child["TCG_HTTP_TIMEOUT"], planned)

    def test_feature_contract_accepts_extended_asia_scope_when_core_matrix_is_complete(self):
        report = feature_contract.audit_feature_contract()
        feature = next(row for row in report["features"] if row["id"] == "promo_collab_movies")
        self.assertTrue(feature["implemented"], feature)

    def test_retired_pokemon_korea_urls_canonicalize_to_current_official_card_page(self):
        expected = "https://pokemonkorea.co.kr/"
        self.assertEqual(update_purchase_sources.checked_url("https://pokemoncard.co.kr/"), expected)
        self.assertEqual(update_purchase_sources.checked_url("https://pokemoncard.co.kr/card/225"), expected)
        self.assertEqual(update_purchase_sources.checked_url("https://new.pokemonkorea.co.kr/card"), expected)
        self.assertIn("pokemoncard.co.kr", update_purchase_sources.OFFICIAL_CHAIN_HOSTS["포켓몬 카드샵"])

    def test_retired_pokemon_korea_urls_are_not_active_discovery_routes(self):
        current = "https://pokemonkorea.co.kr/news/2"
        self.assertEqual((current,), multi_route_event_discovery.OFFICIAL_ROUTES[("포켓몬 카드", "KR")])
        pages = {row[:2]: row[2] for row in social_event_discovery.OFFICIAL_DISCOVERY_PAGES}
        self.assertEqual(current, pages[("포켓몬 카드", "KR")])
        self.assertIn("pokemoncard.co.kr", social_event_discovery.OFFICIAL_HOSTS)
        self.assertIn("new.pokemonkorea.co.kr", social_event_discovery.OFFICIAL_HOSTS)
        self.assertIn("pokemonkorea.co.kr", social_event_discovery.OFFICIAL_HOSTS)
        tracker = next(row for row in update_promo_events.KR_MOVIE_TRACKERS if row["game"] == "포켓몬 카드")
        self.assertEqual(current, tracker["source"])

    def test_event_and_link_audit_recovery_never_fall_back_to_retired_root(self):
        expected_news = "https://pokemonkorea.co.kr/news/2"
        expected_home = "https://pokemonkorea.com/"
        self.assertEqual(update_promo_events.OFFICIAL_SOURCE_REPLACEMENTS["https://pokemonkorea.co.kr/"], expected_news)
        self.assertEqual(update_promo_events.OFFICIAL_SOURCE_REPLACEMENTS["https://www.pokemonkorea.co.kr/"], expected_news)
        self.assertEqual(validate_external_links.FALLBACKS["pokemoncard.co.kr"], expected_home)
        self.assertEqual(validate_external_links.FALLBACKS["pokemonkorea.co.kr"], expected_home)


    def test_automatic_china_catalog_provenance_and_watch_sidecar(self):
        """Exercise all V571 fixtures inside mandatory Collection Verification CI."""
        from tcg_reliability.test_china_official_catalog_v571 import ChinaV571Tests
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(ChinaV571Tests)
        result=unittest.TestResult()
        suite.run(result)
        findings=[(case.id(),str(traceback)) for case,traceback in result.failures+result.errors]
        self.assertEqual(result.testsRun,5)
        self.assertEqual(findings,[],findings)


if __name__ == "__main__":
    unittest.main()
