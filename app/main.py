from __future__ import annotations

import base64
import os
import platform
import shutil
import subprocess
import tempfile
import uuid
import sys
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.document_parser import ensure_supported, ensure_supported_source
from app.fill_service import fill_document_pair


def resource_path(relative_path: str) -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / relative_path
    return Path(__file__).resolve().parent.parent / relative_path


BASE_DIR = resource_path("")
STATIC_DIR = BASE_DIR / "static"
JOB_DIR = Path(tempfile.gettempdir()) / "archi_doc_fill_jobs"
JOB_DIR.mkdir(parents=True, exist_ok=True)

MIME_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

app = FastAPI(title="建筑项目资料自动填写助手")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class FillPathsRequest(BaseModel):
    sourcePaths: list[str]
    templatePath: str


class OpenFileRequest(BaseModel):
    path: str


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.post("/api/select-sources")
async def select_sources():
    paths = choose_files(
        prompt="选择参考资料（最多 3 个，支持 Word/PDF/Excel）",
        multiple=True,
        allowed_extensions={".docx", ".xlsx", ".pdf"},
    )
    paths = paths[:3]
    if not paths:
        return {"files": []}
    for path in paths:
        try:
            ensure_supported_source(path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"files": [file_info(path) for path in paths]}


@app.post("/api/select-template")
async def select_template():
    paths = choose_files(
        prompt="选择待填写资料（支持 Word/Excel）",
        multiple=False,
        allowed_extensions={".docx", ".xlsx"},
    )
    if not paths:
        return {"file": None}
    path = paths[0]
    try:
        ensure_supported(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"file": file_info(path)}


@app.post("/api/open-file")
async def open_file(request: OpenFileRequest):
    path = safe_existing_path(request.path)
    open_system_file(path)
    return {"ok": True}


@app.post("/api/stage-files")
async def stage_files(
    role: str = Form(...),
    files: List[UploadFile] = File(...),
):
    role = role.strip().lower()
    if role not in {"source", "template"}:
        raise HTTPException(status_code=400, detail="未知文件类型。")
    if not files:
        raise HTTPException(status_code=400, detail="请选择文件。")
    if role == "source" and len(files) > 3:
        raise HTTPException(status_code=400, detail="参考资料最多上传 3 个文件。")
    if role == "template" and len(files) != 1:
        raise HTTPException(status_code=400, detail="待填写资料一次只能选择 1 个文件。")

    job_id = uuid.uuid4().hex
    job_path = JOB_DIR / "staged" / job_id
    job_path.mkdir(parents=True, exist_ok=True)
    staged_paths: list[Path] = []

    for index, file in enumerate(files, start=1):
        suffix = Path(file.filename or "").suffix.lower()
        try:
            if role == "source":
                ensure_supported_source(Path(f"source{suffix}"))
            else:
                ensure_supported(Path(f"template{suffix}"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        safe_name = safe_upload_name(file.filename or f"{role}_{index}{suffix}")
        staged_path = unique_child_path(job_path, safe_name)
        staged_path.write_bytes(await file.read())
        staged_paths.append(staged_path)

    return {
        "files": [file_info(path) for path in staged_paths],
        "paths": [str(path) for path in staged_paths],
        "staged": True,
    }


@app.post("/api/fill-paths")
async def fill_documents_by_paths(request: FillPathsRequest):
    if not request.sourcePaths:
        raise HTTPException(status_code=400, detail="请至少选择 1 份参考资料。")
    if len(request.sourcePaths) > 3:
        raise HTTPException(status_code=400, detail="参考资料最多上传 3 个文件。")

    source_paths = [safe_existing_path(path) for path in request.sourcePaths]
    template_path = safe_existing_path(request.templatePath)
    try:
        for path in source_paths:
            ensure_supported_source(path)
        template_suffix = ensure_supported(template_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    backup_path = create_backup(template_path)
    job_id = uuid.uuid4().hex
    job_path = JOB_DIR / job_id
    job_path.mkdir(parents=True, exist_ok=True)
    output_name = f"已填写_{template_path.stem}{template_suffix}"
    output_path = job_path / output_name

    result = await fill_document_pair(source_paths, template_path, output_path, output_name, require_ai=True)
    file_bytes = template_path.read_bytes()
    return {
        **result.to_response_payload(),
        "jobId": job_id,
        "mimeType": MIME_TYPES.get(template_suffix, "application/octet-stream"),
        "fileBase64": base64.b64encode(file_bytes).decode("ascii"),
        "writtenPath": str(template_path),
        "backupPath": str(backup_path),
    }


@app.post("/api/fill")
async def fill_documents(
    source_files: Optional[List[UploadFile]] = File(default=None),
    source_file: Optional[UploadFile] = File(default=None),
    template_file: UploadFile = File(...),
):
    uploaded_sources = list(source_files or [])
    if source_file is not None:
        uploaded_sources.append(source_file)
    if not uploaded_sources:
        raise HTTPException(status_code=400, detail="请至少选择 1 份参考资料。")
    if len(uploaded_sources) > 3:
        raise HTTPException(status_code=400, detail="参考资料最多上传 3 个文件。")

    template_suffix = Path(template_file.filename or "").suffix.lower()
    try:
        for file in uploaded_sources:
            ensure_supported_source(Path(file.filename or "source"))
        ensure_supported(Path(f"template{template_suffix}"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id = uuid.uuid4().hex
    job_path = JOB_DIR / job_id
    job_path.mkdir(parents=True, exist_ok=True)
    source_paths: list[Path] = []
    template_path = job_path / f"template{template_suffix}"
    output_name = f"已填写_{Path(template_file.filename or 'template').stem}{template_suffix}"
    output_path = job_path / output_name

    for index, file in enumerate(uploaded_sources, start=1):
        suffix = Path(file.filename or "").suffix.lower()
        source_path = job_path / f"source_{index}{suffix}"
        source_path.write_bytes(await file.read())
        source_paths.append(source_path)
    template_path.write_bytes(await template_file.read())

    result = await fill_document_pair(source_paths, template_path, output_path, output_name, require_ai=True)
    file_bytes = output_path.read_bytes()
    return {
        **result.to_response_payload(),
        "jobId": job_id,
        "mimeType": MIME_TYPES.get(template_suffix, "application/octet-stream"),
        "fileBase64": base64.b64encode(file_bytes).decode("ascii"),
        "sourcePaths": [str(p) for p in source_paths],
        "templatePath": str(template_path),
        "outputPath": str(output_path),
    }


def file_info(path: Path) -> dict:
    return {
        "name": path.name,
        "path": str(path),
        "size": path.stat().st_size,
        "suffix": path.suffix.lower(),
    }


def safe_existing_path(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail=f"文件不存在：{value}")
    return path


def create_backup(path: Path) -> Path:
    backup_path = path.with_name(f"{path.name}.bak")
    counter = 1
    while backup_path.exists():
        backup_path = path.with_name(f"{path.name}.bak.{counter}")
        counter += 1
    shutil.copy2(path, backup_path)
    return backup_path


def safe_upload_name(value: str) -> str:
    name = Path(value).name.strip() or "upload"
    return name.replace("/", "_").replace("\\", "_")


def unique_child_path(directory: Path, filename: str) -> Path:
    path = directory / filename
    if not path.exists():
        return path
    stem = path.stem
    suffix = path.suffix
    counter = 1
    while True:
        candidate = directory / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def open_system_file(path: Path) -> None:
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.Popen(["open", str(path)])
        elif system == "Windows":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"打开文件失败：{exc}") from exc


def choose_files(prompt: str, multiple: bool, allowed_extensions: set[str]) -> list[Path]:
    if platform.system() == "Darwin":
        return choose_files_macos(prompt, multiple, allowed_extensions)
    return choose_files_tk(prompt, multiple, allowed_extensions)


def choose_files_macos(prompt: str, multiple: bool, allowed_extensions: set[str]) -> list[Path]:
    multiple_clause = "with multiple selections allowed" if multiple else ""
    script = f'''
set chosenFiles to choose file with prompt "{prompt}" {multiple_clause}
set outputText to ""
if class of chosenFiles is list then
    repeat with chosenFile in chosenFiles
        set outputText to outputText & POSIX path of chosenFile & linefeed
    end repeat
else
    set outputText to POSIX path of chosenFiles
end if
return outputText
'''
    try:
        result = subprocess.run(["osascript", "-e", script], check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        if exc.returncode == 1:
            return []
        raise HTTPException(status_code=500, detail=f"选择文件失败：{exc.stderr.strip()}") from exc
    paths = [Path(line).expanduser().resolve() for line in result.stdout.splitlines() if line.strip()]
    return [path for path in paths if path.suffix.lower() in allowed_extensions]


def choose_files_tk(prompt: str, multiple: bool, allowed_extensions: set[str]) -> list[Path]:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"当前环境不支持系统文件选择器：{exc}") from exc

    root = tk.Tk()
    root.withdraw()
    filetypes = [("支持的文件", " ".join(f"*{ext}" for ext in sorted(allowed_extensions)))]
    try:
        if multiple:
            selected = filedialog.askopenfilenames(title=prompt, filetypes=filetypes)
            return [Path(path).expanduser().resolve() for path in selected]
        selected = filedialog.askopenfilename(title=prompt, filetypes=filetypes)
        return [Path(selected).expanduser().resolve()] if selected else []
    finally:
        root.destroy()
