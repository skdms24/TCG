"""The original V646 watch must recognize only the exact CI successor."""
import unittest
from pathlib import Path
from unittest.mock import patch

from execution import ci_history_checkout_successor_20261204 as proof
import sync_v376_successor_test_support as sync

NAME = '.github/workflows/repository-integrity-guard.yml'
SOURCE = sync.V646_FEATURE_PROOF['candidate_commit']


class HistoryScopeTests(unittest.TestCase):
    def test_another_checkout_cannot_borrow_the_reviewed_scope(self):
        other = proof.ROOT.parent
        self.assertEqual([NAME], proof.preserve_history_checkout_scope([NAME], SOURCE, repo=other))
        with self.assertRaisesRegex(AssertionError, 'cross-checkout'):
            proof.validate_history_checkout(NAME, proof.EXPECTED['before'][NAME]['sha256'], repo=other)
        with patch.object(sync, 'ROOT', other):
            self.assertEqual([NAME], sync.preserve_reviewed_v648_update_scope([NAME], SOURCE))

    def test_original_failing_v646_assertions_now_accept_exact_successor(self):
        from execution.tests.test_tablet_successor_v646 import SuccessorV646Tests
        SuccessorV646Tests().test_new_generation_has_exact_candidate_and_digest()

    def test_only_exact_workflow_is_delegated(self):
        self.assertEqual(['unknown.py'], proof.preserve_history_checkout_scope([NAME, 'unknown.py'], SOURCE))
        self.assertEqual(['unknown.py'], sync.preserve_reviewed_v648_update_scope([NAME, 'unknown.py'], SOURCE))
        self.assertEqual([NAME, NAME], proof.preserve_history_checkout_scope([NAME, NAME], SOURCE))

    def test_older_different_source_unknown_source_and_explicit_head_remain_visible(self):
        for source, head in ((proof.EXPECTED['base'], SOURCE),
                             (sync.V646_FEATURE_PROOF['base_commit'], 'HEAD'),
                             ('0' * 40, 'HEAD'), ('HEAD', 'HEAD')):
            with self.subTest(source=source, head=head):
                self.assertEqual([NAME], proof.preserve_history_checkout_scope([NAME], source, head))

    def test_prior_boundary_cannot_erase_older_changes(self):
        self.assertEqual([], proof.preserve_history_checkout_scope([NAME], SOURCE, prior_head=proof.EXPECTED['base']))
        self.assertEqual([NAME], proof.preserve_history_checkout_scope([NAME], SOURCE,
                         prior_head=sync.V646_FEATURE_PROOF['base_commit']))

    def test_every_new_request_rejects_live_proof_siblings_and_manifest_tamper(self):
        real_read = Path.read_bytes
        for name in proof.EXPECTED['files']:
            self.assertEqual([], proof.preserve_history_checkout_scope([NAME], SOURCE))
            def changed(path, name=name):
                data = real_read(path)
                return data + b'\n# unreviewed' if path == proof.ROOT / name else data
            with self.subTest(name=name), patch.object(Path, 'read_bytes', changed):
                self.assertEqual([NAME], proof.preserve_history_checkout_scope([NAME], SOURCE))

    def test_linked_parent_and_changed_committed_bytes_cannot_delegate(self):
        real_link = Path.is_symlink
        with patch.object(Path, 'is_symlink', lambda p: p == proof.ROOT / '.github/workflows' or real_link(p)):
            self.assertEqual([NAME], proof.preserve_history_checkout_scope([NAME], SOURCE))
        git = proof.git
        def changed(*args):
            data = git(*args)
            return data + b'unreviewed' if args == ('show', 'HEAD:' + NAME) else data
        with patch.object(proof, 'git', changed):
            self.assertEqual([NAME], proof.preserve_history_checkout_scope([NAME], SOURCE))


    def test_v63_rejects_mixed_history_and_live_tamper(self):
        path = "execution/workspace_review_successor_v1018.py"
        parent = "4cf5b8b363180363d79a92720240bb6ffbe4e0e2"
        candidate = "826cfdc29b01e5c211a08db3943b04dd4d70c5db"
        git = proof.git
        data = git("show", candidate + ":" + path)
        proof._verify_v63_workspace(path, data)
        for other in (git("show", parent + ":" + path), data + b" "):
            with self.assertRaises(AssertionError):
                proof._verify_v63_workspace(path, other)
        for target in (("log", "-1", "--format=%P %T", candidate),
                       ("show", parent + ":" + path), ("show", candidate + ":" + path),
                       ("ls-tree", "-z", "HEAD", "--", path),
                       ("show", candidate + ":integrity_manifest.json")):
            def changed(*args):
                output = git(*args)
                return output + b"x" if args == target else output
            with self.subTest(target=target), patch.object(proof, "git", changed):
                with self.assertRaises((AssertionError, ValueError)):
                    proof._verify_v63_workspace(path, data)


if __name__ == '__main__':
    unittest.main()
