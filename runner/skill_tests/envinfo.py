from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

PACKAGES = (
    "openpyxl", "python-pptx", "python-docx", "pdfplumber", "pdf2image",
    "Pillow", "lxml", "defusedxml", "PyYAML", "playwright",
)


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


def collect() -> dict[str, str]:
    versions: dict[str, str] = {
        "os": f"{platform.system()} {platform.release()} ({_os_pretty()})",
        "arch": platform.machine(),
        "python": sys.version.split()[0],
    }
    mapping = {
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
    for pkg in PACKAGES:
        try:
            versions[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            continue
    return versions


def summarize(versions: dict[str, str]) -> str:
    parts = [
        versions.get("os", ""),
        versions.get("arch", ""),
        f"Python {versions['python']}" if "python" in versions else "",
        versions.get("libreoffice", ""),
        versions.get("pandoc", ""),
        versions.get("pdftotext", ""),
        f"Chromium {versions['chromium']}" if "chromium" in versions else "",
    ]
    parts.extend(f"{pkg} {versions[pkg]}" for pkg in PACKAGES if pkg in versions)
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
