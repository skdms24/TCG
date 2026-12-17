"""Exact reviewed display-copy successor. Neither an event nor deployment receipt."""
import hashlib
import json
from pathlib import Path
import re

from execution.event_validation_reads_20261123 import live_request, read_live
from execution.git_validation_cache import head_validation_request
from execution.successor_git_reads_20261122 import read

ROOT = Path(__file__).resolve().parents[1]
BASE = "747592c132e8327ee3d65a35b6f123c39ba5003c"
TREE = "645dd0a567d8327f194af2f75d98bbd117301cb6"
MANIFEST = "integrity_manifest.json"
ADDED_TEST = "execution/tests/test_event_category_copy_20261206.py"
PATHS = {"update_promo_events.py", "execution/tablet_event_summary_v890.py",
         "execution/tests/test_tablet_event_summary_v890.py", ADDED_TEST}
RUNTIME_PATHS = {"update_promo_events.py", "execution/tablet_event_summary_v890.py"}


def git(*args):
    return read(ROOT, "--no-replace-objects", *args)


def regular(ref, name):
    row = git("ls-tree", "-z", ref, "--", name)
    match = re.fullmatch(rb"100644 blob ([0-9a-f]{40})\t" + re.escape(name.encode()) + b"\x00", row)
    assert match, name
    raw = git("show", ref + ":" + name)
    return raw, dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), blob=match[1].decode())


def manifest_entry(pin):
    return {key: pin[key] for key in ("bytes", "sha256")}


def checked_manifest(raw):
    def unique(entries):
        result = {}
        for key, value in entries:
            assert key not in result, "duplicate manifest key"
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique)


def current_file(name):
    path = ROOT / name
    for part in (path, *path.parents):
        assert not part.is_symlink(), name
        if part == ROOT:
            break
    assert path.is_file(), name
    return read_live(path)


@head_validation_request(share_objects=True)
def snapshot():
    git("merge-base", "--is-ancestor", BASE, "HEAD")
    rows = [row.split() for row in git("log", "--ancestry-path", "--max-count=128",
            "--format=%H %T %P", BASE + "..HEAD").decode().splitlines()]
    matches = [row[0] for row in rows if row[1:] == [TREE, BASE]]
    assert len(matches) == 1, "missing exact event category copy tree"
    candidate = matches[0]
    assert git("rev-list", "--parents", "-n1", candidate).decode().split() == [candidate, BASE]
    changed = set(git("diff", "--name-only", "-z", "--no-renames", BASE, candidate).decode().split("\0"))
    assert changed == PATHS | {MANIFEST, ""}, "unexpected category copy path"
    manifest = checked_manifest(regular(BASE, MANIFEST)[0])
    result = {}
    for name in sorted(PATHS):
        before = None
        if name == ADDED_TEST:
            assert name not in manifest["files"] and not git("ls-tree", "-z", BASE, "--", name)
        else:
            before, old = regular(BASE, name)
            assert manifest["files"][name] == manifest_entry(old)
        raw, pin = regular(candidate, name)
        manifest["files"][name] = manifest_entry(pin)
        result[name] = before, raw, pin
    assert manifest == checked_manifest(regular(candidate, MANIFEST)[0]), "unexpected category copy manifest delta"
    return result


# Append-only official event date evidence. Retain and check the exact
# historical category-copy tree before recognizing this one narrow successor.
METADATA_BASE = "9a9a269a6f4e97ee9b6ddf3125cbe1339325a5ce"
METADATA_COMMIT = "359867d57104bae6f4a8f1a5451162e41fb38c89"
METADATA_TREE = "9508cca14784b8719d887445ffacbde39363a211"
METADATA_SOURCE = "update_promo_events.py"
METADATA_TEST = "execution/tests/test_event_detail_metadata_date.py"


# Keep the prior proof intact; only the exact reviewed child tree may extend it.
DISCOVERY_BASE = "6229e0919d750f4a0f6b3fcedad1c7ca7115508b"
DISCOVERY_TREE = "91d29a7b4eb0bdd085d0f12fb72bd260f0fa21ad"
DISCOVERY_TESTS = {
    "execution/tests/test_korean_event_month_evidence_20261217.py",
    "execution/tests/test_promo_event_failure_attribution_20261217.py",
    "execution/tests/test_promo_scope_before_budget_20261217.py",
}


def _validate_discovery_successor(previous, live_manifest):
    git("merge-base", "--is-ancestor", METADATA_COMMIT, DISCOVERY_BASE)
    git("merge-base", "--is-ancestor", DISCOVERY_BASE, "HEAD")
    rows = [s.split() for s in git("log", "--ancestry-path", "--format=%H %T %P",
                                  DISCOVERY_BASE + "..HEAD").decode().splitlines()]
    children = [row[0] for row in rows if row[1:] == [DISCOVERY_TREE, DISCOVERY_BASE]]
    assert len(children) == 1, "missing or ambiguous reviewed event discovery tree"
    candidate = children[0]
    git("merge-base", "--is-ancestor", candidate, "HEAD")
    assert git("rev-list", "--parents", "-n1", candidate).decode().split() == [candidate, DISCOVERY_BASE]
    assert git("rev-parse", candidate + "^{tree}").decode().strip() == DISCOVERY_TREE
    changed = git("diff", "--name-only", "-z", "--no-renames",
                  DISCOVERY_BASE, candidate).decode().split("\0")
    assert set(changed) == DISCOVERY_TESTS | {METADATA_SOURCE, MANIFEST, ""}
    before = checked_manifest(regular(DISCOVERY_BASE, MANIFEST)[0])
    raw, original = regular(DISCOVERY_BASE, METADATA_SOURCE)
    assert raw == previous and before["files"][METADATA_SOURCE] == manifest_entry(original)
    accepted = {}
    for path in sorted(DISCOVERY_TESTS | {METADATA_SOURCE}):
        if path in DISCOVERY_TESTS:
            assert path not in before["files"] and not git("ls-tree", "-z", DISCOVERY_BASE, "--", path)
        raw, pin = regular(candidate, path)
        assert raw == current_file(path) == regular("HEAD", path)[0], path
        before["files"][path] = manifest_entry(pin)
        assert live_manifest["files"][path] == before["files"][path], path
        accepted[path] = raw, pin
    assert before == checked_manifest(regular(candidate, MANIFEST)[0]), "unexpected event discovery manifest delta"
    return accepted[METADATA_SOURCE]


@head_validation_request(share_objects=True)
@live_request
def _validate_metadata_successor(previous, live_manifest):
    git("merge-base", "--is-ancestor", METADATA_BASE, "HEAD")
    git("merge-base", "--is-ancestor", METADATA_COMMIT, "HEAD")
    assert git("rev-list", "--parents", "-n1", METADATA_COMMIT).decode().split() == [
        METADATA_COMMIT, METADATA_BASE]
    assert git("rev-parse", METADATA_COMMIT + "^{tree}").decode().strip() == METADATA_TREE
    changed = git("diff", "--name-only", "-z", "--no-renames",
                  METADATA_BASE, METADATA_COMMIT).decode().split("\0")
    assert set(changed) == {METADATA_SOURCE, METADATA_TEST, MANIFEST, ""}
    raw, old = regular(METADATA_BASE, METADATA_SOURCE)
    assert raw == previous, "wrong event metadata preimage"
    before = checked_manifest(regular(METADATA_BASE, MANIFEST)[0])
    assert before["files"][METADATA_SOURCE] == manifest_entry(old)
    assert METADATA_TEST not in before["files"]
    assert not git("ls-tree", "-z", METADATA_BASE, "--", METADATA_TEST)
    accepted = {}
    for path in (METADATA_SOURCE, METADATA_TEST):
        raw, pin = regular(METADATA_COMMIT, path)
        before["files"][path] = manifest_entry(pin)
        live = current_file(path)
        if path != METADATA_SOURCE or live == raw:
            assert live == raw == regular("HEAD", path)[0], path
            assert live_manifest["files"][path] == before["files"][path], path
        accepted[path] = raw, pin
    assert before == checked_manifest(regular(METADATA_COMMIT, MANIFEST)[0])
    metadata = accepted[METADATA_SOURCE]
    if current_file(METADATA_SOURCE) != metadata[0]:
        return _validate_discovery_successor(metadata[0], live_manifest)
    return metadata


@head_validation_request(share_objects=True)
@live_request
def validate_category_copy(root, name, previous):
    assert Path(root).resolve() == ROOT and name in RUNTIME_PATHS, "foreign category copy scope"
    reviewed = snapshot()
    assert previous == reviewed[name][0], "wrong category copy preimage"
    raw = current_file(MANIFEST)
    assert raw == regular("HEAD", MANIFEST)[0], "uncommitted category copy manifest"
    manifest = checked_manifest(raw)
    result = reviewed[name][1:]
    for changed, (_, new, pin) in reviewed.items():
        live = current_file(changed)
        if changed == METADATA_SOURCE and live != new:
            successor = _validate_metadata_successor(new, manifest)
            if name == METADATA_SOURCE:
                result = successor
        else:
            assert live == regular("HEAD", changed)[0] == new, changed
            assert manifest["files"][changed] == manifest_entry(pin), changed
    return result
