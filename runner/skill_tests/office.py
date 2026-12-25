import zipfile
from pathlib import Path


def repack(unpacked: Path, dest: Path) -> None:
    dest.unlink(missing_ok=True)
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file in sorted(unpacked.rglob("*")):
            if file.is_file():
                zf.write(file, file.relative_to(unpacked).as_posix())
