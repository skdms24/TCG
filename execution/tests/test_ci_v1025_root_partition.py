"""V1025 root worker coverage and safe legacy remeasurement fallback."""
import os
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import yaml

from execution.ci_v1025_root_partition import root_inventory, partition_v1025_root_modules

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/v1025-full-coverage-successor.yml"


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.STDOUT)


class RootPartitionTests(unittest.TestCase):
    def setUp(self):
        self.names = [f"test_fixture_{i:03d}.py" for i in range(48)]
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.name", "Fixture")
        git(self.repo, "config", "user.email", "fixture@example.invalid")
        for name in self.names:
            (self.repo / name).write_text("# fixture\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "fixture")

    def test_legacy_inventory_change_keeps_all_tests(self):
        groups, mode = partition_v1025_root_modules(reversed(self.names))
        self.assertEqual(mode, "LEGACY_REMEASURE")
        self.assertEqual(groups, [self.names[i::16] for i in range(16)])
        self.assertEqual(Counter(self.names), Counter(n for g in groups for n in g))

    def test_extra_tracked_name_in_new_commit_never_omitted(self):
        (self.repo / "test_new.py").touch()
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "new root test")
        names = root_inventory(self.repo)
        groups, mode = partition_v1025_root_modules(names)
        self.assertEqual(mode, "LEGACY_REMEASURE")
        self.assertEqual(Counter(names), Counter(n for g in groups for n in g))
        self.assertIn("test_new.py", names)

    def test_tracked_inventory(self):
        self.assertEqual(self.names, root_inventory(self.repo))

    def test_untracked_root_test_rejected(self):
        (self.repo / "test_untracked.py").touch()
        with self.assertRaises(ValueError):
            root_inventory(self.repo)

    def test_missing_root_test_rejected(self):
        (self.repo / self.names[0]).unlink()
        with self.assertRaises(ValueError):
            root_inventory(self.repo)

    def test_symlink_rejected(self):
        p = self.repo / self.names[0]
        p.unlink()
        p.symlink_to(self.repo / self.names[1])
        with self.assertRaises(ValueError):
            root_inventory(self.repo)

    def test_staged_new_test_rejected(self):
        (self.repo / "test_next.py").touch()
        git(self.repo, "add", "test_next.py")
        with self.assertRaises(ValueError):
            root_inventory(self.repo)

    def test_subfolder_rejected(self):
        (self.repo / "sub").mkdir()
        with self.assertRaises(ValueError):
            root_inventory(self.repo / "sub")

    def test_malformed_inputs(self):
        for bad in ([], self.names + [self.names[0]], self.names + ["../test_bad.py"],
                    self.names + [False], self.names[:15]):
            with self.subTest(bad=bad[-1:] if bad else []), self.assertRaises(ValueError):
                partition_v1025_root_modules(bad)


class WorkerIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.workflow = yaml.safe_load(WORKFLOW.read_text())
        jobs = self.workflow["jobs"]
        self.run = next(s["run"] for s in jobs["root_regressions"]["steps"] if
                        s.get("name") == "Execute every assigned root module without skipping failures")
        self.gate = next(s["run"] for s in jobs["full_gate"]["steps"] if
                         s.get("name") == "Check complete partition and immutable historical workflows")

    def test_both_use_same_inventory_and_partition(self):
        self.assertIn("partition_v1025_root_modules(root_inventory(Path('.')))", self.run)
        self.assertIn("root = root_inventory(Path('.'))", self.gate)
        self.assertIn("partition_v1025_root_modules(root)", self.gate)
        self.assertIn("test_ci_v1025_root_partition", self.gate)

    def test_producer_partial_output_is_never_executed(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "python"
            p.write_text("#!/bin/sh\nprintf 'test_partial.py\\n'\nexit 128\n")
            p.chmod(0o755)
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], SHARD="14")
            r = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", self.run],
                               env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(r.returncode, 128)
            self.assertNotIn("V1025_ROOT_START", r.stdout)
            self.assertNotIn("V1025_ROOT_SUMMARY", r.stdout)

    def execute_stub(self, script):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "python"
            p.write_text("#!/bin/sh\n" + script)
            p.chmod(0o755)
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], SHARD="14")
            return subprocess.run(["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", self.run],
                                  env=env, capture_output=True, text=True, timeout=15)

    def test_failure_continues_other_modules_and_fails_shard(self):
        r = self.execute_stub('if [ "$1" = "-" ]; then printf "test_a.py\\ntest_b.py\\n"; exit 0; fi\n'
                              'case "$*" in *test_a.py*) exit 1;; *) exit 0;; esac\n')
        self.assertEqual(r.returncode, 1)
        self.assertIn("module=test_b.py rc=0", r.stdout)
        self.assertIn("selected=2 failed=1", r.stdout)

    def test_empty_successful_producer_fails(self):
        r = self.execute_stub('exit 0\n')
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("V1025_ROOT_START", r.stdout)

    def test_standalone_rc5_fallback_preserved(self):
        r = self.execute_stub('if [ "$1" = "-" ]; then printf "test_a.py\\n"; exit 0; fi\n'
                              'case "$*" in *selfrefine_standalone_test_runner.py*) exit 0;; *) exit 5;; esac\n')
        self.assertEqual(r.returncode, 0)
        self.assertIn("V1025_STANDALONE_FALLBACK", r.stdout)
        self.assertIn("selected=1 failed=0", r.stdout)

    def test_original_final_gate_blockers(self):
        jobs = self.workflow["jobs"]
        self.assertEqual(jobs["full_gate"]["needs"], ["root_regressions", "sync_generations"])
        self.assertEqual(jobs["root_regressions"]["timeout-minutes"], 120)
        self.assertEqual(jobs["full_gate"]["steps"][0]["run"].strip().splitlines(),
                         ['test "$ROOT_RESULT" = success', 'test "$SYNC_RESULT" = success'])


if __name__ == "__main__":
    unittest.main()
