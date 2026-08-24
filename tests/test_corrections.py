from __future__ import annotations

import json
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "imagetrans-efootball/scripts/imagetrans.py"


class CorrectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.store = self.root / "Application Support/ImageTrans-skill/corrections.json"

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_cli(self, command: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["python3", str(SCRIPT), command, *args, "--store", str(self.store)],
            check=False,
            capture_output=True,
            text=True,
        )

    def set_correction(self, target: str) -> subprocess.CompletedProcess[str]:
        return self.run_cli(
            "correction-set",
            "--source",
            "前腰",
            "--context",
            "  eFootball   position label  ",
            "--target",
            target,
        )

    def test_set_lookup_replace_and_forget_contextual_correction(self) -> None:
        created = self.set_correction("Attacking Midfielder")
        self.assertEqual(created.returncode, 0, created.stdout + created.stderr)
        self.assertFalse(json.loads(created.stdout)["replaced"])
        self.assertEqual(stat.S_IMODE(self.store.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.store.parent.stat().st_mode), 0o700)

        listed = self.run_cli("correction-list")
        self.assertEqual(listed.returncode, 0, listed.stdout + listed.stderr)
        self.assertEqual(len(json.loads(listed.stdout)["corrections"]), 1)

        found = self.run_cli(
            "correction-lookup",
            "--source",
            "前腰",
            "--context",
            "EFOOTBALL POSITION LABEL",
        )
        self.assertEqual(found.returncode, 0, found.stdout + found.stderr)
        self.assertEqual(json.loads(found.stdout)["correction"]["target"], "Attacking Midfielder")

        replaced = self.set_correction("AMF")
        self.assertEqual(replaced.returncode, 0, replaced.stdout + replaced.stderr)
        self.assertTrue(json.loads(replaced.stdout)["replaced"])
        records = json.loads(self.store.read_text(encoding="utf-8"))["corrections"]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["target"], "AMF")

        forgotten = self.run_cli(
            "correction-forget",
            "--source",
            "前腰",
            "--context",
            "eFootball position label",
        )
        self.assertEqual(forgotten.returncode, 0, forgotten.stdout + forgotten.stderr)
        self.assertTrue(json.loads(forgotten.stdout)["removed"])
        self.assertEqual(json.loads(self.store.read_text(encoding="utf-8"))["corrections"], [])

    def test_context_is_part_of_the_matching_key(self) -> None:
        self.assertEqual(self.set_correction("AMF").returncode, 0)
        missing = self.run_cli(
            "correction-lookup",
            "--source",
            "前腰",
            "--context",
            "anatomy article",
        )
        self.assertEqual(missing.returncode, 0, missing.stdout + missing.stderr)
        self.assertFalse(json.loads(missing.stdout)["found"])

    def test_malformed_store_is_preserved(self) -> None:
        self.store.parent.mkdir(parents=True)
        original = "{not json\n"
        self.store.write_text(original, encoding="utf-8")
        completed = self.set_correction("AMF")
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(json.loads(completed.stdout)["code"], "correction_store_invalid")
        self.assertEqual(self.store.read_text(encoding="utf-8"), original)

    def test_unwritable_store_reports_persistence_failure(self) -> None:
        blocker = self.root / "blocker"
        blocker.write_text("file", encoding="utf-8")
        self.store = blocker / "corrections.json"
        completed = self.set_correction("AMF")
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(json.loads(completed.stdout)["code"], "correction_store_unwritable")


if __name__ == "__main__":
    unittest.main()
