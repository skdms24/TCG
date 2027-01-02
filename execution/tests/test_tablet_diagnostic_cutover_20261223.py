import os
import sys
import tempfile, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
from execution import tablet_diagnostic_summary as d
NEW='https://github.com/skdms24/TCG.git'
OLD='https://github.com/wlghks24/-tcg-grader.git'
class Test(unittest.TestCase):
    def execute(self,raw,resolved,expected,cron=True):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            text=f"0 8,20 * * * cd '{root}' && bash '{root}/TABLET_GDRIVE_SYNC.sh' >> '{Path.home()}/.local/state/tcg-grader/gdrive-sync-skdms24-TCG/cron.log' 2>&1"
            with patch.object(d.subprocess,'check_output',side_effect=[text if cron else '',raw,resolved]),patch.object(d,'snapshot',return_value={'supervisor':'HOLD','collection':'UNAVAILABLE'}),patch.object(d.subprocess,'run') as send:
                self.assertEqual(d.record(root,root,{}),'SENT' if expected else 'LOCAL_ONLY')
                if expected:
                    send.assert_called_once()
                    self.assertIn('gdrive:TCG_Grader_Sync/skdms24-TCG/receipts/',send.call_args.args[0][2])
                else:send.assert_not_called()
                self.assertTrue((root/d.NAME).is_file())
    def test_new(self):self.execute(NEW+'\n',NEW+'\n',True)
    def test_old(self):self.execute(OLD+'\n',OLD+'\n',False)
    def test_rewrite(self):self.execute(NEW+'\n',OLD+'\n',False)
    def test_multiple(self):self.execute(NEW+'\n'+OLD+'\n',NEW+'\n',False)
    def test_missing(self):self.execute(subprocess.CalledProcessError(1,'git'),'',False)
    def test_no_cron(self):self.execute(NEW+'\n',NEW+'\n',False,cron=False)
    def test_ambiguous_environment_never_sends(self):
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
                    "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE", "GIT_REPLACE_REF_BASE",
                    "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_NAMESPACE"):
            with self.subTest(key=key), patch.dict(os.environ, {key: ""}):
                self.execute(NEW+"\n", NEW+"\n", False)

    def test_other_repository_cannot_supply_the_new_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, other = Path(tmp)/"old", Path(tmp)/"other"
            for path, url in ((old, OLD), (other, NEW)):
                subprocess.run(["git", "init", "-q", str(path)], check=True)
                subprocess.run(["git", "-C", str(path), "remote", "add", "origin", url], check=True)
            cron = f"0 8,20 * * * cd '{old}' && bash '{old}/TABLET_GDRIVE_SYNC.sh' >> '{Path.home()}/.local/state/tcg-grader/gdrive-sync-skdms24-TCG/cron.log' 2>&1"
            real = subprocess.check_output
            def read(args, **kwargs):
                return cron if args == ["crontab", "-l"] else real(args, **kwargs)
            with patch.object(d.subprocess, "check_output", side_effect=read):
                self.assertFalse(d.delivery_enabled(old))
                with patch.dict(os.environ, {"GIT_DIR":str(other/".git"), "GIT_WORK_TREE":str(other)}):
                    self.assertFalse(d.delivery_enabled(old))


    def test_current_guard_and_historical_data_are_both_required(self):
        from execution import photo_rotation_successor_20261211 as proof
        source = sorted(proof.SOURCES - proof.BEFORE_SUPERVISOR)[0]
        name = "execution/tablet_diagnostic_summary.py"
        baseline = "22cba3767b66590a63c2e8288fc8035bcf133989"
        self.assertTrue(proof.validate_diagnostics(source))
        original = proof.regular
        for revision in (baseline, "HEAD"):
            def changed(ref, path):
                raw = original(ref, path)
                return raw + (b" " if ref == revision and path == name else b"")
            with self.subTest(revision=revision), patch.object(proof, "regular", changed):
                with self.assertRaises(AssertionError):
                    proof.validate_diagnostics(source)
        live = proof.live
        with patch.object(proof, "live", lambda path: live(path) + (b" " if path == name else b"")):
            with self.assertRaises(AssertionError):
                proof.validate_diagnostics(source)


if __name__=='__main__':unittest.main(argv=[sys.argv[0]],verbosity=2)
