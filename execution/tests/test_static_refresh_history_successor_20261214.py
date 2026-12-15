import ast
import inspect
import json
import re
import textwrap

import auto_update_all
import unittest
from pathlib import Path
from unittest.mock import patch

from execution import registry_cycle_successor_20261128 as registry
from execution import static_refresh_history_successor_20261214 as history


def recovery_policy(integration, stale_codes):
    error = integration.get('error', '')
    timed_out = (
        integration.get('ok') is False
        and isinstance(error, str)
        and re.fullmatch(r'TIMEOUT: __integration__ [0-9]+초 초과(?: / TIMEOUT: __integration__ [0-9]+초 초과)?', error) is not None
        and auto_update_all._timeout_only_errors([error])
    )
    cached_timeout = (
        integration.get('ok') is True
        and integration.get('deferred_timeout_pending') is True
        and integration.get('timeout_only_cache_fallback') is True
        and not error
    )
    stale_clean = (
        integration.get('ok') is True
        and integration.get('degraded') is False
        and not error
        and 'STALE_SUPPLEMENTARY_SNAPSHOT' in stale_codes
    )
    needs_recovery = timed_out or cached_timeout or stale_clean
    return needs_recovery


def verify(result):
    if (not isinstance(result, dict) or result.get('ok') is not True
            or type(result.get('degraded')) is not bool
            or result.get('degraded') is True
            or type(result.get('failure_count')) is not int
            or result['failure_count'] != 0):
        print(json.dumps({
            'ok': result.get('ok') if isinstance(result, dict) else None,
            'degraded': result.get('degraded') if isinstance(result, dict) else None,
            'failure_count': result.get('failure_count') if isinstance(result, dict) else None,
        }, ensure_ascii=False, indent=2))
        raise SystemExit('supplementary integration recovery did not finish cleanly')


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

    def test_workflow_matches_tested_policy_without_running_yaml(self):
        workflow = (registry.ROOT / history.WORKFLOW).read_text()
        def statements(start, end):
            self.assertEqual(workflow.count(start), 1)
            block, sep, _ = workflow.split(start, 1)[1].partition(end)
            self.assertTrue(sep)
            return ast.parse(textwrap.dedent(block)).body

        policy = statements("for row in freshness if isinstance(row, dict)}\n",
                            "          if not needs_recovery:")
        gate = statements("result = auto_pipeline_runner.run_pipeline()\n",
                          "          post_freshness =")
        expected = ast.parse('import re').body + ast.parse(inspect.getsource(recovery_policy)).body[0].body[:-1]
        self.assertEqual(list(map(ast.dump, policy)), list(map(ast.dump, expected)))
        self.assertEqual(list(map(ast.dump, gate)),
                         list(map(ast.dump, ast.parse(inspect.getsource(verify)).body[0].body)))

    def recovery_needed(self, integration, stale=False):
        return recovery_policy(integration, {'STALE_SUPPLEMENTARY_SNAPSHOT'} if stale else set())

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
        clean = dict(ok=True, degraded=False, failure_count=0)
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
                    with patch("builtins.print"):
                        verify(result)
