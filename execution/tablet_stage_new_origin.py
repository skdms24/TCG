"""Prepare a separate checkout from protected main. Never switch a running tablet."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from execution import tablet_repository_cutover_preflight_20261223 as review
from safe_runtime import unique_json_object, reject_nonstandard_json

URL = review.NEW_CANONICAL
DRIVE = "TCG_Grader_Sync/skdms24-TCG"


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="https",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", str(root), "-c", "core.hooksPath=/dev/null",
         "-c", "http.followRedirects=false", *args], env=env, capture_output=True,
        check=True, timeout=300, text=True).stdout.rstrip("\n")


def fetch_main(root):
    git(root, "fetch", "--no-tags", "--no-recurse-submodules", URL,
        "refs/heads/main:refs/remotes/origin/main")


def routes(root, sha):
    checked = review.inspect(root, expected_head=sha, base=review.MIGRATION_BASE)
    if not checked["candidate_source_reviewed"]:
        raise ValueError("source")
    def blob(name):
        return git(root, "show", sha + ":" + name)
    contract = json.loads(blob("TABLET_GDRIVE_SYNC_CONTRACT.json"),
                          object_pairs_hook=unique_json_object,
                          parse_constant=reject_nonstandard_json)
    if (not isinstance(contract, dict) or contract.get("repository") != "skdms24/TCG"
            or contract.get("remote_root") != DRIVE
            or contract.get("folders") != {
                "inbound": "to_tablet", "receipts": "receipts",
                "last_good": "last_good", "quarantine": "quarantine",
            }
            or contract.get("transport") != "google_drive"):
        raise ValueError("contract")
    checks = {
        "TABLET_GDRIVE_SYNC_INSTALL.sh": {
            "REMOTE_ROOT": '"${TCG_GDRIVE_ROOT:-TCG_Grader_Sync/skdms24-TCG}"',
            "STATE": '"$HOME/.local/state/tcg-grader/gdrive-sync-skdms24-TCG"',
        },
        "tablet_gdrive_sync.py": {
            "REPO": '"skdms24/TCG"', "DEFAULT_REMOTE_ROOT": json.dumps(DRIVE),
            "STATE_GENERATION": '"gdrive-sync-skdms24-TCG"',
        },
    }
    for name in ("TABLET_SCHEDULED_UPDATE.sh", "ANDROID_UPDATE_AND_START.sh",
                 "ANDROID_RECOVER_UPDATE.sh"):
        checks[name] = {"OFFICIAL_HTTPS": json.dumps(URL)}
    for name, settings in checks.items():
        lines = blob(name).splitlines()
        for key, value in settings.items():
            values = [rhs.strip().replace("'", '"') for line in lines
                      for lhs, sep, rhs in [line.partition("=")] if sep and lhs.strip() == key]
            if values != [value]:
                raise ValueError("endpoint")


def inside_checkout(parent):
    return any((p / ".git").exists() for p in (parent, *parent.parents))


def stage(parent, expected_sha, expected_tree):
    result = dict(status="HOLD", activation_authorized=False, physical_tablet_verified=False)
    if not all(isinstance(v, str) and review.SHA40.fullmatch(v)
               for v in (expected_sha, expected_tree)):
        return dict(result, reason="INVALID_RELEASE_ID")
    folder = None
    try:
        parent = Path(parent).resolve(strict=True)
        if inside_checkout(parent):
            return dict(result, reason="STAGE_INSIDE_CHECKOUT")
        folder = Path(tempfile.mkdtemp(dir=parent, prefix="tcg-stage-"))
        git(folder, "init", "--template=", "--initial-branch=main")
        git(folder, "remote", "add", "origin", URL)
        fetch_main(folder)
        if (git(folder, "rev-parse", "origin/main") != expected_sha
                or git(folder, "rev-parse", "origin/main^{tree}") != expected_tree):
            return dict(result, reason="MAIN_OR_TREE_MISMATCH")
        git(folder, "merge-base", "--is-ancestor", review.MIGRATION_BASE, expected_sha)
        git(folder, "switch", "-c", "main", "--track", "origin/main")
        routes(folder, expected_sha)
        if (git(folder, "rev-parse", "--abbrev-ref", "@{u}") != "origin/main"
                or git(folder, "rev-parse", "HEAD") != expected_sha):
            return dict(result, reason="TRACKING_MISMATCH")
        result.update(status="STAGED_INSTALL_HOLD", directory=str(folder),
                      sha=expected_sha, tree=expected_tree, origin=URL, drive=DRIVE)
        folder = None
        return result
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError):
        return dict(result, reason="FETCH_OR_VALIDATION_FAILED")
    finally:
        if folder is not None:
            shutil.rmtree(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("parent", "expected-sha", "expected-tree"):
        parser.add_argument("--" + key, required=True)
    report = stage(**vars(parser.parse_args()))
    print(json.dumps(report))
    raise SystemExit(0 if report["status"] == "STAGED_INSTALL_HOLD" else 2)
