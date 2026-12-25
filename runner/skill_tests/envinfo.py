from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path


def _cmd_version(args: list[str]) -> str | None:
    exe = shutil.which(args[0])
    if not exe:
        return None
    try:
        proc = subprocess.run(args, text=True, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = (proc.stdout or proc.stderr or "").strip().splitlines()
    return text[0] if text else exe


def _pkg(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def collect() -> dict[str, str]:
    versions: dict[str, str] = {
        "os": f"{platform.system()} {platform.release()} ({_os_pretty()})",
        "arch": platform.machine(),
        "python": sys.version.split()[0],
    }
    mapping = {
        "node": ["node", "--version"],
        "npm": ["npm", "--version"],
        "libreoffice": ["soffice", "--version"],
        "pandoc": ["pandoc", "--version"],
        "pdftotext": ["pdftotext", "-v"],
        "pdftoppm": ["pdftoppm", "-v"],
        "zip": ["zip", "-v"],
        "chrome": ["google-chrome", "--version"],
        "git": ["git", "--version"],
    }
    for key, cmd in mapping.items():
        value = _cmd_version(cmd)
        if value:
            versions[key] = value
    for pkg in [
        "openpyxl",
        "pandas",
        "python-pptx",
        "python-docx",
        "Pillow",
        "lxml",
        "defusedxml",
        "pdfplumber",
        "pypdf",
        "pdf2image",
        "reportlab",
        "PyYAML",
        "playwright",
    ]:
        value = _pkg(pkg)
        if value:
            versions[pkg] = value
    return versions


def summarize(versions: dict[str, str], extra: list[str] | None = None) -> str:
    parts = [
        versions.get("os", ""),
        versions.get("arch", ""),
        f"Python {versions['python']}" if "python" in versions else "",
        f"Node {versions['node']}" if "node" in versions else "",
        versions.get("libreoffice", ""),
        versions.get("pandoc", ""),
        versions.get("pdftotext", ""),
        f"Chromium {versions['chromium']}" if "chromium" in versions else "",
    ]
    for key in [
        "openpyxl",
        "pandas",
        "python-pptx",
        "python-docx",
        "pdfplumber",
        "pypdf",
        "pdf2image",
        "reportlab",
        "Pillow",
        "lxml",
        "defusedxml",
        "PyYAML",
        "playwright",
    ]:
        if key in versions:
            parts.append(f"{key} {versions[key]}")
    if extra:
        parts.extend(extra)
    return "；".join(p for p in parts if p)


def _os_pretty() -> str:
    path = Path("/etc/os-release")
    if not path.exists():
        return platform.platform()
    data = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            data[k] = v.strip('"')
    return data.get("PRETTY_NAME", platform.platform())


def today() -> str:
    from datetime import date

    return date.today().isoformat()


def offline_requested() -> bool:
    return os.environ.get("SKILL_TESTS_OFFLINE", "") in {"1", "true", "yes"}
