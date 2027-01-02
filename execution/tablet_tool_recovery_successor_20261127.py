"""Exact source successor for existing tablet tools and package retry.
Never accepts device delivery, runtime-data writes, or uncommitted source.
"""
import hashlib
import json
from pathlib import Path

from execution.git_validation_cache import head_validation_request
from execution.successor_git_reads_20261122 import read as read_git, immutable_source_evidence

ROOT = Path(__file__).resolve().parents[1]
PROOF_PATH = '.github/tablet-autonomy/tablet_tool_recovery_successor_20261127.json'
EXPECTED = json.loads(r'''{
  "schema": "tcg-tablet-tool-recovery-successor/20261127",
  "baseline_commit": "7f5adbc25f9967207edace9fa314bc0a646e19f2",
  "candidate_commit": "f52be0e193c161f6e9d8fa44da27a23b85eff8b0",
  "baseline": {
    ".github/workflows/gpt-tcg-drive-package.yml": {
      "blob": "6404b694c47a883e3bc4ef6ef444350a331bc505",
      "sha256": "36f7ce79fd4d1175f4af1dc7830e4dfcd445638e775b1a2bc3cd1859d75f1139",
      "bytes": 11961
    },
    "execution/tablet_menu_shell_v903.js": {
      "blob": "b741b7dcd633c8bb94e5fa7dc8e5c6c092c6123f",
      "sha256": "d612179f89f97cd92fe331ec8efd6532cb80883352a4960136adfdd43de899a1",
      "bytes": 25070
    },
    "execution/tablet_menu_shell_v903.py": {
      "blob": "1cb0c97ea99c03ded1706858ed0ce7ee672c3242",
      "sha256": "69c7532847cd8c11e4fc733ca38e35f73afd6a955ab0df1bb901c50d067c1742",
      "bytes": 31035
    },
    "execution/tablet_workspace_verify_v1017.py": {
      "blob": "23f602f4b47f3045ffa96b4f4ee5756ef80f0c48",
      "sha256": "6c5632d8824fc742ed75b6bb7182380a03cbbc5033c79516797e67f07389482d",
      "bytes": 6177
    }
  },
  "files": {
    ".github/workflows/gpt-tcg-drive-package.yml": {
      "blob": "e9b5c4271f2dfa987e6eb3e69e2fa1d2bd54320c",
      "sha256": "1e0f7daefb58ca8bb11c145b92613361da55dcf40d3bf010bc879bc3e3a32510",
      "bytes": 12547
    },
    "execution/tablet_menu_shell_v903.js": {
      "blob": "8fd9cc86b730aae7ebf31987c661d7441a8f4ee7",
      "sha256": "88984e8b3fb44ed48d3cc3f17bc23a03d5262ba0d4856dd7423196684d47ec99",
      "bytes": 25291
    },
    "execution/tablet_menu_shell_v903.py": {
      "blob": "ee2e4168aeb468ceaa6c4d33d7b4b428bf90f03f",
      "sha256": "2cdd02b0acf1dfc0c0381acf3de7fcb811f71b435b9a0c34adb1f5625bbc2424",
      "bytes": 31154
    },
    "execution/tests/test_package_event_recovery_20261127.py": {
      "blob": "afe245d30767fcd6ef8e11a30f84e3f8b8a74d04",
      "sha256": "21221828c6063c78a60bf3bdd37f696d08d2f9c77987868ed1d5870ab0e5acff",
      "bytes": 3968
    },
    "execution/tests/test_successor_git_reads_20261122.py": {
      "blob": "d694443451d1abd9e9dbbb71550c5ae9153bc877",
      "sha256": "823e2ad4d7b0c50f70b17db1aaffab60923c97067fa29a48fb63cb5061c2f071",
      "bytes": 60218
    },
    "execution/tests/test_tablet_menu_shell_v903.js": {
      "blob": "5158648118ca40e3eb88f8b9c9eb17b680f41f15",
      "sha256": "2541fc0e4ba7d5267822687ca7d0a2bd455b182f3cb56de0a42a92a6a116d0d7",
      "bytes": 51354
    },
    "execution/tests/test_tablet_menu_shell_v903.py": {
      "blob": "6786770aec9be4c3e262c9bb608aca2fa8a9d567",
      "sha256": "4c71012e5b55220c6b92ba8b21f27dcecf28ae7e0f18dfadadcb6d4421ee9e4d",
      "bytes": 16221
    },
    "integrity_manifest.json": {
      "blob": "b2550ffc7487f11283c716458ce5266196beeeca",
      "sha256": "667c7a789637c4b0d4632337b7bbc43c66135932a5cebcfdcafe3979bb4c74d7",
      "bytes": 322854
    },
    "execution/tablet_workspace_verify_v1017.py": {
      "blob": "debce0b7c25c1de2fe642ccca0324b53d2eeb600",
      "sha256": "78cbba73d1eb3f25378ff3c39a551dafadf28cfbbbb24f6e0a33118510dae274",
      "bytes": 7787
    },
    "execution/tests/test_workspace_restore_v1017.py": {
      "blob": "7fc3f7f109ff988d28a15cea93b81baec3f5fe9e",
      "sha256": "2fe0212642b1909c2cab9f6cdc73ef7040563488c1f9f69f9b550f6a9c50bbd9",
      "bytes": 11141
    }
  },
  "live_paths": [
    ".github/workflows/gpt-tcg-drive-package.yml",
    "execution/tablet_menu_shell_v903.js",
    "execution/tablet_menu_shell_v903.py",
    "execution/tablet_workspace_verify_v1017.py",
    "execution/tests/test_package_event_recovery_20261127.py",
    "execution/tests/test_successor_git_reads_20261122.py",
    "execution/tests/test_tablet_menu_shell_v903.js",
    "execution/tests/test_tablet_menu_shell_v903.py",
    "execution/tests/test_workspace_restore_v1017.py"
  ],
  "physical_tablet_verified": false,
  "runtime_data_modified": false,
  "main_merge_authorized": false,
  "device_restart_authorized": false
}''')


def git(*args):
    return read_git(ROOT, *args)


def pinned(ref, name, pin):
    assert git('ls-tree', '-z', ref, '--', name) == (
        '100644 blob ' + pin['blob'] + '\t' + name + '\0').encode(), name
    raw = git('show', ref + ':' + name)
    assert len(raw) == pin['bytes'], name
    assert hashlib.sha256(raw).hexdigest() == pin['sha256'], name
    return raw


def live_bytes(name):
    target = ROOT / name
    assert target.is_file() and not target.is_symlink(), name
    return target.read_bytes()


@head_validation_request(share_objects=True)
def validate_tablet_tool_recovery(name, prior_digest, *, repo=None):
    assert repo is None or Path(repo).resolve() == ROOT.resolve(), 'wrong review checkout'
    e = EXPECTED
    assert name in e['baseline'], 'unreviewed tablet tool recovery path'
    assert prior_digest == e['baseline'][name]['sha256'], 'wrong prior digest'
    proof = live_bytes(PROOF_PATH)
    assert json.loads(proof) == e, 'tablet tool recovery proof changed'
    assert git('show', 'HEAD:' + PROOF_PATH) == proof, 'uncommitted proof'
    reviewed = immutable_source_evidence(ROOT, e, git, pinned)
    git('merge-base', '--is-ancestor', e['candidate_commit'], 'HEAD')
    # Historical acceptance and mutable/live acceptance are deliberately separate.
    # The common Git reader can reuse immutable objects; each call rereads files.
    live_pins = dict(e['files'])
    workflow = '.github/workflows/gpt-tcg-drive-package.yml'
    parent = '854f5fd7c1799d38e96b308c377cd6dc5fd7925c'
    cutover = 'f94ca5a24cecf2127d78f0ca934b3435261faea7'
    git('merge-base', '--is-ancestor', e['candidate_commit'], parent)
    git('merge-base', '--is-ancestor', cutover, 'HEAD')
    assert git('rev-list', '--parents', '-n1', cutover).decode().split() == [cutover, parent]
    before = pinned(parent, workflow, e['files'][workflow])
    assert before == reviewed[workflow]
    marker = b'  package:\n    runs-on: ubuntu-24.04\n'
    assert before.count(marker) == 1
    guarded = before.replace(marker, b"  package:\n    if: github.repository == 'skdms24/TCG'\n    runs-on: ubuntu-24.04\n")
    live_pins[workflow] = {
        'blob': '3fa8e09381c566ee1f39b154b218aa070638c0c9', 'bytes': 12590,
        'sha256': 'c0fbea2e13c011ede3886425f7610e5802a17a01c68f285ed12962de04fe8f52'}
    assert pinned(cutover, workflow, live_pins[workflow]) == guarded
    package_test = 'execution/tests/test_package_event_recovery_20261127.py'
    assert pinned(parent, package_test, e['files'][package_test]) == reviewed[package_test]
    live_pins[package_test] = {'blob': 'a1ad9b80744915b7a2a9186c529abdaf6ec4ff6e', 'bytes': 4224, 'sha256': 'ad1140389fc26d4def967873d5a19453a9ada2cc12d0c955b108ed1d946a659b'}
    package_bytes = pinned('HEAD', package_test, live_pins[package_test])
    successors = {workflow: guarded, package_test: package_bytes}
    for path in e['live_paths']:
        expected = successors.get(path, reviewed[path])
        assert live_bytes(path) == expected, 'unreviewed live bytes: ' + path
        assert pinned('HEAD', path, live_pins[path]) == expected, path
    manifest_raw = live_bytes('integrity_manifest.json')
    assert git('show', 'HEAD:integrity_manifest.json') == manifest_raw, 'uncommitted manifest'
    manifest = json.loads(manifest_raw)['files']
    for path in e['live_paths']:
        row = live_pins[path]
        assert manifest[path] == {'sha256': row['sha256'], 'bytes': row['bytes']}, path
    # The repository manifest policy covers source, not these proof JSONs.
    # The proof remains bound above to its exact expected content and HEAD.
    assert PROOF_PATH not in manifest, 'proof JSON is outside manifest source policy'
    path = 'execution/tablet_tool_recovery_successor_20261127.py'
    raw = live_bytes(path)
    assert git('show', 'HEAD:' + path) == raw, 'uncommitted proof source: ' + path
    assert manifest[path] == {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}, path
    for key in ('physical_tablet_verified', 'runtime_data_modified',
                'main_merge_authorized', 'device_restart_authorized'):
        assert e[key] is False, key
    return True

@head_validation_request(share_objects=True)
def reviewed_tool_descendants(paths, pins, *, repo, reader, current):
    """Delegate only the two exact UI descendants; keep every other path."""
    candidates = set(paths) & {
        'execution/tablet_menu_shell_v903.js', 'execution/tablet_menu_shell_v903.py'}
    for name in sorted(candidates):
        assert name in pins, 'missing historical UI pin'
        assert current(name) == reader('show', 'HEAD:' + name), 'uncommitted historical UI descendant'
        assert validate_tablet_tool_recovery(name, pins[name]['sha256'], repo=repo)
    return candidates


WORKSPACE_SCHEDULER_SOURCES = (
    '6bdfd15d5f71ad3dfe7c13f77936c7d78f866312',
    '411e410a35786a565501515886b32c66401af902',
    '2d8039a46a92784ea1286ff22711836b0121746e',
    'e5875ab638db531dbc805fa2967c236840afdfe9',
)


def validate_scheduler_cutover(source):
    """Prove the exact repository migration for enumerated historical scheduler readers."""
    name = 'TABLET_SCHEDULED_UPDATE.sh'
    assert source in (*WORKSPACE_SCHEDULER_SOURCES,
                      'cbf53671310d0181e2aa35667fe9d51ff2d33781',
                      'd31254c5ee1f82dcd14727bb94a6b1b53074ac00',
                      'f52be0e193c161f6e9d8fa44da27a23b85eff8b0',
                      '4a1baf4fc3b52b1a81829b02070a58452854b33e',
                      '3aacfbeef3436837ac47b80f9785cd3898e3d67d',
                      '3345fb845217d2d331b4feb80180c6a1ac9dfc12',
                      'ebe077c18aee08b8466f4cd7f2b41216f3b3d813',
                      '8990c3ecb0e7c42f38a2ce1fcbfa94fd9ae6dc63',
                      '6c78831bbb6e188717f86ef90243a836d2e0b67a',
                      '742751dce03c711f7a4ca7a882d2fec69fb3ac55',
                      '9b9d89e3e6fc108d8cdbb7dde8b8d52c19fa0f1d',
                      'ba88782137041467190f252412c1a19858cadc66',
                      '6cd8c3da3d17bc8983b0467441380acd00ce0eb4',
                      '0389a135840e8ecb168716e11d81554f03a12d66')
    parent = '854f5fd7c1799d38e96b308c377cd6dc5fd7925c'
    cutover = 'f94ca5a24cecf2127d78f0ca934b3435261faea7'
    old = dict(blob='2b30b108928fb41436182e20fadbb262aaae2135', bytes=21353,
               sha256='b6bd75a65089cf8e34a168eadcd4d05da1591d24301171da2204ea4f987e26c6')
    new = dict(blob='215544c1862a1d93b9ca7a5642d5307b35377d2b', bytes=22781,
               sha256='17ec1af625da3ec1be1926341a0c3a196c3ca38c6ae898a8530d978db74bae63')
    git('merge-base', '--is-ancestor', source, parent)
    git('merge-base', '--is-ancestor', cutover, 'HEAD')
    assert git('rev-list', '--parents', '-n1', cutover).decode().split() == [cutover, parent]
    assert pinned(source, name, old) == pinned(parent, name, old)
    assert pinned(cutover, name, new) == pinned('HEAD', name, new) == live_bytes(name)
    return old['sha256']
