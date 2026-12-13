import unittest
from pathlib import Path
from unittest.mock import patch

from execution import photo_link_outcomes_successor_20261206 as entry
from execution import photo_rotation_successor_20261211 as proof


class PhotoRotationSuccessorTests(unittest.TestCase):
    def test_only_exact_callers_and_requested_paths(self):
        for source in proof.SOURCES:
            with self.subTest(source=source):
                self.assertEqual(proof.PATHS, entry.reviewed_photo_link_outcome_paths(
                    proof.COHORT | {"other.py"}, source=source))
                path = "tablet_image_auto_v2.py"
                self.assertEqual({path}, entry.reviewed_photo_link_outcome_paths([path], source=source))
                self.assertEqual(set(), entry.reviewed_photo_link_outcome_paths([path, path], source=source))
                self.assertEqual(set(), entry.reviewed_photo_link_outcome_paths([path], source=source, head=proof.BASE))
                self.assertEqual(set(), entry.reviewed_photo_link_outcome_paths([path], source=source, repo=entry.ROOT.parent))
        self.assertEqual(set(), entry.reviewed_photo_link_outcome_paths(proof.PATHS, source=proof.BASE))

    def test_rejects_uncommitted_live_bytes_even_after_success(self):
        source = sorted(proof.SOURCES)[0]
        original = Path.read_bytes
        self.assertEqual(proof.PATHS, proof.reviewed_rotation_paths(proof.PATHS, source=source))
        for name in proof.COHORT | proof.EXPANDED_FILES | proof.CAPACITY_FILES | {proof.MANIFEST}:
            def edited(path, target=entry.ROOT / name):
                value = original(path)
                return value + b"\n" if path == target else value
            with self.subTest(path=name), patch.object(Path, "read_bytes", edited), self.assertRaises(AssertionError):
                proof.reviewed_rotation_paths(proof.PATHS, source=source)

    def test_wrong_tree_or_missing_ancestor_is_rejected(self):
        source = sorted(proof.SOURCES)[0]
        for field, value in (("TREE", "0" * 40), ("CANDIDATE", "0" * 40)):
            with self.subTest(field=field), patch.object(proof, field, value), self.assertRaises(AssertionError):
                proof.reviewed_rotation_paths(proof.PATHS, source=source)

    def test_source_preimage_mismatch_is_rejected(self):
        source = sorted(proof.SOURCES)[0]
        original = proof.regular
        def changed(ref, path):
            value = original(ref, path)
            return value + b"\n" if (ref, path) == (source, "tablet_image_auto_v2.py") else value
        with patch.object(proof, "regular", changed), self.assertRaisesRegex(AssertionError, "preimage"):
            proof.reviewed_rotation_paths(proof.PATHS, source=source)

    def test_partial_metadata_only_exact_descendants(self):
        names = {'execution/tablet_image_metadata_repair.py',
                 'execution/tests/test_metadata_repair_v654.py'}
        source = 'e5875ab638db531dbc805fa2967c236840afdfe9'
        check = entry.reviewed_photo_link_outcome_paths
        self.assertEqual(names, check(names | {'unknown.py'}, source=source))
        self.assertEqual(set(), check(names, source=proof.BASE))
        for name in names:
            self.assertEqual({name}, check([name], source=source))
            original = Path.read_bytes
            def tamper(path):
                value = original(path)
                return value+b'# changed' if path==entry.ROOT/name else value
            with patch.object(Path,'read_bytes',tamper):
                with self.assertRaises(AssertionError):
                    check(names, source=source)
