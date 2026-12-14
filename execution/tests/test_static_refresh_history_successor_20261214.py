import unittest
from pathlib import Path
from unittest.mock import patch

from execution import registry_cycle_successor_20261128 as registry
from execution import static_refresh_history_successor_20261214 as history


class StaticRefreshHistoryTests(unittest.TestCase):
    def test_exact_refresh_only_changes_checkout_depth(self):
        before = registry.git('show', f'{history.BASE}:{history.WORKFLOW}')
        current = (registry.ROOT / history.WORKFLOW).read_bytes()
        self.assertEqual(current, before.replace(history.OLD, history.NEW))
        rows, _ = registry.publish_check_successor_evidence()
        self.assertEqual(current, rows[history.WORKFLOW])

    def test_unreviewed_workflow_or_other_publisher_edit_stays_blocked(self):
        original = Path.read_bytes
        for name in (history.WORKFLOW, '.github/workflows/grading-company-watch.yml'):
            with self.subTest(path=name):
                target = registry.ROOT / name
                def modified(path):
                    raw = original(path)
                    return raw + b'\n# unreviewed\n' if path == target else raw
                with patch.object(Path, 'read_bytes', modified), self.assertRaises(AssertionError):
                    registry.publish_check_successor_evidence()

    def test_checkout_without_exact_ancestry_cannot_borrow_a_valid_pin(self):
        e = registry.PUBLISH_MAIN_REF_GATE_EXPECTED
        previous_pin = e['files'][history.WORKFLOW]
        previous = registry.git('show', f'{history.BASE}:{history.WORKFLOW}')
        def git(*args):
            if args == ('merge-base', '--is-ancestor', history.CANDIDATE, 'HEAD'):
                raise AssertionError('not a descendant')
            return registry.git(*args)
        with self.assertRaisesRegex(AssertionError, 'not a descendant'):
            history.checkout_history_evidence(git, registry.pinned, previous, previous_pin,
                                               previous.replace(history.OLD, history.NEW))
