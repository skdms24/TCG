"""Exact source coverage must not hide unknown paths or warmed-up tampering."""
from pathlib import Path
import unittest
from unittest.mock import patch
from execution.workspace_sync_scope_v1018 import reviewed_workspace_scope_v1018
ROOT=Path(__file__).resolve().parents[2]
class WorkspaceSyncScopeTests(unittest.TestCase):
    def test_known_paths_are_verified_and_unknown_paths_remain(self):
        paths=['index.html','verify_browser_runtime.js','unknown.py']
        covered=reviewed_workspace_scope_v1018(paths)
        self.assertEqual({'index.html','verify_browser_runtime.js'},covered)
        self.assertEqual({'unknown.py'},set(paths)-covered)
    def test_empty_or_unknown_only_never_claims_coverage(self):
        self.assertEqual(set(),reviewed_workspace_scope_v1018([]))
        self.assertEqual(set(),reviewed_workspace_scope_v1018(['main','other.js']))
    def test_live_tamper_rejected_after_a_successful_check(self):
        reviewed_workspace_scope_v1018(['index.html'])
        original=Path.read_bytes
        for name in ('index.html','verify_browser_runtime.js'):
            def changed(path,name=name):
                raw=original(path)
                return raw+b'UNREVIEWED' if path==ROOT/name else raw
            with self.subTest(name=name),patch.object(Path,'read_bytes',changed):
                with self.assertRaises(AssertionError):
                    reviewed_workspace_scope_v1018(['index.html'])

    def test_scheduler_migration_preserves_unknown_paths_and_rechecks_live_bytes(self):
        from execution import tablet_tool_recovery_successor_20261127 as proof
        name = 'TABLET_SCHEDULED_UPDATE.sh'
        paths = [name, 'unknown.py']
        for source in (
            '6bdfd15d5f71ad3dfe7c13f77936c7d78f866312',
            '411e410a35786a565501515886b32c66401af902',
            '2d8039a46a92784ea1286ff22711836b0121746e',
            'e5875ab638db531dbc805fa2967c236840afdfe9',
        ):
            with self.subTest(source=source):
                self.assertEqual({name}, reviewed_workspace_scope_v1018(paths, source=source))
                with patch.object(proof, 'live_bytes', return_value=b'changed'):
                    with self.assertRaises(AssertionError):
                        reviewed_workspace_scope_v1018(paths, source=source)
        for source in (None, '0' * 40, 'HEAD'):
            self.assertEqual(set(), reviewed_workspace_scope_v1018(paths, source=source))


class V59GuardTests(unittest.TestCase):
    def test_exact_guard_and_stale_digest(self):
        from execution.workspace_review_successor_v1018 import validate_workspace_review_v1018
        path = "execution/tablet_image_unified_v888.py"
        digest = "175264c4898f9d4f3c1b9483499a3a0e6a6ad9f8ba5be69665e42eb152223b3a"
        self.assertTrue(validate_workspace_review_v1018(path, digest))
        with self.assertRaises(AssertionError):
            validate_workspace_review_v1018(path, "0" * 64)
        original = Path.read_bytes
        for target in (path, "execution/tablet_unified_runtime_v889.py", "safe_runtime.py"):
            def changed(source):
                return original(source) + (b"\n" if source == ROOT / target else b"")
            with self.subTest(target=target), patch.object(Path, "read_bytes", changed):
                with self.assertRaises(AssertionError):
                    validate_workspace_review_v1018(path, digest)
