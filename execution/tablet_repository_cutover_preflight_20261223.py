#!/usr/bin/env python3
"""Read-only Git object/provenance review for the December repository migration.

No fetch, config/ref mutation, checkout, backup, server start, or install.
Static source pins are necessary but never sufficient for activation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

MIGRATION_BASE = "854f5fd7c1799d38e96b308c377cd6dc5fd7925c"
OLD_REPOSITORY = b"wlghks24/-tcg-grader"
NEW_REPOSITORY = b"skdms24/TCG"
NEW_CANONICAL = "https://github.com/skdms24/TCG.git"
NEW_ORIGINS = {
    "https://github.com/skdms24/TCG", NEW_CANONICAL,
    "https://github.com/skdms24/TCG/", NEW_CANONICAL + "/",
    "git@github.com:skdms24/TCG", "git@github.com:skdms24/TCG.git",
    "ssh://git@github.com/skdms24/TCG", "ssh://git@github.com/skdms24/TCG.git",
}
PIN_PATHS = (
    "TABLET_SCHEDULED_UPDATE.sh", "ANDROID_UPDATE_AND_START.sh",
    "ANDROID_RECOVER_UPDATE.sh", "VERIFY_TABLET_FINAL.sh",
    "execution/tablet_delivery_status_v1005.py",
    "execution/tablet_preserved_update.py", "tablet_runtime_probe.py",
    "tablet_runtime_qa.py", ".github/workflows/android-updater-guard.yml",
)
SHA40 = re.compile(r"[0-9a-f]{40}\Z")
MINIMUM_EXTERNAL_GATES = (
    "new_repository_protected_exact_head_required_ci_and_approval",
    "validated_new_repository_drive_package_and_isolated_generation",
    "consistent_quiesced_photo_learning_backup_and_verified_offdevice_copy",
    "authorized_transactional_origin_and_runtime_transition_and_rollback",
    "lenovo_actual_sha_health_photo_preservation_learning_and_reboot_receipt",
)


def _git(root: Path, *args: str) -> bytes:
    env = dict(os.environ)
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    return subprocess.run(["git", "-C", str(root), *args], env=env,
                          capture_output=True, timeout=30, check=True).stdout


def _text(root: Path, *args: str) -> str:
    return _git(root, *args).decode("utf-8").rstrip("\n")


def _line(root: Path, *args: str) -> str:
    value = _git(root, *args).decode("utf-8")
    return value[:-1] if value.endswith("\n") and value.count("\n") == 1 else ""


def _hash(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def inspect(root: Path, *, expected_head: str, base: str = MIGRATION_BASE) -> dict:
    # "ready" deliberately does not exist: the code reviewer cannot attest
    # external CI, backup, deployment authorization, or a physical tablet.
    out = {
        "schema": "tablet_repository_cutover_preflight_20261223",
        "candidate_source_reviewed": False, "physical_tablet_verified": False,
        "writes_performed": False, "activation_authorized": False,
        "status": "HOLD", "missing_external_gates": list(MINIMUM_EXTERNAL_GATES),
        "source_files": [],
    }
    if not all(SHA40.fullmatch(x) for x in (expected_head, base)):
        out["reason"] = "INVALID_EXACT_SHA"
        return out
    # A separate checkout must be the repository actually inspected. Git's
    # inherited per-repository overrides can redirect even a -C invocation.
    # Do not sanitize user config and silently accept an ambiguous origin.
    identity_overrides = (
        "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE", "GIT_REPLACE_REF_BASE",
        "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_NAMESPACE",
    )
    if any(key in os.environ for key in identity_overrides):
        out["reason"] = "AMBIGUOUS_GIT_REPOSITORY_CONTEXT"
        return out
    try:
        root = Path(root).resolve(strict=True)
        if _line(root, "rev-parse", "--show-toplevel") != str(root):
            out["reason"] = "NOT_CHECKOUT_ROOT"
            return out
        disk = _text(root, "rev-parse", "--verify", "HEAD")
        out["candidate_head"] = disk
        out["migration_base"] = base
        if disk != expected_head:
            out["reason"] = "EXACT_CANDIDATE_HEAD_MISMATCH"
            return out
        _git(root, "merge-base", "--is-ancestor", base, expected_head)
        # Ref comparison must come from actual Git objects, not a report or
        # hard-coded label that could confuse old/new at the same SHA.
        origin_raw = _line(root, "config", "--get-all", "remote.origin.url")
        origin_resolved = _line(root, "remote", "get-url", "--all", "origin")
        push = _line(root, "remote", "get-url", "--push", "--all", "origin")
        literal = _line(root, "ls-remote", "--get-url", NEW_CANONICAL)
        out["canonical_new_origin_local_only"] = (
            origin_raw in NEW_ORIGINS and origin_raw == origin_resolved == push and literal == NEW_CANONICAL
        )
        # Target code is reviewed from exact Git blobs, never a mutable overlay.
        matches = True
        for name in PIN_PATHS:
            old = _git(root, "show", f"{base}:{name}")
            target = _git(root, "show", f"{expected_head}:{name}")
            runtime = root / name
            if (runtime.resolve(strict=True) != runtime or not runtime.is_file()
                    or runtime.stat().st_size != len(target) or runtime.read_bytes() != target):
                matches = False
            out["source_files"].append({
                "path": name, "base_sha256": _hash(old), "candidate_sha256": _hash(target),
                "candidate_new_pin": NEW_REPOSITORY in target,
                "candidate_old_pin": OLD_REPOSITORY in target,
            })
        out["source_pin_count"] = sum(row["candidate_new_pin"] and not row["candidate_old_pin"]
                                      for row in out["source_files"])
        dirty = bool(_text(root, "status", "--porcelain", "--untracked-files=all"))
        out["candidate_worktree_clean"] = not dirty
        if not out["canonical_new_origin_local_only"]:
            out["reason"] = "ORIGIN_MIX_OR_WRITING_TO_OLD_REPOSITORY_HOLD"
        elif out["source_pin_count"] != len(PIN_PATHS):
            out["reason"] = "RUNTIME_SOURCE_PIN_MIGRATION_INCOMPLETE"
        elif dirty:
            out["reason"] = "UNREVIEWED_DIRTY_CANDIDATE"
        elif not matches:
            out["reason"] = "RUNTIME_SOURCE_BYTES_MISMATCH"
        else:
            out["candidate_source_reviewed"] = True
            out["reason"] = "STATIC_SOURCE_REVIEW_ONLY_EXTERNAL_GATES_PENDING"
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError):
        # No raw Git output (possible private URL/path/token) in a receipt.
        out["reason"] = "GIT_SOURCE_OR_HISTORY_UNAVAILABLE"
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--expected-head", required=True)
    args = parser.parse_args(argv)
    result = inspect(args.root, expected_head=args.expected_head)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    # This preflight never makes a release or device-ready decision.
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
