from __future__ import annotations

import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
PACKAGE = DIST / "archi-doc-fill-assistant-local-plugin-0.1.0.zip"

INCLUDE = [
    ".codex-plugin",
    "app",
    "scripts",
    "skills",
    "static",
    "tests",
    "test_cases_formal",
    "README.md",
    "requirements.txt",
    ".env.example",
    ".gitignore",
]

EXCLUDE_NAMES = {
    ".env",
    ".DS_Store",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "dist",
    "build-backend",
    "dist-backend",
}


def should_skip(path: Path) -> bool:
    return any(part in EXCLUDE_NAMES for part in path.parts)


def main() -> None:
    DIST.mkdir(exist_ok=True)
    if PACKAGE.exists():
        PACKAGE.unlink()
    with zipfile.ZipFile(PACKAGE, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for item in INCLUDE:
            path = ROOT / item
            if not path.exists():
                continue
            if path.is_file():
                archive.write(path, path.relative_to(ROOT))
                continue
            for child in path.rglob("*"):
                relative = child.relative_to(ROOT)
                if child.is_file() and not should_skip(relative):
                    archive.write(child, relative)
    print(PACKAGE)
    print(f"大小：{PACKAGE.stat().st_size / 1024 / 1024:.2f} MB")


if __name__ == "__main__":
    main()
