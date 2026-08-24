from __future__ import annotations

import json
import struct
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
EVAL_ROOT = REPO_ROOT / "evals"


class EvalTests(unittest.TestCase):
    def test_public_eval_manifest_references_valid_png_fixtures(self) -> None:
        payload = json.loads((EVAL_ROOT / "evals.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["schema"], 1)
        self.assertEqual(payload["skill"], "imagetrans-translation")
        identifiers: set[str] = set()
        for case in payload["evals"]:
            self.assertNotIn(case["id"], identifiers)
            identifiers.add(case["id"])
            self.assertTrue(case["prompt"].strip())
            self.assertTrue(case["acceptance"])
            for relative in case["files"]:
                fixture = EVAL_ROOT / relative
                self.assertEqual(fixture.suffix, ".png")
                self.assertTrue(fixture.is_file(), fixture)
                with fixture.open("rb") as stream:
                    self.assertEqual(stream.read(8), b"\x89PNG\r\n\x1a\n")
                    length = struct.unpack(">I", stream.read(4))[0]
                    self.assertEqual(stream.read(4), b"IHDR")
                    width, height = struct.unpack(">II", stream.read(8))
                self.assertEqual(length, 13)
                self.assertGreater(width, 0)
                self.assertGreater(height, 0)

    def test_private_corpus_policy_ignores_real_data(self) -> None:
        rules = (EVAL_ROOT / "private/.gitignore").read_text(encoding="utf-8").splitlines()
        self.assertEqual(rules[0], "*")
        self.assertIn("!.gitignore", rules)
        self.assertIn("!manifest.example.json", rules)
        example = json.loads(
            (EVAL_ROOT / "private/manifest.example.json").read_text(encoding="utf-8")
        )
        self.assertEqual(example["schema"], 1)
        self.assertTrue(example["cases"])


if __name__ == "__main__":
    unittest.main()
