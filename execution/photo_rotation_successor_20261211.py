"""Prove the exact photo rotation source for the exact historical sync callers, not a release."""
import subprocess

from execution.event_validation_reads_20261123 import live_request
from execution.git_validation_cache import head_validation_request
from execution.photo_link_outcomes_successor_20261206 import (
    MANIFEST, git, live, manifest, pin, regular,
)

BASE = "020998d702cff460785c811aede3894fc39e4c03"
CANDIDATE = "bdca7337cf39dc1acfc7241dc1a597234aa8a618"
TREE = "8a27d9623f92a17b41c8275b360abebc42730072"
SOURCES = frozenset((
    "627e4727eae2b69ee4a96e3671928282eaffe849",  # V655
    "3345fb845217d2d331b4feb80180c6a1ac9dfc12",  # V656
    "4a1baf4fc3b52b1a81829b02070a58452854b33e",  # V657
    "6c78831bbb6e188717f86ef90243a836d2e0b67a",  # V880
    "6cd8c3da3d17bc8983b0467441380acd00ce0eb4",  # V1014
    "8990c3ecb0e7c42f38a2ce1fcbfa94fd9ae6dc63",  # V658
    "ba5f53c49c20378923b7d48af1380f31930af6c3",  # V1017
    "e5e898f8dd6e93fea5c4042e9ca2c763ab5d0421",  # V654
    "ebe077c18aee08b8466f4cd7f2b41216f3b3d813",  # V1034
    "cbf53671310d0181e2aa35667fe9d51ff2d33781",  # V1035
    "d31254c5ee1f82dcd14727bb94a6b1b53074ac00",  # V1036
    "f52be0e193c161f6e9d8fa44da27a23b85eff8b0",  # V1037
    "0389a135840e8ecb168716e11d81554f03a12d66",  # V1039
    "9b9d89e3e6fc108d8cdbb7dde8b8d52c19fa0f1d",  # V884
    "742751dce03c711f7a4ca7a882d2fec69fb3ac55",  # V883
    "6bdfd15d5f71ad3dfe7c13f77936c7d78f866312",  # V995
    "411e410a35786a565501515886b32c66401af902",  # V997
    "2d8039a46a92784ea1286ff22711836b0121746e",  # V999
    "e5875ab638db531dbc805fa2967c236840afdfe9",  # V1001
    "ba88782137041467190f252412c1a19858cadc66",  # V1003
    "3aacfbeef3436837ac47b80f9785cd3898e3d67d",  # V1021
))
PATHS = frozenset((
    "execution/tablet_image_collection_policy.py",
    "execution/tests/test_image_metadata_enrichment.py",
    "tablet_image_auto_v2.py",
))
COHORT = PATHS | {
    "execution/tablet_feature_inventory_v894.py",
    "execution/tests/test_tablet_feature_inventory_v894.py",
}
CAPACITY_BASE = "a860ebc3e46ce3a42826a0c63f113e1dbe9869f7"
CAPACITY = "feb19bb3168798bdc4773122fcdf6f6501f88c1d"
LIBRARY = "tablet_image_library_v1.py"
COLLECTOR = "tablet_image_auto_v2.py"
EXPANDED_BASE = "d7e7ea5abd162d2640ea3c6ab017067f04f74317"
EXPANDED = "2c0efa78199393fd8a1dfde0b0505ee5fcff3911"
EXPANDED_FILES = {
    "execution/tablet_card_facts_v904.py",
    "execution/tablet_card_view_v904.py",
    "execution/tablet_collection_report_v899.py",
    "execution/tablet_entity_store_v892.py",
    "execution/tablet_image_reciprocity_v887.py",
    "execution/tests/test_tablet_card_facts_v904.py",
    "execution/tests/test_tablet_unified_runtime_v889.py",
    "tablet_image_library_v1.py",
}
CAPACITY_FILES = {COLLECTOR, LIBRARY, "execution/tests/test_tablet_unified_runtime_v889.py"}


@head_validation_request(share_objects=True)
@live_request
def validate_capacity():
    git("merge-base", "--is-ancestor", CANDIDATE, CAPACITY_BASE)
    git("merge-base", "--is-ancestor", CAPACITY, "HEAD")
    assert git("rev-list", "--parents", "-n1", CAPACITY).decode().split() == [CAPACITY, CAPACITY_BASE]
    assert regular(CAPACITY_BASE, COLLECTOR) == regular(CANDIDATE, COLLECTOR)
    changed = git("diff", "--no-renames", "--name-only", "-z", CAPACITY_BASE, CAPACITY)
    assert set(changed.decode().rstrip("\0").split("\0")) == CAPACITY_FILES | {MANIFEST}
    expected = manifest(regular(CAPACITY_BASE, MANIFEST))
    current = live(MANIFEST)
    assert current == regular("HEAD", MANIFEST)
    entries = manifest(current)["files"]
    for path in sorted(CAPACITY_FILES):
        assert expected["files"][path] == pin(regular(CAPACITY_BASE, path))
        after = regular(CAPACITY, path)
        expected["files"][path] = pin(after)
        assert regular(EXPANDED_BASE, path) == after, path
    assert manifest(regular(CAPACITY, MANIFEST)) == expected
    assert git("rev-list", "--parents", "-n1", EXPANDED).decode().split() == [EXPANDED, EXPANDED_BASE]
    git("merge-base", "--is-ancestor", EXPANDED, "HEAD")
    delta = git("diff", "--no-renames", "--name-only", "-z", EXPANDED_BASE, EXPANDED)
    assert set(delta.decode().rstrip("\0").split("\0")) == EXPANDED_FILES | {MANIFEST}
    expanded = manifest(regular(EXPANDED_BASE, MANIFEST))
    for path in sorted(EXPANDED_FILES | CAPACITY_FILES):
        assert expanded["files"][path] == pin(regular(EXPANDED_BASE, path))
        after = regular(EXPANDED, path)
        assert regular("HEAD", path) == live(path) == after, path
        expanded["files"][path] = pin(after)
        assert entries[path] == pin(after), path
    assert manifest(regular(EXPANDED, MANIFEST)) == expanded
    return True


@head_validation_request(share_objects=True)
@live_request
def reviewed_rotation_paths(paths, *, source):
    """Return only requested paths at exact reviewed bytes."""
    if SUPERVISOR in paths and source in SOURCES and source not in BEFORE_SUPERVISOR:
        validate_diagnostics(source)
        return {SUPERVISOR} | reviewed_rotation_paths(set(paths)-{SUPERVISOR}, source=source)
    wanted = set(paths) & (PATHS | {LIBRARY})
    if source not in SOURCES or not wanted:
        return set()
    try:
        git("merge-base", "--is-ancestor", source, BASE)
        git("merge-base", "--is-ancestor", CANDIDATE, "HEAD")
    except subprocess.CalledProcessError as exc:
        raise AssertionError("missing reviewed photo rotation lineage") from exc
    assert git("rev-list", "--parents", "-n1", CANDIDATE).decode().split() == [CANDIDATE, BASE]
    assert git("rev-parse", CANDIDATE + "^{tree}").decode().strip() == TREE
    changed = set(git("diff", "--no-renames", "--name-only", "-z", BASE, CANDIDATE)
                  .decode().rstrip("\0").split("\0"))
    assert changed == COHORT | {MANIFEST}, "unreviewed photo rotation inventory"
    expected = manifest(regular(BASE, MANIFEST))
    current_manifest = live(MANIFEST)
    assert current_manifest == regular("HEAD", MANIFEST), "uncommitted rotation manifest"
    current = manifest(current_manifest)["files"]
    assert validate_capacity()
    if LIBRARY in wanted:
        assert regular(source, LIBRARY) == regular(CAPACITY_BASE, LIBRARY)
    for path in sorted(COHORT):
        before = regular(BASE, path)
        if path in PATHS:
            assert regular(source, path) == before, f"unreviewed rotation preimage: {path}"
        assert expected["files"][path] == pin(before)
        after = regular(CANDIDATE, path)
        expected["files"][path] = pin(after)
        if path == COLLECTOR:
            after = regular(CAPACITY, path)
        if path == "execution/tablet_image_collection_policy.py":
            after = guarded_image_source(path, after)
        assert regular("HEAD", path) == live(path) == after, f"unreviewed rotation bytes: {path}"
        assert current[path] == pin(after), f"unreviewed rotation manifest: {path}"
    assert manifest(regular(CANDIDATE, MANIFEST)) == expected, "unreviewed rotation manifest delta"
    return wanted


SUPERVISOR = 'execution/tablet_local_automation.py'
DIAGNOSTICS = {SUPERVISOR, 'execution/tablet_diagnostic_summary.py',
               'execution/tests/test_tablet_diagnostic_summary.py'}
BEFORE_SUPERVISOR = frozenset((
    'e5e898f8dd6e93fea5c4042e9ca2c763ab5d0421',
    '627e4727eae2b69ee4a96e3671928282eaffe849',
    '3345fb845217d2d331b4feb80180c6a1ac9dfc12',
))


def _diagnostic_cutover(candidate, name, original):
    """Bind only the reviewed repository migration, preserving the original proof."""
    parent = '854f5fd7c1799d38e96b308c377cd6dc5fd7925c'
    revision = 'f94ca5a24cecf2127d78f0ca934b3435261faea7'
    tree = '2d974cfa128ee0ce37ce3a1890464be3deee628f'
    assert name == 'execution/tablet_diagnostic_summary.py'
    git('merge-base', '--is-ancestor', candidate, parent)
    git('merge-base', '--is-ancestor', revision, 'HEAD')
    assert git('rev-list', '--parents', '-n1', revision).decode().split() == [revision, parent]
    assert git('rev-parse', revision + '^{tree}').decode().strip() == tree
    assert regular(parent, name) == original
    assert manifest(regular(parent, MANIFEST))['files'][name] == pin(original)
    updated = regular(revision, name)
    assert pin(updated) == {'bytes': 6890, 'sha256': 'bfa408a12a39d66f334ca1c1e13237dd72eeea145ab0b2c9949e2dc6ce952ddd'}
    assert manifest(regular(revision, MANIFEST))['files'][name] == pin(updated)
    # Preserve the migration and bind the environment guard to its exact V64 input.
    baseline = "22cba3767b66590a63c2e8288fc8035bcf133989"
    git("merge-base", "--is-ancestor", revision, baseline)
    git("merge-base", "--is-ancestor", baseline, "HEAD")
    assert regular(baseline, name) == updated
    assert manifest(regular(baseline, MANIFEST))["files"][name] == pin(updated)
    guarded = regular("HEAD", name)
    assert pin(guarded) == {
        "bytes": 7418,
        "sha256": "9d99e55fe098e7304a1f4588ef8c4ae62727682b3952d2f2f718a35b8a495246",
    }
    return guarded


@head_validation_request(share_objects=True)
@live_request
def validate_diagnostics(source):
    base = '3e04c27c6f2865d0548474b38055470d3ebf71ee'
    candidate = 'cd2c9a0399957839953eb1c4c8580af9014206c8'
    assert source in SOURCES and source not in BEFORE_SUPERVISOR
    git('merge-base','--is-ancestor',source,base)
    git('merge-base','--is-ancestor',candidate,'HEAD')
    assert git('rev-list','--parents','-n1',candidate).decode().split() == [candidate,base]
    assert regular(source,SUPERVISOR) == regular(base,SUPERVISOR)
    paths = git('diff','--no-renames','--name-only','-z',base,candidate)
    assert set(paths.decode().rstrip(chr(0)).split(chr(0))) == DIAGNOSTICS | {MANIFEST}
    expected = manifest(regular(base,MANIFEST))
    assert expected['files'][SUPERVISOR] == pin(regular(base,SUPERVISOR))
    current = live(MANIFEST)
    assert regular('HEAD',MANIFEST) == current
    entries = manifest(current)['files']
    for name in DIAGNOSTICS:
        data = regular(candidate,name)
        expected['files'][name] = pin(data)
        if name == 'execution/tablet_diagnostic_summary.py':
            data = _diagnostic_cutover(candidate, name, data)
        assert regular('HEAD',name) == live(name) == data, name
        assert entries[name] == pin(data)
    assert expected == manifest(regular(candidate,MANIFEST))
    return True


PILLOW_BASE = "c1276be505afaf6982443cbddda7424a9315280b"
PILLOW_INSERT = b"import safe_runtime  # noqa: F401  # Block Pillow ImageMath on standalone imports.\n\n"
PILLOW_OC = ("ocr_accuracy_boost_v147.py", "ocr_multistage_regions_v16.py")


def guarded_image_source(path, before):
    """Only the literal guard insertion on the exact V56 source is reviewed."""
    anchors = {
        "execution/tablet_image_collection_policy.py": b"PERIOD_SECONDS=",
        **dict.fromkeys(PILLOW_OC, b"from PIL import"),
    }
    anchor = anchors[path]
    git("merge-base", "--is-ancestor", PILLOW_BASE, "HEAD")
    assert regular(PILLOW_BASE, path) == before and before.count(anchor) == 1
    guard = regular(PILLOW_BASE, "safe_runtime.py")
    assert regular("HEAD", "safe_runtime.py") == live("safe_runtime.py") == guard
    after = before.replace(anchor, PILLOW_INSERT + anchor, 1)
    assert regular("HEAD", path) == live(path) == after, path
    assert manifest(live(MANIFEST))["files"][path] == pin(after)
    return after
