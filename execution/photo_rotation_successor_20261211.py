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
    parent = '26f40f73801569bd5a33146897e97b2642658197'
    tree = '83d370ab8eb1811ab05a08c8d79499bfd4fdc36a'
    git('merge-base','--is-ancestor',candidate,parent)
    rows = git('log','--ancestry-path','--format=%H %T %P',parent+'..HEAD')
    [revision] = [r.split()[0] for r in rows.decode().splitlines() if r.split()[1:] == [tree,parent]]
    delta = git('diff','--name-only','-z','--no-renames',parent,revision)
    assert set(delta.decode().rstrip(chr(0)).split(chr(0))) == (DIAGNOSTICS - {SUPERVISOR}) | {MANIFEST}
    updated = manifest(regular(parent,MANIFEST))
    updated['generated_at'] = '2026-12-13T15:06:15+00:00'
    status_parent = '26c62b1476336c81079b7383e7b71156b4568eb4'
    status_tree = '526081087ed74cd67135f391e927fd9ca9a07177'
    git('merge-base','--is-ancestor',revision,status_parent)
    [status_revision] = [r.split()[0] for r in rows.decode().splitlines()
                         if r.split()[1:] == [status_tree,status_parent]]
    status_delta = git('diff','--name-only','-z','--no-renames',status_parent,status_revision)
    assert set(status_delta.decode().rstrip(chr(0)).split(chr(0))) == (DIAGNOSTICS - {SUPERVISOR}) | {MANIFEST}
    status_manifest = manifest(regular(status_parent,MANIFEST))
    status_manifest['generated_at'] = '2026-12-13T23:56:32+00:00'
    run_parent = 'df02a48b4f347ae718337f44d0a5525764ebe29d'
    run_tree = '5918a336537df3c5acab830c18b97b54acf41eb9'
    git('merge-base','--is-ancestor',status_revision,run_parent)
    [run_revision] = [r.split()[0] for r in rows.decode().splitlines()
                      if r.split()[1:] == [run_tree,run_parent]]
    run_delta = git('diff','--name-only','-z','--no-renames',run_parent,run_revision)
    assert set(run_delta.decode().rstrip(chr(0)).split(chr(0))) == (DIAGNOSTICS - {SUPERVISOR}) | {MANIFEST}
    run_manifest = manifest(regular(run_parent,MANIFEST))
    run_manifest['generated_at'] = '2026-12-14T02:03:00+00:00'
    for name in DIAGNOSTICS:
        original = regular(candidate,name)
        assert regular(parent,name) == original, name
        assert updated['files'][name] == pin(original), name
        expected['files'][name] = pin(original)
        data = regular(revision,name)
        updated['files'][name] = pin(data)
        assert regular(status_parent,name) == data
        assert status_manifest['files'][name] == pin(data)
        data = regular(status_revision,name)
        status_manifest['files'][name] = pin(data)
        assert regular(run_parent,name) == data
        assert run_manifest['files'][name] == pin(data)
        data = regular(run_revision,name)
        run_manifest['files'][name] = pin(data)
        assert regular('HEAD',name) == live(name) == data, name
        assert entries[name] == pin(data)
    assert run_manifest == manifest(regular(run_revision,MANIFEST))
    assert status_manifest == manifest(regular(status_revision,MANIFEST))
    assert updated == manifest(regular(revision,MANIFEST))
    assert expected == manifest(regular(candidate,MANIFEST))
    return True
