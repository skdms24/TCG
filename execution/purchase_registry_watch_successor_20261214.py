"""Verify the exact reviewed purchase collector without widening registry eligibility."""
import hashlib
import json

BASE = "26f40f73801569bd5a33146897e97b2642658197"
TREE = "c2be9dbbc3364277c507c673904ccf559248955d"
PURCHASE = "update_purchase_sources.py"
TEST = "execution/tests/test_purchase_registry_watch_transition_20261214.py"
MANIFEST = "integrity_manifest.json"


def verify_watch_successor(git, pinned, previous, previous_pin, live):
    # GitHub may assign author metadata when constructing the Git object. The
    # entire functional tree, its unique direct parent, and live bytes must match.
    git("merge-base", "--is-ancestor", BASE, "HEAD")
    log = git("log", "--ancestry-path", "--format=%H %T %P", BASE + "..HEAD").decode()
    matching = [row[0] for line in log.splitlines()
                if (row := line.split())[1:] == [TREE, BASE]]
    assert len(matching) == 1, "missing or ambiguous exact purchase successor"
    commit = matching[0]
    changed = git("diff", "--no-renames", "--name-only", "-z", BASE, commit)
    assert set(changed.decode().rstrip("\0").split("\0")) == {PURCHASE, TEST, MANIFEST}
    assert pinned(BASE, PURCHASE, previous_pin) == previous
    before = json.loads(git("show", BASE + ":" + MANIFEST))
    after = json.loads(git("show", commit + ":" + MANIFEST))
    assert before["files"][PURCHASE] == {k: previous_pin[k] for k in ("sha256", "bytes")}
    assert TEST not in before["files"]
    for name in (PURCHASE, TEST):
        data = git("show", commit + ":" + name)
        pin = {"blob": git("rev-parse", commit + ":" + name).decode().strip(),
               "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        assert pinned(commit, name, pin) == data
        before["files"][name] = {k: pin[k] for k in ("sha256", "bytes")}
        if name == PURCHASE:
            reviewed, purchase_pin = data, pin
    before["generated_at"] = after["generated_at"]
    assert before == after, "unreviewed purchase manifest delta"
    assert pinned("HEAD", PURCHASE, purchase_pin) == reviewed == live
    return reviewed, purchase_pin
