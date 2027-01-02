"""Read-only Pillow release check. Run python -m execution.pillow_release_check.

Compare the project resolver with what this interpreter actually loads.
Exit 0 permits review only. Never install packages or authorize a rollout.
"""
from __future__ import annotations

import base64
import hashlib
from importlib import metadata, util
from importlib.machinery import EXTENSION_SUFFIXES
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
    if parts < (13, 1, 0):
        return "BELOW_PROJECT_MINIMUM"
    if parts[0] != 13:
        return "OUTSIDE_PROJECT_RANGE"
    return "REQUIRES_AUDIT"


def _verified_files(dist):
    """Check critical files against local RECORD, not a proof of publisher identity."""
    required = {"__init__.py", "_version.py", "Image.py", "ImageOps.py",
                "JpegImagePlugin.py", "PngImagePlugin.py"}
    native = {"_imaging" + suffix for suffix in EXTENSION_SUFFIXES}
    paths = {}
    for entry in dist.files or ():
        name = entry.name
        if name not in required | native or str(entry) != "PIL/" + name:
            continue
        key = "_imaging" if name in native else name
        path = Path(dist.locate_file(entry))
        if (key in paths or path.is_symlink() or not path.is_file()
                or not entry.hash or entry.hash.mode != "sha256"
                or path.stat().st_size != entry.size):
            raise ValueError("invalid Pillow installation record")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if base64.urlsafe_b64encode(digest.digest()).rstrip(b"=").decode() != entry.hash.value:
            raise ValueError("Pillow file digest mismatch")
        paths[key] = path.resolve(strict=True)
    if set(paths) != required | {"_imaging"}:
        raise ValueError("incomplete Pillow installation record")
    return paths


def _origin(name, expected):
    spec = util.find_spec(name)
    if spec is None or not spec.origin or Path(spec.origin).resolve(strict=True) != expected:
        raise ValueError("Pillow import location mismatch")
    if name in sys.modules and Path(sys.modules[name].__file__).resolve(strict=True) != expected:
        raise ValueError("Pillow loaded module mismatch")


def installed():
    import safe_runtime  # noqa: F401  # establish the application's ImageMath policy
    distributions = list(metadata.distributions(name="Pillow"))
    if len(distributions) != 1:
        raise ValueError("missing or ambiguous Pillow distribution")
    dist = distributions[0]
    paths = _verified_files(dist)
    _origin("PIL", paths["__init__.py"])
    import PIL
    if [Path(p).resolve(strict=True) for p in PIL.__path__] != [paths["__init__.py"].parent]:
        raise ValueError("unexpected Pillow package search path")
    for key, path in paths.items():
        if key != "__init__.py":
            _origin("PIL." + key.removesuffix(".py"), path)
    from PIL import Image, ImageOps, __version__

    if dist.version != __version__ or Image.core.PILLOW_VERSION != __version__:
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
    for key, path in paths.items():
        name = "PIL" if key == "__init__.py" else "PIL." + key.removesuffix(".py")
        if name in sys.modules:
            _origin(name, path)
    return __version__


def assess(code, data):
    if not isinstance(data, dict) or not isinstance(data.get("dependencies"), list):
        return {"status": "AUDIT_INVALID"}
    versions = []
    findings = []
    seen = set()
    for row in data["dependencies"]:
        if (not isinstance(row, dict) or "skip_reason" in row
                or not isinstance(row.get("name"), str) or not row["name"]
                or not isinstance(row.get("version"), str) or not row["version"]
                or not isinstance(row.get("vulns"), list)):
            return {"status": "AUDIT_INCOMPLETE"}
        if (not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?", row["name"])
                or not re.fullmatch(r"[!-~]+", row["version"])):
            return {"status": "AUDIT_INVALID"}
        name = re.sub(r"[-_.]+", "-", row["name"].lower())
        if name in seen:
            return {"status": "AUDIT_DUPLICATE_PACKAGE"}
        seen.add(name)
        if name == "pillow":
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
    except subprocess.TimeoutExpired:
        return {"status": "AUDIT_TIMEOUT"}
    except (OSError, subprocess.SubprocessError):
        return {"status": "AUDIT_UNAVAILABLE"}
    if not proc.stdout or not proc.stdout.strip():
        if proc.returncode and (proc.stderr or b"").strip().endswith(b": No module named pip_audit"):
            return {"status": "AUDIT_UNAVAILABLE"}
        return {"status": "AUDIT_FAILED" if proc.returncode else "AUDIT_EMPTY"}
    try:
        from safe_runtime import reject_nonstandard_json, unique_json_object
        data = json.loads(proc.stdout, object_pairs_hook=unique_json_object,
                          parse_constant=reject_nonstandard_json)
    except (ValueError, TypeError, RuntimeError, ImportError):
        return {"status": "AUDIT_INVALID"}
    return assess(proc.returncode, data)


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
