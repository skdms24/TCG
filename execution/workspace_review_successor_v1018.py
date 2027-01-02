"""Exact reviewed UI/FX descendant; old source proofs remain immutable."""
from execution.event_validation_reads_20261123 import live_request, read_live
from execution.git_validation_cache import head_validation_request
from execution.successor_git_reads_20261122 import read as read_git

import hashlib
import json
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parents[1]
EXPECTED={'schema': 'tcg-workspace-review/v1018', 'baseline_commit': '19bf209fc6531de05903dc06baafcd10d98d4a30', 'candidate_commit': 'd1a42aae3a61827e4c6438ab850526e8ac437971', 'files': {'execution/tablet_event_summary_v890.py': {'before_sha256': '22078c19bec6a7681d44111477defb133b361e295ca393773dcb69b29e226370', 'sha256': '3f655b09b9cb07f161aa44b64d73ea73437a9c189083a82d2896a7703c531030', 'bytes': 8372}, 'execution/tablet_menu_shell_v903.js': {'before_sha256': 'b3f2611225af353fab7769b0aa2746d24343eae52cd1c6657da20f32350dc69a', 'sha256': '5960c623288904cb9794a988d47e6ecec99ff9a31d5be28704bfc2dba3d5e49e', 'bytes': 24315}, 'execution/tablet_menu_shell_v903.py': {'before_sha256': '458c642836a17c32a13fd6f23979ca4294e1522f0653d31b2c32270e601be20e', 'sha256': 'e9e90eabc1f77cc065209b3d4ba9f4cfb7fd12f4b19bf5895ab0477a999e9d0c', 'bytes': 30170}, 'index.html': {'before_sha256': '2dfeb27532f9b8ff6c6ce1761fa523d10175c73c862c715ab51bf71b60a86aeb', 'sha256': '3fd90dc27a100060132cbffd265ae53c2b901c0c0f662c4315195c6ee2f19175', 'bytes': 352120}, 'verify_browser_runtime.js': {'before_sha256': 'b844c5440313ba10a229dce18355e5055ba1571d69516f6b8349af3017777beb', 'sha256': 'f5f91d6e2987ba6caf02c828e3d7ee633fe71b71879797d90697f06ce05cd852', 'bytes': 29519}}, 'physical_tablet_verified': False, 'runtime_data_modified': False}


def _verify_v59_guard(name, before):
    """Require the exact V59 commit, guard-only delta and unchanged live modules."""
    parent = "c1276be505afaf6982443cbddda7424a9315280b"
    candidate = "4cf5b8b363180363d79a92720240bb6ffbe4e0e2"
    tree = "3c623e49e8decf865ee9027b403dcf68b9001e7a"
    anchors = {
        "execution/tablet_image_unified_v888.py": b"import tablet_image_library_v1",
        "execution/tablet_unified_runtime_v889.py": b"import tablet_image_auto_v2",
    }
    from execution.photo_rotation_successor_20261211 import git, regular, live
    assert name in anchors
    assert git("log", "-1", "--format=%P %T", candidate).decode().split() == [parent, tree]
    git("merge-base", "--is-ancestor", candidate, "HEAD")
    assert regular(parent, name) == before
    guard = b"import safe_runtime  # noqa: F401  # Block Pillow ImageMath on standalone imports.\n\n"
    for path, anchor in anchors.items():
        previous = regular(parent, path)
        assert previous.count(anchor) == 1
        expected = previous.replace(anchor, guard + anchor, 1)
        assert regular(candidate, path) == expected == regular("HEAD", path) == live(path)
    assert regular(candidate, "safe_runtime.py") == regular("HEAD", "safe_runtime.py") == live("safe_runtime.py")
    return True


@head_validation_request()
@live_request
def validate_workspace_review_v1018(name, prior_digest=None):
    if name in ('execution/tablet_entity_store_v892.py', 'execution/tablet_image_reciprocity_v887.py',
                'execution/tablet_collection_report_v899.py', 'execution/tablet_card_view_v904.py',
                'execution/tablet_card_facts_v904.py'):
        from execution.photo_rotation_successor_20261211 import EXPANDED_BASE, regular, validate_capacity
        original = regular('ba5f53c49c20378923b7d48af1380f31930af6c3', name)
        assert original == regular(EXPANDED_BASE, name)
        assert hashlib.sha256(original).hexdigest() == prior_digest
        return validate_capacity()
    if name == 'execution/tablet_feature_inventory_v894.py':
        from execution.photo_rotation_successor_20261211 import BASE, PATHS, regular, reviewed_rotation_paths
        source = 'ba5f53c49c20378923b7d48af1380f31930af6c3'
        assert regular(source, name) == regular(BASE, name)
        assert hashlib.sha256(regular(source, name)).hexdigest() == prior_digest
        return reviewed_rotation_paths(PATHS, source=source) == PATHS
    if name == 'execution/tablet_image_unified_v888.py':
        from execution.photo_rotation_successor_20261211 import regular
        before = regular('ba5f53c49c20378923b7d48af1380f31930af6c3', name)
        assert hashlib.sha256(before).hexdigest() == prior_digest
        return _verify_v59_guard(name, before)
    if name == 'execution/tablet_unified_runtime_v889.py':
        # Preserve the original remote UI proof before checking the guard.
        assert prior_digest == '88ab3ecff5840077a4e0e1ca117c7f2490068a65e2c929f56df82c0e7e1343e6'
        assert validate_workspace_review_v1018('index.html')
        base = 'ff0fb88ab486e4f878159f3a91865aff3818deca'
        candidate = 'd142fc48c2dd34cf13c160fcbb7580a08e981d9c'
        def git(*a): return read_git(ROOT, *a)
        git('merge-base', '--is-ancestor', base, candidate)
        git('merge-base', '--is-ancestor', candidate, 'HEAD')
        assert git('diff', '--no-renames', '--name-only', base, candidate).decode().splitlines() == [name]
        before = git('show', base + ':' + name)
        raw = git('show', candidate + ':' + name)
        assert hashlib.sha256(before).hexdigest() == prior_digest
        assert hashlib.sha256(raw).hexdigest() == '216efa2d84d35d0e9ede35567fe7393a7ecb15e99a8363a6758f7c5d321aa289'
        assert len(raw) == 15154
        return _verify_v59_guard(name, raw)
    if name == 'execution/tablet_workspace_verify_v1017.py':
        assert prior_digest == '6c5632d8824fc742ed75b6bb7182380a03cbbc5033c79516797e67f07389482d'
        # Preserve the entire original V1018 review and its live siblings.
        assert validate_workspace_review_v1018('index.html')
        from execution.tablet_tool_recovery_successor_20261127 import validate_tablet_tool_recovery
        return validate_tablet_tool_recovery(name, prior_digest, repo=ROOT)
    assert name in EXPECTED['files']
    assert prior_digest in (None,EXPECTED['files'][name]['before_sha256'])
    p=ROOT/'.github/tablet-autonomy/workspace_review_v1018.json'
    assert p.is_file() and not p.is_symlink()
    assert json.loads(p.read_text())==EXPECTED
    def git(*a):return read_git(ROOT,*a)
    base,candidate=EXPECTED['baseline_commit'],EXPECTED['candidate_commit']
    git('merge-base','--is-ancestor',base,candidate)
    git('merge-base','--is-ancestor',candidate,'HEAD')
    assert git('diff','--no-renames','--name-only',base,candidate).decode().splitlines()==sorted(EXPECTED['files'])
    for path,pin in EXPECTED['files'].items():
        before=git('show',base+':'+path);raw=git('show',candidate+':'+path)
        assert hashlib.sha256(before).hexdigest()==pin['before_sha256']
        assert hashlib.sha256(raw).hexdigest()==pin['sha256'] and len(raw)==pin['bytes']
        current=ROOT/path
        assert current.is_file() and not current.is_symlink()
        if path=='execution/tablet_event_summary_v890.py' and read_live(current)!=raw:
            assert read_live(current)==git('show','HEAD:'+path)
            from execution.events_collection_successor_20261123 import validate_events_collection_successor
            assert validate_events_collection_successor(path,pin['sha256'])
        elif path=='execution/tablet_menu_shell_v903.py' and read_live(current)!=raw:
            from execution.event_ui_successor_20261122 import validate_event_ui_successor
            assert validate_event_ui_successor(path,prior_digest=pin['sha256'])
        elif path=='execution/tablet_menu_shell_v903.js' and read_live(current)!=raw:
            # Preserve all historical pins and the other four live siblings.
            # Only this exact menu descendant may use its independent proof.
            from execution.menu_resize_successor_20261122 import validate_menu_resize_successor_20261122
            assert validate_menu_resize_successor_20261122(path, prior_digest=pin['sha256'])
        elif path=='index.html' and read_live(current)!=raw:
            # Keep the immutable V1018 source and every live sibling pinned.
            # A later price-parser correction requires its exact descendant proof.
            from execution.tablet_feature_review_successor_20261203 import validate_feature_review
            assert validate_feature_review(path, prior_digest=pin['sha256'])
        elif path=='verify_browser_runtime.js' and read_live(current)!=raw:
            from execution.browser_ci_repair_successor_20261206 import validate_browser_ci_repair
            assert validate_browser_ci_repair(ROOT, path, raw)
        else:
            assert read_live(current)==raw==git('show','HEAD:'+path)
    for path in ('main','.github/tablet-autonomy/workspace_restore_v1017.json','.github/tablet-autonomy/deployment_repairs_successor_v1001.json'):
        assert (ROOT/path).read_bytes()==git('show',base+':'+path)
    return True
