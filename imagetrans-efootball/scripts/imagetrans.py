#!/usr/bin/env python3
"""Deterministic local adapter for the imagetrans-efootball skill."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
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


def natural_key(path: Path) -> tuple[object, ...]:
    return tuple(int(part) if part.isdigit() else part for part in re.split(r"(\d+)", path.name))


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
    jdks = sorted(install.glob("jdk-*/Contents/Home"), key=natural_key, reverse=True)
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


def command_preflight(args: argparse.Namespace) -> None:
    if sys.platform != "darwin":
        raise CliError(
            "unsupported_platform",
            "imagetrans-efootball v1 supports macOS only.",
            platform=sys.platform,
        )
    install = resolve_install(args.imagetrans_dir)
    java, javafx = resolve_runtime(install)
    template = validate_files(install, javafx)
    version = java_version(java)
    emit(
        {
            "status": "ok",
            "imagetrans_dir": str(install),
            "jar": str(install / "ImageTrans.jar"),
            "java": str(java),
            "java_version": version,
            "javafx_lib": str(javafx),
            "template": str(template),
        }
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    preflight = subparsers.add_parser("preflight", help="Validate the local macOS ImageTrans runtime.")
    preflight.add_argument("--imagetrans-dir", help="Override the ImageTrans resources directory.")
    preflight.set_defaults(handler=command_preflight)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    try:
        args.handler(args)
    except CliError as error:
        fail(error)


if __name__ == "__main__":
    main()
