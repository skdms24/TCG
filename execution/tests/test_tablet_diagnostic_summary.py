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
