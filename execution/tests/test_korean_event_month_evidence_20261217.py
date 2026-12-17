import datetime as dt
import unittest
from unittest.mock import patch

import auto_update_all
import static_data_publish_gate
import update_promo_events as p


class MonthEvidenceTests(unittest.TestCase):
    root='https://onepiece-cardgame.kr/events.do'
    source='https://onepiece-cardgame.kr/events/view.do?brdno=6932'

    def discover(self, page, source=None, index_region='KR', index_game='원피스 카드'):
        source=source or self.source
        html=f'<a href="{source}">원피스 카드게임 플래그쉽 배틀 2027년 1월</a>'
        responses={self.root:html,source:page}
        with patch.object(p,'event_today',return_value=dt.date(2026,12,17)), patch.object(
           p,'safe_read_text',return_value='{}'), patch.object(p,'fetch',side_effect=responses.__getitem__):
            return p.discover((index_region,index_game,self.root))

    def test_official_month_and_application_day_stay_distinct(self):
        rows,errors=self.discover(
            '<p>공지 2026-11-27</p><h2>이벤트 기간</h2><p>2027년 1월</p>'
            '<h2>이벤트 참가 방법</h2><p>안내 참조</p>'
            '<h2>응모 기간</h2><p>11월 27일 ~ 12월 14일</p>')
        self.assertEqual([],errors)
        [row]=rows
        self.assertTrue(p.valid(row))
        self.assertEqual(('2027-01-01','2027-01-31','month'),tuple(row[k] for k in ('start_date','end_date','date_precision')))
        self.assertIn('정확한 일자 미발표',row['date_label'])
        self.assertFalse(row.get('claim_deadline'))
        payload = {'items': [row], 'archive_items': []}
        auto_update_all.validate_json('promo_events.json', payload)
        self.assertEqual({}, static_data_publish_gate.first_invalid_public_row('promo_events.json', payload))

    def test_month_only_allowed_in_exact_section_on_approved_kr_event(self):
        section='<h2>이벤트 기간</h2><p>2027년 1월</p><h2>이벤트 참가 방법</h2>'
        cases=(
           ('<h2>응모 기간</h2><p>2027년 1월</p><h2>이벤트 참가 방법</h2>',self.source),
           (section.replace('1월','13월'),self.source),
           (section,'https://onepiece-cardgame.kr/topics/view.do?brdno=6932'),
           (section.replace('1월','1월 또는 2월'),self.source),
           (section + section.replace('1월','2월'),self.source),
        )
        for detail,url in cases:
            with self.subTest(url=url,detail=detail):
                rows,errors=self.discover(detail,url)
                self.assertEqual([],rows)
                self.assertTrue(any('event date evidence missing' in e for e in errors))

    def test_existing_precise_official_date_preserved(self):
        rows,errors=self.discover(
            '<h2>이벤트 기간</h2><p>2026년 11월 28일(토) ~ 12월 18일(금)</p><h2>이벤트 참가 방법</h2>')
        self.assertEqual([],errors)
        [row]=rows
        self.assertEqual('2026-11-28',row['start_date'])
        self.assertEqual('2026-12-18',row['end_date'])
        self.assertNotEqual('month',row.get('date_precision'))

    def test_month_clears_stale_claim_and_rechecks_official_period(self):
        evidence=('<h2>이벤트 기간</h2><p>2027년 1월</p><h2>이벤트 참가 방법</h2>'
                  '<p>카드게임 플래그쉽 배틀</p>')
        rows,errors=self.discover(evidence)
        self.assertEqual([],errors)
        [month]=rows
        newer=p._supersede_event({**month,'claim_deadline':'2027-02-08'},month)
        self.assertIsNone(newer.get('claim_deadline'))
        self.assertEqual('2027-02-08',newer['change_history'][0]['claim_deadline'])
        with patch.object(p,'fetch',return_value=evidence):
            _,error=p.check_existing(newer)
        self.assertIsNone(error)
        with patch.object(p,'fetch',return_value=evidence.replace('1월','2월')):
            retained,error=p.check_existing(newer)
        self.assertIn('근거 변경 또는 누락',error)
        self.assertEqual('2027-01-01',retained['start_date'])
