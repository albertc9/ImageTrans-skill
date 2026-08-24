from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import make_fake_install


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "imagetrans-translation/scripts/imagetrans.py"


class WorkspaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.install = make_fake_install(self.root)
        self.downloads = self.root / "Downloads"

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["python3", str(SCRIPT), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def prepare(self, source: Path) -> dict[str, object]:
        completed = self.run_cli(
            "prepare",
            "--input",
            str(source),
            "--downloads-dir",
            str(self.downloads),
            "--imagetrans-dir",
            str(self.install),
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        return json.loads(completed.stdout)

    def test_prepare_stages_file_and_manifest(self) -> None:
        source = self.root / "tier list.png"
        source.write_bytes(b"png")
        payload = self.prepare(source)
        run_dir = Path(str(payload["run_dir"]))
        manifest = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["inputs"][0]["original"], str(source.resolve()))
        self.assertEqual((run_dir / "project/tier list.png").read_bytes(), b"png")
        self.assertTrue((run_dir / "template/1.itp").is_file())
        workflow = json.loads((run_dir / "template/custom_workflow.json").read_text(encoding="utf-8"))
        self.assertEqual(workflow[0]["flow"], ["Text detection", "Merge areas", "Sort"])
        self.assertNotIn("Translation", workflow[0]["flow"])

    def test_prepare_directory_deduplicates_staged_names(self) -> None:
        source_dir = self.root / "batch"
        (source_dir / "a").mkdir(parents=True)
        (source_dir / "b").mkdir(parents=True)
        (source_dir / "a/card.png").write_bytes(b"one")
        (source_dir / "b/card.png").write_bytes(b"two")
        (source_dir / "ignore.txt").write_text("ignore", encoding="utf-8")
        payload = self.prepare(source_dir)
        names = [item["staged_name"] for item in payload["inputs"]]
        self.assertEqual(names, ["card.png", "card_2.png"])

    def test_finish_publishes_collision_safe_png_and_cleans_run(self) -> None:
        source = self.root / "chart.png"
        source.write_bytes(b"source")
        payload = self.prepare(source)
        run_dir = Path(str(payload["run_dir"]))
        (run_dir / "renders/1").mkdir(parents=True)
        (run_dir / "renders/2").mkdir()
        (run_dir / "renders/1/chart.png").write_bytes(b"best")
        (run_dir / "renders/2/chart.png").write_bytes(b"latest")
        manifest_path = run_dir / "run.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["render_count"] = 2
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        self.downloads.mkdir(exist_ok=True)
        (self.downloads / "chart_en.png").write_bytes(b"existing")

        completed = self.run_cli(
            "finish", "--run-dir", str(run_dir), "--render-index", "1", "--qa-pass"
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["outputs"], [str((self.downloads / "chart_en_2.png").resolve())])
        self.assertEqual(result["render_index"], 1)
        self.assertEqual((self.downloads / "chart_en_2.png").read_bytes(), b"best")
        self.assertFalse(run_dir.exists())

    def test_finish_marks_unresolved_visual_defect(self) -> None:
        source = self.root / "card.png"
        source.write_bytes(b"source")
        payload = self.prepare(source)
        run_dir = Path(str(payload["run_dir"]))
        (run_dir / "renders/1").mkdir(parents=True)
        (run_dir / "renders/1/card.png").write_bytes(b"best available")
        manifest_path = run_dir / "run.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["render_count"] = 3
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        completed = self.run_cli("finish", "--run-dir", str(run_dir), "--needs-review", "--render-index", "1")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        result = json.loads(completed.stdout)
        self.assertTrue(result["needs_review"])
        self.assertEqual(result["outputs"], [str((self.downloads / "card_en_needs-review.png").resolve())])
        self.assertFalse(run_dir.exists())

    def test_ocr_dry_run_uses_template_and_project_boundaries(self) -> None:
        source = self.root / "ocr.png"
        source.write_bytes(b"source")
        payload = self.prepare(source)
        run_dir = Path(str(payload["run_dir"]))
        completed = self.run_cli("ocr", "--run-dir", str(run_dir), "--dry-run")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        command = json.loads(completed.stdout)["command"]
        self.assertIn("--module-path", command)
        self.assertEqual(command[-2:], [str(run_dir / "template"), str(run_dir / "project")])

    def test_cleanup_rejects_unmanaged_directory(self) -> None:
        unsafe = self.root / "not-managed"
        unsafe.mkdir()
        (unsafe / "run.json").write_text(
            json.dumps(
                {
                    "run_dir": str(unsafe.resolve()),
                    "downloads_dir": str(self.downloads.resolve()),
                }
            ),
            encoding="utf-8",
        )
        completed = self.run_cli("cleanup", "--run-dir", str(unsafe))
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(json.loads(completed.stdout)["code"], "unsafe_run_directory")
        self.assertTrue(unsafe.exists())

    def test_cleanup_removes_managed_run_only(self) -> None:
        source = self.root / "cleanup.png"
        source.write_bytes(b"source")
        payload = self.prepare(source)
        run_dir = Path(str(payload["run_dir"]))
        sentinel = self.downloads / "keep.txt"
        sentinel.write_text("keep", encoding="utf-8")

        completed = self.run_cli("cleanup", "--run-dir", str(run_dir))
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertFalse(run_dir.exists())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
