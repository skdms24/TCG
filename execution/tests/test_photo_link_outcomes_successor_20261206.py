"""Ensure diagnostic lineage cannot borrow other checkouts or hide tampered files."""
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from execution import photo_link_outcomes_successor_20261206 as proof


class PhotoLinkOutcomesSuccessorTests(unittest.TestCase):
    def test_exact_paths_only_at_matching_ancestor_preimage(self):
        names = sorted(proof.PATHS)
        self.assertEqual(proof.PATHS, proof.reviewed_photo_link_outcome_paths(
            names + ["main"], source=proof.BASE))
        self.assertEqual(set(), proof.reviewed_photo_link_outcome_paths(
            names + names, source=proof.BASE))
        self.assertEqual(set(), proof.reviewed_photo_link_outcome_paths(
            names, source=proof.BASE, repo=proof.ROOT.parent))
        old = "901e211693d6fad84ef33be46a909444bd2d57dd"  # Before V653.
        self.assertEqual({proof.REGRESSION}, proof.reviewed_photo_link_outcome_paths(
            names, source=old))
        with self.assertRaises(subprocess.CalledProcessError):
            proof.reviewed_photo_link_outcome_paths(names, source="0" * 40)

    def test_warm_request_never_accepts_later_live_tampering(self):
        names = sorted(proof.PATHS)
        original = Path.read_bytes
        for name in (*names, proof.MANIFEST):
            self.assertEqual(proof.PATHS, proof.reviewed_photo_link_outcome_paths(
                names, source=proof.BASE))
            def altered(path, target=proof.ROOT / name):
                data = original(path)
                return data + b" unreviewed" if path == target else data
            with self.subTest(name=name), patch.object(Path, "read_bytes", altered):
                with self.assertRaises(AssertionError):
                    proof.reviewed_photo_link_outcome_paths(names, source=proof.BASE)

    def test_exact_candidate_tree_is_required(self):
        with patch.object(proof, "TREE", "0" * 40), self.assertRaises(AssertionError):
            proof.reviewed_photo_link_outcome_paths([proof.BRIDGE], source=proof.BASE)
