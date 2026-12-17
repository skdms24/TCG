"""Provider detail enrichment is bounded, local and identity-specific; no live calls."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
import tablet_image_auto_v2 as auto
import tablet_image_library_v1 as library
from execution import tablet_catalog_bridge as bridge


class ImageFixture(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.base=Path(temp.name);self.repo=self.base/'repo';self.repo.mkdir()
        self.store=self.base/'private';self.store.mkdir();(self.store/'images').mkdir()
        self.addCleanup(patch.stopall);patch.object(library,'storage_root',return_value=self.store).start()
        self.write('tcg_game_registry.json',{'schema_version':1,'games':[{'id':'pokemon','canonical':'Pokémon'}]})
        self.write('market_watch.json',{'items':[]});self.write('releases.json',{'items':[]});self.write('market_prices.json',{'entries':{}})
        buf=io.BytesIO();Image.new('RGB',(20,30),'white').save(buf,format='PNG');self.png=buf.getvalue()
        self.row={'key':'pokemon/ja/sv1s-001','provider':'TCGdex','game_id':'pokemon','region':'JP','kind':'CARD',
                  'name':'Fixture sv1s-001','url':'https://assets.tcgdex.net/ja/sv/sv1s/001/high.webp',
                  'source':'https://api.tcgdex.net/v2/ja/cards',
                  'card_metadata':{'card_code':'sv1s-001','language':'ja'}}
    def write(self,name,payload):(self.repo/name).write_text(json.dumps(payload))
    def save(self,metadata=None):
        return library.save_image(self.repo,{'game_id':'pokemon','region':'JP','kind':'CARD','name':'Fixture',
            'provider':'TCGdex','source_id':self.row['key'],'source_url':self.row['source'],
            'card_metadata':metadata if metadata is not None else self.row['card_metadata'],
            'image_base64':'data:image/png;base64,'+base64.b64encode(self.png).decode()},trusted_auto=True)


class ImageRotationTests(ImageFixture):
    def test_small_remaining_quota_preserves_pending_page_without_more_downloads(self):
        with patch.object(auto, '_candidate_batches', return_value=[(0,'pokemon|JP',5,'pokemon','JP')]), \
                patch.object(auto, 'candidates_pokemon', return_value=[self.row, self.row]), \
                patch.object(auto, '_complete_candidate_metadata', side_effect=lambda row: row), \
                patch.object(auto.policy, 'RUN_BYTES', 4), \
                patch.object(auto.urllib.request, 'build_opener') as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.status = 200
            response.geturl.return_value = self.row['url']
            response.headers = {'Content-Length': '6', 'Content-Type': 'image/png'}
            result = auto.collect_once(self.repo, sleeper=lambda _: None)
            self.assertTrue(result['deferred'])
            self.assertEqual((result['saved'], result['errors'], result['scanned']), (0, 0, 1))
            self.assertNotIn('pokemon|JP', auto._state(self.store)['pages'])
            self.assertEqual(opener.return_value.open.call_count, 1)
            response.read1.assert_not_called()


    def test_scryfall_filtered_batch_reaches_print_and_wraps(self):
        self.write('tcg_game_registry.json',{'schema_version':1,'games':[{'id':'mtg','canonical':'Magic'}]})
        def batches(state, priority):
            yield 0, 'mtg|US', state['pages'].get('mtg|US', 1), 'mtg', 'US'
        url = 'https://cards.scryfall.io/large/front/1/2/test.jpg'
        card = dict(id='12345678-1234-1234-1234-123456789abc', lang='en', games=['paper'],
                    name='Test', image_uris={'large':url})
        response = {'data':[dict(card, lang='ja')]*8 + [card], 'has_more':False}
        with patch.object(auto, '_candidate_batches', batches), patch.object(
                auto, 'fetch_json', return_value=response) as fetch, patch.object(
                auto, 'fetch_binary', return_value=self.png) as download:
            self.assertEqual(auto.collect_once(self.repo, sleeper=lambda _:None)['saved'], 0)
            self.assertEqual(auto._state(self.store)['pages']['mtg|US'], 2)
            self.assertEqual(auto.collect_once(self.repo, sleeper=lambda _:None)['saved'], 1)
            self.assertEqual(auto._state(self.store)['pages']['mtg|US'], 1)
            download.assert_called_once_with(url)
            self.assertEqual(fetch.call_count, 2)

    def test_scryfall_remote_boundary_and_empty_end(self):
        for page, rows, more, expected in [(1,[{}]*8,True,23),(22,[{}]*175,True,23),
                                           (23,[],False,1),(100000,[{}]*175,True,1)]:
            with self.subTest(page=page), patch.object(auto,'fetch_json',
                    return_value={'data':rows,'has_more':more}) as fetch:
                result=auto.candidates_mtg('US',page)
                self.assertEqual([],result)
                self.assertEqual(result.next_page,expected)
                fetch.assert_called_once()

    def test_filtered_pokemon_page_reaches_printed_card_then_wraps(self):
        digital = {'id':'A1-001','image':'https://assets.tcgdex.net/ja/tcgp/A1/001'}
        printed = {'id':'sv1s-001','name':'Fixture','image':self.row['url'].removesuffix('/high.webp')}
        def batches(state, priority):
            yield 0, 'pokemon|JP', state['pages'].get('pokemon|JP', 1), 'pokemon', 'JP'
        with patch.object(auto, '_candidate_batches', batches), patch.object(
                auto, 'fetch_json', side_effect=[[digital]*8, [printed], {'id':'sv1s-001','set':{'id':'sv1s'}}, []]
        ) as fetch, patch.object(auto, 'fetch_binary', return_value=self.png) as download:
            self.assertEqual(auto.collect_once(self.repo, sleeper=lambda _:None)['saved'], 0)
            self.assertEqual(auto._state(self.store)['pages']['pokemon|JP'], 2)
            self.assertEqual(auto.collect_once(self.repo, sleeper=lambda _:None)['saved'], 1)
            self.assertIn('page=2', fetch.call_args_list[1].args[0])
            download.assert_called_once_with(self.row['url'])
            auto.collect_once(self.repo, sleeper=lambda _:None)
            self.assertEqual(auto._state(self.store)['pages']['pokemon|JP'], 1)

    def test_exhausted_request_budget_keeps_next_source_for_next_cycle(self):
        sources = {('pokemon',region):'TCGdex' for region in ('JP','US')}
        def listing(url):
            auto._BUDGET_CONTEXT.current.reserve_request('TCGdex')
            return []
        with patch.object(auto, 'SUPPORTED', sources), patch.object(auto.policy, 'RUN_REQUESTS', 1), \
                patch.object(auto, 'fetch_json', side_effect=listing):
            result = auto.collect_once(self.repo, sleeper=lambda _:None)
        self.assertTrue(result['deferred'])
        self.assertEqual(auto._state(self.store)['next_source_index'], 1)

    def test_broken_http_response_does_not_abort_later_sources(self):
        from http.client import IncompleteRead
        with patch.object(auto, 'SUPPORTED', {('pokemon','JP'):'TCGdex', ('pokemon','US'):'TCGdex'}), \
                patch.object(auto.urllib.request, 'build_opener') as opener, patch.object(auto.policy, 'REQUEST_SPACING', 0):
            opener.return_value.open.side_effect = IncompleteRead(b'abc')
            result = auto.collect_once(self.repo, sleeper=lambda _:None)
        self.assertEqual(result['errors'], 2)
        self.assertEqual(result['budget']['requests_last_24h'], 2)
        self.assertEqual(result['budget']['bytes_last_24h'], 6)


class ImageMetadataTests(ImageFixture):
    def test_detail_request_uses_exact_locale_and_card_id(self):
        with patch.object(auto,'fetch_json',return_value={'id':'sv1s-001','localId':'001',
                'set':{'id':'sv1s','name':'Fixture Set'},'rarity':'Rare','category':'Pokemon'}) as fetch:
            row=auto._complete_candidate_metadata(self.row)
        fetch.assert_called_once_with('https://api.tcgdex.net/v2/ja/cards/sv1s-001')
        self.assertEqual(row['card_metadata']['set_code'],'sv1s')
        self.assertEqual(row['card_metadata']['card_number'],'001')
        self.assertEqual(row['source'],'https://api.tcgdex.net/v2/ja/cards/sv1s-001')
        self.assertNotIn('set_code',self.row['card_metadata'])
    def test_wrong_card_detail_is_not_attached(self):
        for detail in ({'id':'sv1s-002'},[],None):
            with self.subTest(detail=detail),patch.object(auto,'fetch_json',return_value=detail):
                with self.assertRaises(auto.ProviderError):auto._complete_candidate_metadata(self.row)
    def test_existing_complete_metadata_does_not_trigger_detail(self):
        row={**self.row,'card_metadata':{'card_code':'sv1s-001','set_code':'sv1s'}}
        with patch.object(auto,'fetch_json') as fetch:self.assertEqual(auto._complete_candidate_metadata(row),row)
        fetch.assert_not_called()
    def test_metadata_persists_with_image_and_missing_fields_are_queued(self):
        saved=self.save();record=library.list_images()['items'][0]
        self.assertEqual(record['card_metadata'],self.row['card_metadata'])
        report=bridge.build_report(self.repo)
        self.assertEqual(report['summary']['card_metadata_gaps'],1)
        task=next(x for x in report['gap_queue'] if x.get('image_id')==saved['id'])
        self.assertEqual(task['missing_fields'],['set_reference'])
        bridge.write_gap_queue(self.repo)
        self.assertTrue((self.store/'collection_gap_queue_v2.json').is_file())
    def test_enrichment_updates_only_missing_metadata_and_keeps_image_bytes(self):
        saved=self.save();before={x.name:x.read_bytes() for x in (self.store/'images').iterdir()}
        self.assertTrue(library.enrich_auto_metadata(saved['id'],'TCGdex',self.row['key'],{'set_code':'sv1s'}))
        self.assertEqual(before,{x.name:x.read_bytes() for x in (self.store/'images').iterdir()})
        self.assertFalse(library.enrich_auto_metadata(saved['id'],'TCGdex',self.row['key'],{'set_code':'other'}))
        self.assertFalse(library.enrich_auto_metadata(saved['id'],'Scryfall',self.row['key'],{'rarity':'Rare'}))
        self.assertFalse(library.enrich_auto_metadata(saved['id'],'TCGdex','wrong',{'rarity':'Rare'}))
        self.assertEqual(bridge.build_report(self.repo)['summary']['card_metadata_gaps'],0)
    def test_deleted_image_is_not_recreated_by_metadata_enrichment(self):
        saved=self.save();library.delete_image(saved['id'])
        self.assertFalse(library.enrich_auto_metadata(saved['id'],'TCGdex',self.row['key'],{'set_code':'sv1s'}))
        self.assertEqual(library.list_images()['count'],0)
        self.assertEqual(list((self.store/'images').iterdir()),[])
    def test_untrusted_or_unbounded_metadata_is_rejected_before_storage(self):
        for metadata in ({'unsupported':'x'},{'set_code':'x'*41},{'card_code':True},{'card_code':'a\nb'}):
            with self.subTest(metadata=metadata),self.assertRaises(ValueError):self.save(metadata)
        self.assertEqual(list((self.store/'images').iterdir()),[])
    def test_old_completed_image_is_enriched_without_image_download(self):
        saved=self.save();state=auto._state(self.store)
        state['completed'][hashlib.sha256(self.row['key'].encode()).hexdigest()]={'id':saved['id']}
        auto._save(self.store,state)
        complete={**self.row,'card_metadata':{**self.row['card_metadata'],'set_code':'sv1s'}}
        with patch.object(auto,'_candidate_batches',return_value=[(0,'pokemon|JP',1,'pokemon','JP')]), \
             patch.object(auto,'candidates_pokemon',return_value=[self.row]), \
             patch.object(auto,'_complete_candidate_metadata',return_value=complete), \
             patch.object(auto,'fetch_binary') as download:
            result=auto.collect_once(self.repo,sleeper=lambda _:None)
        download.assert_not_called();self.assertEqual(result['metadata_enriched'],1)
        self.assertEqual(result['saved'],0);self.assertEqual(result['skipped'],1)
        self.assertEqual(library.list_images()['items'][0]['card_metadata']['set_code'],'sv1s')
    def test_completed_deleted_card_does_not_request_metadata(self):
        saved=self.save();library.delete_image(saved['id']);state=auto._state(self.store)
        state['completed'][hashlib.sha256(self.row['key'].encode()).hexdigest()]={'id':saved['id']}
        auto._save(self.store,state)
        with patch.object(auto,'_candidate_batches',return_value=[(0,'pokemon|JP',1,'pokemon','JP')]), \
             patch.object(auto,'candidates_pokemon',return_value=[self.row]), \
             patch.object(auto,'_complete_candidate_metadata') as detail:
            result=auto.collect_once(self.repo,sleeper=lambda _:None)
        detail.assert_not_called();self.assertEqual(result['skipped'],1)
    def test_set_metadata_alone_never_joins_a_card(self):
        self.assertEqual(bridge.codes('pokemon',{'card_metadata':{'set_code':'SV1S'}}),[])
        self.assertEqual(bridge.codes('pokemon',{'card_metadata':{'card_code':'SV1S-001'}}),['SV1S001'])


class ImageTransportTests(unittest.TestCase):
    url = 'https://assets.tcgdex.net/en/card.png'

    def download(self, declared, chunks, remaining=4, limit=8, times=None):
        from unittest.mock import MagicMock
        budget = MagicMock()
        budget.byte_allowance.return_value = remaining
        budget.remaining_seconds.return_value = 25
        self.budget = budget
        with patch.object(auto._BUDGET_CONTEXT, 'current', budget, create=True), \
                patch.object(auto.urllib.request, 'build_opener') as opener, \
                patch.object(auto.time, 'monotonic', side_effect=times, return_value=0):
            response = opener.return_value.open.return_value.__enter__.return_value
            response.status = 200
            response.geturl.return_value = self.url
            response.headers = {'Content-Length': declared, 'Content-Type': 'image/png'}
            response.read1.side_effect = chunks
            self.response = response
            return auto.fetch_binary(self.url, limit)

    def test_daily_remainder_defers_before_body(self):
        with self.assertRaises(auto.policy.Deferred):
            self.download('6', [])
        self.response.read1.assert_not_called()

    def test_undeclared_remainder_defers_and_counts_bytes(self):
        with self.assertRaises(auto.policy.Deferred):
            self.download('', [b'abcd'])
        self.response.read1.assert_called_once_with(4)
        self.assertEqual(self.budget.add_bytes.call_args.args[1], 4)

    def test_late_eof_cannot_authorize_bytes(self):
        with self.assertRaises(auto.policy.Deferred):
            self.download('3', [b'abc', b''], times=[0, 1, 2, 3, 14])
        self.assertEqual(self.budget.add_bytes.call_args.args[1], 3)

    def test_explicit_transport_timeout_keeps_safe_hint(self):
        from urllib.error import URLError
        for error in (TimeoutError('private'), URLError(TimeoutError('private'))):
            with self.assertRaisesRegex(auto.ProviderError, '시간 초과') as caught:
                self.download('', [error])
            self.assertNotIn('private', str(caught.exception))

    def test_hard_cap_and_bad_lengths_still_fail(self):
        for declared, chunks in [('9', []), ('bad', []), ('4', [b'a', b'']), ('', [b'123456789'])]:
            with self.assertRaises(auto.ProviderError):
                self.download(declared, chunks, remaining=8)
        self.assertEqual(self.download('4', [b'abcd', b'']), b'abcd')


if __name__=='__main__':unittest.main()
