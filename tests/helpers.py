from __future__ import annotations

from pathlib import Path


def make_fake_install(root: Path) -> Path:
    install = root / "ImageTrans"
    template = install / "templates/chinese-manhua"
    template.mkdir(parents=True)
    (template / "1.itp").write_text("{}", encoding="utf-8")
    (template / "custom_workflow.json").write_text("[]", encoding="utf-8")
    (template / "config.json").write_text("{}", encoding="utf-8")
    (install / "ImageTrans.jar").write_bytes(b"jar")

    home = install / "jdk-23/Contents/Home"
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
    return install
