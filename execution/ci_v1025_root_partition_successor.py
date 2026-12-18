"""Append-only proof for the V1025 measured root partition successor.

This module is bound only after an exact stage-A commit exists. It never
accepts a guessed commit, a partial path set or a mutable live file.
"""
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ".github/workflows/v1025-full-coverage-successor.yml"
PARTITION = "execution/ci_v1025_root_partition.py"
TEST = "execution/tests/test_ci_v1025_root_partition.py"
MANIFEST = "integrity_manifest.json"
PROOF = {'base': '854f5fd7c1799d38e96b308c377cd6dc5fd7925c', 'before': {'.github/workflows/v1025-full-coverage-successor.yml': {'sha256': '4cb44fc716addd30ca4a4f3116165ba41eeb90ea69905893d34eede2bdd28502', 'bytes': 9690}, 'integrity_manifest.json': {'sha256': 'adbe2d085d5a5dcc65dab0cb4f71226d8e30b5f8c11a611ccb6e7d500e55a8b1', 'bytes': 332802}}, 'after': {'.github/workflows/v1025-full-coverage-successor.yml': {'sha256': '3c4cabb8b1aa338a3a10d63b33d3b5857c1f6ee4c81fca04641be4574a178294', 'bytes': 10306}, 'execution/ci_v1025_root_partition.py': {'sha256': '06984a8596308486e5d8d4a367a6a2c5ee3f07df65027eab4daa3538cee7e1a7', 'bytes': 3452}, 'execution/tests/test_ci_v1025_root_partition.py': {'sha256': 'a655f8d8ed5fb4741397da8c2927b277d6941fb3644528824c925bea7ab94449', 'bytes': 6933}, 'integrity_manifest.json': {'sha256': 'ab94d4e497593c63547c909b8c35ff097c795bbc38319888f47fd7b090570fb4', 'bytes': 333128}}, 'candidate': '262f138a042deaa6e7dcaaaf0cbf985ea926d221'}

def require(ok, why):
    if not ok:
        raise AssertionError(why)

def pin(data):
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}

def _verify(root, proof, prior):
    root = Path(root).resolve()
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=root, timeout=30)
    require(isinstance(proof, dict), "unbound root partition proof")
    base, candidate = proof["base"], proof["candidate"]
    require(all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{40}", x) for x in (base, candidate)),
            "unbound root partition commits")
    expected_paths = {WORKFLOW, PARTITION, TEST, MANIFEST}
    require(set(proof["after"]) == expected_paths and set(proof["before"]) == {WORKFLOW, MANIFEST},
            "incorrect root proof inventory")
    head = git("rev-parse", "--verify", "HEAD").decode("ascii").strip()
    require(re.fullmatch(r"[0-9a-f]{40}", head), "unresolved HEAD")
    require(git("rev-list", "--parents", "-n", "1", candidate).decode("ascii").split() == [candidate, base],
            "wrong stage-A parent")
    git("merge-base", "--is-ancestor", candidate, head)
    changes = git("diff", "--no-renames", "--name-only", "-z", base, candidate).decode("utf-8").split("\0")
    require(changes[-1:] == [""] and len(changes) == len(expected_paths) + 1 and
            set(changes[:-1]) == expected_paths, "unexpected stage-A paths")
    old = {n: git("show", base + ":" + n) for n in proof["before"]}
    after = {n: git("show", candidate + ":" + n) for n in expected_paths}
    require(all(pin(raw) == proof["before"][n] for n, raw in old.items()), "old bytes mismatch")
    require(all(pin(raw) == proof["after"][n] for n, raw in after.items()), "stage-A bytes mismatch")
    require(prior == old[WORKFLOW], "wrong budget predecessor workflow")
    before_manifest = json.loads(old[MANIFEST])
    require(PARTITION not in before_manifest["files"] and TEST not in before_manifest["files"],
            "root module already tracked in baseline")
    require(before_manifest["files"][WORKFLOW] == pin(prior), "old workflow manifest pin mismatch")
    for name in (WORKFLOW, PARTITION, TEST):
        before_manifest["files"][name] = pin(after[name])
    require(before_manifest == json.loads(after[MANIFEST]), "non-root manifest edit")
    # No source or proof can be borrowed from another checkout or a linked file.
    manifest_path = root / MANIFEST
    for name in expected_paths:
        target = root / name
        for part in (target, *target.parents):
            require(not part.is_symlink(), "linked root partition path")
            if part == root:
                break
        for ref in (candidate, head):
            record = git("ls-tree", "-z", ref, "--", name)
            require(record.startswith(b"100644 blob ") and record.endswith(b"\t" + name.encode() + b"\0"),
                    "unexpected committed file mode")
        committed = git("show", head + ":" + name)
        require(target.is_file() and target.read_bytes() == committed, "live root partition bytes differ")
        if name != MANIFEST:
            require(committed == after[name], "unreviewed root partition descendant")
    current = json.loads(manifest_path.read_bytes())
    for name in (WORKFLOW, PARTITION, TEST):
        require(current["files"][name] == pin(after[name]), "current root partition pin mismatch")
    require(git("rev-parse", "--verify", "HEAD").decode("ascii").strip() == head, "HEAD changed during validation")
    return after[WORKFLOW]


def reviewed_root_partition_file(name, prior, *, repo):
    require(Path(repo).resolve() == ROOT, "cross-checkout root proof borrowing")
    require(name == WORKFLOW, "unreviewed root partition path")
    return _verify(ROOT, PROOF, prior)
