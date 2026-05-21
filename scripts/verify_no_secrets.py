from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_NAMES = {".env"}
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"AKLT[A-Za-z0-9_-]{16,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{20,}"),
    re.compile(r"OPENAI_API_KEY\s*=\s*(?!你的|请填写|$)[A-Za-z0-9._-]{12,}"),
]


def scan_file(path: Path) -> list[str]:
    issues: list[str] = []
    if path.name in FORBIDDEN_NAMES:
        issues.append(f"禁止包含配置文件：{path}")
    if path.suffix.lower() == ".zip" and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if Path(name).name in FORBIDDEN_NAMES:
                    issues.append(f"压缩包包含 .env：{name}")
                if name.endswith((".py", ".js", ".json", ".env", ".txt", ".md")):
                    try:
                        text = archive.read(name).decode("utf-8", errors="ignore")
                    except Exception:
                        continue
                    for pattern in SECRET_PATTERNS:
                        if pattern.search(text):
                            issues.append(f"压缩包疑似包含密钥片段：{name}")
                            break
    elif path.suffix.lower() in {".py", ".js", ".json", ".env", ".txt", ".md"}:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                issues.append(f"文件疑似包含密钥片段：{path}")
                break
    return issues


def main() -> None:
    paths = [Path(arg) for arg in sys.argv[1:]]
    if not paths:
        paths = [ROOT / "dist"]
    issues: list[str] = []
    for path in paths:
        if not path.exists():
            continue
        if path.is_file():
            issues.extend(scan_file(path))
        else:
            for child in path.rglob("*"):
                if child.is_file():
                    issues.extend(scan_file(child))
    if issues:
        print("\n".join(issues))
        raise SystemExit(1)
    print("未发现 .env 或明显密钥片段。")


if __name__ == "__main__":
    main()
