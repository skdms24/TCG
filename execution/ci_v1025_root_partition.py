"""Complete tracked V1025 root inventory and reviewed capacity partition.

Only exact measured inventory applies the four reviewed moves. A changed
inventory gets the complete legacy partition, with a visible remeasure signal.
This does not grant any merge or deployment approval.
"""
from collections import Counter
import hashlib
import re
import subprocess
from pathlib import Path

SHARDS = 16
INVENTORY_SHA256 = "f2be025119eac319e1d966e86d32eac48eebbe7a71ec7cbd9d61f36f2e9a16bc"
MOVES = (("test_tablet_gpt_tcg_grader_sync_v388.py", 14, 9),
         ("test_tablet_gpt_tcg_grader_sync_v391.py", 1, 12),
         ("test_tablet_gpt_tcg_grader_sync_v404.py", 14, 8),
         ("test_tablet_gpt_tcg_grader_sync_v655.py", 4, 7))
NAME = re.compile(r"test_[A-Za-z0-9_]+\.py\Z")


def _names(names):
    values = list(names)
    if (len(values) < SHARDS or len(values) > 10000 or
            any(not isinstance(n, str) or not NAME.fullmatch(n) for n in values)
            or len(set(values)) != len(values)):
        raise ValueError("invalid root inventory")
    return sorted(values)


def root_inventory(root):
    root = Path(root).resolve()
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=root, timeout=30)
    if Path(git("rev-parse", "--show-toplevel").decode("utf-8").strip()).resolve() != root:
        raise ValueError("root must be the repository top-level")
    raw = git("ls-files", "--stage", "-z", "--", "test_*.py").decode("utf-8")
    tracked = []
    for row in raw.split("\0"):
        if not row:
            continue
        info, name = row.split("\t", 1)
        if "/" in name:
            continue
        mode, _blob, stage = info.split()
        if mode not in ("100644", "100755") or stage != "0":
            raise ValueError("root test is not a tracked regular file")
        tracked.append(name)
    files = list(root.glob("test_*.py"))
    if (set(tracked) != {p.name for p in files} or
            any(not p.is_file() or p.is_symlink() for p in files)):
        raise ValueError("tracked and live root inventory differ")
    head = []
    for row in git("ls-tree", "-z", "HEAD").decode("utf-8").split("\0"):
        if not row:
            continue
        info, name = row.split("\t", 1)
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        mode, obj_type, _blob = info.split()
        if obj_type != "blob" or mode not in ("100644", "100755"):
            raise ValueError("HEAD root test not regular")
        head.append(name)
    if _names(head) != _names(tracked):
        raise ValueError("HEAD and index root inventory differ")
    return _names(tracked)


def partition_v1025_root_modules(names):
    names = _names(names)
    groups = [names[i::SHARDS] for i in range(SHARDS)]
    digest = hashlib.sha256(("\n".join(names) + "\n").encode()).hexdigest()
    mode = "LEGACY_REMEASURE"
    if digest == INVENTORY_SHA256:
        mode = "REVIEWED_MEASURED_MOVES"
        for name, source, target in MOVES:
            if name not in groups[source] or name in groups[target]:
                raise ValueError("reviewed move source mismatch")
            groups[source].remove(name)
            groups[target].append(name)
    groups = [sorted(g) for g in groups]
    if not all(groups) or Counter(n for g in groups for n in g) != Counter(names):
        raise ValueError("incomplete partition")
    return groups, mode
