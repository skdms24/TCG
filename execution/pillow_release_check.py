"""Read-only Pillow release check. Run python -m execution.pillow_release_check.

Compare the project resolver with what this interpreter actually loads.
Exit 0 permits review only. Never install packages or authorize a rollout.
"""
from __future__ import annotations

from importlib import metadata
import io
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CVE = "CVE-2026-137940"


def policy(version):
    if not isinstance(version, str) or not re.fullmatch(
            r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", version):
        return "UNVERIFIED_VERSION"
    parts = tuple(map(int, version.split(".")))
    if parts <= (13, 0, 0):
        return CVE
    if parts[0] != 13:
        return "OUTSIDE_PROJECT_RANGE"
    return "REQUIRES_AUDIT"


def installed():
    import safe_runtime  # noqa: F401  # establish the application's ImageMath policy
    from PIL import Image, ImageOps, __version__

    versions = [d.version for d in metadata.distributions(name="Pillow")]
    if versions != [__version__] or Image.core.PILLOW_VERSION != __version__:
        raise ValueError("metadata/native disagreement")
    if any(sys.modules.get(name, False) is not None
           for name in ("PIL.ImageMath", "PIL._imagingmath")):
        raise ValueError("missing module guard")
    for fmt in ("PNG", "JPEG"):
        with io.BytesIO() as buf, Image.new("RGB", (8, 6), "white") as src:
            src.save(buf, format=fmt)
            buf.seek(0)
            with Image.open(buf) as restored:
                restored.load()
                if restored.format != fmt or ImageOps.exif_transpose(restored).size != src.size:
                    raise ValueError("image round trip failed")
    return __version__


def assess(code, data):
    if not isinstance(data, dict) or not isinstance(data.get("dependencies"), list):
        return {"status": "AUDIT_INVALID"}
    versions = []
    findings = []
    for row in data["dependencies"]:
        if (not isinstance(row, dict) or "skip_reason" in row
                or not isinstance(row.get("name"), str) or not row["name"]
                or not isinstance(row.get("version"), str) or not row["version"]
                or not isinstance(row.get("vulns"), list)):
            return {"status": "AUDIT_INCOMPLETE"}
        if row["name"].lower() == "pillow":
            versions.append(row["version"])
        for issue in row["vulns"]:
            if not isinstance(issue, dict) or not isinstance(issue.get("id"), str) or not issue["id"]:
                return {"status": "AUDIT_INVALID"}
            findings.append(issue["id"])
    if len(versions) != 1:
        return {"status": "AMBIGUOUS_OR_MISSING_PILLOW"}
    version = versions[0]
    status = policy(version)
    if findings:
        status = "VULNERABILITIES_FOUND"
    elif code != 0:
        status = "AUDIT_FAILED"
    elif status == "REQUIRES_AUDIT":
        status = "AUDIT_CLEAN"
    return {"status": status, "version": version, "findings": findings}


def audit():
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-m", "pip_audit", "--strict", "--progress-spinner",
             "off", "--format", "json", "-r", "requirements.txt"],
            cwd=ROOT, timeout=180, capture_output=True, check=False)
        return assess(proc.returncode, json.loads(proc.stdout))
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"status": "AUDIT_UNAVAILABLE"}


def check():
    report = {"status": "HOLD", "installation_authorized": False, "project": audit()}
    try:
        version = installed()
    except Exception:
        report["runtime"] = "RUNTIME_CHECK_FAILED"
        return report
    report["installed"] = version
    report["runtime"] = policy(version)
    if report["runtime"] != "REQUIRES_AUDIT":
        return report
    if report["project"]["status"] != "AUDIT_CLEAN":
        return report
    if report["project"]["version"] != version:
        report["runtime"] = "AUDITED_VERSION_MISMATCH"
        return report
    report.update(runtime="MATCHED", status="READY_FOR_REVIEW")
    return report


if __name__ == "__main__":
    result = check()
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["status"] == "READY_FOR_REVIEW" else 2)
