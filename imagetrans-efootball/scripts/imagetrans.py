#!/usr/bin/env python3
"""Deterministic local adapter for the imagetrans-efootball skill."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from numbers import Real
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
DEFAULT_CORRECTION_STORE = (
    Path.home() / "Library/Application Support/ImageTrans-skill/corrections.json"
)
WORK_ROOT_NAME = ".imagetrans-work"
MANIFEST_NAME = "run.json"
MAX_RENDER_COUNT = 3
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


def correction_key(source: str, context: str) -> tuple[str, str]:
    return source.strip(), " ".join(context.split()).casefold()


def correction_store_path(value: str | None) -> Path:
    return Path(value).expanduser().resolve() if value else DEFAULT_CORRECTION_STORE.resolve()


def load_corrections(path: Path) -> dict[str, object]:
    if not path.exists():
        return {"schema": 1, "corrections": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CliError(
            "correction_store_invalid",
            "The correction store is unreadable or malformed; it was left unchanged.",
            store=str(path),
            detail=str(exc),
        ) from exc
    records = payload.get("corrections") if isinstance(payload, dict) else None
    if not isinstance(payload, dict) or payload.get("schema") != 1 or not isinstance(records, list):
        raise CliError(
            "correction_store_invalid",
            "The correction store has an unsupported structure; it was left unchanged.",
            store=str(path),
        )
    seen: set[tuple[str, str]] = set()
    for record in records:
        if not isinstance(record, dict):
            raise CliError(
                "correction_store_invalid",
                "The correction store contains an invalid record; it was left unchanged.",
                store=str(path),
            )
        source = record.get("source")
        context = record.get("context")
        target = record.get("target")
        if not all(isinstance(item, str) and item.strip() for item in (source, context, target)):
            raise CliError(
                "correction_store_invalid",
                "The correction store contains an incomplete record; it was left unchanged.",
                store=str(path),
            )
        key = correction_key(source, context)
        if key in seen:
            raise CliError(
                "correction_store_invalid",
                "The correction store contains duplicate contextual keys; it was left unchanged.",
                store=str(path),
            )
        seen.add(key)
    return payload


def write_private_json(path: Path, payload: object) -> None:
    temp: Path | None = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        descriptor = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        os.chmod(path, 0o600)
    except OSError as exc:
        if temp is not None:
            temp.unlink(missing_ok=True)
        raise CliError(
            "correction_store_unwritable",
            "The correction store could not be updated.",
            store=str(path),
            detail=str(exc),
        ) from exc


def correction_arguments(parser: argparse.ArgumentParser, include_target: bool = False) -> None:
    parser.add_argument("--source", required=True)
    parser.add_argument("--context", required=True)
    if include_target:
        parser.add_argument("--target", required=True)
    parser.add_argument("--store", help="Override the correction store path for testing.")


def validated_correction_fields(args: argparse.Namespace) -> tuple[str, str, str | None]:
    source = args.source.strip()
    context = " ".join(args.context.split())
    target_value = getattr(args, "target", None)
    target = target_value.strip() if isinstance(target_value, str) else None
    if not source or not context or (target_value is not None and not target):
        raise CliError(
            "invalid_correction",
            "Correction source, context, and target values must be non-empty.",
        )
    return source, context, target


def command_correction_lookup(args: argparse.Namespace) -> None:
    source, context, _ = validated_correction_fields(args)
    path = correction_store_path(args.store)
    payload = load_corrections(path)
    key = correction_key(source, context)
    for record in payload["corrections"]:
        if correction_key(record["source"], record["context"]) == key:
            emit({"status": "ok", "found": True, "store": str(path), "correction": record})
            return
    emit({"status": "ok", "found": False, "store": str(path)})


def command_correction_list(args: argparse.Namespace) -> None:
    path = correction_store_path(args.store)
    payload = load_corrections(path)
    emit(
        {
            "status": "ok",
            "store": str(path),
            "corrections": payload["corrections"],
        }
    )


def command_correction_set(args: argparse.Namespace) -> None:
    source, context, target = validated_correction_fields(args)
    path = correction_store_path(args.store)
    payload = load_corrections(path)
    records = payload["corrections"]
    key = correction_key(source, context)
    replacement = {
        "source": source,
        "context": context,
        "target": target,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    replaced = False
    for index, record in enumerate(records):
        if correction_key(record["source"], record["context"]) == key:
            records[index] = replacement
            replaced = True
            break
    if not replaced:
        records.append(replacement)
    write_private_json(path, payload)
    emit(
        {
            "status": "ok",
            "store": str(path),
            "replaced": replaced,
            "correction": replacement,
        }
    )


def command_correction_forget(args: argparse.Namespace) -> None:
    source, context, _ = validated_correction_fields(args)
    path = correction_store_path(args.store)
    payload = load_corrections(path)
    key = correction_key(source, context)
    records = payload["corrections"]
    kept = [
        record
        for record in records
        if correction_key(record["source"], record["context"]) != key
    ]
    removed = len(kept) != len(records)
    if removed:
        payload["corrections"] = kept
        write_private_json(path, payload)
    emit({"status": "ok", "store": str(path), "removed": removed})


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
        "precisionMode": 0,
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


def project_path(run_dir: Path, manifest: dict[str, object]) -> Path:
    project_dir = Path(str(manifest.get("project_dir", ""))).resolve()
    if project_dir.parent != run_dir:
        raise CliError("invalid_run", "Run manifest contains an unsafe project directory.")
    return project_dir / "1.itp"


def load_project(run_dir: Path, manifest: dict[str, object]) -> tuple[Path, dict[str, object]]:
    path = project_path(run_dir, manifest)
    try:
        project = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CliError(
            "invalid_project",
            "ImageTrans project is missing or malformed.",
            project=str(path),
            detail=str(exc),
        ) from exc
    if not isinstance(project, dict) or not isinstance(project.get("images"), dict):
        raise CliError("invalid_project", "ImageTrans project contains no image map.", project=str(path))
    return path, project


def command_extract(args: argparse.Namespace) -> None:
    run_dir, manifest = load_run(args.run_dir)
    path, project = load_project(run_dir, manifest)
    images: list[dict[str, object]] = []
    box_count = 0
    for image_name, image in project["images"].items():
        boxes = image.get("boxes", []) if isinstance(image, dict) else []
        if not isinstance(boxes, list):
            raise CliError("invalid_project", "Image record contains an invalid box list.", image=image_name)
        exported: list[dict[str, object]] = []
        for index, box in enumerate(boxes):
            if not isinstance(box, dict):
                raise CliError("invalid_project", "Project contains an invalid text box.", image=image_name)
            exported.append(
                {
                    "index": index,
                    "source": str(box.get("text", "")),
                    "target": str(box.get("target") or ""),
                    "geometry": box.get("geometry", {}),
                    "font_size": box.get("suitableSize"),
                    "text_color": parsed_color(box.get("textColor")),
                    "background_color": parsed_color(box.get("bgColor")),
                }
            )
        box_count += len(exported)
        images.append({"name": image_name, "boxes": exported})

    payload: dict[str, object] = {
        "schema": 1,
        "run_dir": str(run_dir),
        "project": str(path),
        "images": images,
    }
    if args.output:
        output = Path(args.output).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(output, payload)
        emit({"status": "ok", "output": str(output), "images": len(images), "boxes": box_count})
    else:
        emit(payload)


def validated_geometry(value: object) -> dict[str, Real]:
    if not isinstance(value, dict):
        raise CliError("invalid_translations", "Text box geometry must be an object.")
    geometry: dict[str, Real] = {}
    for key in ("X", "Y", "width", "height"):
        item = value.get(key)
        if isinstance(item, bool) or not isinstance(item, Real):
            raise CliError("invalid_translations", f"Geometry field {key} must be numeric.")
        if key in {"X", "Y"} and item < 0:
            raise CliError("invalid_translations", f"Geometry field {key} cannot be negative.")
        if key in {"width", "height"} and item <= 0:
            raise CliError("invalid_translations", f"Geometry field {key} must be positive.")
        geometry[key] = item
    return geometry


def parsed_color(value: object) -> list[int] | None:
    if not isinstance(value, str):
        return None
    parts = value.split(",")
    try:
        channels = [float(part.strip()) for part in parts]
    except ValueError:
        return None
    if (
        len(channels) != 3
        or any(not math.isfinite(channel) for channel in channels)
        or any(channel < 0 or channel > 255 for channel in channels)
    ):
        return None
    return [round(channel) for channel in channels]


def validated_color(value: object, field: str) -> str:
    if (
        not isinstance(value, list)
        or len(value) != 3
        or any(isinstance(channel, bool) or not isinstance(channel, int) for channel in value)
        or any(channel < 0 or channel > 255 for channel in value)
    ):
        raise CliError(
            "invalid_translations",
            f"{field} must be an array of three integer channels from 0 to 255.",
        )
    return ",".join(str(channel) for channel in value)


def validated_translation_box(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise CliError("invalid_translations", "Each translation box must be an object.")
    index = value.get("index")
    if index is not None and (isinstance(index, bool) or not isinstance(index, int) or index < 0):
        raise CliError("invalid_translations", "Box index must be a non-negative integer or null.")
    if value.get("delete") is True:
        if index is None:
            raise CliError("invalid_translations", "A new box cannot be marked for deletion.")
        return {"index": index, "delete": True}

    source = value.get("source")
    target = value.get("target")
    if not isinstance(source, str) or not source.strip():
        raise CliError("invalid_translations", "Every retained box requires non-empty source text.")
    if not isinstance(target, str) or not target.strip():
        raise CliError("invalid_translations", "Every retained box requires non-empty target text.")
    result: dict[str, object] = {"index": index, "source": source, "target": target}
    geometry = value.get("geometry")
    if geometry is not None:
        result["geometry"] = validated_geometry(geometry)
    elif index is None:
        raise CliError("invalid_translations", "A new text box requires geometry.")
    font_size = value.get("font_size")
    if font_size is not None:
        if isinstance(font_size, bool) or not isinstance(font_size, Real) or font_size <= 0:
            raise CliError("invalid_translations", "font_size must be a positive number.")
        result["font_size"] = font_size
    for field in ("text_color", "background_color"):
        if field in value and value[field] is not None:
            result[field] = validated_color(value[field], field)
    return result


def new_project_box(record: dict[str, object]) -> dict[str, object]:
    return {
        "suitableSize": record.get("font_size", 18),
        "bgColor": record.get("background_color", "255,255,255"),
        "verticalBaseLineShift": 0,
        "geometry": record["geometry"],
        "text": record["source"],
        "textColor": record.get("text_color", "0,0,0"),
        "target": record["target"],
    }


def command_apply(args: argparse.Namespace) -> None:
    run_dir, manifest = load_run(args.run_dir)
    path, project = load_project(run_dir, manifest)
    translations_path = Path(args.translations).expanduser().resolve()
    try:
        payload = json.loads(translations_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CliError(
            "invalid_translations",
            "Translation file is missing or malformed.",
            translations=str(translations_path),
            detail=str(exc),
        ) from exc
    supplied_images = payload.get("images") if isinstance(payload, dict) else None
    if not isinstance(supplied_images, list):
        raise CliError("invalid_translations", "Translation file must contain an images list.")

    project_images: dict[str, object] = project["images"]
    supplied_names: set[str] = set()
    updated = deleted = added = 0
    for supplied_image in supplied_images:
        if not isinstance(supplied_image, dict) or not isinstance(supplied_image.get("name"), str):
            raise CliError("invalid_translations", "Each translated image requires a name.")
        name = supplied_image["name"]
        if name in supplied_names or name not in project_images:
            raise CliError("invalid_translations", "Translation references a duplicate or unknown image.", image=name)
        supplied_names.add(name)
        image = project_images[name]
        if not isinstance(image, dict) or not isinstance(image.get("boxes"), list):
            raise CliError("invalid_project", "Project image contains no valid box list.", image=name)
        boxes: list[object] = image["boxes"]
        records_value = supplied_image.get("boxes")
        if not isinstance(records_value, list):
            raise CliError("invalid_translations", "Each translated image requires a boxes list.", image=name)
        records = [validated_translation_box(record) for record in records_value]

        existing_indexes = [record["index"] for record in records if record["index"] is not None]
        if len(existing_indexes) != len(set(existing_indexes)):
            raise CliError("invalid_translations", "A box index appears more than once.", image=name)
        if set(existing_indexes) != set(range(len(boxes))):
            raise CliError(
                "incomplete_translations",
                "Every existing OCR box must be translated or deleted.",
                image=name,
                expected=list(range(len(boxes))),
                supplied=sorted(existing_indexes),
            )

        delete_indexes: list[int] = []
        new_boxes: list[dict[str, object]] = []
        for record in records:
            index = record["index"]
            if index is None:
                new_boxes.append(new_project_box(record))
                added += 1
                continue
            if record.get("delete") is True:
                delete_indexes.append(index)
                deleted += 1
                continue
            box = boxes[index]
            if not isinstance(box, dict):
                raise CliError("invalid_project", "Project contains an invalid text box.", image=name)
            box["text"] = record["source"]
            box["target"] = record["target"]
            box["textColor"] = record.get("text_color", "0,0,0")
            if "background_color" in record:
                box["bgColor"] = record["background_color"]
            if "geometry" in record:
                box["geometry"] = record["geometry"]
            if "font_size" in record:
                box["suitableSize"] = record["font_size"]
            updated += 1
        for index in sorted(delete_indexes, reverse=True):
            del boxes[index]
        boxes.extend(new_boxes)

    if supplied_names != set(project_images):
        raise CliError(
            "incomplete_translations",
            "Every project image must appear in the translation file.",
            expected=sorted(project_images),
            supplied=sorted(supplied_names),
        )

    project["dirPath"] = str(path.parent)
    settings = project.setdefault("settings", {})
    if not isinstance(settings, dict):
        raise CliError("invalid_project", "Project settings are invalid.")
    settings.update({"targetLang": "en", "output_format": 0, "output_folder": "out", "precisionMode": 0})
    ui_settings = project.setdefault("UISettings", {})
    if not isinstance(ui_settings, dict):
        raise CliError("invalid_project", "Project UI settings are invalid.")
    ui_settings["precisionMode"] = False
    atomic_json(path, project)
    emit(
        {
            "status": "ok",
            "project": str(path),
            "updated": updated,
            "deleted": deleted,
            "added": added,
        }
    )


def configure_render_workflow(project_dir: Path, detect_background: bool) -> None:
    flow = ["Generate translated pictures"]
    if detect_background:
        flow.insert(0, "Detect background color")
    workflow = [
        {
            "name": "render",
            "flow": flow,
            "play_sound": False,
        }
    ]
    settings = {
        "sourceLang": "zh-CN",
        "targetLang": "en",
        "precisionMode": 0,
        "output_format": 0,
        "output_folder": "out",
    }
    atomic_json(project_dir / "custom_workflow.json", workflow)
    atomic_json(project_dir / "settings.json", settings)


def validate_render_targets(project: dict[str, object]) -> int:
    translated = 0
    images = project["images"]
    for image_name, image in images.items():
        boxes = image.get("boxes") if isinstance(image, dict) else None
        if not isinstance(boxes, list) or not boxes:
            raise CliError(
                "render_not_ready",
                "Every image requires at least one reviewed text box before rendering.",
                image=image_name,
            )
        for index, box in enumerate(boxes):
            target = box.get("target") if isinstance(box, dict) else None
            if not isinstance(target, str) or not target.strip():
                raise CliError(
                    "render_not_ready",
                    "Every retained text box requires a target before rendering.",
                    image=image_name,
                    index=index,
                )
            translated += 1
    return translated


def command_render(args: argparse.Namespace) -> None:
    run_dir, manifest = load_run(args.run_dir)
    path, project = load_project(run_dir, manifest)
    translated = validate_render_targets(project)
    render_count = manifest.get("render_count", 0)
    if not isinstance(render_count, int) or render_count < 0:
        raise CliError("invalid_run", "Run manifest contains an invalid render count.")
    if render_count >= MAX_RENDER_COUNT:
        raise CliError(
            "repair_limit_reached",
            "The initial render and two targeted repair renders have already been used.",
            render_count=render_count,
        )
    runtime = manifest.get("runtime")
    if not isinstance(runtime, dict):
        raise CliError("invalid_run", "Run manifest contains no ImageTrans runtime.")
    project_dir = path.parent
    configure_render_workflow(project_dir, detect_background=render_count == 0)
    command = image_trans_command(runtime, [str(path), "0", "workflow"])
    if args.dry_run:
        emit(
            {
                "status": "ok",
                "dry_run": True,
                "translated_boxes": translated,
                "command": command,
            }
        )
        return

    output_dir = project_dir / "out"
    if output_dir.exists():
        shutil.rmtree(output_dir)
    _, log = execute_image_trans(runtime, [str(path), "0", "workflow"], args.timeout)
    rendered: list[tuple[str, Path]] = []
    for item in manifest.get("inputs", []):
        if not isinstance(item, dict):
            raise CliError("invalid_run", "Run manifest contains an invalid input record.")
        staged_name = str(item["staged_name"])
        rendered.append((staged_name, rendered_path(run_dir, staged_name)))

    render_index = render_count + 1
    snapshot_dir = run_dir / "renders" / str(render_index)
    try:
        snapshot_dir.mkdir(parents=True, exist_ok=False)
        for staged_name, source in rendered:
            shutil.copy2(source, snapshot_dir / f"{Path(staged_name).stem}.png")
    except Exception:
        shutil.rmtree(snapshot_dir, ignore_errors=True)
        raise

    manifest["render_count"] = render_index
    atomic_json(run_dir / MANIFEST_NAME, manifest)
    emit(
        {
            "status": "ok",
            "render_count": manifest["render_count"],
            "translated_boxes": translated,
            "outputs": [str(snapshot_dir / f"{Path(name).stem}.png") for name, _ in rendered],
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


def rendered_path(run_dir: Path, staged_name: str, render_index: int | None = None) -> Path:
    staged = Path(staged_name)
    base = run_dir / "renders" / str(render_index) if render_index is not None else run_dir / "project/out"
    candidates = (
        base / f"{staged.stem}.png",
        base / staged.name,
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
    render_count = manifest.get("render_count", 0)
    if not isinstance(render_count, int) or render_count < 1:
        raise CliError("finish_not_ready", "No completed ImageTrans render is available.")
    render_index = args.render_index or render_count
    if render_index < 1 or render_index > render_count:
        raise CliError(
            "invalid_render_index",
            "The selected render snapshot does not exist.",
            render_index=render_index,
            render_count=render_count,
        )

    reserved: set[str] = set()
    plans: list[tuple[Path, Path]] = []
    for item in inputs:
        if not isinstance(item, dict):
            raise CliError("invalid_run", "Run manifest contains an invalid input record.")
        source = rendered_path(run_dir, str(item["staged_name"]), render_index)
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
            "render_index": render_index,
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

    extract = subparsers.add_parser("extract", help="Export OCR boxes for visual review and translation.")
    extract.add_argument("--run-dir", required=True)
    extract.add_argument("--output", help="Write the editable translation JSON to this path.")
    extract.set_defaults(handler=command_extract)

    apply = subparsers.add_parser("apply", help="Validate and inject reviewed source and target boxes.")
    apply.add_argument("--run-dir", required=True)
    apply.add_argument("--translations", required=True)
    apply.set_defaults(handler=command_apply)

    render = subparsers.add_parser("render", help="Render reviewed targets with ImageTrans.")
    render.add_argument("--run-dir", required=True)
    render.add_argument("--timeout", type=int, default=300)
    render.add_argument("--dry-run", action="store_true")
    render.set_defaults(handler=command_render)

    finish = subparsers.add_parser("finish", help="Publish rendered PNGs and remove the run directory.")
    finish.add_argument("--run-dir", required=True)
    finish.add_argument("--render-index", type=int, help="Publish the best inspected render snapshot.")
    qa = finish.add_mutually_exclusive_group(required=True)
    qa.add_argument("--qa-pass", action="store_true")
    qa.add_argument("--needs-review", action="store_true")
    finish.set_defaults(handler=command_finish)

    cleanup = subparsers.add_parser("cleanup", help="Remove one validated managed run directory.")
    cleanup.add_argument("--run-dir", required=True)
    cleanup.set_defaults(handler=command_cleanup)

    correction_lookup = subparsers.add_parser(
        "correction-lookup", help="Look up one explicit contextual user correction."
    )
    correction_arguments(correction_lookup)
    correction_lookup.set_defaults(handler=command_correction_lookup)

    correction_list = subparsers.add_parser(
        "correction-list", help="Read the validated contextual correction store once."
    )
    correction_list.add_argument("--store", help="Override the correction store path for testing.")
    correction_list.set_defaults(handler=command_correction_list)

    correction_set = subparsers.add_parser(
        "correction-set", help="Atomically add or replace one contextual user correction."
    )
    correction_arguments(correction_set, include_target=True)
    correction_set.set_defaults(handler=command_correction_set)

    correction_forget = subparsers.add_parser(
        "correction-forget", help="Delete one explicit contextual user correction."
    )
    correction_arguments(correction_forget)
    correction_forget.set_defaults(handler=command_correction_forget)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    try:
        args.handler(args)
    except CliError as error:
        fail(error)


if __name__ == "__main__":
    main()
