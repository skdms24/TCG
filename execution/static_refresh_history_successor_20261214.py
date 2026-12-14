"""Exact workflow checkout-depth successor; no change to publication permission."""
import hashlib
import json

WORKFLOW = ".github/workflows/tcg-static-data-refresh.yml"
MANIFEST = "integrity_manifest.json"
BASE = "26f40f73801569bd5a33146897e97b2642658197"
CANDIDATE = "54b6407d93271879b83c4efc0effc9b94493fadc"
TREE = "5576e5fdb40a5f86f148cad141c2e5442586be62"
OLD = b"          fetch-depth: 2\n"
NEW = b"          fetch-depth: 0\n"


def checkout_history_evidence(git, pinned, previous, previous_pin, live):
    """Only accept the one reviewed edit, under the exact ancestral tree."""
    assert git("rev-list", "--parents", "-n1", CANDIDATE).decode().split() == [CANDIDATE, BASE]
    assert git("rev-parse", CANDIDATE + "^{tree}").decode().strip() == TREE
    git("merge-base", "--is-ancestor", CANDIDATE, "HEAD")
    changed = git("diff", "--no-renames", "--name-only", "-z", BASE, CANDIDATE)
    assert set(changed.decode().rstrip("\0").split("\0")) == {WORKFLOW, MANIFEST}
    assert pinned(BASE, WORKFLOW, previous_pin) == previous
    assert previous.count(OLD) == 1 and NEW not in previous
    reviewed = previous.replace(OLD, NEW, 1)
    assert live == reviewed, "unreviewed static refresh workflow"
    info = {"bytes": len(reviewed), "sha256": hashlib.sha256(reviewed).hexdigest()}
    blob = git("rev-parse", CANDIDATE + ":" + WORKFLOW).decode().strip()
    pin = {"blob": blob, **info}
    assert pinned(CANDIDATE, WORKFLOW, pin) == reviewed == pinned("HEAD", WORKFLOW, pin)
    expected = json.loads(git("show", BASE + ":" + MANIFEST))
    target = json.loads(git("show", CANDIDATE + ":" + MANIFEST))
    assert expected["files"][WORKFLOW] == {k: previous_pin[k] for k in info}
    expected["files"][WORKFLOW] = info
    expected["generated_at"] = target["generated_at"]
    assert expected == target, "unreviewed checkout history manifest delta"
    return reviewed, pin
