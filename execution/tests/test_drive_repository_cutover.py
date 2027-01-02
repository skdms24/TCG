"""New account Drive cutover: no live service/credentials/tablet required."""
from pathlib import Path
import copy, json, os, tempfile, unittest
from unittest.mock import patch
import fcntl
import tablet_gdrive_sync as core
import tablet_gdrive_publish as pub
import tablet_gdrive_sync_hardening as hard
import tablet_gdrive_sync_perf_v262 as perf
import tablet_collection_publish as collection

SHA = "854f5fd7c1799d38e96b308c377cd6dc5fd7925c"
NEW = "skdms24/TCG"
OLD = "wlghks24/-tcg-grader"
ROOT = "TCG_Grader_Sync/skdms24-TCG"
OLD_ROOT = "TCG_Grader_Sync"
URL = "https://github.com/" + NEW + ".git"
OLD_URL = "https://github.com/" + OLD + ".git"

class Cutover(unittest.TestCase):
    def package(self, td):
        root=td/"repo"; root.mkdir()
        for name in core.OUTPUTS:
            (root/name).write_text(json.dumps({"fixture": name}))
        return pub.build_package(root, td/"out", run_id="migration_fixture_01", main_sha=SHA, run_gates=False)

    def test_real_producer_consumer_same_repository_and_17_hashes(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            bundle,path,m=self.package(root)
            self.assertEqual(NEW, m["repository"])
            self.assertEqual(NEW, collection.REPO)
            self.assertEqual(17,len(m["files"]))
            self.assertEqual(m,core.load_manifest(path))
            stage=root/"recv";stage.mkdir()
            core.extract_bundle(bundle,stage,m)
            self.assertEqual(set(core.OUTPUTS),{x.name for x in stage.iterdir()})
            for row in m["files"]:
                self.assertEqual(row["sha256"],core.sha256(stage/row["name"]))

    def test_old_repository_manifest_rejected_even_with_same_sha_and_hashes(self):
        with tempfile.TemporaryDirectory() as t:
            _,path,m=self.package(Path(t))
            self.assertEqual(SHA,m["main_sha"])
            m["repository"]=OLD;core.atomic_write_json(path,m)
            with self.assertRaisesRegex(ValueError,"repository mismatch"):
                core.load_manifest(path)

    def test_producer_and_retention_refuse_old_root_before_remote_io(self):
        with tempfile.TemporaryDirectory() as t:
            bundle,path,m=self.package(Path(t))
            with patch.object(pub,"run") as calls,patch.object(core,"run") as core_calls:
                for value in (OLD_ROOT, "TCG_Grader_Sync/other"):
                    with self.assertRaisesRegex(ValueError,"Drive root"):
                        pub.upload_package(bundle,path,m,remote_root=value)
                    with self.assertRaisesRegex(ValueError,"Drive root"):
                        pub.prune_remote_drive(remote_root=value)
                calls.assert_not_called();core_calls.assert_not_called()

    def test_producer_pins_new_repo_exact_main_and_workflow_identity(self):
        with patch.object(pub,"run",side_effect=[URL,"",SHA,SHA]) as calls,patch.dict(os.environ,{"GITHUB_REPOSITORY":NEW}):
            self.assertEqual(pub.trusted_main_sha(Path(".")),SHA)
            self.assertEqual(4,calls.call_count)
        with patch.object(pub,"run",return_value=OLD_URL) as calls:
            with self.assertRaisesRegex(ValueError,"untrusted git origin"):
                pub.trusted_main_sha(Path("."))
            self.assertEqual(1,calls.call_count)
        with patch.object(pub,"run",return_value=URL),patch.dict(os.environ,{"GITHUB_REPOSITORY":OLD}):
            with self.assertRaisesRegex(ValueError,"workflow repository"):
                pub.trusted_main_sha(Path("."))

    def test_receiver_rejects_old_origin_even_when_sha_identical(self):
        with tempfile.TemporaryDirectory() as t:
            repo=Path(t);(repo/".git").mkdir()
            for gate in (core.ensure_exact_main,perf.pinned_ensure_exact_main):
                with patch.object(core,"run",return_value=OLD_URL) as calls,patch.object(core.subprocess,"run") as update:
                    with self.assertRaisesRegex(ValueError,"untrusted git origin"):
                        gate(repo,SHA)
                    self.assertEqual(1,calls.call_count);update.assert_not_called()
                with patch.object(core,"run",side_effect=[URL,SHA]) as calls,patch.object(core.subprocess,"run") as update:
                    gate(repo,SHA)
                    self.assertEqual(2,calls.call_count);update.assert_not_called()

    def test_receiver_old_root_stops_before_origin_or_rclone(self):
        for fn in (core.sync_once,perf.sync_once_receipt_fail_closed,hard.run_sync):
            with tempfile.TemporaryDirectory() as t,patch.object(Path,"home",return_value=Path(t)),patch.object(core,"run",return_value="") as calls:
                with self.assertRaisesRegex(ValueError,"Drive root"):
                    fn(Path(t),"gdrive",OLD_ROOT)
                calls.assert_not_called()

    def test_pending_old_receipt_and_inflight_block_new_before_state_creation(self):
        with tempfile.TemporaryDirectory() as t,patch.object(Path,"home",return_value=Path(t)):
            old=Path(t)/".local/state/tcg-grader/gdrive-sync"
            (old/"receipts").mkdir(parents=True)
            receipt=old/"receipts/TABLET_SYNC_RECEIPT_legacy.json"
            receipt.write_text('{"repository":"'+OLD+'"}')
            with patch.object(core,"run",return_value=URL),patch.object(hard,"_run_sync_new",create=True) as execute:
                with self.assertRaisesRegex(RuntimeError,"legacy receipt"):
                    hard.run_sync(Path("."),"gdrive",ROOT)
                execute.assert_not_called()
                self.assertFalse(core.state_root().exists())
                self.assertEqual('{"repository":"'+OLD+'"}',receipt.read_text())
                receipt.with_suffix(".json.sent").touch()
                marker=old/hard.INFLIGHT;marker.write_text("prior state")
                with self.assertRaisesRegex(RuntimeError,"legacy Drive sync recovery"):
                    hard.run_sync(Path("."),"gdrive",ROOT)
                self.assertEqual("prior state",marker.read_text())

    def test_active_legacy_runner_blocks_new(self):
        with tempfile.TemporaryDirectory() as t,patch.object(Path,"home",return_value=Path(t)):
            old=Path(t)/".local/state/tcg-grader/gdrive-sync";old.mkdir(parents=True)
            lock=old/hard.RUNNER_LOCK;lock.write_text("legacy active")
            with lock.open("r+") as h:
                fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with patch.object(core,"run",return_value=URL),patch.object(hard,"_run_sync_new",create=True) as execute:
                    with self.assertRaisesRegex(RuntimeError,"still running"):
                        hard.run_sync(Path("."),"gdrive",ROOT)
                    execute.assert_not_called()
                fcntl.flock(h,fcntl.LOCK_UN)
            self.assertEqual("legacy active",lock.read_text())

    def test_new_state_and_remote_generation_separate_old_unchanged(self):
        with tempfile.TemporaryDirectory() as t,patch.object(Path,"home",return_value=Path(t)):
            old=Path(t)/".local/state/tcg-grader/gdrive-sync";old.mkdir(parents=True)
            lock=old/hard.RUNNER_LOCK;lock.write_text("old settled")
            with patch.object(core,"run",return_value=URL),patch.object(core,"sync_once",return_value=0) as sync:
                self.assertEqual(hard.run_sync(Path("."),"gdrive",ROOT),0)
                sync.assert_called_once_with(Path("."),"gdrive",ROOT)
            self.assertTrue(core.state_root().is_dir())
            self.assertNotEqual(old,hard.state_root())
            self.assertEqual("old settled",lock.read_text())

    def test_new_pending_receipt_with_old_repository_refused(self):
        with tempfile.TemporaryDirectory() as t:
            state=Path(t);(state/"receipts").mkdir()
            receipt=state/"receipts/TABLET_SYNC_RECEIPT_legacy.json"
            receipt.write_text('{"repository":"'+OLD+'"}')
            with patch.object(core,"rclone_upload") as upload:
                with self.assertRaisesRegex(RuntimeError,"another repository"):
                    perf.strict_flush_pending_receipts("gdrive",ROOT,state)
                upload.assert_not_called();self.assertFalse(receipt.with_suffix(".json.sent").exists())

if __name__=="__main__":unittest.main()
