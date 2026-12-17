"""Exercise production package, receipt and restart paths against a temporary Drive."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import tablet_gdrive_publish as pub
import tablet_gdrive_sync as core
import tablet_gdrive_sync_perf_v262 as perf


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.repo = self.home/'repo'
        self.remote = self.home/'remote'
        self.repo.mkdir()
        self.remote.mkdir()
        for name in core.OUTPUTS:
            (self.repo/name).write_text(json.dumps({'name': name}))
        self.bundle, self.path, self.manifest = pub.build_package(
            self.repo, self.remote, run_id='replay001', main_sha='a'*40, run_gates=False)
        self.state = self.home/'.local/state/tcg-grader/gdrive-sync'
        self.done = self.state/'completed/replay001'
        self.start = self.mock(core, 'start_server')
        self.apply = self.mock(core, 'apply_stage', wraps=core.apply_stage)
        self.mock(core, 'ensure_exact_main')
        self.mock(core, 'backup_current', wraps=perf.hard.hardened_backup_current)
        self.mock(core, 'restore_backup', wraps=perf.hard.hardened_restore_backup)
        self.mock(core, 'write_receipt', wraps=perf.hard.hardened_write_receipt)
        self.mock(core, 'stop_server')
        self.health = self.mock(core, 'health_ok', return_value=True)
        self.runtime = self.mock(core, 'runtime_matches_main', return_value=True)
        self.gate = self.mock(core, 'run_project_gates')
        self.mock(core, 'list_manifests', return_value=[self.path.name])
        self.mock(Path, 'home', return_value=self.home)
        self.upload = self.mock(core, 'rclone_upload')
        self.copy = self.mock(core, 'rclone_copyto', side_effect=self.readback)
        self.send = self.mock(pub, '_upload_one')
        self.mock(pub, '_remote_exists', side_effect=[False,False,True,True])
        self.prune = self.mock(pub, 'prune_remote_drive', return_value={'status':'OK'})

    def mock(self, obj, name, **kwargs):
        ctx = patch.object(obj, name, **kwargs)
        self.addCleanup(ctx.stop)
        return ctx.start()

    def readback(self, remote, path, local):
        shutil.copyfile(self.remote/Path(path).name, local)

    def sync(self):
        return perf.sync_once_receipt_fail_closed(self.repo, 'gdrive', 'TCG_Grader_Sync')

    def interrupt(self):
        self.upload.side_effect = [TimeoutError(), None, None]
        with self.assertRaises(TimeoutError):
            self.sync()
        self.assertFalse(self.done.exists())
        self.assertEqual(self.apply.call_count, 1)

    def test_lost_ack_retries_receipt_without_reinstall(self):
        self.interrupt()
        self.assertEqual(self.sync(), 0)
        self.assertEqual(self.done.read_text().strip(), self.path.name)
        self.assertEqual(self.gate.call_count, 2)
        self.assertEqual(self.apply.call_count, 1)
        self.assertEqual(self.start.call_count, 1)
        self.assertEqual(self.upload.call_count, 2)
        self.assertEqual(self.sync(), 0)
        self.assertEqual(self.apply.call_count, 1)

    def test_missing_completion_after_sent(self):
        self.sync()
        self.done.unlink()
        self.sync()
        self.assertEqual(self.apply.call_count, 1)
        self.assertEqual(self.upload.call_count, 1)

    def test_runtime_mismatch_cannot_resume(self):
        self.interrupt()
        self.runtime.return_value = False
        with self.assertRaises(RuntimeError):
            self.sync()
        self.assertFalse(self.done.exists())

    def test_data_change_cannot_resume(self):
        self.interrupt()
        (self.repo/core.OUTPUTS[0]).write_text('{}')
        self.sync()
        self.assertEqual(self.apply.call_count, 2)

    def test_gate_failure_cannot_resume(self):
        self.interrupt()
        self.gate.side_effect = RuntimeError('hold')
        with self.assertRaises(RuntimeError):
            self.sync()
        self.assertFalse(self.done.exists())

    def test_changed_manifest_readback_blocks_retention(self):
        def changed(remote, path, local):
            self.readback(remote, path, local)
            if local.name == self.path.name:
                data = json.loads(local.read_bytes())
                data['main_sha'] = 'b'*40
                local.write_text(json.dumps(data))
        self.copy.side_effect = changed
        with self.assertRaises(ValueError):
            pub.upload_package(self.bundle, self.path, self.manifest)
        self.prune.assert_not_called()

    def test_local_damage_blocks_transfer(self):
        self.bundle.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            pub.upload_package(self.bundle, self.path, self.manifest)
        self.send.assert_not_called()

    def test_timeout_with_exact_remote_bytes_does_not_resend(self):
        self.send.side_effect = [subprocess.TimeoutExpired('rclone',120), None]
        self.assertEqual(pub.upload_package(self.bundle, self.path, self.manifest)['status'],'OK')
        self.assertEqual(self.send.call_count, 2)

    def test_changed_timeout_object_never_publishes_manifest(self):
        self.send.side_effect = subprocess.TimeoutExpired('rclone',120)
        self.copy.side_effect = lambda remote, path, local: local.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            pub.upload_package(self.bundle, self.path, self.manifest)
        self.assertEqual(self.send.call_count, 1)
        self.prune.assert_not_called()

    def test_failed_replacement_does_not_inherit_sent_flag(self):
        self.sync()
        self.done.unlink()
        (self.repo/core.OUTPUTS[0]).write_text('{}')
        self.upload.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.sync()
        _, sent = perf._receipt_paths(self.state, 'replay001')
        self.assertFalse(sent.exists())
        self.assertFalse(self.done.exists())

    def test_bad_receipt_and_wrong_server_never_create_completion(self):
        self.interrupt()
        receipt, _ = perf._receipt_paths(self.state, 'replay001')
        data = json.loads(receipt.read_text())
        data['main_sha'] = 'c'*40
        receipt.write_text(json.dumps(data))
        with self.assertRaises(RuntimeError):
            self.sync()
        self.assertFalse(self.done.exists())

    def test_existing_lock_excludes_parallel_install(self):
        (self.state/'sync.lock').mkdir(parents=True)
        self.sync()
        self.apply.assert_not_called()
        self.assertFalse(self.done.exists())

    def test_gate_routes_only_new_report_and_preserves_failure(self):
        import io
        from contextlib import redirect_stderr
        from execution.drive_gate_handoff import REPORTS
        for key, report in REPORTS.items():
            path = self.repo / report
            def gate(root):
                path.write_text(json.dumps({'findings':[
                    {'severity':'high', 'code':'GRADING_COMPANY_NO_HEALTHY_SOURCE'},
                    {'severity':'critical', 'code':'STALE_AUTO_UPDATE_REPORT'},
                    {'severity':'high', 'code':'INVALID_EVENT_ROW'},
                    {'severity':'critical', 'code':'PRIVATE', 'target':'purchase_sources.json'}]}))
                raise subprocess.CalledProcessError(2, ['python', key])
            for callback in (gate, subprocess.CalledProcessError(2, ['python',key])):
                stream = io.StringIO()
                with patch.object(pub.publisher, 'gates', side_effect=callback), redirect_stderr(stream):
                    with self.assertRaises(subprocess.CalledProcessError):
                        pub.build_package(self.repo, self.home/'blocked')
                out = stream.getvalue()
                self.assertNotIn('PRIVATE', out)
                if callback is gate:
                    for label in ('FRESHNESS','PURCHASE','EVENT','OFFICIAL_EVIDENCE'):
                        self.assertIn(label, out)
                else:
                    self.assertIn('UNCLASSIFIED', out)
        self.assertFalse(list((self.home/'blocked').iterdir()))
