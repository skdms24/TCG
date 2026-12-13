"""Exact descendant of the tablet cross-review candidate; no release approval."""

from execution.git_validation_cache import head_validation_request
from execution import feature_fix_successor_20261205 as prior

BASE = "74991d30d9b1d1abe07d8b9dcfdd7be738bc5589"
TREE = "e98ebbdd329d20b3c0f6894ac6628bd6943df153"
PATHS = frozenset({
    "box_knowledge_stats.js",
    "execution/tablet_event_filters_20261122.py",
    "execution/tablet_image_training.py",
    "execution/tests/test_tablet_event_filters_20261122.py",
    "execution/tests/test_tablet_image_training.py",
    "execution/tests/test_video_economics_v997.py",
    "execution/tests/test_video_market_krw_v997.py",
    "index.html",
    "test_box_hot_observation_v537.py",
})


@head_validation_request(share_objects=True)
def exact_audit_pins():
    """Find the single reviewed tree with the exact parent on the current ancestry."""
    git = prior._git
    manifest_path = prior.MANIFEST
    git("merge-base", "--is-ancestor", BASE, "HEAD")
    history = git("log", "--ancestry-path", "--max-count=256",
                  "--format=%H %T %P", BASE + "..HEAD").decode().splitlines()
    matches = [row.split()[0] for row in history if row.split()[1:] == [TREE, BASE]]
    assert len(matches) == 1, "missing or ambiguous reviewed tablet audit tree"
    candidate = matches[0]
    assert git("rev-list", "--parents", "-n1", candidate).decode().split() == [candidate, BASE]
    changed = set(git("diff", "--name-only", "-z", "--no-renames", BASE, candidate).decode().split("\0"))
    assert changed == PATHS | {manifest_path, ""}, "unexpected tablet audit inventory"
    manifest = prior._manifest(prior._regular(BASE, manifest_path))
    expected = {}
    for name in sorted(PATHS):
        before = prior._regular(BASE, name)
        assert manifest["files"][name] == prior._digest(before), name
        raw = prior._regular(candidate, name)
        manifest["files"][name] = prior._digest(raw)
        expected[name] = before, raw, manifest["files"][name]
    assert manifest == prior._manifest(prior._regular(candidate, manifest_path)), "unexpected audit manifest delta"
    from execution.csp_validation_cache import assert_csp_bytes
    assert assert_csp_bytes(expected["index.html"][1])
    return expected


def validate_audit_descendant(name, old_raw):
    """Require correct historic bytes, present committed file, and exact live manifest pin."""
    assert name in PATHS, "unreviewed audit path"
    before, raw, pin = exact_audit_pins()[name]
    assert old_raw == before, "wrong audit preimage"
    assert prior._live(name) == prior._regular("HEAD", name) == raw, f"unreviewed audit bytes: {name}"
    manifest = prior._live(prior.MANIFEST)
    assert manifest == prior._regular("HEAD", prior.MANIFEST), "uncommitted audit manifest"
    assert prior._manifest(manifest)["files"][name] == pin, "unreviewed audit manifest pin"
    return True
