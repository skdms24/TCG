"""Isolated real-Git/dummy-device regressions for the reviewed repo cutover.

Only a test shim redirects canonical network fetch to a local fixture.
No physical tablet, external URL, Drive, or long-running daemon is used.
"""
from __future__ import annotations
import os
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from execution.tablet_delivery_status_v1005 import evaluate
from execution import tablet_preserved_update as preserve

ROOT = Path(__file__).resolve().parents[2]
OLD = "https://github.com/wlghks24/-tcg-grader.git"
NEW = "https://github.com/skdms24/TCG.git"


class CutoverTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.server = self.tmp / "local-remote"
        self.server.mkdir()
        self.device = self.tmp / "device"
        self.trace = self.tmp / "fetch.trace"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.real_git = shutil.which("git")
        self.env = dict(os.environ, HOME=str(self.home), TMPDIR=str(self.tmp),
                        GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1",
                        GIT_TERMINAL_PROMPT="0", REAL_GIT=self.real_git,
                        TEST_REMOTE=str(self.server), FETCH_TRACE=str(self.trace),
                        PATH=str(self.bin)+os.pathsep+os.environ["PATH"])
        self.git(self.server, "init", "-b", "main")
        self.git(self.server, "config", "user.name", "Static Test")
        self.git(self.server, "config", "user.email", "fixture@example.invalid")
        for entry in ("main", "TABLET_SCHEDULED_UPDATE.sh", "ANDROID_UPDATE_AND_START.sh",
                      "ANDROID_RECOVER_UPDATE.sh"):
            shutil.copy2(ROOT / entry, self.server / entry)
        (self.server / "VERIFY_TABLET_FINAL.sh").write_text("#!/bin/bash\nexit 0\n")
        (self.server / "START_TCG_UPDATER_ANDROID.sh").write_text("#!/bin/bash\nexit 0\n")
        (self.server / ".gitignore").write_text("private_photos/\n")
        (self.server / "learning_store.json").write_bytes(b'{"learned":0}\n')
        (self.server / "code.txt").write_text("v1\n")
        self.git(self.server, "add", ".")
        self.git(self.server, "commit", "-m", "fixture")
        self.git(self.tmp, "clone", str(self.server), str(self.device))
        self.set_origin(NEW)
        self.head = self.git(self.device, "rev-parse", "HEAD")
        self.tracked_bytes = b'{"learned":"keep"}\n'
        (self.device / "learning_store.json").write_bytes(self.tracked_bytes)
        photo = self.device / "private_photos" / "card.jpg"
        photo.parent.mkdir()
        self.photo_bytes = b"not real photo"
        photo.write_bytes(self.photo_bytes)
        self.shim("git", '''#!/bin/sh
if [ "$1" = fetch ]; then
    printf '%s\n' "$*" >>"$FETCH_TRACE"
    if [ "${FETCH_FAIL:-0}" = 1 ]; then exit 9; fi
    if [ "$2" = "https://github.com/skdms24/TCG.git" ] || [ "$2" = "https://github.com/wlghks24/-tcg-grader.git" ]; then
      shift; shift; exec "$REAL_GIT" fetch "$TEST_REMOTE" "$@"
    fi
    exit 98
fi
if [ "$1" = -C ] && [ "$3" = ls-remote ] && [ "$4" = --exit-code ]; then
    shift; shift; shift; shift; shift; shift
    exec "$REAL_GIT" ls-remote --exit-code --heads "$TEST_REMOTE" "$@"
fi
exec "$REAL_GIT" "$@"
''')
        # Prevent fixture scheduling/learning from starting background work.
        self.shim("python", "#!/bin/sh\nexit 1\n")
        self.shim("nohup", "#!/bin/sh\nexit 1\n")
        self.shim("sleep", "#!/bin/sh\nexit 0\n")

    def shim(self, name, text):
        file = self.bin / name
        file.write_text(text)
        file.chmod(0o700)

    def git(self, root, *args):
        return subprocess.run([self.real_git, "-C", str(root), *args],
                              capture_output=True, check=True, text=True,
                              env=self.env, timeout=30).stdout.strip()

    def set_origin(self, url):
        self.git(self.device, "remote", "set-url", "origin", url)

    def command(self, *args, **env):
        return subprocess.run(["bash", *args], cwd=self.device,
                              env={**self.env, **env}, capture_output=True,
                              text=True, timeout=30)

    def calls(self):
        return self.trace.read_text().splitlines() if self.trace.exists() else []

    def status(self):
        path = self.home / ".local/state/tcg-grader/scheduled-update/status.env"
        return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)

    def assert_preserved(self):
        self.assertEqual(self.tracked_bytes, (self.device/"learning_store.json").read_bytes())
        self.assertEqual(self.photo_bytes, (self.device/"private_photos/card.jpg").read_bytes())

    def test_old_origin_scheduler_holds_before_fetch_or_ref_update(self):
        self.set_origin(OLD)
        result = self.command("main", "update-now")
        self.assertEqual(12, result.returncode, result.stdout+result.stderr)
        self.assertEqual([], self.calls())
        self.assertEqual("ORIGIN_MISMATCH_HOLD", self.status()["RESULT"])
        self.assertEqual(self.head, self.git(self.device, "rev-parse", "refs/remotes/origin/main"))
        self.assertEqual(OLD, self.git(self.device, "remote", "get-url", "origin"))
        self.assert_preserved()

    def test_new_scheduler_checks_only_canonical_new_source_and_receipt(self):
        self.command("main", "update-now")
        self.assertEqual(["fetch " + NEW + " refs/heads/main:refs/remotes/origin/main"], self.calls())
        self.assertEqual("UP_TO_DATE", self.status()["RESULT"])
        self.assertEqual("skdms24/TCG", self.status()["SOURCE_REPOSITORY"])
        self.assertEqual(NEW, self.status()["SOURCE_REMOTE"])
        self.assertEqual(self.head, self.status()["LOCAL_SHA"])
        self.assert_preserved()

    def test_mixed_remote_urls_rejected(self):
        self.git(self.device, "config", "--add", "remote.origin.url", OLD)
        result = self.command("main", "update-now")
        self.assertEqual(12, result.returncode)
        self.assertEqual([], self.calls())
        self.assert_preserved()

    def test_empty_trailing_duplicate_origin_rejected(self):
        self.git(self.device, "config", "--add", "remote.origin.url", "")
        result = self.command("main", "update-now")
        self.assertEqual(12, result.returncode)
        self.assertEqual([], self.calls())
        self.assert_preserved()

    def test_canonical_redirect_rejected_before_network(self):
        self.git(self.device, "config", "url.https://example.invalid/tcg.git.insteadOf", NEW)
        result = self.command("main", "update-now")
        self.assertEqual(12, result.returncode)
        self.assertEqual([], self.calls())
        self.assert_preserved()

    def test_manifest_target_same_sha_wrong_origin_not_success(self):
        self.set_origin(OLD)
        result = self.command("ANDROID_UPDATE_AND_START.sh", TCG_UPDATE_ONLY="1",
                              TCG_TARGET_MAIN_SHA=self.head)
        self.assertEqual(12, result.returncode, result.stdout+result.stderr)
        self.assertEqual([], self.calls())
        self.assert_preserved()

    def test_manifest_target_same_sha_failed_fetch_not_success(self):
        result = self.command("ANDROID_UPDATE_AND_START.sh", TCG_UPDATE_ONLY="1",
                              TCG_TARGET_MAIN_SHA=self.head, FETCH_FAIL="1")
        self.assertEqual(2, result.returncode, result.stdout+result.stderr)
        self.assertEqual(1, len(self.calls()))
        self.assertTrue(self.calls()[0].startswith("fetch " + NEW))
        self.assert_preserved()

    def test_exact_new_fast_forward_keeps_dirty_learning_and_ignored_photo(self):
        (self.server/"code.txt").write_text("v2\n")
        self.git(self.server, "add", "code.txt")
        self.git(self.server, "commit", "-m", "fixture code change")
        target = self.git(self.server, "rev-parse", "HEAD")
        result = self.command("ANDROID_UPDATE_AND_START.sh", TCG_UPDATE_ONLY="1",
                              TCG_TARGET_MAIN_SHA=target)
        self.assertEqual(0, result.returncode, result.stdout+result.stderr)
        self.assertEqual(target, self.git(self.device, "rev-parse", "HEAD"))
        self.assertEqual("v2\n", (self.device/"code.txt").read_text())
        self.assertEqual(["fetch " + NEW + " refs/heads/main:refs/remotes/origin/main"], self.calls())
        self.assert_preserved()

    def test_recovery_wrong_origin_stops_before_fetch(self):
        self.set_origin(OLD)
        updater = (self.device/"ANDROID_UPDATE_AND_START.sh").read_bytes()
        result = self.command("ANDROID_RECOVER_UPDATE.sh")
        self.assertEqual(12, result.returncode)
        self.assertEqual([], self.calls())
        self.assertEqual(updater, (self.device/"ANDROID_UPDATE_AND_START.sh").read_bytes())
        self.assert_preserved()

    def test_old_receipt_cannot_prove_new_source_even_at_equal_sha(self):
        state = self.tmp / "receipt"
        state.mkdir()
        receipt = state / "status.env"
        common = f"RESULT=UPDATED\nLOCAL_SHA={self.head}\nREMOTE_SHA={self.head}\nLAST_CHECK=2026-12-23T11:00:00+0900\n"
        now = datetime(2026, 12, 23, 2, 0, tzinfo=timezone.utc)
        git = {"sha_full":self.head, "origin_main":self.head, "branch":"main",
               "origin_url":NEW, "origin_raw":NEW, "canonical_fetch_url":NEW}
        receipt.write_text(common)
        def report():
            return evaluate(self.device, git, {"ok":True},
                            {"ok":True,"running_build_sha":self.head}, state_root=state, now=now)
        self.assertEqual("MAIN_UPDATE_UNVERIFIED", report()["code_update_status"])
        receipt.write_text(common+"SOURCE_REPOSITORY=skdms24/TCG\nSOURCE_REMOTE="+NEW+"\n")
        self.assertEqual("LOCAL_MAIN_CHECK_VERIFIED", report()["code_update_status"])
        self.assertFalse(report()["physical_tablet_verified"])
        git["origin_raw"] = NEW + "\n" + OLD
        self.assertEqual("MAIN_UPDATE_UNVERIFIED", report()["code_update_status"])

    def test_preserve_repair_plan_only_does_not_mutate(self):
        before = self.git(self.device,"rev-parse","HEAD")
        with mock.patch.dict(os.environ, self.env):
            result = preserve.repair(self.device, self.tmp/"backup", apply=False)
        self.assertEqual("PLAN_ONLY",result["status"])
        self.assertFalse((self.tmp/"backup").exists())
        self.assertEqual(before,self.git(self.device,"rev-parse","HEAD"))
        self.assertEqual([],self.calls())
        self.assert_preserved()

    def test_preserve_apply_refuses_cached_sha_not_live_new_main(self):
        (self.server/"code.txt").write_text("new upstream tip\n")
        self.git(self.server, "add", "code.txt")
        self.git(self.server, "commit", "-m", "tip advanced")
        with mock.patch.dict(os.environ, self.env):
            with self.assertRaisesRegex(preserve.Hold,"EXACT_NEW_MAIN_READBACK_REQUIRED"):
                preserve.repair(self.device,self.tmp/"backup",apply=True)
        self.assertFalse((self.tmp/"backup").exists())
        self.assertEqual(self.head,self.git(self.device,"rev-parse","HEAD"))
        self.assert_preserved()


if __name__ == "__main__":
    unittest.main()
