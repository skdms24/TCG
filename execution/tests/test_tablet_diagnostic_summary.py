import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from execution import tablet_diagnostic_summary as d
import sync_v376_successor_test_support as sync


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.info = {'status':'HOLD','reason':'PRIVATE','running':{'running_build_sha':'PRIVATE'}}
        self.data = {'last_result':{'saved':0,'errors':52,'issues':['PRIVATE 보관함 목록 용량 제한 초과','출처 요청 예산 도달']}}
        reader = patch.object(d,'read_snapshot',return_value=self.data)
        reader.start()
        self.addCleanup(reader.stop)

    @patch.object(d,'delivery_enabled',return_value=False)
    @patch.object(subprocess,'run')
    def test_local_only_and_no_duplicates(self,run,enabled):
        self.assertEqual('LOCAL_ONLY', d.record(self.root,self.root,self.info))
        self.assertEqual('RECENT', d.record(self.root,self.root,self.info))
        run.assert_not_called()
        self.assertNotIn('PRIVATE',(self.root/d.NAME).read_text())

    @patch.object(d,'delivery_enabled',return_value=True)
    @patch.object(subprocess,'run')
    def test_redaction(self,run,enabled):
        self.assertEqual('SENT',d.record(self.root,self.root,self.info))
        raw=run.call_args.kwargs['input']
        self.assertNotIn(b'PRIVATE',raw)
        self.assertEqual(['BUDGET','INDEX_FULL'],[c for c in json.loads(raw)['snapshot']['codes'] if c!='OTHER'])

    @patch.object(d,'delivery_enabled',return_value=True)
    @patch.object(subprocess,'run',side_effect=subprocess.TimeoutExpired('rclone',15))
    def test_failure_retains_local(self,run,enabled):
        self.assertEqual('DELIVERY_PENDING',d.record(self.root,self.root,self.info))
        self.assertTrue((self.root/d.NAME).is_file())

    def test_cloud_off_and_unrelated_cron_are_not_permission(self):
        for text in ('', '# TABLET_GDRIVE_SYNC.sh', '0 8 * * * bash /tmp/TABLET_GDRIVE_SYNC.sh'):
            with patch.object(subprocess,'check_output',return_value=text):
                self.assertFalse(d.delivery_enabled(self.root))

    @patch.object(d,'delivery_enabled',return_value=True)
    @patch.object(subprocess,'run')
    def test_history_is_rebuilt_and_expired(self,run,enabled):
        now=int(d.time.time())
        (self.root/'diagnostic-hours.json').write_text(json.dumps([
            {'at':now-90000,'codes':['HTTP_403']},
            {'at':now-3600,'codes':['PRIVATE','INDEX_FULL']}]))
        d.record(self.root,self.root,self.info)
        raw=run.call_args.kwargs['input']
        self.assertNotIn(b'PRIVATE',raw)
        self.assertNotIn(b'HTTP_403',raw)
        self.assertEqual(2,json.loads(raw)['issue_observations_24h']['INDEX_FULL'])

    def test_shared_child_once_per_tree_and_never_after_exception(self):
        calls=[]
        @sync._visit_once
        def child(case):
            calls.append(1)
            if len(calls)==1:
                raise ValueError
        @sync._visit_once
        def parent(case):
            child(case)
            child(case)
        with self.assertRaises(ValueError):
            parent(self)
        parent(self)
        parent(self)
        self.assertEqual(3,len(calls))

    def test_distinguish_run_time_failures_and_waits(self):
        self.data['last_result'].update(run_at='2026-12-13T13:43:35.273420+00:00',
            issues=['mtg|US: 출처 요청 예산 도달','PRIVATE: 출처 MIME 형식 오류'],
            per_source={'mtg|US':{'errors':0},'pokemon|US':{'errors':2},
                        'PRIVATE':{'errors':4},'swu|US':{'errors':True}})
        snapshot=d.snapshot(self.root,self.info,1797174182)
        self.assertLess(snapshot['collection_at'],snapshot['at'])
        self.assertEqual({'pokemon|US':2},snapshot['source_errors'])
        self.assertEqual(1,snapshot['detail_hints']['RESPONSE_MIME'])
        self.assertNotIn('PRIVATE',json.dumps(snapshot))
        for invalid in ['2027-01-01T00:00:00+00:00','2026-01-01','bad',True]:
            self.data['last_result']['run_at']=invalid
            self.assertNotIn('collection_at',d.snapshot(self.root,self.info,1797174182))

    def test_scheduler_outcomes_and_legacy_aliases(self):
        state = self.root/'scheduled-update'
        state.mkdir()
        for raw, expected in [('OK','PASS'), ('PASS','PASS'), ('FAILED','FAILED'),
                              ('HOLD','HOLD'), ('ERROR','ERROR'), ('PRIVATE','UNKNOWN'),
                              ('PRECHECK_FAILED','PRECHECK_FAILED'),
                              ('SELFTEST_FAILED','SELFTEST_FAILED')]:
            with self.subTest(raw=raw):
                (state/'autonomy-status.env').write_text(f'AUTONOMY_RESULT={raw}\n')
                snap = d.snapshot(self.root/'automation', self.info, 1797174182)
                self.assertEqual(expected, snap['autonomy'])
                self.assertNotIn('PRIVATE', json.dumps(snap))

    @patch.object(d,'delivery_enabled',return_value=True)
    @patch.object(subprocess,'run')
    def test_failure_stage_survives_delivery(self, run, enabled):
        state = self.root/'scheduled-update'
        state.mkdir()
        (state/'autonomy-status.env').write_text('AUTONOMY_RESULT=SELFTEST_FAILED\n')
        folder = self.root/'automation'
        folder.mkdir()
        self.assertEqual('SENT', d.record(self.root, folder, self.info))
        payload = run.call_args.kwargs['input']
        self.assertLessEqual(len(payload), 2048)
        report = json.loads(payload)
        self.assertEqual('SELFTEST_FAILED', report['snapshot']['autonomy'])
        self.assertEqual(1, report['issue_observations_24h']['AUTONOMY_SELFTEST_FAILED'])

    def test_observe_blocked_recovery_without_granting_it(self):
        state=self.root/'scheduled-update'
        state.mkdir()
        log=state/'logs/autonomy-20261213-230000.log'
        (state/'autonomy-status.env').write_text(f'AUTONOMY_RESULT=HOLD\nAUTONOMY_LOG={log}\n')
        with patch.object(d,'read_log',return_value=dict(first_gate_reasons=['HIGH_DRIFT_RECOVERY_ONLY'],
                largest_change_dimension='source_health',selected_gate_action='TRAIN_JOB_STRATEGY',
                recovery_action_candidates=['RECHECK_DEGRADED_SOURCES','PRIVATE'], repeated_hold_risk=True)):
            info=d.snapshot(self.root/'automation',self.info,1797174182)['recovery']
        self.assertEqual(['RECHECK_DEGRADED_SOURCES'],info['candidates'])
        self.assertFalse(info['selected_recovery'])
        self.assertTrue(info['repeat_risk'])

    @patch.object(d,'delivery_enabled',return_value=True)
    @patch.object(subprocess,'run')
    def test_optional_detail_never_expands_upload_budget(self,run,enabled):
        with patch.object(d,'snapshot',return_value={'collection':'LAST_RESULT','supervisor':'HOLD',
                'source_errors':{'PRIVATE': 'x'*2500},'collection_at':111}):
            self.assertEqual('SENT',d.record(self.root,self.root,self.info))
        payload=run.call_args.kwargs['input']
        self.assertLessEqual(len(payload),2048)
        self.assertNotIn(b'PRIVATE',payload)
        self.assertEqual(111,json.loads(payload)['snapshot']['collection_at'])
