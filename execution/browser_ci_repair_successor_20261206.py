"""Evidence for the exact CI harness repair; never a production or release receipt."""
from pathlib import Path

from execution.event_validation_reads_20261123 import live_request
from execution.git_validation_cache import head_validation_request
from execution.event_category_copy_successor_20261206 import (
    current_file, git, regular, checked_manifest, manifest_entry,
)

ROOT = Path(__file__).resolve().parents[1]
MAIN_BASE = "ff0fb88ab486e4f878159f3a91865aff3818deca"
MERGE_TREE = "82c3fe2bb4f4c94930d45f4b5a5eb6ee7ea1dc8f"
REPAIR_TREE = "d6cecf1d791dd6c441713bac11a74f6f8918701d"
DRAFT_HEADS = (
    "7972b6c278c28af74224d4d3116e2c10ed20b686",
    "d6c3eb0d02319eab5e612d7716d5b4aeee3e4150",
    "1e1db3a50e6bb4cd5de08490bfb0f425147e8646",
)
BROWSER = "verify_browser_runtime.js"
FX_TEST = "test_edition_fx_failclosed_v328.py"
MANIFEST = "integrity_manifest.json"
REPAIR_PATHS = {BROWSER, FX_TEST, "execution/tests/test_tablet_sync_successor_v1039.py",
                "sync_v376_successor_test_support.py"}


@head_validation_request(share_objects=True)
def history():
    rows = [line.split() for line in git("log", "--ancestry-path", "--max-count=200",
                         "--format=%H %T %P", MAIN_BASE + "..HEAD").decode().splitlines()]
    [parent] = [row[0] for row in rows if len(row) == 4 and row[1] == MERGE_TREE]
    for head in DRAFT_HEADS:
        git("merge-base", "--is-ancestor", head, parent)
    [candidate] = [row[0] for row in rows if row[1:] == [REPAIR_TREE, parent]]
    inventory = set(git("diff", "--name-only", "-z", "--no-renames", parent, candidate).decode().split("\0"))
    assert inventory == REPAIR_PATHS | {MANIFEST, ""}, "unexpected browser CI repair paths"
    manifest = checked_manifest(regular(parent, MANIFEST)[0])
    for path in sorted(REPAIR_PATHS):
        before = regular(parent, path)[1]
        assert manifest["files"][path] == manifest_entry(before), path
        manifest["files"][path] = manifest_entry(regular(candidate, path)[1])
    assert manifest == checked_manifest(regular(candidate, MANIFEST)[0]), "unexpected browser CI manifest delta"
    return parent, candidate, rows


@head_validation_request(share_objects=True)
@live_request
def validate_browser_ci_repair(repo, path, previous):
    assert Path(repo).resolve() == ROOT and path == BROWSER, "unreviewed verifier scope"
    parent, candidate, _ = history()
    assert regular(parent, BROWSER)[0] == previous, "wrong verifier preimage"
    manifest = current_file(MANIFEST)
    assert manifest == regular("HEAD", MANIFEST)[0]
    entries = checked_manifest(manifest)["files"]
    for name in (BROWSER, FX_TEST):
        raw, pin = regular(candidate, name)
        assert current_file(name) == regular("HEAD", name)[0] == raw, name
        assert entries[name] == manifest_entry(pin), name
    return True
