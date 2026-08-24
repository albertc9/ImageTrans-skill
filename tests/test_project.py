from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import make_fake_install


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "imagetrans-efootball/scripts/imagetrans.py"


class ProjectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        self.install = make_fake_install(self.root)
        self.downloads = self.root / "Downloads"
        self.source = self.root / "graphic.png"
        self.source.write_bytes(b"source")
        prepared = self.run_cli(
            "prepare",
            "--input",
            str(self.source),
            "--downloads-dir",
            str(self.downloads),
            "--imagetrans-dir",
            str(self.install),
        )
        self.assertEqual(prepared.returncode, 0, prepared.stdout + prepared.stderr)
        self.run_dir = Path(json.loads(prepared.stdout)["run_dir"])
        self.project_path = self.run_dir / "project/1.itp"
        self.project = {
            "settings": {},
            "images": {
                "graphic.png": {
                    "boxes": [
                        {
                            "text": "进攻边卫",
                            "target": None,
                            "textColor": "1,2,3",
                            "bgColor": "250.4,239.6,230.2",
                            "geometry": {"X": 10, "Y": 20, "width": 90, "height": 30},
                            "suitableSize": 16,
                        },
                        {
                            "text": "误识别",
                            "target": None,
                            "geometry": {"X": 120, "Y": 20, "width": 60, "height": 30},
                        },
                    ]
                }
            },
            "dirPath": str(self.run_dir / "project"),
        }
        self.project_path.write_text(json.dumps(self.project), encoding="utf-8")

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["python3", str(SCRIPT), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def write_translations(self, boxes: list[dict[str, object]]) -> Path:
        path = self.run_dir / "translations.json"
        path.write_text(
            json.dumps({"schema": 1, "images": [{"name": "graphic.png", "boxes": boxes}]}),
            encoding="utf-8",
        )
        return path

    def test_extract_exports_narrow_editable_schema(self) -> None:
        completed = self.run_cli("extract", "--run-dir", str(self.run_dir))
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["schema"], 1)
        self.assertEqual(payload["images"][0]["boxes"][0]["source"], "进攻边卫")
        self.assertEqual(payload["images"][0]["boxes"][0]["target"], "")
        self.assertEqual(payload["images"][0]["boxes"][0]["font_size"], 16)
        self.assertEqual(payload["images"][0]["boxes"][0]["text_color"], [1, 2, 3])
        self.assertEqual(payload["images"][0]["boxes"][0]["background_color"], [250, 240, 230])

    def test_apply_updates_deletes_and_adds_boxes(self) -> None:
        translations = self.write_translations(
            [
                {
                    "index": 0,
                    "source": "进攻边卫",
                    "target": "Offensive Full-back",
                    "geometry": {"X": 11, "Y": 21, "width": 100, "height": 32},
                    "font_size": 15,
                    "text_color": [4, 5, 6],
                    "background_color": [245, 220, 100],
                },
                {"index": 1, "delete": True},
                {
                    "index": None,
                    "source": "T0前五",
                    "target": "T0 Top 5",
                    "geometry": {"X": 200, "Y": 20, "width": 75, "height": 30},
                },
            ]
        )
        completed = self.run_cli(
            "apply", "--run-dir", str(self.run_dir), "--translations", str(translations)
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual((result["updated"], result["deleted"], result["added"]), (1, 1, 1))
        project = json.loads(self.project_path.read_text(encoding="utf-8"))
        boxes = project["images"]["graphic.png"]["boxes"]
        self.assertEqual([box["target"] for box in boxes], ["Offensive Full-back", "T0 Top 5"])
        self.assertEqual(boxes[0]["geometry"]["X"], 11)
        self.assertEqual(boxes[0]["textColor"], "4,5,6")
        self.assertEqual(boxes[0]["bgColor"], "245,220,100")
        self.assertEqual(project["settings"]["output_format"], 0)

    def test_apply_rejects_unaccounted_ocr_box(self) -> None:
        translations = self.write_translations(
            [
                {
                    "index": 0,
                    "source": "进攻边卫",
                    "target": "Offensive Full-back",
                }
            ]
        )
        completed = self.run_cli(
            "apply", "--run-dir", str(self.run_dir), "--translations", str(translations)
        )
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(json.loads(completed.stdout)["code"], "incomplete_translations")

    def test_render_dry_run_uses_reviewed_project_only(self) -> None:
        translations = self.write_translations(
            [
                {"index": 0, "source": "进攻边卫", "target": "Offensive Full-back"},
                {"index": 1, "delete": True},
            ]
        )
        applied = self.run_cli(
            "apply", "--run-dir", str(self.run_dir), "--translations", str(translations)
        )
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        completed = self.run_cli("render", "--run-dir", str(self.run_dir), "--dry-run")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["translated_boxes"], 1)
        self.assertEqual(payload["command"][-3:], [str(self.project_path), "0", "workflow"])
        workflow = json.loads(
            (self.run_dir / "project/custom_workflow.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            workflow[0]["flow"],
            ["Detect background color", "Generate translated pictures"],
        )
        project = json.loads(self.project_path.read_text(encoding="utf-8"))
        self.assertEqual(project["settings"]["precisionMode"], 0)
        self.assertFalse(project["UISettings"]["precisionMode"])
        self.assertEqual(project["images"]["graphic.png"]["boxes"][0]["textColor"], "0,0,0")

        manifest_path = self.run_dir / "run.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["render_count"] = 1
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        repair = self.run_cli("render", "--run-dir", str(self.run_dir), "--dry-run")
        self.assertEqual(repair.returncode, 0, repair.stdout + repair.stderr)
        workflow = json.loads(
            (self.run_dir / "project/custom_workflow.json").read_text(encoding="utf-8")
        )
        self.assertEqual(workflow[0]["flow"], ["Generate translated pictures"])

    def test_render_rejects_empty_target(self) -> None:
        completed = self.run_cli("render", "--run-dir", str(self.run_dir), "--dry-run")
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(json.loads(completed.stdout)["code"], "render_not_ready")

    def test_render_enforces_two_repair_limit(self) -> None:
        translations = self.write_translations(
            [
                {"index": 0, "source": "进攻边卫", "target": "Offensive Full-back"},
                {"index": 1, "delete": True},
            ]
        )
        applied = self.run_cli(
            "apply", "--run-dir", str(self.run_dir), "--translations", str(translations)
        )
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        manifest_path = self.run_dir / "run.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["render_count"] = 3
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        completed = self.run_cli("render", "--run-dir", str(self.run_dir), "--dry-run")
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(json.loads(completed.stdout)["code"], "repair_limit_reached")


if __name__ == "__main__":
    unittest.main()
