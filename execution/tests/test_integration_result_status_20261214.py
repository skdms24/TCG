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
                row = self.run_output({'ok': ok, 'degraded': degraded, 'queries': []})
                self.assertIs(row['ok'], ok)
                self.assertIs(row['degraded'], degraded)
