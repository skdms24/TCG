import copy
from pathlib import Path
import unittest
from unittest.mock import patch
from execution import events_collection_successor_20261123 as proof
from execution.workspace_review_successor_v1018 import validate_workspace_review_v1018


class EventsCollectionSuccessorTests(unittest.TestCase):
    def run_proof(self, name='execution/tablet_menu_shell_v903.py'):
        return proof.validate_events_collection_successor(name, proof.EXPECTED['baseline'][name]['sha256'])

    def test_exact_source_and_preserved_legacy_whole_set(self):
        for name in proof.EXPECTED['baseline']:
            self.assertTrue(self.run_proof(name))
        self.assertTrue(validate_workspace_review_v1018('index.html'))

    def test_wrong_path_and_prior_digest_rejected(self):
        with self.assertRaises(AssertionError):proof.validate_events_collection_successor('index.html','0'*64)
        with self.assertRaises(AssertionError):proof.validate_events_collection_successor('execution/tablet_menu_shell_v903.py','0'*64)

    def test_live_files_reread_after_success(self):
        original=Path.read_bytes
        for name in proof.EXPECTED['live_paths']:
            self.assertTrue(self.run_proof())
            def changed(path):
                raw=original(path)
                return raw+b'x' if path==proof.ROOT/name else raw
            with patch.object(Path,'read_bytes',changed),self.assertRaises(AssertionError):self.run_proof()

    def test_live_symlinks_rejected(self):
        original=Path.is_symlink
        for name in proof.EXPECTED['live_paths']:
            with patch.object(Path,'is_symlink',lambda p:p==proof.ROOT/name or original(p)),self.assertRaises(AssertionError):self.run_proof()

    def test_extra_source_delta_rejected(self):
        original=proof.git
        def changed(*args):
            raw=original(*args)
            return raw+b'other.py\0' if args[0]=='diff' else raw
        with patch.object(proof,'git',changed),self.assertRaises(AssertionError):self.run_proof()

    def test_forged_pin_and_device_or_data_claim_rejected(self):
        for field,value in [('physical_tablet_verified',True),('runtime_data_modified',True)]:
            e=copy.deepcopy(proof.EXPECTED);e[field]=value
            with patch.object(proof,'EXPECTED',e),self.assertRaises(AssertionError):self.run_proof()
        e=copy.deepcopy(proof.EXPECTED);e['files'][e['live_paths'][0]]['sha256']='0'*64
        with patch.object(proof,'EXPECTED',e),self.assertRaises(AssertionError):self.run_proof()

    def test_committed_head_mutation_rejected(self):
        original=proof.git
        def changed(*args):
            raw=original(*args)
            return raw+b'x' if args[0]=='show' and args[1].startswith('HEAD:') else raw
        with patch.object(proof,'git',changed),self.assertRaises(AssertionError):self.run_proof()

    def test_unrelated_original_sibling_not_relaxed(self):
        original=Path.read_bytes
        def changed(path):
            raw=original(path)
            return raw+b'x' if path==proof.ROOT/'index.html' else raw
        with patch.object(Path,'read_bytes',changed),self.assertRaises(AssertionError):validate_workspace_review_v1018('index.html')

    def test_date_successor_regression_test_live_mutation_rejected(self):
        name = 'execution/tests/test_promo_event_date_ranges_v1040.py'
        self.assertTrue(self.run_proof('update_promo_events.py'))
        original = Path.read_bytes
        def changed(path):
            raw = original(path)
            return raw+b'x' if path == proof.ROOT/name else raw
        with patch.object(Path, 'read_bytes', changed), self.assertRaises(AssertionError):
            self.run_proof('update_promo_events.py')

    def test_date_successor_unreviewed_ancestry_rejected(self):
        import subprocess
        original = proof.git
        candidate = proof.PROMO_DATE_EXPECTED['candidate_commit']
        def changed(*args):
            if args == ('merge-base', '--is-ancestor', candidate, 'HEAD'):
                raise subprocess.CalledProcessError(1, ['git', *args])
            return original(*args)
        with patch.object(proof, 'git', changed), self.assertRaises(subprocess.CalledProcessError):
            self.run_proof('update_promo_events.py')

    def test_sync_date_scope_preserves_unrelated_and_duplicate_paths(self):
        source = '0389a135840e8ecb168716e11d81554f03a12d66'
        name = 'update_promo_events.py'
        current = lambda p: (proof.ROOT/p).read_bytes()
        check = lambda paths: proof.reviewed_promo_date_paths(
            paths, source=source, reader=proof.git, current=current)
        self.assertEqual(check(['unknown.py']), set())
        self.assertEqual(check([name, 'unknown.py']), {name})
        with self.assertRaises(AssertionError):
            check([name, name])

    def test_sync_date_scope_rejects_wrong_source_and_dirty_manifest(self):
        name = 'update_promo_events.py'
        current = lambda p: (proof.ROOT/p).read_bytes()
        with self.assertRaises(AssertionError):
            proof.reviewed_promo_date_paths([name], source='0'*40,
                                          reader=proof.git, current=current)
        dirty = lambda p: current(p)+(b' ' if p == 'integrity_manifest.json' else b'')
        with self.assertRaises(AssertionError):
            proof.reviewed_promo_date_paths(
                [name], source='0389a135840e8ecb168716e11d81554f03a12d66',
                reader=proof.git, current=dirty)

    def test_repartition_successor_rejects_mutated_regression_and_history(self):
        import subprocess
        name = 'execution/tests/test_event_repartition_recovery_20261202.py'
        self.assertTrue(self.run_proof('update_promo_events.py'))
        original_read = Path.read_bytes
        def changed(path):
            raw = original_read(path)
            return raw+b'x' if path == proof.ROOT/name else raw
        with patch.object(Path, 'read_bytes', changed), self.assertRaises(AssertionError):
            self.run_proof('update_promo_events.py')
        original_git = proof.git
        successor = proof.EVENT_REPARTITION_EXPECTED
        def wrong_parent(*args):
            if args == ('rev-list', '--parents', '-n', '1', successor['candidate_commit']):
                return b'wrong parent\n'
            return original_git(*args)
        with patch.object(proof, 'git', wrong_parent), self.assertRaises(AssertionError):
            self.run_proof('update_promo_events.py')
        def absent_ancestor(*args):
            if args == ('merge-base', '--is-ancestor', successor['candidate_commit'], 'HEAD'):
                raise subprocess.CalledProcessError(1, ['git', *args])
            return original_git(*args)
        with patch.object(proof, 'git', absent_ancestor), self.assertRaises(subprocess.CalledProcessError):
            self.run_proof('update_promo_events.py')

    def test_scope_successor_rejects_dirty_live_diagnostic_and_wrong_parent(self):
        from execution import registry_cycle_successor_20261128 as scope
        import subprocess
        name = 'update_promo_events.py'
        self.assertTrue(self.run_proof(name))
        original_read = Path.read_bytes
        for path in ('static_data_publish_gate.py', 'execution/tests/test_registry_validation_scope_20261202.py'):
            with self.subTest(path=path), patch.object(
                    Path, 'read_bytes', lambda p: original_read(p) + b'x'
                    if p == proof.ROOT / path else original_read(p)):
                with self.assertRaises(AssertionError):
                    self.run_proof(name)
        original_git = proof.git
        for transition in (scope.SCOPE_EXPECTED, scope.DIAGNOSTIC_EXPECTED):
            candidate = transition['candidate_commit']
            def bad_parent(*args):
                if args == ('rev-list', '--parents', '-n', '1', candidate):
                    return b'wrong parent\n'
                return original_git(*args)
            with self.subTest(candidate=candidate), patch.object(proof, 'git', bad_parent):
                with self.assertRaises(AssertionError):
                    self.run_proof(name)
            def missing_ancestor(*args):
                if args == ('merge-base', '--is-ancestor', candidate, 'HEAD'):
                    raise subprocess.CalledProcessError(1, ['git', *args])
                return original_git(*args)
            with patch.object(proof, 'git', missing_ancestor):
                with self.assertRaises(subprocess.CalledProcessError):
                    self.run_proof(name)


    def test_category_copy_witness_never_accepts_another_checkout_or_dirty_test(self):
        from execution import event_category_copy_successor_20261206 as copy_proof
        name = "update_promo_events.py"
        previous = copy_proof.regular(copy_proof.BASE, name)[0]
        self.assertTrue(copy_proof.validate_category_copy(copy_proof.ROOT, name, previous)[0])
        for location, before in ((copy_proof.ROOT.parent, previous), (copy_proof.ROOT, previous+b'x')):
            with self.subTest(location=location), self.assertRaises(AssertionError):
                copy_proof.validate_category_copy(location, name, before)
        original = Path.read_bytes
        with patch.object(Path, "read_bytes", lambda p: original(p)+b'x'
                          if p==copy_proof.ROOT/copy_proof.ADDED_TEST else original(p)):
            with self.assertRaises(AssertionError):
                copy_proof.validate_category_copy(copy_proof.ROOT, name, previous)


def load_tests(loader, tests, pattern):
    # The existing root test_grading_self_learning loader already loads this
    # module. Keep the new regression in that exact CI route, not a new shard.
    tests.addTests(loader.loadTestsFromName(
        "execution.tests.test_event_repartition_recovery_20261202"))
    tests.addTests(loader.loadTestsFromName(
        "execution.tests.test_registry_validation_scope_20261202"))
    tests.addTests(loader.loadTestsFromName(
        "execution.tests.test_event_category_copy_20261206"))
    tests.addTests(loader.loadTestsFromName(
        "execution.tests.test_promo_discovery_failure_isolation_20261214"))
    return tests
