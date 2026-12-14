import unittest
from pathlib import Path
from unittest.mock import patch

from execution import registry_cycle_successor_20261128 as registry
from execution import static_refresh_history_successor_20261214 as history


class StaticRefreshHistoryTests(unittest.TestCase):
    def test_exact_refresh_only_changes_checkout_depth(self):
        before = registry.git('show', f'{history.BASE}:{history.WORKFLOW}')
        current = (registry.ROOT / history.WORKFLOW).read_bytes()
        self.assertEqual(registry.git('show', f'{history.CANDIDATE}:{history.WORKFLOW}'),
                         before.replace(history.OLD, history.NEW))
        self.assertIn(history.NEW, current)
        self.assertNotIn(history.OLD, current)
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

    def recovery_needed(self, integration, stale=False):
        import auto_update_all
        import textwrap
        workflow = (registry.ROOT / history.WORKFLOW).read_text()
        code = workflow.split("for row in freshness if isinstance(row, dict)}\n", 1)[1].split("          if not needs_recovery:", 1)[0]
        scope = dict(integration=integration, auto_update_all=auto_update_all,
                     stale_codes={"STALE_SUPPLEMENTARY_SNAPSHOT"} if stale else set())
        exec(textwrap.dedent(code), scope)
        return scope["needs_recovery"]

    def test_uncached_timeout_and_cached_recovery(self):
        timeout = "TIMEOUT: __integration__ 180초 초과"
        for msg in (timeout, timeout + " / " + timeout):
            self.assertTrue(self.recovery_needed(dict(ok=False, error=msg)))
        self.assertTrue(self.recovery_needed(dict(ok=True, degraded=True,
            deferred_timeout_pending=True, timeout_only_cache_fallback=True)))
        self.assertTrue(self.recovery_needed(dict(ok=True, degraded=False), stale=True))
        self.assertFalse(self.recovery_needed(dict(ok=True, degraded=False)))

    def test_stale_snapshot_cannot_hide_other_failure(self):
        for error in ("KeyError after timeout", "HTTP 403", "TIMEOUT: __integration__ 90초 초과 / ValueError", None):
            self.assertFalse(self.recovery_needed(dict(ok=False, error=error), stale=True))
        self.assertFalse(self.recovery_needed(dict(ok=True, degraded=True, error="schema error")))
        self.assertFalse(self.recovery_needed({}, stale=True))

    def test_recovery_requires_explicit_clean_result_before_publication(self):
        import json
        import textwrap
        workflow = (registry.ROOT / history.WORKFLOW).read_text()
        check = workflow.split("result = auto_pipeline_runner.run_pipeline()\n", 1)[1]
        check = textwrap.dedent(check.split("          post_freshness =", 1)[0])
        clean = dict(ok=True, degraded=False, failure_count=0)
        def verify(result):
            exec(check, dict(result=result, json=json, print=lambda *args, **kwargs: None))
        verify(clean)
        for field, values in [('degraded', [None, 0, 'false', True]),
                              ('failure_count', [None, False, 1, -1, '0']),
                              ('ok', [False, None, 1, 'true'])]:
            for value in values + ['missing']:
                result = dict(clean)
                if value == 'missing':
                    del result[field]
                else:
                    result[field] = value
                with self.subTest(field=field, value=value), self.assertRaises(SystemExit):
                    verify(result)
