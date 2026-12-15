"""Exercise the actual nested report producers with isolated synthetic output."""
import ast
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import auto_update_all as updater


def producer(name, **overrides):
    source = Path(updater.__file__).read_text()
    node, = (x for x in ast.walk(ast.parse(source))
             if isinstance(x, ast.FunctionDef) and x.name == name)
    scope = vars(updater).copy()
    scope.update(overrides)
    exec(compile(ast.Module(body=[node], type_ignores=[]), updater.__file__, 'exec'), scope)
    return scope[name]


class IntegrationResultStatusTests(unittest.TestCase):
    def run_output(self, payload):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report = root / '.integration_result.tmp.json'
            def run(*args, **kwargs):
                report.write_text(json.dumps(payload), encoding='utf-8')
                return SimpleNamespace(returncode=0)
            return producer('integration_runner', ROOT=root, _run_managed_process=run)(60)

    def test_malformed_status_is_never_promoted_to_clean_success(self):
        for payload in ({}, {'ok': True}, {'ok': 'false', 'degraded': False},
                        {'ok': 1, 'degraded': 0}, {'ok': True, 'degraded': None}):
            with self.subTest(payload=payload), self.assertRaisesRegex(ValueError, 'integration result status schema'):
                self.run_output(payload)

    def test_valid_success_degraded_and_failure_keep_explicit_state(self):
        for ok, degraded in ((True, False), (True, True), (False, False), (False, True)):
            with self.subTest(ok=ok, degraded=degraded):
                row = self.run_output({'ok': ok, 'degraded': degraded, 'queries': [], 'errors': [], 'failure_count': int(not ok)})
                self.assertIs(row['ok'], ok)
                self.assertIs(row['degraded'], degraded)

    def test_invalid_payload_cannot_inflate_counts(self):
        valid = dict(ok=True, degraded=False, queries=[], errors=[], failure_count=0)
        for override in (dict(queries=None), dict(queries=[None]), dict(queries=[{}]),
                         dict(queries=[dict(results="abc")]), dict(queries=[dict(results=[1])]),
                         dict(errors="timeout"), dict(errors=[None]), dict(failure_count=None),
                         dict(failure_count=False), dict(failure_count=1), dict(ok=False),
                         dict(ok=False, failure_count=-1), dict(social=dict(candidate_count=True)),
                         dict(supplementary=dict(candidate_count=-1))):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.run_output({**valid, **override})

    def test_warning_does_not_invent_failure(self):
        result = self.run_output(dict(ok=True, degraded=True, errors=['slow provider'],
                                      failure_count=0, queries=[dict(results=[{}, {}])],
                                      supplementary=dict(candidate_count=1)))
        self.assertEqual(result['candidate_count'], 3)
        self.assertIn('slow provider', result['error'])
        self.assertEqual(result['failure_count'], 0)

    def test_official_social_subset(self):
        for total, official in [(10,11),(10,10),(0,1),(0,0),(10,3)]:
            with self.subTest(total=total, official=official):
                payload = dict(ok=True, degraded=False, queries=[], errors=[], failure_count=0,
                               social=dict(candidate_count=total, official_social_candidate_count=official))
                if official > total:
                    with self.assertRaises(ValueError):
                        self.run_output(payload)
                else:
                    self.assertEqual(self.run_output(payload)['official_social_candidate_count'], official)

    def test_optional_metadata_types(self):
        base = dict(ok=True, degraded=False, queries=[], errors=[], failure_count=0)
        for field, invalid in [('platform', []), ('platform', None), ('platform', False),
                               ('notice', {}), ('notice', []), ('notice', 0)]:
            with self.subTest(field=field, invalid=invalid), self.assertRaises(ValueError):
                self.run_output({**base, field: invalid})
        for metadata in [{}, dict(platform={}, notice=None),
                         dict(platform={'writable': True}, notice='자료 확인')]:
            with self.subTest(metadata=metadata):
                result = self.run_output({**base, **metadata})
                self.assertEqual(result['platform'], metadata.get('platform', {}))
                self.assertEqual(result['note'], metadata.get('notice'))

    def test_failure_without_details_remains_diagnosable(self):
        base = dict(ok=False, degraded=False, queries=[], failure_count=1)
        for messages in ([], [''], ['  ']):
            with self.subTest(messages=messages):
                row = self.run_output(dict(base, errors=messages))
                self.assertFalse(row['ok'])
                self.assertEqual(row['failure_count'], 1)
                self.assertEqual(row['error'], 'INTEGRATION_FAILURE_NO_DETAIL')
        self.assertEqual(self.run_output(dict(base, errors=['provider unavailable']))['error'],
                         'provider unavailable')
        clean = dict(base, ok=True, failure_count=0, errors=[])
        self.assertEqual(self.run_output(clean)['error'], '')

    def test_social_error_alone_has_safe_reason(self):
        source = Path(updater.__file__).with_name('auto_pipeline_runner.py').read_text()
        tree = ast.parse(source)
        node, = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                 and n.name == '_social_failure_messages']
        scope = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'social', 'exec'), scope)
        messages = scope['_social_failure_messages']
        self.assertEqual(messages(True, []), ['SOCIAL_COLLECTION_FAILED'])
        self.assertEqual(messages(False, ['warning']), [])
        self.assertEqual(messages(True, ['timeout'] * 25), ['timeout'] * 20)
