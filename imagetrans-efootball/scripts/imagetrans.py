#!/usr/bin/env python3
"""Deterministic local adapter for the imagetrans-efootball skill."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import NoReturn


DEFAULT_INSTALL = Path("/Applications/ImageTrans.app/Contents/Resources/ImageTrans")
TEMPLATE_NAME = "chinese-manhua"
REQUIRED_TEMPLATE_FILES = ("1.itp", "custom_workflow.json", "config.json")
REQUIRED_JAVAFX_JARS = (
    "javafx.base.jar",
    "javafx.controls.jar",
    "javafx.graphics.jar",
    "javafx.web.jar",
    "javafx.swing.jar",
)
DEFAULT_DOWNLOADS = Path("/Users/albert/Downloads")
WORK_ROOT_NAME = ".imagetrans-work"
MANIFEST_NAME = "run.json"
SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
JAVA_MODULES = "javafx.base,javafx.controls,javafx.graphics,javafx.web,javafx.swing"
JAVA_FLAGS = (
    "-Djava.library.path=./",
    "--add-modules",
    JAVA_MODULES,
    "--add-opens",
    "javafx.controls/com.sun.javafx.scene.control.skin=ALL-UNNAMED",
    "--add-exports",
    "javafx.base/com.sun.javafx.collections=ALL-UNNAMED",
    "--add-exports",
    "java.desktop/sun.awt=ALL-UNNAMED",
    "--add-exports",
    "java.desktop/com.sun.imageio.plugins.jpeg=ALL-UNNAMED",
    "--add-exports",
    "java.desktop/com.sun.imageio.plugins.png=ALL-UNNAMED",
    "--add-exports",
    "java.desktop/com.sun.imageio.plugins.bmp=ALL-UNNAMED",
    "--add-exports",
    "java.desktop/com.sun.imageio.plugins.gif=ALL-UNNAMED",
    "--add-exports",
    "java.desktop/com.sun.imageio.plugins.wbmp=ALL-UNNAMED",
    "--add-exports",
    "java.desktop/com.sun.imageio.spi=ALL-UNNAMED",
    "--add-opens",
    "java.desktop/com.sun.imageio.plugins.jpeg=ALL-UNNAMED",
)


class CliError(Exception):
    def __init__(self, code: str, message: str, **details: object) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


def emit(payload: dict[str, object]) -> None:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def fail(error: CliError) -> NoReturn:
    emit({"status": "error", "code": error.code, "message": error.message, **error.details})
    raise SystemExit(2)


def natural_key(value: str) -> tuple[object, ...]:
    return tuple(int(part) if part.isdigit() else part for part in re.split(r"(\d+)", value))


def resolve_install(explicit: str | None) -> Path:
    candidate = explicit or os.environ.get("IMAGETRANS_DIR")
    install = Path(candidate).expanduser() if candidate else DEFAULT_INSTALL
    install = install.resolve()
    if not install.is_dir():
        raise CliError(
            "imagetrans_not_found",
            "ImageTrans installation directory does not exist.",
            imagetrans_dir=str(install),
        )
    return install


def resolve_runtime(install: Path) -> tuple[Path, Path]:
    jdks = sorted(
        install.glob("jdk-*/Contents/Home"),
        key=lambda home: natural_key(home.parents[1].name),
        reverse=True,
    )
    for home in jdks:
        java = home / "bin/java"
        javafx = home / "javafx/lib"
        if java.is_file() and os.access(java, os.X_OK) and javafx.is_dir():
            return java, javafx
    raise CliError(
        "bundled_runtime_not_found",
        "No executable bundled Java runtime with JavaFX was found.",
        imagetrans_dir=str(install),
    )


def validate_files(install: Path, javafx: Path) -> Path:
    missing: list[str] = []
    jar = install / "ImageTrans.jar"
    if not jar.is_file():
        missing.append(str(jar))

    template = install / "templates" / TEMPLATE_NAME
    for name in REQUIRED_TEMPLATE_FILES:
        path = template / name
        if not path.is_file():
            missing.append(str(path))

    for name in REQUIRED_JAVAFX_JARS:
        path = javafx / name
        if not path.is_file():
            missing.append(str(path))

    if missing:
        raise CliError(
            "missing_installation_files",
            "ImageTrans is installed but required files are missing.",
            missing=missing,
        )
    return template


def java_version(java: Path) -> str:
    try:
        completed = subprocess.run(
            [str(java), "-version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CliError(
            "java_unavailable",
            "The bundled Java runtime could not be executed.",
            java=str(java),
            detail=str(exc),
        ) from exc
    if completed.returncode != 0:
        raise CliError(
            "java_unavailable",
            "The bundled Java runtime returned an error.",
            java=str(java),
            returncode=completed.returncode,
            detail=(completed.stderr or completed.stdout).strip(),
        )
    lines = (completed.stderr or completed.stdout).splitlines()
    return lines[0].strip() if lines else "unknown"


def inspect_runtime(explicit: str | None) -> dict[str, str]:
    if sys.platform != "darwin":
        raise CliError(
            "unsupported_platform",
            "imagetrans-efootball v1 supports macOS only.",
            platform=sys.platform,
        )
    install = resolve_install(explicit)
    java, javafx = resolve_runtime(install)
    template = validate_files(install, javafx)
    version = java_version(java)
    return {
        "imagetrans_dir": str(install),
        "jar": str(install / "ImageTrans.jar"),
        "java": str(java),
        "java_version": version,
        "javafx_lib": str(javafx),
        "template": str(template),
    }


def command_preflight(args: argparse.Namespace) -> None:
    emit({"status": "ok", **inspect_runtime(args.imagetrans_dir)})


def atomic_json(path: Path, payload: object) -> None:
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def collect_inputs(input_path: Path) -> list[Path]:
    resolved = input_path.expanduser().resolve()
    if resolved.is_file():
        if resolved.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
            raise CliError(
                "unsupported_input",
                "Input file is not a supported image.",
                input=str(resolved),
                supported=sorted(SUPPORTED_IMAGE_EXTENSIONS),
            )
        return [resolved]
    if resolved.is_dir():
        images = sorted(
            (
                path.resolve()
                for path in resolved.rglob("*")
                if path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
            ),
            key=lambda path: str(path).casefold(),
        )
        if images:
            return images
        raise CliError("no_images", "Input directory contains no supported images.", input=str(resolved))
    raise CliError("input_not_found", "Input path does not exist.", input=str(resolved))


def unique_name(name: str, used: set[str]) -> str:
    path = Path(name)
    candidate = path.name
    index = 2
    while candidate.casefold() in used:
        candidate = f"{path.stem}_{index}{path.suffix.lower()}"
        index += 1
    used.add(candidate.casefold())
    return candidate


def configure_ocr_template(template_dir: Path) -> None:
    workflow = [
        {
            "name": "ocr",
            "flow": ["Text detection", "Merge areas", "Sort"],
            "ocrInterval": 100,
            "detectionMethod": "0",
            "mergeOperation": "0",
            "scale": 0.5,
            "auto_remove_low_confidence_areas": False,
            "panel_detection_method": 0,
            "play_sound": False,
        }
    ]
    settings = {
        "sourceLang": "zh-CN",
        "targetLang": "en",
        "precisionMode": 1,
        "output_format": 0,
        "output_folder": "out",
    }
    atomic_json(template_dir / "custom_workflow.json", workflow)
    atomic_json(template_dir / "settings.json", settings)


def command_prepare(args: argparse.Namespace) -> None:
    runtime = inspect_runtime(args.imagetrans_dir)
    sources = collect_inputs(Path(args.input))
    downloads = Path(args.downloads_dir).expanduser().resolve()
    downloads.mkdir(parents=True, exist_ok=True)
    work_root = downloads / WORK_ROOT_NAME
    work_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=work_root)).resolve()

    try:
        template_dir = run_dir / "template"
        project_dir = run_dir / "project"
        shutil.copytree(runtime["template"], template_dir)
        configure_ocr_template(template_dir)
        project_dir.mkdir()
        used: set[str] = set()
        staged: list[dict[str, str]] = []
        for source in sources:
            staged_name = unique_name(source.name, used)
            staged_path = project_dir / staged_name
            shutil.copy2(source, staged_path)
            staged.append(
                {
                    "original": str(source),
                    "staged": str(staged_path),
                    "staged_name": staged_name,
                    "output_stem": source.stem,
                }
            )

        manifest: dict[str, object] = {
            "schema": 1,
            "run_dir": str(run_dir),
            "downloads_dir": str(downloads),
            "template_dir": str(template_dir),
            "project_dir": str(project_dir),
            "runtime": runtime,
            "inputs": staged,
        }
        atomic_json(run_dir / MANIFEST_NAME, manifest)
    except Exception:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise

    emit(
        {
            "status": "ok",
            "run_dir": str(run_dir),
            "manifest": str(run_dir / MANIFEST_NAME),
            "project": str(project_dir / "1.itp"),
            "inputs": staged,
        }
    )


def image_trans_command(runtime: dict[str, object], arguments: list[str]) -> list[str]:
    return [
        str(runtime["java"]),
        JAVA_FLAGS[0],
        "--module-path",
        str(runtime["javafx_lib"]),
        *JAVA_FLAGS[1:],
        "-jar",
        str(runtime["jar"]),
        *arguments,
    ]


def execute_image_trans(
    runtime: dict[str, object], arguments: list[str], timeout: int
) -> tuple[list[str], str]:
    command = image_trans_command(runtime, arguments)
    try:
        completed = subprocess.run(
            command,
            cwd=str(runtime["imagetrans_dir"]),
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CliError(
            "imagetrans_execution_failed",
            "ImageTrans could not complete the requested workflow.",
            command=command,
            detail=str(exc),
        ) from exc
    log = "\n".join(part for part in (completed.stdout, completed.stderr) if part).strip()
    if completed.returncode != 0:
        raise CliError(
            "imagetrans_execution_failed",
            "ImageTrans returned an error.",
            command=command,
            returncode=completed.returncode,
            log_tail=log[-4000:],
        )
    return command, log


def command_ocr(args: argparse.Namespace) -> None:
    run_dir, manifest = load_run(args.run_dir)
    runtime = manifest.get("runtime")
    if not isinstance(runtime, dict):
        raise CliError("invalid_run", "Run manifest contains no ImageTrans runtime.")
    template_dir = Path(str(manifest.get("template_dir", ""))).resolve()
    project_dir = Path(str(manifest.get("project_dir", ""))).resolve()
    if template_dir.parent != run_dir or project_dir.parent != run_dir:
        raise CliError("invalid_run", "Run manifest contains unsafe project paths.")
    command = image_trans_command(runtime, [str(template_dir), str(project_dir)])
    if args.dry_run:
        emit({"status": "ok", "dry_run": True, "command": command})
        return

    _, log = execute_image_trans(runtime, [str(template_dir), str(project_dir)], args.timeout)
    project = project_dir / "1.itp"
    try:
        data = json.loads(project.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CliError(
            "ocr_project_missing",
            "ImageTrans completed without a readable OCR project.",
            project=str(project),
            detail=str(exc),
        ) from exc
    images = data.get("images")
    if not isinstance(images, dict) or not images:
        raise CliError(
            "ocr_project_empty",
            "ImageTrans OCR project contains no imported images.",
            project=str(project),
        )
    emit(
        {
            "status": "ok",
            "project": str(project),
            "images": len(images),
            "boxes": sum(len(image.get("boxes", [])) for image in images.values()),
            "log_tail": log[-2000:],
        }
    )


def load_run(run_value: str) -> tuple[Path, dict[str, object]]:
    run_dir = Path(run_value).expanduser().resolve()
    manifest_path = run_dir / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CliError(
            "invalid_run",
            "Run directory does not contain a readable manifest.",
            run_dir=str(run_dir),
            detail=str(exc),
        ) from exc
    downloads = Path(str(manifest.get("downloads_dir", ""))).expanduser().resolve()
    expected_root = (downloads / WORK_ROOT_NAME).resolve()
    if run_dir.parent != expected_root or not run_dir.name.startswith("run-"):
        raise CliError(
            "unsafe_run_directory",
            "Refusing to operate on a directory outside the managed work root.",
            run_dir=str(run_dir),
            expected_root=str(expected_root),
        )
    if manifest.get("run_dir") != str(run_dir):
        raise CliError(
            "invalid_run",
            "Run manifest does not match its directory.",
            run_dir=str(run_dir),
        )
    return run_dir, manifest


def output_path(downloads: Path, stem: str, needs_review: bool, reserved: set[str]) -> Path:
    suffix = "_en_needs-review" if needs_review else "_en"
    base = f"{stem}{suffix}"
    candidate = downloads / f"{base}.png"
    index = 2
    while candidate.name.casefold() in reserved or candidate.exists():
        candidate = downloads / f"{base}_{index}.png"
        index += 1
    reserved.add(candidate.name.casefold())
    return candidate


def rendered_path(run_dir: Path, staged_name: str) -> Path:
    staged = Path(staged_name)
    project_dir = run_dir / "project"
    candidates = (
        project_dir / "out" / f"{staged.stem}.png",
        project_dir / "out" / staged.name,
    )
    for candidate in candidates:
        if candidate.is_file() and candidate.suffix.lower() == ".png":
            return candidate
    raise CliError(
        "rendered_png_missing",
        "ImageTrans did not produce the expected PNG.",
        staged_name=staged_name,
        checked=[str(path) for path in candidates],
    )


def command_finish(args: argparse.Namespace) -> None:
    run_dir, manifest = load_run(args.run_dir)
    downloads = Path(str(manifest["downloads_dir"])).resolve()
    inputs = manifest.get("inputs")
    if not isinstance(inputs, list) or not inputs:
        raise CliError("invalid_run", "Run manifest contains no inputs.", run_dir=str(run_dir))

    reserved: set[str] = set()
    plans: list[tuple[Path, Path]] = []
    for item in inputs:
        if not isinstance(item, dict):
            raise CliError("invalid_run", "Run manifest contains an invalid input record.")
        source = rendered_path(run_dir, str(item["staged_name"]))
        destination = output_path(downloads, str(item["output_stem"]), args.needs_review, reserved)
        plans.append((source, destination))

    created: list[Path] = []
    try:
        for source, destination in plans:
            temp = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
            try:
                shutil.copy2(source, temp)
                os.replace(temp, destination)
            finally:
                temp.unlink(missing_ok=True)
            created.append(destination)
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise

    shutil.rmtree(run_dir)
    emit(
        {
            "status": "ok",
            "needs_review": args.needs_review,
            "outputs": [str(destination) for _, destination in plans],
        }
    )


def command_cleanup(args: argparse.Namespace) -> None:
    run_dir, _ = load_run(args.run_dir)
    shutil.rmtree(run_dir)
    emit({"status": "ok", "removed": str(run_dir)})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    preflight = subparsers.add_parser("preflight", help="Validate the local macOS ImageTrans runtime.")
    preflight.add_argument("--imagetrans-dir", help="Override the ImageTrans resources directory.")
    preflight.set_defaults(handler=command_preflight)

    prepare = subparsers.add_parser("prepare", help="Stage image inputs in an isolated ImageTrans run.")
    prepare.add_argument("--input", required=True, help="Image file or directory to stage.")
    prepare.add_argument("--downloads-dir", default=str(DEFAULT_DOWNLOADS))
    prepare.add_argument("--imagetrans-dir", help="Override the ImageTrans resources directory.")
    prepare.set_defaults(handler=command_prepare)

    ocr = subparsers.add_parser("ocr", help="Run rapid OCR through ImageTrans template mode.")
    ocr.add_argument("--run-dir", required=True)
    ocr.add_argument("--timeout", type=int, default=300)
    ocr.add_argument("--dry-run", action="store_true")
    ocr.set_defaults(handler=command_ocr)

    finish = subparsers.add_parser("finish", help="Publish rendered PNGs and remove the run directory.")
    finish.add_argument("--run-dir", required=True)
    finish.add_argument("--needs-review", action="store_true")
    finish.set_defaults(handler=command_finish)

    cleanup = subparsers.add_parser("cleanup", help="Remove one validated managed run directory.")
    cleanup.add_argument("--run-dir", required=True)
    cleanup.set_defaults(handler=command_cleanup)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    try:
        args.handler(args)
    except CliError as error:
        fail(error)


if __name__ == "__main__":
    main()
