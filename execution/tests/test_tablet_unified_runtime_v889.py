"""Real shared-budget collector call, no live requests or server deployment."""
import json
import threading
from unittest.mock import patch
from execution.tests import test_image_metadata_enrichment as fixtures
from execution import tablet_unified_runtime_v889 as runtime
import tablet_image_auto_v2 as auto
import tablet_image_library_v1 as library


class LibraryCapacityTests(fixtures.ImageFixture):
    def test_full_index_stops_rotation_once_and_keeps_the_unfinished_page(self):
        index = self.store / 'index.json'
        library._save_index(self.store, {'version':1, 'items':[]})
        before = index.read_bytes()
        batches = [(2,'pokemon|JP',1,'pokemon','JP'), (3,'pokemon|US',1,'pokemon','US')]
        candidate = dict(self.row, card_metadata={'card_code':'sv1s-001','set_code':'sv1s'})
        with patch.object(library, 'MAX_INDEX_BYTES', len(before)), \
             patch.object(auto, '_candidate_batches', return_value=batches), \
             patch.object(auto, 'candidates_pokemon', return_value=[candidate]*3), \
             patch.object(auto, 'fetch_binary', return_value=self.png) as download:
            result = auto.collect_once(self.repo, sleeper=lambda _:None)
        download.assert_called_once()
        self.assertTrue(result['storage_blocked'])
        self.assertTrue(result['deferred'])
        self.assertEqual(result['saved'], 0)
        self.assertEqual(result['errors'], 0)
        self.assertIn('목록 용량', result['issues'][0])
        state = auto._state(self.store)
        self.assertEqual(state['next_source_index'], 2)
        self.assertEqual(state['pages'], {})
        self.assertEqual(state['completed'], {})
        self.assertEqual(index.read_bytes(), before)
        self.assertEqual(list((self.store / 'images').iterdir()), [])

    def test_resume_with_1489_images_and_49_bytes_left_in_legacy_index(self):
        self.save({'card_code':'sv1s-001','set_code':'sv1s','language':'ja'})
        index = self.store / 'index.json'
        original = library._load(self.store)['items'][0]
        rows = [dict(original, id=f'{i:032x}', source_id=f'pokemon/ja/test-{i:04d}',
                     name='Card') for i in range(1489)]
        payload = {'version':1, 'items':rows}
        library._save_index(self.store, payload)
        extra, remainder = divmod(1_199_951 - index.stat().st_size, len(rows))
        self.assertTrue(0 <= extra <= 125)
        for i, row in enumerate(rows):
            row['name'] += 'x' * (extra + (i < remainder))
        library._save_index(self.store, payload)
        self.assertEqual(index.stat().st_size, 1_199_951)
        prior_image = library.get_image(rows[0]['id'])
        candidate = dict(self.row, card_metadata={'card_code':'sv1s-001','set_code':'sv1s'})
        with patch.object(auto, '_candidate_batches', return_value=[(0,'pokemon|JP',1,'pokemon','JP')]), \
             patch.object(auto, 'candidates_pokemon', return_value=[candidate]), \
             patch.object(auto, 'fetch_binary', return_value=self.png) as download:
            result = auto.collect_once(self.repo, sleeper=lambda _:None)
            self.assertEqual(result['saved'], 1, result['issues'])
            self.assertEqual(auto.collect_once(self.repo, sleeper=lambda _:None)['saved'], 0)
            download.assert_called_once()
        after = json.loads(index.read_text())['items']
        self.assertEqual(len(after), 1490)
        self.assertEqual(after[:-1], rows)
        self.assertEqual(library.get_image(rows[0]['id']), prior_image)
        self.assertEqual(library.list_images()['count'], 1490)
        full = after + [dict(original, id=f'{i:032x}') for i in range(1490, 2500)]
        library._save_index(self.store, {'version':1, 'items':full})
        self.assertEqual(library.list_images()['count'], 2500)
        self.save()
        self.assertEqual(library.list_images()['count'], 2501)
        full = library._load(self.store)['items'] + [
            dict(original, id=f'{i:032x}') for i in range(2501, library.MAX_RECORDS)]
        library._save_index(self.store, {'version':1, 'items':full})
        self.assertEqual(library.list_images()['count'], library.MAX_RECORDS)
        with self.assertRaises(library.LibraryFull):
            self.save()
        self.assertEqual(library._load(self.store)['items'], full)


class IntegratedCycleTests(fixtures.ImageMetadataTests):
    def test_health_reports_installed_collector_and_json_hooks_from_actual_handler(self):
        class Base:
            def _require_request_host(self): return True
            def json(self, payload, code=200): self.payload = payload
            def do_GET(self): return self.json({'ok': True, 'collection_health': {'healthy': True}})
        def fetch(url): raise AssertionError('health must not fetch a provider')
        fetch._tcg_raw_json_v900 = True
        handler = runtime.make_handler(Base)()
        handler.path = '/api/health'
        with patch.object(runtime, '_COLLECTOR_REVISION', 'f' * 40), patch.object(auto, 'collect_once', runtime.collect_once), patch.object(auto, 'fetch_json', fetch):
            handler.do_GET()
        self.assertTrue(handler.payload['ok'])
        info = handler.payload['unified_runtime']
        self.assertTrue(info['adapter_active'])
        self.assertTrue(info['collector_hook_active'])
        self.assertTrue(info['provider_json_hook_active'])
        self.assertEqual('f' * 40, info['startup_revision'])
        handler.path = '/other-health'
        handler.do_GET()
        self.assertNotIn('unified_runtime', handler.payload)

    def test_existing_worker_entry_repairs_set_only_photo_and_keeps_original(self):
        saved = self.save({'set_code': 'sv1s'})
        before = library.get_image(saved['id'])
        with patch.object(runtime, '_COLLECTOR_REVISION', 'e' * 40), patch.object(auto, '_candidate_batches', return_value=[]), patch.object(auto, 'fetch_json', return_value={
                'id': 'sv1s-001', 'localId': '001', 'set': {'id': 'sv1s'}}) as fetch:
            result = runtime.collect_once(self.repo, sleeper=lambda _: None)
        self.assertEqual(1, result['metadata_enriched'])
        self.assertEqual(1, result['metadata_repair_attempted'])
        self.assertEqual(1, fetch.call_count)
        self.assertEqual(before, library.get_image(saved['id']))
        self.assertEqual('001', library.list_images()['items'][0]['card_metadata']['card_number'])
        self.assertEqual(result, auto._state(self.store)['last_result'])
        self.assertEqual(901, result['receipt_schema'])
        self.assertEqual('e' * 40, result['collector_revision'])
        self.assertIn('cycle_finished_at', result)
        self.assertIsNone(getattr(auto._BUDGET_CONTEXT, 'current', None))

    def test_repair_and_original_collector_share_identical_budget(self):
        self.save({})
        seen = []
        def repair(*args, **kwargs):
            seen.append(auto._BUDGET_CONTEXT.current)
            return {'attempted': 0, 'enriched': 0, 'issues': [], 'deferred': False}
        original = auto._collect_once
        def collect(*args, **kwargs):
            self.assertIs(seen[0], auto._BUDGET_CONTEXT.current)
            return original(*args, **kwargs)
        with patch.object(runtime, 'repair_existing', side_effect=repair), patch.object(auto, '_collect_once', side_effect=collect), patch.object(auto, 'fetch_json', return_value={'id': 'sv1s-001', 'set': {'id': 'sv1s'}}), patch.object(auto, '_candidate_batches', return_value=[]):
            runtime.collect_once(self.repo)

    def test_install_refuses_second_scheduler(self):
        from types import SimpleNamespace
        fake = SimpleNamespace(Handler=object)
        with patch.object(runtime, '_INSTALLED', False), patch.object(auto, '_SCHEDULER', object()):
            with self.assertRaises(RuntimeError):
                runtime.install(fake)
        self.assertIs(fake.Handler, object)

    def test_install_is_idempotent_and_existing_worker_uses_new_cycle(self):
        from types import SimpleNamespace
        class Base:
            pass
        fake = SimpleNamespace(Handler=Base)
        with patch.object(runtime, '_INSTALLED', False), patch.object(auto, 'collect_once', runtime._ORIGINAL_COLLECT), patch.object(auto, '_THREAD', None), patch.object(auto, '_SCHEDULER', None):
            runtime.install(fake)
            first = fake.Handler
            runtime.install(fake)
            self.assertIs(first, fake.Handler)
            self.assertIs(auto.collect_once, runtime.collect_once)
            self.assertTrue(issubclass(first, Base))

    def test_unified_http_route_contains_real_photo_metadata_and_collection_button(self):
        import io
        self.save({'set_code': 'sv1s', 'card_number': '001'})
        class Base:
            def _require_request_host(self): return True
            def send_response(self, code): self.code = code
            def send_header(self, key, value): pass
            def end_headers(self): pass
            def json(self, payload, code=200): self.code, self.payload = code, payload
            def do_GET(self): self.fallback = True
        h = runtime.make_handler(Base)()
        h.path = '/tablet-unified'
        h.directory = str(self.repo)
        h.client_address = ('127.0.0.1', 1234)
        h.wfile = io.BytesIO()
        (self.repo / 'index.html').write_text('''<!doctype html><html><head><meta http-equiv="Content-Security-Policy" content="default-src 'self'; connect-src 'self'; script-src 'self'; style-src 'unsafe-inline'"></head><body><a class="feature-shortcut" href="#releaseBoard" data-feature-key="promo-event-info">행사<small>설명</small></a></body></html>''')
        h.do_GET()
        self.assertEqual(200, h.code)
        page = h.wfile.getvalue().decode()
        self.assertIn('/api/local-card-images/display/', page)
        self.assertNotIn('data:image/', page)
        self.assertIn('001', page)
        self.assertIn('/api/local-card-images/auto-start', page)
        self.assertIn('id="tcg903-grid"', page)
        self.assertIn("connect-src 'self'", page)
        h.path = '/index.html'
        h.wfile = io.BytesIO()
        h.do_GET()
        self.assertIn('TCG 카드·BOX 라이브러리', h.wfile.getvalue().decode())
        h.path = '/index.html?view=classic'
        h.wfile = io.BytesIO()
        h.do_GET()
        self.assertIn('data-feature-key="promo-event-info"', h.wfile.getvalue().decode())
        h.client_address = ('192.168.0.2', 1234)
        h.do_GET()
        self.assertEqual(403, h.code)

    def test_all_existing_feature_menus_survive_in_new_navigation(self):
        from pathlib import Path
        import re
        root = Path(__file__).resolve().parents[2]
        original = (root / 'index.html').read_text()
        keys = set(re.findall(r'data-feature-key="([^"]+)"', original))
        navigation = runtime.feature_navigation(root)
        self.assertGreaterEqual(len(keys), 18)
        for key in keys:
            self.assertIn('/index.html?feature=' + key, navigation)
        self.assertIn('프로모', navigation)
        self.assertIn('구매', navigation)
        self.assertIn('학습', navigation)

    def test_rebound_host_is_rejected_before_any_private_data_read(self):
        import io
        class Base:
            def _require_request_host(self):
                self.code = 421
                return False
            def do_GET(self):
                raise AssertionError('rejected request reached fallback')
        h = runtime.make_handler(Base)()
        h.client_address = ('127.0.0.1', 1234)
        h.directory = str(self.repo)
        h.wfile = io.BytesIO()
        for path in ('/tablet-events-all', '/tablet-unified', '/api/local-card-images/catalog-links', '/index.html',
                     '/tablet_market_hub_v881.html', '/any-other-route'):
            h.path = path
            with patch.object(runtime, 'read_live') as read, patch.object(runtime, 'export_html') as export:
                h.do_GET()
                read.assert_not_called()
                export.assert_not_called()
            self.assertEqual(421, h.code)
        self.assertEqual(b'', h.wfile.getvalue())

    def test_registry_event_route_filters_and_preserves_loopback_guard(self):
        import io
        import shutil
        from pathlib import Path
        shutil.copyfile(Path(__file__).resolve().parents[2] / 'tcg_game_registry.json', self.repo / 'tcg_game_registry.json')
        class Base:
            def _require_request_host(self): return True
            def send_response(self, code): self.code = code
            def send_header(self, key, value): pass
            def end_headers(self): pass
            def json(self, payload, code=200): self.code, self.payload = code, payload
            def do_GET(self): raise AssertionError('event route reached fallback')
        h = runtime.make_handler(Base)()
        (self.repo / 'index.html').write_text('<html><head></head><body><main class="app"><section id="releaseBoard">행사</section></main></body></html>')
        h.path = '/tablet-events-all?game=mtg&region=US'
        h.directory = str(self.repo)
        h.client_address = ('127.0.0.1', 1234)
        h.wfile = io.BytesIO()
        h.do_GET()
        self.assertEqual(200, h.code)
        page = h.wfile.getvalue().decode()
        self.assertIn('전체 TCG', page)
        self.assertIn('NOT_SEARCHED', page)
        self.assertIn('value="mtg" selected', page)
        self.assertIn('<option selected>US', page)
        h.client_address = ('192.168.0.2', 1234)
        h.do_GET()
        self.assertEqual(403, h.code)

    def test_display_endpoint_serves_verified_photo_and_preserves_access_guards(self):
        import io
        from PIL import Image
        saved = self.save({'set_code': 'sv1s', 'card_number': '001'})
        before = library.get_image(saved['id'])
        class Base:
            def _require_request_host(self): return self.host_ok
            def send_response(self, code): self.code = code
            def send_header(self, key, value): self.headers[key] = value
            def end_headers(self): pass
            def json(self, payload, code=200): self.code, self.payload = code, payload
            def do_GET(self): raise AssertionError('display route fallback')
        h = runtime.make_handler(Base)()
        h.host_ok = True
        h.path = '/api/local-card-images/display/' + saved['id']
        h.directory = str(self.repo)
        h.client_address = ('127.0.0.1', 1234)
        h.headers = {}; h.wfile = io.BytesIO()
        from execution import tablet_image_unified_v888 as images
        with patch.object(images, 'display_compression', side_effect=AssertionError('encoding in display HTTP')):
            h.do_GET()
        self.assertEqual(200, h.code)
        self.assertTrue(h.headers['Content-Type'].startswith('image/'))
        self.assertEqual('private, no-store', h.headers['Cache-Control'])
        with Image.open(io.BytesIO(h.wfile.getvalue())) as photo:
            photo.load()
        self.assertEqual(before, library.get_image(saved['id']))
        h.path = '/api/local-card-images/display/../../bad'
        h.do_GET()
        self.assertEqual(400, h.code)
        h.path = '/api/local-card-images/display/' + saved['id']
        h.client_address = ('192.168.1.2', 1234)
        h.do_GET()
        self.assertEqual(403, h.code)
        h.host_ok = False; h.wfile = io.BytesIO()
        h.do_GET()
        self.assertEqual(b'', h.wfile.getvalue())
