"""Exact V645 follow-up for local image collection controls, not a device receipt."""
import hashlib
from pathlib import Path
import subprocess

from execution.event_category_copy_successor_20261206 import (
    ROOT, checked_manifest, current_file, git, manifest_entry, regular,
)
from execution.event_validation_reads_20261123 import live_request
from execution.git_validation_cache import head_validation_request

BASE = "1dc7e7fa68119d959b450e868a04a27cc0b6d32a"
TREE = "f53f4e373a7d83df98e1cc9836b7bbfc4cf53957"
PATHS = frozenset(("tablet_image_auto_v2.js", "execution/tests/test_restored_private_images.py"))
MANIFEST = "integrity_manifest.json"


@head_validation_request(share_objects=True)
def evidence():
    git("merge-base", "--is-ancestor", BASE, "HEAD")
    changes = git("log", "--ancestry-path", "--max-count=128",
                  "--format=%H %T %P", BASE + "..HEAD").decode().splitlines()
    [candidate] = [row.split()[0] for row in changes if row.split()[1:] == [TREE, BASE]]
    inventory = set(git("diff", "--name-only", "-z", "--no-renames", BASE,
                        candidate).decode().split("\0"))
    assert inventory == PATHS | {MANIFEST, ""}, "unexpected image-control change"
    old_manifest = checked_manifest(regular(BASE, MANIFEST)[0])
    reviewed = {}
    for name in sorted(PATHS):
        _, before = regular(BASE, name)
        assert old_manifest["files"][name] == manifest_entry(before), name
        raw, after = regular(candidate, name)
        old_manifest["files"][name] = manifest_entry(after)
        reviewed[name] = before["sha256"], raw, after
    assert old_manifest == checked_manifest(regular(candidate, MANIFEST)[0])
    # Pin the complete reviewed UI + regression tree and its single parent.
    base = "26f40f73801569bd5a33146897e97b2642658197"
    tree = "410eb5d48af8df53f151e8b2c90ac481b9fa01f4"
    git("merge-base", "--is-ancestor", candidate, base)
    history = git("log", "--ancestry-path", "--format=%H %T %P", base + "..HEAD")
    [ui] = [row.split()[0] for row in history.decode().splitlines()
            if row.split()[1:] == [tree, base]]
    changed = git("diff", "--name-only", "-z", "--no-renames", base, ui)
    assert set(changed.decode().split("\0")) == PATHS | {MANIFEST, ""}
    prior = checked_manifest(regular(base, MANIFEST)[0])
    for name in sorted(PATHS):
        original, previous, pin = reviewed[name]
        assert regular(base, name)[0] == previous
        assert prior["files"][name] == manifest_entry(pin)
        raw, after = regular(ui, name)
        prior["files"][name] = manifest_entry(after)
        reviewed[name] = original, raw, after
    prior["generated_at"] = "2026-12-13T15:00:29+00:00"
    assert prior == checked_manifest(regular(ui, MANIFEST)[0])
    return reviewed


@head_validation_request(share_objects=True)
@live_request
def validate_image_collection_controls(name, historic_digest):
    assert name in PATHS
    reviewed = evidence()
    old, _, _ = reviewed[name]
    assert historic_digest == old, "wrong V645 image-control preimage"
    live_manifest = current_file(MANIFEST)
    assert live_manifest == regular("HEAD", MANIFEST)[0], "uncommitted manifest"
    entries = checked_manifest(live_manifest)["files"]
    for path, (_, raw, pin) in reviewed.items():
        assert current_file(path) == regular("HEAD", path)[0] == raw, path
        assert hashlib.sha256(raw).hexdigest() == pin["sha256"], path
        assert entries[path] == manifest_entry(pin), path
    return True


V646_SOURCE = "5368cbfe8f4d4a2390c4168705c3e1c4e43e96ca"


@head_validation_request(share_objects=True)
@live_request
def preserve_v646_image_controls_scope(visible, source, head="HEAD", *, prior_head=None, repo=None):
    """Delegate only the exact image-control descendant of the V646 watched source."""
    if (source != V646_SOURCE or head != "HEAD" or prior_head not in (None, "HEAD")
            or (repo is not None and Path(repo).resolve() != ROOT)
            or not PATHS.intersection(visible) or len(visible) != len(set(visible))):
        return visible
    try:
        git("merge-base", "--is-ancestor", V646_SOURCE, BASE)
        watched = PATHS.intersection(visible)
        for name in sorted(watched):
            old_raw, old_pin = regular(V646_SOURCE, name)
            assert regular(BASE, name)[0] == old_raw, "earlier image-control change"
            assert validate_image_collection_controls(name, old_pin["sha256"])
        return [name for name in visible if name not in watched]
    except (AssertionError, OSError, ValueError, KeyError, subprocess.SubprocessError):
        return visible  # Missing or changed evidence continues to block release.
