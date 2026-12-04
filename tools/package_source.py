"""Create a clean open-source source archive.

Usage:
    python tools/package_source.py

The archive contains the runnable source tree, vendored Windows binaries,
documentation, tests, CI config and screenshots, but excludes local build
artifacts, runtime data and caches.
"""

from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.paths import APP_VERSION  # noqa: E402

PACKAGE_NAME = f"AndroidMirror-OpenSource-v{APP_VERSION}"
OUTPUT = ROOT / "dist" / f"{PACKAGE_NAME}.zip"

EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    ".idea",
    ".vscode",
    "__pycache__",
    "build",
    "dist",
    "open-source",
    "source-package",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".log", ".spec", ".tmp", ".zip"}
EXCLUDED_NAMES = {"Thumbs.db", "desktop.ini", ".DS_Store"}


def should_include(path: Path) -> bool:
    if path.name in EXCLUDED_NAMES:
        return False
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    for part in path.parts:
        if part in EXCLUDED_DIRS or part.startswith(".runtime"):
            return False
    return path.is_file()


def main() -> int:
    if not (ROOT / "app.py").is_file():
        print(f"not a project root: {ROOT}", file=sys.stderr)
        return 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    if OUTPUT.exists():
        OUTPUT.unlink()

    files = sorted(
        path
        for path in ROOT.rglob("*")
        if should_include(path)
    )
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            relative = path.relative_to(ROOT)
            archive.write(path, f"{PACKAGE_NAME}/{relative.as_posix()}")

    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    print(f"Created {OUTPUT}")
    print(f"Files: {len(files)}")
    print(f"Size : {OUTPUT.stat().st_size:,} bytes")
    print(f"SHA256: {digest.upper()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
