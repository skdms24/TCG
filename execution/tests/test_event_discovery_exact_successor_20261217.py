"""The extension is accepted only with the review tree and live pinned bytes."""
from unittest import TestCase, mock
from execution import event_category_copy_successor_20261206 as proof


class ExactEventDiscoverySuccessor(TestCase):
    def verify(self):
        old=proof.snapshot()[proof.METADATA_SOURCE][0]
        return proof.validate_category_copy(proof.ROOT,proof.METADATA_SOURCE,old)

    def test_exact_live_continuation_preserves_original_chain(self):
        raw,pin=self.verify()
        self.assertEqual(proof.current_file(proof.METADATA_SOURCE),raw)
        self.assertEqual(len(raw),pin['bytes'])

    def test_live_tampering_or_claim_without_exact_parent_rejected(self):
        raw=proof.current_file
        for name in (*sorted(proof.DISCOVERY_TESTS),proof.METADATA_SOURCE):
            with self.subTest(path=name),mock.patch.object(proof,'current_file',
                    side_effect=lambda n: raw(n)+(b'\n' if n==name else b'')),self.assertRaises(AssertionError):
                self.verify()
        with mock.patch.object(proof,'DISCOVERY_TREE','0'*40),self.assertRaises(AssertionError):
            self.verify()
