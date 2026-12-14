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

    info = {"bytes": len(reviewed), "sha256": hashlib.sha256(reviewed).hexdigest()}
    blob = git("rev-parse", CANDIDATE + ":" + WORKFLOW).decode().strip()
    pin = {"blob": blob, **info}
    assert pinned(CANDIDATE, WORKFLOW, pin) == reviewed
    expected = json.loads(git("show", BASE + ":" + MANIFEST))
    target = json.loads(git("show", CANDIDATE + ":" + MANIFEST))
    assert expected["files"][WORKFLOW] == {k: previous_pin[k] for k in info}
    expected["files"][WORKFLOW] = info
    expected["generated_at"] = target["generated_at"]
    assert expected == target, "unreviewed checkout history manifest delta"
    changes = (
        ("a8ccd5546227fbe30ce1b970c5892b74c38814b1", "8e4187fde19129d368871f00ffb82bf04f2deaf9"),
        ("74b6755e2ec03199975fe94a9ce6fb5f52e79e8e", "f94075762343b8e3f2bdedf5e0063698f28cf07d"),
    )
    prior = CANDIDATE
    for parent, tree in changes:
        git("merge-base", "--is-ancestor", prior, parent)
        rows = git("log", "--ancestry-path", "--format=%H %T %P", parent + "..HEAD")
        matches = [r.split()[0] for r in rows.decode().splitlines() if r.split()[1:] == [tree, parent]]
        assert len(matches) == 1, "missing exact timeout recovery change"
        revision = matches[0]
        assert pinned(parent, WORKFLOW, pin) == reviewed
        delta = git("diff", "--no-renames", "--name-only", "-z", parent, revision)
        assert set(delta.decode().rstrip(chr(0)).split(chr(0))) == {WORKFLOW, MANIFEST}
        updated = json.loads(git("show", parent + ":" + MANIFEST))
        assert updated["files"][WORKFLOW] == info
        revised = json.loads(git("show", revision + ":" + MANIFEST))
        updated["generated_at"] = revised["generated_at"]
        updated["files"][WORKFLOW] = revised["files"][WORKFLOW]
        assert updated == revised
        blob = git("rev-parse", revision + ":" + WORKFLOW).decode().strip()
        pin = {"blob": blob, **revised["files"][WORKFLOW]}
        reviewed = pinned(revision, WORKFLOW, pin)
        info = revised["files"][WORKFLOW]
        prior = revision
    assert live == reviewed == pinned("HEAD", WORKFLOW, pin)
    return live, pin
