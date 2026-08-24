from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "imagetrans-efootball/scripts/imagetrans.py"


class PreflightTests(unittest.TestCase):
    def make_install(self) -> Path:
        root = Path(self.tempdir.name) / "ImageTrans"
        (root / "templates/chinese-manhua").mkdir(parents=True)
        for name in ("1.itp", "custom_workflow.json", "config.json"):
            (root / "templates/chinese-manhua" / name).write_text("{}", encoding="utf-8")
        (root / "ImageTrans.jar").write_bytes(b"jar")

        home = root / "jdk-23/Contents/Home"
        (home / "bin").mkdir(parents=True)
        java = home / "bin/java"
        java.write_text("#!/bin/sh\necho 'openjdk version \"23-test\"' >&2\n", encoding="utf-8")
        java.chmod(0o755)
        javafx = home / "javafx/lib"
        javafx.mkdir(parents=True)
        for name in (
            "javafx.base.jar",
            "javafx.controls.jar",
            "javafx.graphics.jar",
            "javafx.web.jar",
            "javafx.swing.jar",
        ):
            (javafx / name).write_bytes(b"jar")
        return root

    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_preflight(self, install: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "preflight", "--imagetrans-dir", str(install)],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_reports_resolved_runtime(self) -> None:
        install = self.make_install()
        completed = self.run_preflight(install)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["imagetrans_dir"], str(install.resolve()))
        self.assertTrue(payload["java"].endswith("jdk-23/Contents/Home/bin/java"))
        self.assertTrue(payload["template"].endswith("templates/chinese-manhua"))

    def test_reports_missing_jar(self) -> None:
        install = self.make_install()
        (install / "ImageTrans.jar").unlink()
        completed = self.run_preflight(install)
        self.assertEqual(completed.returncode, 2)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["code"], "missing_installation_files")
        self.assertIn(str((install / "ImageTrans.jar").resolve()), payload["missing"])


if __name__ == "__main__":
    unittest.main()
