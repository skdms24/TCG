import unittest
from execution import event_category_copy_successor_20261206 as m


class ManifestReuse(unittest.TestCase):
    raw = b'{"files":{"a":{"bytes":1,"sha256":"x"}},"policy":{"k":[0]}}'

    def setUp(self):
        m._manifest_template.cache_clear()
        self.addCleanup(m._manifest_template.cache_clear)

    def test_caller_edits_cannot_poison_next_read(self):
        doc = m.checked_manifest(self.raw)
        doc["files"]["a"]["bytes"] = 3
        doc["policy"]["k"].append(1)
        doc["files"].clear()
        self.assertEqual(m.checked_manifest(self.raw), m._decode_manifest(self.raw))
        self.assertEqual(m._manifest_template.cache_info().hits, 1)

    def test_changed_bytes_and_duplicate_keys(self):
        m.checked_manifest(self.raw)
        self.assertEqual(m.checked_manifest(self.raw.replace(b'1', b'2'))["files"]["a"]["bytes"], 2)
        for _ in range(2):
            with self.assertRaisesRegex(AssertionError, "duplicate"):
                m.checked_manifest(self.raw.replace(b'1', b'1,"bytes":1'))

    def test_nested_pins_are_isolated(self):
        raw = self.raw.replace(b'1', b'[1]')
        m.checked_manifest(raw)["files"]["a"]["bytes"].clear()
        self.assertEqual(m.checked_manifest(raw), m._decode_manifest(raw))

    def test_uncached_inputs_and_bound(self):
        for raw in (bytearray(self.raw), self.raw.decode(), b' ' * 524289 + self.raw):
            self.assertEqual(m.checked_manifest(raw), m._decode_manifest(self.raw))
        self.assertEqual(m._manifest_template.cache_info().currsize, 0)
        for i in range(20):
            m.checked_manifest(self.raw + b' ' * i)
        self.assertEqual(m._manifest_template.cache_info().currsize, 12)
