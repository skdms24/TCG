import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from execution import tablet_stage_new_origin as stage


class StageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.parent = Path(temp.name)
        self.repo = self.parent / "fixture"
        self.repo.mkdir()
        self.git("init", "-b", "main")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Fixture")
        for name in stage.review.PIN_PATHS:
            p = self.repo / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("wlghks24/-tcg-grader")
        self.commit()
        self.old = self.sha
        base = patch.object(stage.review, "MIGRATION_BASE", self.old)
        base.start()
        self.addCleanup(base.stop)
        for name in stage.review.PIN_PATHS:
            (self.repo / name).write_text('OFFICIAL_HTTPS="' + stage.URL + '"\n')
        for name in ("TABLET_GDRIVE_SYNC_INSTALL.sh", "tablet_gdrive_sync.py"):
            (self.repo / name).write_bytes((Path(__file__).resolve().parents[2] / name).read_bytes())
        self.contract = self.repo / "TABLET_GDRIVE_SYNC_CONTRACT.json"
        self.contract.write_bytes((Path(__file__).resolve().parents[2] / self.contract.name).read_bytes())
        self.commit()

    def test_missing_folders(self):
        contract = json.loads(self.contract.read_text())
        del contract["folders"]
        self.contract.write_text(json.dumps(contract))
        self.commit()
        self.assertEqual(self.prepare()["status"], "HOLD")

    def test_wrong_folder(self):
        original = self.contract.read_text()
        for key in ("inbound", "receipts", "last_good", "quarantine"):
            with self.subTest(key=key):
                contract = json.loads(original)
                contract["folders"][key] = "legacy"
                self.contract.write_text(json.dumps(contract))
                self.commit()
                self.assertEqual(self.prepare()["status"], "HOLD")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args],
                                       text=True, stderr=subprocess.PIPE).strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-m", "fixture")
        self.sha = self.git("rev-parse", "HEAD")
        self.tree = self.git("rev-parse", "HEAD^{tree}")

    def prepare(self, sha=None, tree=None):
        def fetch(folder):
            subprocess.run(["git", "-C", str(folder), "fetch", "-q", str(self.repo),
                            "refs/heads/main:refs/remotes/origin/main"], check=True)
        # CI may put its own temporary directory inside a surrounding Git workspace.
        # The no-write check is exercised separately without this fixture.
        with patch.object(stage, "inside_checkout", return_value=False), \
                patch.object(stage, "fetch_main", side_effect=fetch):
            result = stage.stage(self.parent, sha or self.sha, tree or self.tree)
        self.assertFalse(result["activation_authorized"])
        self.assertFalse(result["physical_tablet_verified"])
        if result["status"] == "HOLD":
            self.assertEqual(list(self.parent.iterdir()), [self.repo])
        return result

    def test_new_route_in_separate_checkout(self):
        (self.repo / "learning_store.json").write_bytes(b"private")
        r = self.prepare()
        self.assertEqual(r["status"], "STAGED_INSTALL_HOLD", r)
        folder = Path(r["directory"])
        self.assertEqual(stage.git(folder, "remote", "get-url", "origin"), stage.URL)
        self.assertEqual(stage.git(folder, "branch", "--show-current"), "main")
        self.assertFalse((folder / "learning_store.json").exists())
        self.assertEqual((self.repo / "learning_store.json").read_bytes(), b"private")

    def test_nested_directory_cannot_borrow_parent_checkout(self):
        folder = Path(self.prepare()["directory"])
        child = folder / "execution"
        child.mkdir(exist_ok=True)
        result = stage.review.inspect(child, expected_head=self.sha, base=self.old)
        self.assertFalse(result["candidate_source_reviewed"])
        self.assertEqual(result["reason"], "NOT_CHECKOUT_ROOT")

    def test_old_push_origin_is_mixed(self):
        folder = Path(self.prepare()["directory"])
        stage.git(folder, "remote", "set-url", "--push", "origin",
                  "https://github.com/wlghks24/-tcg-grader.git")
        result = stage.review.inspect(folder, expected_head=self.sha, base=self.old)
        self.assertFalse(result["candidate_source_reviewed"])
        self.assertEqual(result["reason"], "ORIGIN_MIX_OR_WRITING_TO_OLD_REPOSITORY_HOLD")

    def test_hidden_checkout_edits_hold(self):
        folder = Path(self.prepare()["directory"])
        name = "TABLET_SCHEDULED_UPDATE.sh"
        stage.git(folder, "update-index", "--assume-unchanged", name)
        (folder / name).write_text("old updater")
        result = stage.review.inspect(folder, expected_head=self.sha, base=self.old)
        self.assertFalse(result["candidate_source_reviewed"])
        self.assertEqual(result["reason"], "RUNTIME_SOURCE_BYTES_MISMATCH")

    def test_wrong_main_or_tree(self):
        for sha, tree in [(self.old, self.tree), (self.sha, "a"*40)]:
            self.assertEqual(self.prepare(sha, tree)["reason"], "MAIN_OR_TREE_MISMATCH")

    def test_old_drive(self):
        (self.repo / "tablet_gdrive_sync.py").write_text("TCG_Grader_Sync")
        self.commit()
        self.assertEqual(self.prepare()["status"], "HOLD")

    def test_old_scheduler(self):
        (self.repo / "TABLET_SCHEDULED_UPDATE.sh").write_text("wlghks24/-tcg-grader")
        self.commit()
        self.assertEqual(self.prepare()["status"], "HOLD")

    def test_no_stage_in_device(self):
        self.assertEqual(stage.stage(self.repo, self.sha, self.tree)["reason"], "STAGE_INSIDE_CHECKOUT")

    def test_network_failure(self):
        with patch.object(stage, "inside_checkout", return_value=False), \
                patch.object(stage, "fetch_main", side_effect=subprocess.TimeoutExpired("fetch", 1)) as fetch:
            self.assertEqual(stage.stage(self.parent, self.sha, self.tree)["status"], "HOLD")
        fetch.assert_called_once()
        self.assertEqual(list(self.parent.iterdir()), [self.repo])

    def test_only_canonical_main(self):
        with patch.object(stage, "git") as run:
            stage.fetch_main(self.repo)
            run.assert_called_once_with(self.repo, "fetch", "--no-tags", "--no-recurse-submodules",
                                        "https://github.com/skdms24/TCG.git",
                                        "refs/heads/main:refs/remotes/origin/main")

    def test_duplicate_endpoint(self):
        for name, extra in (("tablet_gdrive_sync.py", 'DEFAULT_REMOTE_ROOT = "TCG_Grader_Sync"'),
                            ("TABLET_SCHEDULED_UPDATE.sh", 'OFFICIAL_HTTPS="https://example.invalid"')):
            with self.subTest(name=name):
                path = self.repo / name
                old = path.read_text()
                path.write_text(old + "\n" + extra + "\n")
                self.commit()
                self.assertEqual(self.prepare()["status"], "HOLD")
                path.write_text(old)

    # Test actual stage() and routes() using the native fixture. Only remote fetch is redirected.
    def run_stage(self, **overrides):
        self.git('remote','add','origin',stage.URL)
        def fetch(folder):
            env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
            subprocess.run(['git','-C',str(folder),'fetch','-q',str(self.repo),
                            'refs/heads/main:refs/remotes/origin/main'],env=env,check=True)
        with patch.object(stage,'inside_checkout',return_value=False),patch.object(stage,'fetch_main',side_effect=fetch),patch.dict(os.environ,overrides):
            result=stage.stage(self.parent,self.sha,self.tree)
        self.assertFalse(result['activation_authorized'])
        self.assertFalse(result['physical_tablet_verified'])
        return result
    def test_stage_redirect(self):
        r=self.run_stage(GIT_DIR=str(self.repo/'.git'),GIT_WORK_TREE=str(self.repo))
        self.assertEqual('HOLD',r['status'],r)
        self.assertEqual([self.repo],list(self.parent.iterdir()))
    def test_stage_empty_override(self):
        r=self.run_stage(GIT_NAMESPACE='')
        self.assertEqual('HOLD',r['status'],r)
        self.assertEqual([self.repo],list(self.parent.iterdir()))
    def test_stage_clean_candidate(self):
        r=self.run_stage()
        self.assertEqual('STAGED_INSTALL_HOLD',r['status'],r)
        self.assertEqual(self.sha,stage.git(Path(r['directory']),'rev-parse','HEAD'))
