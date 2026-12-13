"""Exact source successor for the reviewed tablet event, BOX and grade fixes."""
import hashlib
import json
from pathlib import Path
import re

from execution.event_validation_reads_20261123 import read_live
from execution.git_validation_cache import head_validation_request
from execution.successor_git_reads_20261122 import read

ROOT = Path(__file__).resolve().parents[1]
BASE = "ff0fb88ab486e4f878159f3a91865aff3818deca"
CANDIDATE = "c82486b9685dea9bea8461486ade030fd3724f50"
MANIFEST = "integrity_manifest.json"
PATHS = frozenset({
    "box_knowledge_stats.js",
    "execution/tablet_event_filters_20261122.py",
    "execution/tablet_image_training.py",
    "execution/tests/test_box_country_navigation.py",
    "execution/tests/test_box_game_evidence_20261205.py",
    "execution/tests/test_tablet_event_region_group.py",
    "execution/tests/test_tablet_image_training.py",
    "test_box_market_date_exact_v540.py",
    "test_box_market_freshness_v535.py",
})
_NEW = frozenset({
    "execution/tests/test_box_game_evidence_20261205.py",
    "execution/tests/test_tablet_event_region_group.py",
})


def _git(*args):
    return read(ROOT, "--no-replace-objects", *args)


def _digest(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def _regular(ref, name):
    entry = _git("ls-tree", "-z", ref, "--", name)
    assert re.fullmatch(rb"100644 blob [a-f0-9]{40}\t" + re.escape(name.encode()) + rb"\x00", entry), name
    return _git("show", ref + ":" + name)


def _live(name):
    path = ROOT / name
    for part in (path, *path.parents):
        assert not part.is_symlink(), f"linked review path: {name}"
        if part == ROOT:
            break
    assert path.is_file(), name
    return read_live(path)


def _unique(rows):
    out = {}
    for key, value in rows:
        assert key not in out, f"duplicate manifest key: {key}"
        out[key] = value
    return out


def _manifest(raw):
    return json.loads(raw, object_pairs_hook=_unique)


def _exact_candidate():
    assert _git("rev-list", "--parents", "-n1", CANDIDATE).decode().split() == [CANDIDATE, BASE]
    _git("merge-base", "--is-ancestor", CANDIDATE, "HEAD")
    changed = set(_git("diff", "--name-only", "-z", "--no-renames", BASE, CANDIDATE).decode().split("\0"))
    assert changed == PATHS | {MANIFEST, ""}, "unexpected feature candidate inventory"
    manifest = _manifest(_regular(BASE, MANIFEST))
    candidate_manifest = _manifest(_regular(CANDIDATE, MANIFEST))
    pins = {}
    for name in sorted(PATHS):
        if name in _NEW:
            assert not _git("ls-tree", "-z", BASE, "--", name) and name not in manifest["files"]
        else:
            assert manifest["files"][name] == _digest(_regular(BASE, name)), name
        reviewed = _regular(CANDIDATE, name)
        pins[name] = (reviewed, _digest(reviewed))
        manifest["files"][name] = pins[name][1]
    assert manifest == candidate_manifest, "unexpected feature manifest delta"
    return pins


@head_validation_request(share_objects=True)
def reviewed_fix_paths(paths, *, source, reader=None, current="HEAD"):
    """Return only attested paths whose originating old bytes match the preimage.

    Caller-owned readers are intentionally not used: this proof always checks
    the same immutable repository and the current, uncached worktree bytes.
    """
    if current != "HEAD":
        return []
    paths = set(paths) & PATHS
    if not paths:
        return []
    assert re.fullmatch(r"[0-9a-f]{40}", source), "invalid predecessor"
    _git("merge-base", "--is-ancestor", source, BASE)
    pins = _exact_candidate()
    manifest = _live(MANIFEST)
    assert manifest == _regular("HEAD", MANIFEST), "uncommitted feature manifest"
    current_pins = _manifest(manifest)["files"]
    accepted = []
    for name in sorted(paths):
        if name in _NEW:
            if _git("ls-tree", "-z", source, "--", name):
                continue
        elif _regular(source, name) != _regular(BASE, name):
            continue
        raw, pin = pins[name]
        if name in {"box_knowledge_stats.js", "execution/tablet_event_filters_20261122.py",
                    "execution/tablet_image_training.py", "execution/tests/test_tablet_image_training.py"} and current_pins.get(name) != pin:
            from execution.tablet_audit_successor_20261206 import validate_audit_descendant
            assert validate_audit_descendant(name, raw)
        else:
            assert _live(name) == _regular("HEAD", name) == raw, f"unreviewed feature bytes: {name}"
            assert current_pins.get(name) == pin, f"unreviewed feature manifest pin: {name}"
        accepted.append(name)
    return accepted
