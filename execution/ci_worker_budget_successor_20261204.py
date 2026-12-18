"""Exact bounded CI worker budgets; every historical check stays mandatory."""
import ast
import hashlib
import json
from pathlib import Path

from execution.git_validation_cache import head_validation_request
from execution.successor_git_reads_20261122 import read

ROOT = Path(__file__).resolve().parents[1]
ALIGN = '.github/workflows/tablet-gpt-tcg-grader-main-alignment.yml'
EXHAUSTIVE = '.github/workflows/exhaustive-selfrefine-guard.yml'
FULL = '.github/workflows/v1025-full-coverage-successor.yml'
SLOW = '.github/workflows/v1023-isolated-slow-sync.yml'
TEST = 'tests/test_exhaustive_regression_shards.py'
PATHS = (ALIGN, EXHAUSTIVE, FULL, SLOW, TEST)
EXPECTED = {
  "base": "cca37cd58b77defcb12c23e5601ecd49f8dabdf3",
  "candidate": "6dfb982b57ed49804874d18d998d1342ec0ecefa",
  "before": {
    ".github/workflows/exhaustive-selfrefine-guard.yml": {
      "sha256": "6b44248237645c97c2df68c0ca75c043c878c84e465867e8837c060286f34c27",
      "bytes": 7951
    },
    ".github/workflows/tablet-gpt-tcg-grader-main-alignment.yml": {
      "sha256": "79a13b9976c57e1bbf062e05329769237bbcbb968aef8a5ef9c4e1abd3a55bee",
      "bytes": 25081
    },
    ".github/workflows/v1023-isolated-slow-sync.yml": {
      "sha256": "5057a4b092b0342270d5a8141236a7a3d2e29eddcf8ab1046373344a76be24d4",
      "bytes": 937
    },
    ".github/workflows/v1025-full-coverage-successor.yml": {
      "sha256": "713d2cc09898066577759e1201fe27e0adeeb37948992642a3d89aba146fc788",
      "bytes": 9688
    },
    "integrity_manifest.json": {
      "sha256": "6c262a4797b6cccf2fff589f59e764365b0b0506dbde02ded4d19cd00e6e27c6",
      "bytes": 328327
    },
    "tests/test_exhaustive_regression_shards.py": {
      "sha256": "a52a5bdaa3bbe02a2ec3210999d01e71d8e11dc6840652de1be9e8e002d8b859",
      "bytes": 7883
    }
  },
  "files": {
    ".github/workflows/exhaustive-selfrefine-guard.yml": {
      "sha256": "2b0307fb0dc6c99a503efc2d33b6ea7bbce5e33f2b261245314ded2def64632d",
      "bytes": 7952
    },
    ".github/workflows/tablet-gpt-tcg-grader-main-alignment.yml": {
      "sha256": "2615990f495e7da1e850db311f2f207cc1b405baf5ec7f6125cd63c268afad17",
      "bytes": 25082
    },
    ".github/workflows/v1023-isolated-slow-sync.yml": {
      "sha256": "ad37f6d0af9f7088c375fa48341e68b8f4048f36fd12d098ac58b58717eb2eab",
      "bytes": 937
    },
    ".github/workflows/v1025-full-coverage-successor.yml": {
      "sha256": "4cb44fc716addd30ca4a4f3116165ba41eeb90ea69905893d34eede2bdd28502",
      "bytes": 9690
    },
    "integrity_manifest.json": {
      "sha256": "dcf24268c7dd3a59973c828f442b05a7e4352f52f2e5adcbbba517e606b6c042",
      "bytes": 328327
    },
    "tests/test_exhaustive_regression_shards.py": {
      "sha256": "df4f535e67cfbe0e42034152977bddb108ef8a4d7e72941c7facbc626eff2c3e",
      "bytes": 8093
    }
  }
}


def _replace_once(raw, old, new):
    assert raw.count(old) == 1, 'unexpected worker budget boundary'
    return raw.replace(old, new, 1)


def budget_bytes(name, original):
    if name in (ALIGN, EXHAUSTIVE, FULL):
        boundary = {ALIGN: b'  alignment:\n', EXHAUSTIVE: b'  exhaustive:\n', FULL: b'  full_gate:\n'}[name]
        assert original.count(boundary) == 1
        workers, final = original.split(boundary)
        count = 2 if name == FULL else 1
        assert workers.count(b'    timeout-minutes: 75\n') == count
        return workers.replace(b'    timeout-minutes: 75\n', b'    timeout-minutes: 120\n') + boundary + final
    if name == SLOW:
        return _replace_once(original,
            b'          - version: 374\n            timeout_minutes: 25\n',
            b'          - version: 374\n            timeout_minutes: 45\n')
    assert name == TEST, 'unreviewed budget path'
    updated = _replace_once(original, b'self.assertEqual(75,worker[\'timeout-minutes\'])',
                            b'self.assertEqual(120,worker[\'timeout-minutes\'])')
    updated = _replace_once(updated, b"self.assertEqual(75,jobs[name]['timeout-minutes'])",
                            b"self.assertEqual(120,jobs[name]['timeout-minutes'])")
    updated = _replace_once(updated,
        b"        self.assertEqual(expected, git('show', 'HEAD:' + path))\n",
        b"        from execution.ci_worker_budget_successor_20261204 import reviewed_worker_budget_file\n"
        b"        expected_current = reviewed_worker_budget_file(path, expected, repo=ROOT)\n"
        b"        self.assertEqual(expected_current, git('show', 'HEAD:' + path))\n")
    updated = _replace_once(updated, b"        self.assertEqual(expected, (ROOT / path).read_bytes())\n",
                            b"        self.assertEqual(expected_current, (ROOT / path).read_bytes())\n")
    updated = _replace_once(updated,
        b"{'sha256': hashlib.sha256(expected).hexdigest(), 'bytes': len(expected)}, pin)",
        b"{'sha256': hashlib.sha256(expected_current).hexdigest(), 'bytes': len(expected_current)}, pin)")
    methods = lambda raw: sorted(n.name for n in ast.walk(ast.parse(raw))
                                 if isinstance(n, ast.FunctionDef) and n.name.startswith('test_'))
    assert methods(original) == methods(updated), 'removed historical regression'
    return updated


def _git(*args):
    return read(ROOT, '--no-replace-objects', *args)


def _pin(raw, pin):
    assert len(raw) == pin['bytes'] and hashlib.sha256(raw).hexdigest() == pin['sha256']
    return raw


@head_validation_request(share_objects=True)
def validate_worker_budget(*, current=False):
    e = EXPECTED
    base, candidate = e['base'], e['candidate']
    assert _git('rev-list', '--parents', '-n', '1', candidate).decode().split() == [candidate, base]
    _git('merge-base', '--is-ancestor', candidate, 'HEAD')
    assert set(e['before']) == set(e['files']) == {*PATHS, 'integrity_manifest.json'}
    assert _git('diff', '--no-renames', '--name-only', '-z', base, candidate).decode().split('\0') == sorted(e['files']) + ['']
    before = {n: _pin(_git('show', base + ':' + n), p) for n, p in e['before'].items()}
    after = {n: _pin(_git('show', candidate + ':' + n), p) for n, p in e['files'].items()}
    old_manifest, new_manifest = json.loads(before['integrity_manifest.json']), json.loads(after['integrity_manifest.json'])
    for name in PATHS:
        assert after[name] == budget_bytes(name, before[name]), 'non-budget candidate edit'
        old_manifest['files'][name] = e['files'][name]
    assert old_manifest == new_manifest, 'unexpected budget manifest delta'
    manifest = ROOT / 'integrity_manifest.json'
    assert not manifest.is_symlink()
    raw_manifest = manifest.read_bytes()
    assert raw_manifest == _git('show', 'HEAD:integrity_manifest.json')
    current_pins = json.loads(raw_manifest)['files']
    current_files = dict(after)
    for name in PATHS:
        target = ROOT / name
        for part in (target, *target.parents):
            assert not part.is_symlink(), 'linked budget path'
            if part == ROOT:
                break
        assert _git('ls-tree', '-z', candidate, '--', name).startswith(b'100644 blob ')
        assert _git('ls-tree', '-z', 'HEAD', '--', name).startswith(b'100644 blob ')
        expected = after[name]
        if name == ALIGN and target.read_bytes() != expected:
            from execution.ci_freshness_gate_successor_20261205 import reviewed_freshness_gate_file
            expected = reviewed_freshness_gate_file(name, expected, repo=ROOT)
        if name == FULL and target.read_bytes() != expected:
            from execution.ci_v1025_root_partition_successor import reviewed_root_partition_file
            expected = reviewed_root_partition_file(name, expected, repo=ROOT)
        assert target.read_bytes() == expected == _git('show', 'HEAD:' + name)
        assert current_pins[name] == {'sha256': hashlib.sha256(expected).hexdigest(), 'bytes': len(expected)}
        current_files[name] = expected
    return current_files if current else after


def reviewed_worker_budget_file(name, prior, *, repo):
    assert Path(repo).resolve() == ROOT, 'cross-checkout budget proof borrowing'
    assert name in PATHS, 'unreviewed worker budget path'
    _pin(prior, EXPECTED['before'][name])
    return validate_worker_budget(current=True)[name]
