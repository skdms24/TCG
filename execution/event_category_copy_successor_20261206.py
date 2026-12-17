"""Exact reviewed display-copy successor. Neither an event nor deployment receipt."""
from copy import deepcopy
from functools import lru_cache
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


def _decode_manifest(raw):
    def unique(entries):
        result = {}
        for key, value in entries:
            assert key not in result, "duplicate manifest key"
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique)


@lru_cache(maxsize=12)
def _manifest_template(raw):
    parsed = _decode_manifest(raw)
    files = parsed.get("files") if isinstance(parsed, dict) else None
    # Only flat pins can be safely copied with dict.copy. Never hand out
    # nested mutable values belonging to a cached parse.
    flat = isinstance(files, dict) and all(
        isinstance(pin, dict) and pin.keys() == {"bytes", "sha256"}
        and type(pin["bytes"]) is int and type(pin["sha256"]) is str
        for pin in files.values())
    return parsed, flat


def checked_manifest(raw):
    """Reuse only exact immutable input bytes. Live reads remain mandatory."""
    if type(raw) is not bytes or len(raw) > 524288:
        return _decode_manifest(raw)
    template, flat = _manifest_template(raw)
    if not flat:
        return deepcopy(template)
    return {key: ({name: pin.copy() for name, pin in value.items()}
                  if key == "files" else deepcopy(value))
            for key, value in template.items()}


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


@head_validation_request(share_objects=True)
@live_request
def validate_category_copy(root, name, previous):
    assert Path(root).resolve() == ROOT and name in RUNTIME_PATHS, "foreign category copy scope"
    reviewed = snapshot()
    assert previous == reviewed[name][0], "wrong category copy preimage"
    raw = current_file(MANIFEST)
    assert raw == regular("HEAD", MANIFEST)[0], "uncommitted category copy manifest"
    manifest = checked_manifest(raw)
    for changed, (_, new, pin) in reviewed.items():
        assert current_file(changed) == regular("HEAD", changed)[0] == new, changed
        assert manifest["files"][changed] == manifest_entry(pin), changed
    return reviewed[name][1:]
