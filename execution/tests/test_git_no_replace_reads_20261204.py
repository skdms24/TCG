"""Real-Git cache/override regressions with the security flag preserved."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from execution import git_validation_cache as cache
from execution import successor_git_reads_20261122 as reads

FLAG = '--no-replace-objects'


class NoReplaceReadTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.path = self.root / 'a.txt'
        self.path.write_bytes(b'first')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.a = self.git('rev-parse', 'HEAD').decode().strip()
        self.oid = self.git('rev-parse', self.a + ':a.txt').decode().strip()
        self.path.write_bytes(b'other')
        self.git('commit', '-qam', 'candidate')
        self.b = self.git('rev-parse', 'HEAD').decode().strip()
        cache._cached_object_read.cache_clear()
        cache._cached_status_read.cache_clear()
        reads.metadata.cache_clear()

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, stderr=subprocess.PIPE)

    def read(self, *args):
        return reads.read(self.root, FLAG, *args)

    def test_exact_parent_rows_reuse_only_fixed_commit_ids(self):
        for prefix in ([], [FLAG]):
            for limit in (['-n1'], ['-n', '1']):
                args = [*prefix, 'rev-list', '--parents', *limit, self.b]
                for _ in range(2):
                    self.assertEqual(self.git(*args), reads.read(self.root, *args))
        self.assertEqual(4, cache._cached_object_read.cache_info().hits)
        for args in (['-n1', 'HEAD'], ['-n1', self.b[:10]], ['-n2', self.b],
                     ['-n1', self.b, '--'], ['-n1', self.a + '..' + self.b]):
            self.assertIsNone(cache._immutable_command(
                ['git', 'rev-list', '--parents', *args], self.root, subprocess.run, allow_head=True))

    def test_parent_rows_respect_live_replacements_and_flags(self):
        args = ('rev-list', '--parents', '-n1', self.b)
        for prefix in ([], [FLAG]):
            self.assertEqual(self.git(*prefix, *args), reads.read(self.root, *prefix, *args))
        self.git('replace', self.b, self.a)
        self.assertNotEqual(self.git(*args), self.git(FLAG, *args))
        for prefix in ([], [FLAG]):
            self.assertEqual(self.git(*prefix, *args), reads.read(self.root, *prefix, *args))
        self.assertEqual(0, cache._cached_object_read.cache_info().hits)

    def test_parent_row_does_not_survive_object_removal(self):
        args = ('rev-list', '--parents', '-n1', self.b)
        self.assertEqual(self.git(*args), self.read(*args))
        (self.root / '.git' / 'objects' / self.b[:2] / self.b[2:]).unlink()
        with self.assertRaises(subprocess.CalledProcessError):
            self.read(*args)

    def test_fixed_blob_and_tree_have_real_hits_and_preserve_flag(self):
        command = ['git', FLAG, 'show', self.a + ':a.txt']
        self.assertEqual(tuple(command), cache._immutable_command(command, self.root,
                         subprocess.run, allow_head=False))
        for _ in range(2):
            self.assertEqual(b'first', self.read('show', self.a + ':a.txt'))
            self.assertEqual(self.git(FLAG, 'ls-tree', '-z', self.a, '--', 'a.txt'),
                             self.read('ls-tree', '-z', self.a, '--', 'a.txt'))
        self.assertGreater(cache._cached_object_read.cache_info().hits, 0)
        self.assertEqual(1, reads.metadata.cache_info().hits)

    def test_both_ancestry_statuses_remain_exact_and_cached(self):
        for a, b, expected in ((self.a, self.b, 0), (self.b, self.a, 1)):
            command = ['git', FLAG, 'merge-base', '--is-ancestor', a, b]
            for _ in range(2):
                result = cache.git_validation_run(command, cwd=self.root, capture_output=True)
                self.assertEqual(expected, result.returncode)
                self.assertEqual(command, result.args)
        self.assertEqual(2, cache._cached_status_read.cache_info().hits)

    def test_diff_flags_keep_live_config_and_native_command(self):
        for order in (['--no-renames', '--name-only'], ['--name-only', '--no-renames']):
            command = ['git', FLAG, 'diff', *order, self.a + '..' + self.b, '--', 'a.txt']
            for _ in range(2):
                self.assertEqual(self.git(*command[1:]),
                    cache.git_validation_output(command, cwd=self.root))
        self.assertEqual(2, cache._cached_object_read.cache_info().hits)
        self.git('config', 'diff.orderFile', str(self.root / 'missing-order-file'))
        with self.assertRaises(subprocess.CalledProcessError):
            cache.git_validation_output(command, cwd=self.root)

    def test_replace_ref_disables_cache_but_cannot_remove_security_flag(self):
        self.assertEqual(b'first', self.read('show', self.a + ':a.txt'))
        before = cache._cached_object_read.cache_info()
        self.git('replace', self.a, self.b)
        self.assertEqual(b'other', self.git('show', self.a + ':a.txt'))
        self.assertEqual(b'first', self.read('show', self.a + ':a.txt'))
        self.assertEqual(before, cache._cached_object_read.cache_info())

    def test_head_changes_reject_outer_request_and_next_request_is_fresh(self):
        @cache.head_validation_request(share_objects=True)
        def verify():
            self.assertEqual(b'other', self.read('show', 'HEAD:a.txt'))
            self.git('update-ref', 'HEAD', self.a)
            return True
        with self.assertRaisesRegex(AssertionError, 'HEAD changed'):
            verify()
        self.assertEqual(b'first', self.read('show', 'HEAD:a.txt'))
        self.assertEqual(self.git('ls-tree', '-z', 'HEAD', '--', 'a.txt'),
                         self.read('ls-tree', '-z', 'HEAD', '--', 'a.txt'))

    def test_object_deletion_after_tree_read_prevents_outer_approval(self):
        @cache.head_validation_request(share_objects=True)
        def verify():
            self.read('ls-tree', '-z', self.a, '--', 'a.txt')
            (self.root / '.git/objects' / self.oid[:2] / self.oid[2:]).unlink()
            return True
        with self.assertRaisesRegex(AssertionError, 'cache context changed'):
            verify()

    def test_injected_executor_receives_original_literal_command(self):
        with patch.object(subprocess, 'check_output', return_value=b'injected') as output:
            self.assertEqual(b'injected', self.read('show', 'HEAD:a.txt'))
        output.assert_called_once_with(['git', FLAG, 'show', 'HEAD:a.txt'],
                                     cwd=str(self.root), timeout=30)

    def test_unknown_or_repeated_global_options_still_bypass_cache(self):
        for command in (['git', FLAG, FLAG, 'show', self.a + ':a.txt'],
                        ['git', '-c', 'core.pager=cat', 'show', self.a + ':a.txt'],
                        ['git', FLAG, 'gc'], ['git', FLAG]):
            self.assertIsNone(cache._immutable_command(command, self.root,
                              subprocess.run, allow_head=False))

    def test_global_option_without_subcommand_keeps_native_fallback(self):
        native = subprocess.run(['git', FLAG], cwd=self.root, capture_output=True)
        self.assertNotEqual(0, native.returncode)
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            reads.read(self.root, FLAG)
        self.assertEqual(native.returncode, caught.exception.returncode)


if __name__ == '__main__':
    unittest.main()
