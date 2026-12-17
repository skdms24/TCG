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
    @patch.object(d.time,'sleep')
    def test_failure_retains_local(self,sleep,run,enabled):
        self.assertEqual('DELIVERY_PENDING',d.record(self.root,self.root,self.info))
        self.assertEqual(2,run.call_count)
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

    def observed(self, previous, latest):
        (self.root/'diagnostic-hours.json').write_text(json.dumps(previous))
        with patch.object(d,'snapshot',return_value=latest), patch.object(
                d,'delivery_enabled',return_value=True), patch.object(subprocess,'run') as send:
            self.assertEqual('SENT',d.record(self.root,self.root,self.info))
            payload=send.call_args.kwargs['input']
            self.assertLessEqual(len(payload),2048)
            return json.loads(payload)['observed_runs_24h']

    def test_hourly_readback_does_not_multiply_runs(self):
        now=int(d.time.time())
        old=dict(at=now-3600,codes=['HIGH_DRIFT'],collection_at=now-7200,
                 autonomy_at=now-8000,zero_save_error=True)
        latest=dict(collection='LAST_RESULT',supervisor='SUPERVISING',high_drift=True,
                    collection_at=now-7200,autonomy_at=now-8000,counts=dict(saved=0,errors=1))
        self.assertEqual(dict(collection=1,zero_save_errors=1,high_drift=1),
                         self.observed([old,dict(old,at=now-500)],latest))

    def test_distinct_runs_exclude_stale_malformed_and_unattributed(self):
        now=int(d.time.time())
        old=[dict(at=now-3600,codes=['HIGH_DRIFT'],collection_at=t,autonomy_at=t,
                  zero_save_error=True) for t in (True,'PRIVATE',now+300,now-90000,now-7200)]
        latest=dict(collection='LAST_RESULT',supervisor='SUPERVISING',high_drift=True,
                    collection_at=now-300,counts=dict(saved=36,errors=1))
        self.assertEqual(dict(collection=2,zero_save_errors=1,high_drift=1),
                         self.observed(old,latest))

    def test_delayed_collection_requires_enabled_idle_supervisor(self):
        now=1797210657
        self.data['last_result']['run_at']='2026-12-13T12:43:35+00:00'
        self.data.update(auto_enabled=True,job={'running':False})
        info=dict(status='SUPERVISING',collection_interval_seconds=21600)
        self.assertTrue(d.snapshot(self.root,info,now)['collection_late'])
        for enabled,running in ((False,False),(True,True),(None,False)):
            self.data.update(auto_enabled=enabled,job={'running':running})
            self.assertNotIn('collection_late',d.snapshot(self.root,info,now))

    def test_autonomy_timestamp_requires_offset_and_known_outcome(self):
        state=self.root/'scheduled-update'
        state.mkdir()
        for date, expected in [('2026-12-13T23:00:15+0900',True),
                               ('2026-12-13T23:00:15',False),('bad',False)]:
            (state/'autonomy-status.env').write_text('AUTONOMY_RESULT=HOLD\nAUTONOMY_LAST_RUN='+date)
            self.assertEqual(expected,'autonomy_at' in d.snapshot(self.root/'automation',self.info,1797210657))

    @patch.object(d.time,'sleep')
    @patch.object(d,'delivery_enabled',return_value=True)
    @patch.object(subprocess,'run')
    def test_timeout_reuses_redacted_payload_and_counts_once(self, run, enabled, sleep):
        run.side_effect = [subprocess.TimeoutExpired('rclone',15), subprocess.CompletedProcess([],0)]
        self.assertEqual('SENT',d.record(self.root,self.root,self.info))
        self.assertEqual(2,run.call_count)
        self.assertEqual(run.call_args_list[0],run.call_args_list[1])
        payload=run.call_args.kwargs['input']
        self.assertNotIn(b'PRIVATE',payload)
        self.assertLessEqual(len(payload),2048)
        self.assertEqual(1,json.loads(payload)['observations_24h'])
        self.assertEqual('RECENT',d.record(self.root,self.root,self.info))
        self.assertEqual(2,run.call_count)
        sleep.assert_called_once()

    @patch.object(d.time,'sleep')
    @patch.object(d,'delivery_enabled',side_effect=[True,False])
    @patch.object(subprocess,'run',side_effect=subprocess.TimeoutExpired('rclone',15))
    def test_cloud_off_during_backoff_cancels_retry(self,run,enabled,sleep):
        self.assertEqual('LOCAL_ONLY',d.record(self.root,self.root,self.info))
        run.assert_called_once()
        self.assertTrue((self.root/d.NAME).is_file())

    @patch.object(d,'delivery_enabled',return_value=True)
    @patch.object(subprocess,'run',side_effect=subprocess.CalledProcessError(1,'rclone'))
    def test_unknown_delivery_failure_does_not_retry(self,run,enabled):
        self.assertEqual('DELIVERY_PENDING',d.record(self.root,self.root,self.info))
        run.assert_called_once()

    @patch.object(d,'delivery_enabled',return_value=True)
    @patch.object(subprocess,'run')
    def test_budget_wait_is_distinct_from_source_error(self,run,enabled):
        self.data['last_result'].update(
            issues=['mtg|US: 출처 요청 예산 도달']*2 + ['onepiece|CN-T: 출처 요청 예산 도달',
                'PRIVATE: 출처 요청 예산 도달','Scryfall: 출처 요청 예산 도달',
                'pokemon|US: 출처 요청 예산 도달 PRIVATE',None],
            per_source={'mtg|US':{'errors':0},'onepiece|CN-T':{'errors':0},'pokemon|US':{'errors':1}})
        self.assertEqual('SENT',d.record(self.root,self.root,self.info))
        payload=run.call_args.kwargs['input']
        self.assertNotIn(b'PRIVATE',payload)
        result=json.loads(payload)['snapshot']
        self.assertEqual(['mtg|US','onepiece|CN-T'],result['budget_wait_sources'])
        self.assertEqual({'pokemon|US':1},result['source_errors'])

    @patch.object(d,'delivery_enabled',return_value=True)
    @patch.object(subprocess,'run')
    def test_drop_optional_waits_before_error_evidence(self,run,enabled):
        with patch.object(d,'snapshot',return_value={'collection':'LAST_RESULT','supervisor':'HOLD',
                'source_errors':{'mtg|US':1},'budget_wait_sources':['x'*2100]}):
            self.assertEqual('SENT',d.record(self.root,self.root,self.info))
        payload=run.call_args.kwargs['input']
        self.assertLessEqual(len(payload),2048)
        self.assertEqual({'mtg|US':1},json.loads(payload)['snapshot']['source_errors'])

    def test_image_state_is_independent_of_query_job_ok(self):
        for status in ('HOLD', 'WAITING_FOR_REVIEWED_RAW_PHOTOS',
                       'DEFERRED_RESOURCE_BUDGET', 'WAITING_FOR_FIRST_SIX_HOUR_CYCLE'):
            info = dict(status='SUPERVISING', learning=dict(ok=True,
                        image_learning=dict(status=status, reason='PRIVATE')))
            row = d.snapshot(self.root, info, 1000)
            self.assertIs(row['learning_ok'], True)
            self.assertEqual(row['image_learning'], status)
            self.assertNotIn('PRIVATE', json.dumps(row))

    def test_only_report_explicit_image_attempts_from_checked_cycle(self):
        for state, attempted, expected in [('CHECKED', True, True), ('CHECKED', False, False),
                                           ('LAST_OBSERVED', True, None), ('CHECKED', 1, None)]:
            image = dict(status=state, last_cycle={'models':[
                {'training_attempted': attempted, 'identity': 'PRIVATE'}]})
            row = d.snapshot(self.root, dict(status='SUPERVISING', learning_status_cached=False,
                             learning=dict(ok=True, image_learning=image)), 1000)
            self.assertEqual(row['image_learning'], state)
            self.assertIs(row.get('image_training_attempted'), expected)
            self.assertNotIn('PRIVATE', json.dumps(row))

    def test_unknown_image_payload_never_echoed(self):
        for image in (None, [], {'status': 'PRIVATE'}, {'status': ['HOLD']}):
            row = d.snapshot(self.root, dict(status='SUPERVISING',
                             learning=dict(ok=True, image_learning=image)), 1000)
            self.assertNotIn('image_learning', row)

    def test_cached_training_is_not_a_new_attempt(self):
        image = dict(status='CHECKED', last_cycle={'models':[{'training_attempted':True}]})
        info = dict(status='SUPERVISING', learning_status_cached=True,
                    learning=dict(ok=True, image_learning=image))
        row = d.snapshot(self.root, info, 1000)
        self.assertTrue(row['image_learning_cached'])
        self.assertNotIn('image_training_attempted', row)

    def test_unconfirmed_cache_state_never_implies_fresh_training(self):
        image = dict(status='CHECKED', last_cycle={'models': [{'training_attempted': True}]})
        info = dict(status='SUPERVISING', learning=dict(ok=True, image_learning=image))
        for fields in [{}] + [dict(learning_status_cached=v)
                              for v in ('true', 'false', 0, 1, None, [], {}, '')]:
            with self.subTest(fields=fields):
                row = d.snapshot(self.root, {**info, **fields}, 1000)
                self.assertEqual(row['image_learning'], 'CHECKED')
                self.assertNotIn('image_training_attempted', row)
                self.assertNotIn('image_learning_cached', row)


class DiagnosticIssueSchemaTests(unittest.TestCase):
    def test_publish_partial_snapshot_without_leaking_invalid_issue_details(self):
        for issues in (None, {"raw": "PRIVATE"}, ["PRIVATE"] * 101):
            with self.subTest(type=type(issues).__name__), tempfile.TemporaryDirectory() as root:
                directory = Path(root)
                source = {"last_result": {"scanned": 9, "saved": 8, "errors": 1,
                                         "skipped": False, "issues": issues, "deferred": True}}
                with patch.object(d, "read_snapshot", return_value=source), \
                     patch.object(d, "delivery_enabled", return_value=False):
                    self.assertEqual("LOCAL_ONLY", d.record(directory, directory, {"status": "HOLD"}))
                raw = (directory / d.NAME).read_text()
                self.assertNotIn("PRIVATE", raw)
                snap = json.loads(raw)["snapshot"]
                self.assertEqual("LAST_RESULT", snap["collection"])
                self.assertEqual({"scanned": 9, "saved": 8, "errors": 1}, snap["counts"])
                self.assertEqual(["SCHEMA"], snap["codes"])
                self.assertIs(True, snap["deferred"])

    def test_good_issue_shape_and_disabled_state_remain_intact(self):
        source = {"auto_enabled": False, "last_result": {
            "saved": 2, "issues": ["보관함 목록 용량", "출처 요청 예산 도달"]}}
        with tempfile.TemporaryDirectory() as root, \
             patch.object(d, "read_snapshot", return_value=source):
            snap = d.snapshot(Path(root), {"status": "HOLD"}, 1797345770)
        self.assertEqual("DISABLED", snap["collection"])
        self.assertEqual({"saved": 2}, snap["counts"])
        self.assertIn("INDEX_FULL", snap["codes"])
        self.assertIn("BUDGET", snap["codes"])
        self.assertNotIn("SCHEMA", snap["codes"])


class UpdateReceiptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        state = self.base / 'scheduled-update'
        state.mkdir()
        self.path = state / 'status.env'
        self.now = 1797516368
        self.sha = 'a' * 40
        self.raw = ('LAST_CHECK=2026-12-17T23:00:00+0900\nRESULT=UPDATED\n'
                    f'LOCAL_SHA={self.sha}\nREMOTE_SHA={self.sha}\nMESSAGE=PRIVATE\n')
        reader = patch.object(d, 'read_snapshot', return_value={})
        reader.start()
        self.addCleanup(reader.stop)

    def report(self, runtime=None):
        info = {'status':'SUPERVISING', 'running':{'running_build_sha':runtime}}
        return d.snapshot(self.base / 'automation', info, self.now)

    def test_restart_and_current_are_distinct(self):
        self.path.write_text(self.raw)
        self.assertEqual('UPDATED', self.report()['update_result'])
        self.assertNotIn('update_runtime_match', self.report())
        self.assertIs(self.report('b'*40)['update_runtime_match'], False)
        self.assertIs(self.report(self.sha)['update_runtime_match'], True)
        self.assertEqual(1797516000, self.report()['update_at'])
        self.assertNotIn('PRIVATE', json.dumps(self.report()))
        self.assertNotIn(self.sha, json.dumps(self.report()))

    def test_failure_is_not_success(self):
        for code in ('FETCH_FAILED','LOCAL_CHANGES_HOLD','POSTCHECK_MISMATCH','UPDATE_FAILED'):
            self.path.write_text(self.raw.replace('UPDATED', code).replace('REMOTE_SHA='+self.sha,'REMOTE_SHA=unknown'))
            self.assertEqual(code, self.report()['update_result'])
            self.assertNotIn('update_runtime_match', self.report(self.sha))

    def test_inconsistent_stale_and_malformed_receipts(self):
        for raw in (self.raw.replace(self.sha, 'b'*40, 1), self.raw+'RESULT=UPDATED\n',
                    self.raw.replace('UPDATED','EVIL'), self.raw.replace('2026','2027'),
                    self.raw.replace(self.sha,'0'*40), self.raw+'X'*9000):
            self.path.write_text(raw)
            self.assertEqual('INVALID', self.report()['update_result'])
        self.path.write_text(self.raw.replace('2026','2025'))
        self.assertEqual('STALE', self.report()['update_result'])

    def test_missing_and_linked_receipts(self):
        self.assertEqual('MISSING', self.report()['update_result'])
        other = self.base / 'other'
        other.write_text(self.raw)
        self.path.symlink_to(other)
        self.assertEqual('INVALID', self.report()['update_result'])

    @patch.object(d, 'delivery_enabled', return_value=True)
    @patch.object(subprocess, 'run')
    def test_delivery_is_bounded_and_redacted(self, run, enabled):
        self.path.write_text(self.raw.replace('UPDATED','UP_TO_DATE'))
        folder = self.base / 'automation'
        folder.mkdir()
        with patch.object(d.time, 'time', return_value=self.now):
            self.assertEqual('SENT', d.record(self.base, folder, {'status':'HOLD'}))
        payload = run.call_args.kwargs['input']
        self.assertLessEqual(len(payload), 2048)
        self.assertNotIn(b'PRIVATE', payload)
        self.assertNotIn(self.sha.encode(), payload)
        self.assertEqual('UP_TO_DATE', json.loads(payload)['snapshot']['update_result'])
