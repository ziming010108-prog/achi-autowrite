from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence

from fastapi import HTTPException
from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook

from app.ai_matcher import AIMatcher, MatchResult, SourceField
from app.document_parser import FillMapping, FillSlot, apply_fills, detect_fill_slots, ensure_supported, extract_source_text


@dataclass
class FillDocumentResult:
    output_name: str
    output_path: Path
    match_result: MatchResult
    slots: List[FillSlot]
    fills: List[FillMapping]
    filled_text: str
    document_preview: dict

    @property
    def mode(self) -> str:
        return self.match_result.mode

    @property
    def warning(self) -> str:
        return self.match_result.warning

    @property
    def source_fields(self) -> List[SourceField]:
        return self.match_result.source_fields

    def to_response_payload(self) -> dict:
        return {
            "downloadName": self.output_name,
            "mode": self.mode,
            "warning": self.warning,
            "sourceFields": [field.to_dict() for field in self.source_fields],
            "slots": [slot.to_dict() for slot in self.slots],
            "fills": [fill.to_dict() for fill in self.fills],
            "filledText": self.filled_text,
            "documentPreview": self.document_preview,
        }


async def fill_document_pair(
    source_paths: Path | Sequence[Path],
    template_path: Path,
    output_path: Path,
    output_name: str,
    require_ai: bool = False,
) -> FillDocumentResult:
    try:
        normalized_source_paths = [source_paths] if isinstance(source_paths, Path) else list(source_paths)
        source_text = "\n\n".join(
            f"【参考资料：{path.name}】\n{extract_source_text(path)}" for path in normalized_source_paths
        )
        slots = detect_fill_slots(template_path)
        if not source_text.strip():
            raise HTTPException(status_code=422, detail="完整资料中没有识别到可用文本。")
        if not slots:
            raise HTTPException(status_code=422, detail="待填写资料中没有识别到明显待填位置。")

        matcher = AIMatcher()
        match_result = await matcher.match(source_text, slots, require_ai=require_ai)
        applied_fills = [fill for fill in match_result.fills if fill.value and fill.confidence >= 0.55]
        apply_fills(template_path, output_path, applied_fills)
        filled_text = extract_source_text(output_path)
        document_preview = build_document_preview(output_path)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"处理失败：{exc}") from exc

    return FillDocumentResult(
        output_name=output_name,
        output_path=output_path,
        match_result=match_result,
        slots=slots,
        fills=applied_fills,
        filled_text=filled_text,
        document_preview=document_preview,
    )


def build_document_preview(path: Path) -> dict:
    ext = ensure_supported(path)
    if ext == ".docx":
        return build_docx_preview(path)
    if ext == ".xlsx":
        return build_xlsx_preview(path)
    return {"type": "unknown", "blocks": []}


def build_docx_preview(path: Path) -> dict:
    doc = Document(path)
    blocks = []
    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            paragraph = Paragraph(child, doc)
            text = clean_preview_text(paragraph.text)
            if text:
                blocks.append({"type": "paragraph", "text": text})
        elif isinstance(child, CT_Tbl):
            table = Table(child, doc)
            rows = []
            for row in table.rows:
                cells = [clean_preview_text(cell.text) for cell in row.cells]
                if any(cells):
                    rows.append(cells)
            if rows:
                blocks.append({"type": "table", "rows": rows})
    return {"type": "docx", "blocks": blocks}


def build_xlsx_preview(path: Path) -> dict:
    wb = load_workbook(path, data_only=True)
    sheets = []
    for ws in wb.worksheets:
        max_row = min(ws.max_row, 120)
        max_col = min(ws.max_column, 30)
        rows = []
        for row_index in range(1, max_row + 1):
            row_values = []
            has_value = False
            for col_index in range(1, max_col + 1):
                value = ws.cell(row=row_index, column=col_index).value
                text = clean_preview_text(value)
                row_values.append(text)
                has_value = has_value or bool(text)
            if has_value:
                rows.append(row_values)
        sheets.append({"name": ws.title, "rows": rows})
    return {"type": "xlsx", "sheets": sheets}


def clean_preview_text(value) -> str:
    return " ".join(str(value or "").split())
