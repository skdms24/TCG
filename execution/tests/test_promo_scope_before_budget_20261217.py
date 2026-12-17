import datetime as dt
import unittest
from unittest.mock import patch

import update_promo_events as promo


class ScopeBeforeBudgetTests(unittest.TestCase):
    root='https://www.naruto-cardgame.com/asia-en/'

    def get(self, links, region='KR'):
        html=''.join(f'<a href="{href}">{title}</a>' for href,title in links)
        requests=[]
        def fetch(src):
            requests.append(src)
            if src==self.root:
                return html
            if '/outside' in src:
                return '<p>detail has no date</p>'
            return '<p>Event Period December 26 - 29, 2026</p>'
        with patch.object(promo,'fetch',side_effect=fetch),patch.object(promo,'safe_read_text',return_value='{}'),patch.object(
           promo,'event_today',return_value=dt.date(2026,12,17)):
            rows,errors=promo.discover((region,'나루토 카드',self.root))
        return rows,errors,requests

    def test_known_outside_results_do_not_starve_later_seoul_event(self):
        outside=[(f'/outside{i}','Naruto Event in Kuala Lumpur') for i in range(promo.MAX_DETAIL_REQUESTS_PER_INDEX)]
        rows,errors,calls=self.get(outside+[('/seoul','Naruto Event in Seoul')])
        self.assertEqual([],errors)
        self.assertEqual([self.root,'https://www.naruto-cardgame.com/seoul'],calls)
        self.assertEqual(['KR'],[row['region'] for row in rows])

    def test_after_two_results_does_not_report_outside_as_unreviewed(self):
        exact=[('/seoul','Naruto Event in Seoul'),('/busan','Naruto Event in Busan')]
        rows,errors,calls=self.get(exact+[('/outside','Naruto Event in Kuala Lumpur'),
                                         ('https://untrusted.invalid/new','Naruto Event in Seoul')])
        self.assertEqual(2,len(rows))
        self.assertEqual([],errors)
        self.assertEqual(3,len(calls))
        rows,errors,_=self.get(exact+[('/new','Naruto Event in Seongnam')])
        self.assertEqual(2,len(rows))
        self.assertTrue(any('result budget reached' in error for error in errors))

    def test_approved_asia_scope_and_unknown_date_still_follow_existing_policy(self):
        rows,errors,calls=self.get([('/malaysia','Naruto Event in Kuala Lumpur')],'ASIA')
        self.assertEqual(['ASIA'],[row['region'] for row in rows])
        self.assertEqual([],errors)
        self.assertEqual(2,len(calls))
        rows,errors,calls=self.get([('/outside-unknown','Naruto Card Game Event Information')])
        self.assertEqual([],rows)
        self.assertTrue(any('event date evidence missing' in error for error in errors))
        self.assertEqual(2,len(calls))

    def test_later_dated_notice_still_discovered_after_detail_budget_is_reached(self):
        unresolved=[(f'/outside-ambiguous{i}','Naruto Card Game Event Information')
                    for i in range(promo.MAX_DETAIL_REQUESTS_PER_INDEX+3)]
        rows,errors,calls=self.get(unresolved+[('/known-date','Naruto Event in Seoul 2026-12-26')])
        self.assertEqual([('KR','2026-12-26')],[(r['region'],r['start_date']) for r in rows])
        self.assertEqual(promo.MAX_DETAIL_REQUESTS_PER_INDEX+1,len(calls))
        self.assertEqual(1,sum('detail request budget reached' in e for e in errors))
        self.assertTrue(any('event date evidence missing' in e for e in errors))
