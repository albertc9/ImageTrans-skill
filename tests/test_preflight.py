from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import make_fake_install


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "imagetrans-translation/scripts/imagetrans.py"


class PreflightTests(unittest.TestCase):
    def make_install(self) -> Path:
        return make_fake_install(Path(self.tempdir.name))

    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_preflight(self, install: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["python3", str(SCRIPT), "preflight", "--imagetrans-dir", str(install)],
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
