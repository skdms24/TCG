"""Exact V648 sync boundary and retained private-data recovery regressions."""
import subprocess
import unittest
from unittest.mock import patch

from execution.tests import test_tablet_preserved_update as fixtures


def _fixture_remote(case):
    """Publish the fixture branch to a separate local repository before repair."""
    remote = case.root / "upstream.git"
    subprocess.run(["git", "init", "--quiet", "--bare", str(remote)], check=True)
    case.g("push", str(remote), "refs/heads/candidate:refs/heads/main")
    return remote


def _reader(case, remote, original):
    def read(repo, *args, **kwargs):
        if args[:2] == ("ls-remote", "--exit-code"):
            expected = ("ls-remote", "--exit-code", "--heads",
                        "https://github.com/skdms24/TCG.git", "refs/heads/main")
            if repo != case.repo or args != expected:
                raise AssertionError("unexpected fixture readback")
            args = (*args[:3], str(remote), args[-1])
        return original(repo, *args, **kwargs)
    return read


class _RecoverySuite(unittest.TestSuite):
    def run(self, result, debug=False):
        setup = fixtures.PreservedUpdateTests.setUp
        original = fixtures.m.exact_git_line

        def isolated(case):
            setup(case)
            read = _reader(case, _fixture_remote(case), original)
            case.enterContext(patch.object(fixtures.m, "exact_git_line", read))

        with patch.object(fixtures.PreservedUpdateTests, "setUp", isolated):
            return super().run(result, debug)


class ReadbackTests(unittest.TestCase):
    def setUp(self):
        case = fixtures.PreservedUpdateTests('test_mm_data_kept_and_both_source_versions_archived')
        self.addCleanup(case.doCleanups)
        # Capture the real reader before setUp installs its own local transport.
        original = fixtures.m.exact_git_line
        case.setUp()
        self.case = case
        self.remote = _fixture_remote(case)
        self.read = _reader(case, self.remote, original)

    def test_stale_target_blocks_before_backup(self):
        case = self.case
        case.g("update-ref", "refs/remotes/origin/main", case.base)
        case.dirty()
        before = case.g("write-tree")
        with patch.object(fixtures.m, "exact_git_line", self.read):
            with self.assertRaisesRegex(fixtures.m.Hold, "EXACT_NEW_MAIN_READBACK_REQUIRED"):
                case.apply()
        self.assertEqual(before, case.g("write-tree"))
        self.assertFalse(case.backups.exists())

    def test_foreign_repository_and_wrong_remote_rejected(self):
        args = ("ls-remote", "--exit-code", "--heads")
        with self.assertRaises(AssertionError):
            self.read(self.remote, *args, fixtures.m.OFFICIAL, "refs/heads/main")
        with self.assertRaises(AssertionError):
            self.read(self.case.repo, *args, "other", "refs/heads/main")


def load_tests(loader, tests, pattern):
    recovery = loader.loadTestsFromName('execution.tests.test_graphify_preserved_update_v648')
    tests.addTest(_RecoverySuite([recovery]))
    for module in ('execution.tests.test_tcg_local_collection_v505',
                   'execution.tests.test_graphify_successor_v648'):
        tests.addTests(loader.loadTestsFromName(module))
    return tests


if __name__ == '__main__':
    unittest.main()
