"""Bounded, diagnostic-only routing for the two existing package gates."""
import subprocess
import sys
from pathlib import Path
import json

from safe_runtime import safe_read_bytes

REPORTS = {
    "static_data_publish_gate.py": "STATIC_DATA_PUBLISH_REPORT.json",
    "collection_verification_gate_contextual.py": "COLLECTION_VERIFICATION_REPORT.json",
}
STALE = {"STALE_AUTO_UPDATE_REPORT", "STALE_SUPPLEMENTARY_SNAPSHOT",
         "STALE_EVENT_SNAPSHOT", "STALE_SOCIAL_SNAPSHOT", "STALE_COLLECTION_STATE"}


def _identity(path):
    try:
        st = path.lstat()
        return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns
    except OSError:
        return None


def _route(row):
    code = row.get("code")
    if not isinstance(code, str):
        return "UNCLASSIFIED"
    if code in STALE:
        return "FRESHNESS"
    if code == "GRADING_COMPANY_NO_HEALTHY_SOURCE":
        return "OFFICIAL_EVIDENCE"
    if code == "AUXILIARY_INTEGRATION_NOT_CLEAN":
        return "INTEGRATION"
    if row.get("target") in ("purchase_sources.json", "purchase_signals.json"):
        return "PURCHASE"
    if "EVENT" in code or row.get("target") == "promo_events.json":
        return "EVENT"
    if code == "DEGRADED_COLLECTION_OUTPUT":
        return "COLLECTION"
    return "UNCLASSIFIED"


def checked_gates(root, gates):
    """Inspect only the report produced by the failing command; never authorize a retry."""
    before = {key: _identity(root / name) for key, name in REPORTS.items()}
    try:
        gates(root)
    except subprocess.CalledProcessError as exc:
        cmd = exc.cmd
        key = Path(cmd[1]).name if isinstance(cmd, (list, tuple)) and len(cmd) > 1 else ""
        routes = set()
        if key in REPORTS:
            path = root / REPORTS[key]
            identity = _identity(path)
            if identity is not None and identity != before[key] and not path.is_symlink():
                try:
                    report = json.loads(safe_read_bytes(path, max_bytes=2_000_000))
                    findings = report.get("findings") if isinstance(report, dict) else None
                    if isinstance(findings, list) and _identity(path) == identity:
                        for row in findings:
                            if not isinstance(row, dict):
                                routes.add("UNCLASSIFIED")
                            elif row.get("severity") in ("critical", "high"):
                                routes.add(_route(row))
                except (OSError, ValueError, RecursionError):
                    pass
        print("TCG_GATE_HOLD " + json.dumps({
            "gate": key if key in REPORTS else "OTHER",
            "exit": exc.returncode,
            "routes": sorted(routes or {"UNCLASSIFIED"}),
        }), file=sys.stderr)
        raise
