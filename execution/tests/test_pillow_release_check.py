import json
import subprocess
import unittest
from unittest.mock import patch

from execution import pillow_release_check as gate


def row(version="13.0.0", **kwargs):
    return dict({"name": "pillow", "version": version, "vulns": []}, **kwargs)


class ReleaseTests(unittest.TestCase):
    def evaluate(self, versions, local="13.0.0", code=0):
        proc = subprocess.CompletedProcess([], code, json.dumps({"dependencies": versions}))
        with patch.object(gate.subprocess, "run", return_value=proc) as run, \
                patch.object(gate, "installed", return_value=local):
            result = gate.check()
        args = run.call_args.args[0]
        self.assertIn("--strict", args)
        self.assertNotIn("--ignore-vuln", args)
        self.assertEqual(args[-2:], ["-r", "requirements.txt"])
        self.assertFalse(result["installation_authorized"])
        return result

    def test_real_finding_shape(self):
        r = self.evaluate([row(vulns=[{"id": gate.CVE, "fix_versions": []}])], code=1)
        self.assertEqual(r["project"]["findings"], [gate.CVE])
        self.assertEqual(r["runtime"], gate.CVE)
        self.assertEqual(r["status"], "HOLD")

    def test_false_clean_still_blocked(self):
        self.assertEqual(self.evaluate([row()])["project"]["status"], gate.CVE)

    def test_minimum_release_boundary(self):
        for old in ("13.0.1", "13.0.99"):
            self.assertEqual(self.evaluate([row(old)], old)["runtime"], "BELOW_PROJECT_MINIMUM")
        version = "13.1.0"
        self.assertEqual(self.evaluate([row(version)], version)["status"], "READY_FOR_REVIEW")
        self.assertEqual(self.evaluate([row(version)], "13.0.0")["status"], "HOLD")
        issue = row(version, vulns=[{"id": gate.CVE}])
        self.assertEqual(self.evaluate([issue], version)["status"], "HOLD")

    def test_stale_tablet(self):
        self.assertEqual(self.evaluate([row("13.99.1")])["runtime"], gate.CVE)

    def test_different_clean_build(self):
        self.assertEqual(self.evaluate([row("13.99.1")], "13.99.2")["runtime"],
                         "AUDITED_VERSION_MISMATCH")

    def test_synthetic_clean_candidate_review_only(self):
        self.assertEqual(self.evaluate([row("13.99.1")], "13.99.1")["status"], "READY_FOR_REVIEW")

    def test_nonzero_exit(self):
        self.assertEqual(self.evaluate([row("13.99.1")], "13.99.1", 1)["status"], "HOLD")

    def test_other_package_issue(self):
        self.assertEqual(self.evaluate([row("13.99.1"), row(name="other", vulns=[{"id": "X"}])],
                                       "13.99.1")["status"], "HOLD")

    def test_incomplete_audit(self):
        good = row("13.99.1")
        for rows in ([], [good, good], [None], [row(skip_reason="offline")],
                     [row("13.99.1", vulns=None)], [good, {}], [good, row(name="other", vulns=[{}])]):
            with self.subTest(rows=rows):
                self.assertEqual(self.evaluate(rows, "13.99.1")["status"], "HOLD")

    def test_bad_versions(self):
        for version in ("12.4.0", "13.0.0", "13.0.1rc1", "13.00.1", "14.0.0", "", None):
            with self.subTest(version=version):
                self.assertEqual(self.evaluate([row(version)], version)["status"], "HOLD")

    def test_no_scanner_and_no_runtime(self):
        with patch.object(gate.subprocess, "run", side_effect=FileNotFoundError), \
                patch.object(gate, "installed", side_effect=ImportError):
            r = gate.check()
        self.assertEqual(r["project"]["status"], "AUDIT_UNAVAILABLE")
        self.assertEqual(r["runtime"], "RUNTIME_CHECK_FAILED")
        self.assertEqual(r["status"], "HOLD")

    def test_standalone_image_paths(self):
        import sys
        for name in ("execution.tablet_image_collection_policy", "execution.tablet_image_unified_v888",
                     "execution.tablet_unified_runtime_v889", "ocr_accuracy_boost_v147",
                     "ocr_multistage_regions_v16"):
            with self.subTest(name=name):
                proc = subprocess.run([sys.executable, "-I", "-B", "-c", """
import importlib, sys
sys.path.insert(0, sys.argv[1])
importlib.import_module(sys.argv[2])
for name in ("PIL.ImageMath", "PIL._imagingmath"):
    if sys.modules.get(name, False) is not None:
        raise AssertionError(name)
""", str(gate.ROOT), name], capture_output=True, text=True, timeout=30, cwd=gate.ROOT)
                self.assertEqual(proc.returncode, 0, proc.stderr)


class GuardScopeTests(unittest.TestCase):
    def test_exact_ocr_paths_and_boundaries(self):
        import sync_v376_successor_test_support as support
        from execution.photo_rotation_successor_20261211 import PILLOW_OC
        check = support._guarded_ocr_scope
        paths = [*PILLOW_OC, "unknown.py"]
        for source in (*support._DIRECT_DRIVE_SOURCES, support.V426_CANDIDATE,
                       support.V427_CANDIDATE, support.V428_CANDIDATE,
                       support.V431_CANDIDATE, support.V432_CANDIDATE):
            self.assertEqual(check(paths, source, "HEAD"), ["unknown.py"])
            self.assertEqual(check(paths, source, source), paths)
            self.assertEqual(check(paths, source, "HEAD", source), paths)
            self.assertEqual(check(paths * 2, source, "HEAD"), paths * 2)
        self.assertEqual(check(paths, "0" * 40, "HEAD"), paths)

    def test_unreviewed_ocr_change_remains_visible(self):
        from pathlib import Path
        import sync_v376_successor_test_support as support
        from execution.photo_rotation_successor_20261211 import PILLOW_OC
        original = Path.read_bytes
        for name in (*PILLOW_OC, "safe_runtime.py"):
            def changed(path):
                return original(path) + (b"\n" if path == gate.ROOT / name else b"")
            with self.subTest(name=name), patch.object(Path, "read_bytes", changed):
                paths = list(PILLOW_OC)
                self.assertEqual(support._guarded_ocr_scope(paths, support.V378_CANDIDATE, "HEAD"), paths)


class AuditInputTests(unittest.TestCase):
    def run_report(self, payload, code=0):
        proc = subprocess.CompletedProcess([], code, payload)
        with patch.object(gate.subprocess, "run", return_value=proc), \
                patch.object(gate, "installed", return_value="13.99.1"):
            result = gate.check()
        self.assertFalse(result["installation_authorized"])
        return result

    def test_duplicate_key_cannot_erase_finding(self):
        for payload in (
            b'{"dependencies":[{"name":"pillow","version":"13.99.1","vulns":[{"id":"X"}],"vulns":[]}]}',
            b'{"dependencies":[],"dependencies":[{"name":"pillow","version":"13.99.1","vulns":[]}]}',
            b'{"dependencies":[{"name":"pillow","version":"13.0.0","version":"13.99.1","vulns":[]}]}',
        ):
            with self.subTest(payload=payload):
                self.assertEqual(self.run_report(payload)["status"], "HOLD")

    def test_malformed_report(self):
        for payload in (b"{", b"\xff", b"[" * 2000 + b"]" * 2000,
                        b'{"dependencies":[],"value":NaN}', b'{"dependencies":[],"value":Infinity}'):
            with self.subTest(prefix=payload[:25]):
                self.assertEqual(self.run_report(payload)["project"]["status"], "AUDIT_INVALID")

    def test_missing_output_is_distinct(self):
        self.assertEqual(self.run_report(b"  ")["project"]["status"], "AUDIT_EMPTY")
        self.assertEqual(self.run_report(b"", 1)["project"]["status"], "AUDIT_FAILED")

    def test_scanner_timeout(self):
        with patch.object(gate.subprocess, "run", side_effect=subprocess.TimeoutExpired("scan", 180)):
            self.assertEqual(gate.audit()["status"], "AUDIT_TIMEOUT")

    def test_package_identity(self):
        for rows in ([row("13.99.1"), row(name=" Pillow ")],
                     [row("13.99.1"), row(name="pkg-a"), row(name="Pkg_A")],
                     [row("13.99.1"), row(name="pkg", version=" ")],
                     [row("13.99.1"), row(name="pkg", version="2.0\n")]):
            with self.subTest(rows=rows):
                self.assertEqual(self.run_report(json.dumps({"dependencies": rows}))["status"], "HOLD")

    def test_missing_scanner_exposes_no_local_path(self):
        proc = subprocess.CompletedProcess([], 1, b"", b"/private/python: No module named pip_audit\n")
        with patch.object(gate.subprocess, "run", return_value=proc):
            self.assertEqual(gate.audit(), {"status": "AUDIT_UNAVAILABLE"})


class PillowRecordTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        import base64
        import hashlib
        from importlib.metadata import PackagePath

        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "PIL").mkdir()
        files = []
        for filename in ("__init__.py", "_version.py", "Image.py", "ImageOps.py",
                         "JpegImagePlugin.py", "PngImagePlugin.py",
                         "_imaging" + gate.EXTENSION_SUFFIXES[0]):
            item = PackagePath("PIL/" + filename)
            data = filename.encode()
            (self.root / item).write_bytes(data)
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            item.hash = SimpleNamespace(mode="sha256", value=digest)
            item.size = len(data)
            files.append(item)
        self.dist = SimpleNamespace(files=files, locate_file=self.root.joinpath)

    def test_complete(self):
        self.assertEqual(len(gate._verified_files(self.dist)), 7)

    def test_missing_record(self):
        self.dist.files = None
        with self.assertRaises(ValueError):
            gate._verified_files(self.dist)

    def test_duplicate_native(self):
        self.dist.files.append(self.dist.files[-1])
        with self.assertRaises(ValueError):
            gate._verified_files(self.dist)

    def test_missing_native(self):
        self.dist.files.pop()
        with self.assertRaises(ValueError):
            gate._verified_files(self.dist)

    def test_missing_digest(self):
        self.dist.files[0].hash = None
        with self.assertRaises(ValueError):
            gate._verified_files(self.dist)

    def test_same_size_drift(self):
        for entry in self.dist.files:
            with self.subTest(name=entry.name):
                path = self.root / entry
                saved = path.read_bytes()
                path.write_bytes(b"x" * len(saved))
                with self.assertRaisesRegex(ValueError, "digest mismatch"):
                    gate._verified_files(self.dist)
                path.write_bytes(saved)

    def test_redirected_file(self):
        p = self.root / self.dist.files[0]
        other = p.rename(self.root / "other")
        p.symlink_to(other)
        with self.assertRaises(ValueError):
            gate._verified_files(self.dist)

    def test_alternate_search_path_rejected_before_imageops(self):
        import sys
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", """
import sys
sys.path.insert(0,sys.argv[1])
from execution import pillow_release_check as gate
import safe_runtime, PIL
PIL.__path__.insert(0, sys.argv[2])
try:
    gate.installed()
except ValueError as exc:
    if "search path" not in str(exc) or "PIL.ImageOps" in sys.modules:
        raise
else:
    raise AssertionError("unexpected import accepted")
""", str(gate.ROOT), str(self.root / "PIL")], timeout=30, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
