"""Attest the exact photo-diagnostic descendant, never device or release approval."""
import hashlib
import json
import re
from pathlib import Path

from execution.event_validation_reads_20261123 import live_request, read_live
from execution.git_validation_cache import head_validation_request
from execution.successor_git_reads_20261122 import read

ROOT = Path(__file__).resolve().parents[1]
BASE = "88686fb62727f6d52314712ff443a217801d724f"
TREE = "49239defc1be9f43f9c92d7b5d4bf44332d23317"
BRIDGE = "execution/tablet_catalog_bridge.py"
REGRESSION = "execution/tests/test_tablet_catalog_bridge.py"
MANIFEST = "integrity_manifest.json"
PATHS = frozenset((BRIDGE, REGRESSION))


def git(*args):
    return read(ROOT, "--no-replace-objects", *args)


def regular(ref, path):
    assert re.fullmatch(rb"100644 blob [0-9a-f]{40}\t" + re.escape(path.encode()) + rb"\x00",
                        git("ls-tree", "-z", ref, "--", path)), path
    return git("show", ref + ":" + path)


def live(name):
    target = ROOT / name
    for part in (target, *target.parents):
        assert not part.is_symlink(), name
        if part == ROOT:
            break
    assert target.is_file(), name
    return read_live(target)


def pin(raw):
    return {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def manifest(raw):
    def unique(rows):
        result = {}
        for key, value in rows:
            assert key not in result, "duplicate diagnostic manifest key"
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique)


@head_validation_request(share_objects=True)
def _exact_pins():
    git("merge-base", "--is-ancestor", BASE, "HEAD")
    rows = git("log", "--ancestry-path", "--max-count=256", "--format=%H %T %P",
               BASE + "..HEAD").decode().splitlines()
    matches = [row.split()[0] for row in rows if row.split()[1:] == [TREE, BASE]]
    assert len(matches) == 1, "missing or ambiguous photo diagnostic candidate"
    candidate = matches[0]
    assert git("rev-list", "--parents", "-n1", candidate).decode().split() == [candidate, BASE]
    assert set(git("diff", "--no-renames", "--name-only", "-z", BASE, candidate)
               .decode().split("\0")) == PATHS | {MANIFEST, ""}, "diagnostic inventory changed"
    expected = manifest(regular(BASE, MANIFEST))
    pins = {}
    for path in sorted(PATHS):
        before = regular(BASE, path)
        assert expected["files"][path] == pin(before)
        raw = regular(candidate, path)
        pins[path] = before, raw
        expected["files"][path] = pin(raw)
    assert manifest(regular(candidate, MANIFEST)) == expected, "diagnostic manifest delta changed"
    return pins


@head_validation_request(share_objects=True)
@live_request
def validate_photo_link_outcomes(name, prior_digest, *, repo):
    assert Path(repo).resolve() == ROOT, "cannot borrow another checkout's photo evidence"
    assert name in PATHS, "unreviewed photo diagnostic path"
    pins = _exact_pins()
    assert pin(pins[name][0])["sha256"] == prior_digest, "wrong photo diagnostic predecessor"
    raw_manifest = live(MANIFEST)
    assert raw_manifest == regular("HEAD", MANIFEST), "uncommitted photo diagnostic manifest"
    current = manifest(raw_manifest)["files"]
    for path, (_, raw) in pins.items():
        assert live(path) == regular("HEAD", path) == raw, f"unreviewed photo diagnostics: {path}"
        assert current[path] == pin(raw), f"wrong photo diagnostic manifest pin: {path}"
    return True


def reviewed_photo_link_outcome_paths(paths, *, source, head="HEAD", repo=ROOT):
    """Cover only a requested exact path whose source preimage matches the baseline."""
    paths = list(paths)
    if head != "HEAD" or len(paths) != len(set(paths)) or Path(repo).resolve() != ROOT:
        return set()
    from execution.photo_rotation_successor_20261211 import reviewed_rotation_paths
    rotation = reviewed_rotation_paths(paths, source=source)
    matching = set(paths) & PATHS
    if not matching:
        return rotation
    assert re.fullmatch("[0-9a-f]{40}", source), "invalid photo diagnostic source"
    git("merge-base", "--is-ancestor", source, BASE)
    eligible = {name for name in matching
                if not git("diff", "--no-renames", "--name-only", "-z", source, BASE, "--", name)}
    for name in sorted(eligible):
        assert validate_photo_link_outcomes(name, pin(regular(source, name))["sha256"], repo=repo)
    return eligible | rotation

def reviewed_photo_paths(paths, *, source, head="HEAD", repo=ROOT):
    """Keep old snapshots and later diagnostics independently pinned."""
    from execution.photo_snapshot_successor_20261206 import (
        PHOTO, SYNC_SOURCES, V997_PHOTO, validate_photo_snapshot,
    )
    paths = list(paths)
    if head != "HEAD" or len(paths) != len(set(paths)) or Path(repo).resolve() != ROOT:
        return set()
    result = reviewed_photo_link_outcome_paths(paths, source=source, head=head, repo=repo)
    if PHOTO in paths and (source == V997_PHOTO or source in SYNC_SOURCES):
        assert validate_photo_snapshot(source=source)
        result.add(PHOTO)
    return result
