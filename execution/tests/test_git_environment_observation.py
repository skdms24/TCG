"""The fast path may reuse a name filter, never an environment value."""
import os
import unittest
from unittest.mock import patch

from execution import git_validation_cache as cache


def reference():
    return tuple(sorted((k, os.environ[k]) for k in os.environ
                        if k in ('PATH', 'LANG') or k.startswith(('GIT_', 'LC_'))))


class EnvironmentObservationTests(unittest.TestCase):
    def test_observe_every_value_and_name_change(self):
        with patch.dict(os.environ, {'PATH': 'fixture', 'UNRELATED': 'A'}, clear=True):
            for key in ('LANG', 'GIT_DIR', 'GIT_CONFIG_KEY_0', 'LC_ALL', 'GIT_한글', 'LC_'):
                for value in ('', 'a', 'b'):
                    os.environ[key] = value
                    self.assertEqual(cache._environment_key(), reference())
                del os.environ[key]
                self.assertEqual(cache._environment_key(), reference())

    @unittest.skipUnless(os.supports_bytes_environ, 'requires bytes environment')
    def test_filter_reuse_still_reads_new_values(self):
        with patch.dict(os.environ, {'LANG': 'one'}):
            cache._environment_key()
            old = cache._git_environment_names.cache_info()
            os.environ['LANG'] = 'two'
            self.assertEqual(cache._environment_key(), reference())
            self.assertGreater(cache._git_environment_names.cache_info().hits, old.hits)
            self.assertEqual(cache._git_environment_names.cache_info().maxsize, 1)

    def test_mapping_replacement_uses_live_keys(self):
        with patch.object(os, 'environ', {'LC_TIME': 'A', 'GIT_DIR': 'override', 'HOME': 'x'}):
            self.assertEqual(cache._environment_key(), reference())

    @unittest.skipUnless(os.supports_bytes_environ, 'requires bytes environment')
    def test_non_utf8_and_byte_mapping_replacement(self):
        with patch.dict(os.environb, {b'GIT_\\xff': b'\\xfe'}):
            self.assertEqual(cache._environment_key(), reference())
            with patch.object(os, 'environb', {}):
                self.assertEqual(cache._environment_key(), reference())

    def test_change_during_readonly_scope_is_rejected(self):
        @cache.head_validation_request(share_objects=True)
        def read():
            root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            self.assertIsNotNone(cache._cache_context(root))
            os.environ['LC_TIME'] = 'second'
            cache._cache_context(root)
        with patch.dict(os.environ, {'LC_TIME': 'first'}):
            with self.assertRaisesRegex(AssertionError, 'environment changed'):
                read()
