"""Keep CVE-2026-137940 out of application code without suppressing pip-audit."""
import ast
from pathlib import Path
import subprocess
import sys
import unittest
import warnings

ROOT = Path(__file__).resolve().parents[2]
BLOCKED = {"PIL.ImageMath", "PIL._imagingmath"}


def forbidden_imports(source, filename):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(source, filename)
    for n in ast.walk(tree):
        names = []
        if isinstance(n, ast.Import):
            names = [item.name for item in n.names]
        elif isinstance(n, ast.ImportFrom):
            names = [n.module] + [f"{n.module}.{item.name}" for item in n.names]
        elif isinstance(n, ast.Call) and n.args:
            func = getattr(n.func, "id", None) or getattr(n.func, "attr", None)
            if func in ("__import__", "import_module") and isinstance(n.args[0], ast.Constant):
                names = [n.args[0].value]
        if any(name in BLOCKED for name in names):
            yield (filename, n.lineno)


class PillowPolicy(unittest.TestCase):
    def run_clean(self, program):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", "import sys; sys.path.insert(0, sys.argv[1])\n" + program, str(ROOT)],
            cwd=ROOT, capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_runtime_blocks_both_modules(self):
        self.run_clean("""
import importlib, safe_runtime
for name in ('PIL.ImageMath', 'PIL._imagingmath'):
    if name not in sys.modules or sys.modules[name] is not None:
        raise AssertionError(name)
    try:
        importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name != name:
            raise
    else:
        raise AssertionError(name)
""")

    def test_preloaded_module_is_rejected(self):
        for name in sorted(BLOCKED):
            self.run_clean(f"""
sys.modules[{name!r}] = object()
try:
    import safe_runtime
except RuntimeError as exc:
    if 'CVE-2026-137940' not in str(exc):
        raise
else:
    raise AssertionError('unsafe preload')
""")

    def test_import_forms(self):
        for statement in ("from PIL import ImageMath as m", "import PIL._imagingmath",
                          "from PIL.ImageMath import lambda_eval",
                          "importlib.import_module('PIL.ImageMath')", "__import__('PIL._imagingmath')"):
            self.assertTrue(list(forbidden_imports(statement, "example")))
        self.assertFalse(list(forbidden_imports("from PIL import Image, ImageOps", "example")))

    def test_tracked_python_sources(self):
        names = subprocess.check_output(["git", "ls-files", "-z", "--", "*.py"], cwd=ROOT).decode().split("\0")
        self.assertIn("safe_runtime.py", names)
        violations = [hit for name in names if name
                      for hit in forbidden_imports((ROOT / name).read_bytes(), name)]
        self.assertEqual([], violations)
