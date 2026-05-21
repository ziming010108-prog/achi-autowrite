from __future__ import annotations

import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List, Optional

from docx import Document
from docx.document import Document as DocxDocument
from docx.table import _Cell, Table
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


SUPPORTED_TARGET_EXTENSIONS = {".docx", ".xlsx"}
SUPPORTED_SOURCE_EXTENSIONS = {".docx", ".xlsx", ".pdf"}
BLANK_RE = re.compile(r"[_＿]{2,}|[…]{2,}|\.{3,}")
TRAILING_LABEL_RE = re.compile(r"(.{1,40}[：:])\s*$")
TITLE_GAP_RE = re.compile(r"(自动填写表|复核清单|汇总表|资料台账|^.{2,30}表$|^.{2,30}清单$)")


@dataclass
class FillSlot:
    id: str
    file_type: str
    kind: str
    context: str
    label_hint: str
    location: dict

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class FillMapping:
    slot_id: str
    value: str
    source_field: str
    confidence: float
    reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def ensure_supported(path: Path) -> str:
    ext = path.suffix.lower()
    if ext not in SUPPORTED_TARGET_EXTENSIONS:
        raise ValueError(f"暂不支持的文件类型：{ext}，请上传 .docx 或 .xlsx")
    return ext


def ensure_supported_source(path: Path) -> str:
    ext = path.suffix.lower()
    if ext not in SUPPORTED_SOURCE_EXTENSIONS:
        raise ValueError(f"暂不支持的参考资料类型：{ext}，请上传 .docx、.xlsx 或 .pdf")
    return ext


def extract_source_text(path: Path) -> str:
    ext = ensure_supported_source(path)
    if ext == ".docx":
        return "\n".join(_extract_docx_lines(path))
    if ext == ".xlsx":
        return "\n".join(_extract_xlsx_lines(path))
    if ext == ".pdf":
        return "\n".join(_extract_pdf_lines(path))
    raise ValueError("unsupported file type")


def detect_fill_slots(path: Path) -> List[FillSlot]:
    ext = ensure_supported(path)
    if ext == ".docx":
        return _detect_docx_slots(path)
    if ext == ".xlsx":
        return _detect_xlsx_slots(path)
    raise ValueError("unsupported file type")


def apply_fills(template_path: Path, output_path: Path, fills: Iterable[FillMapping]) -> None:
    ext = ensure_supported(template_path)
    usable_fills = [fill for fill in fills if fill.value and fill.confidence >= 0.55]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if ext == ".docx":
        _apply_docx_fills(template_path, usable_fills)
    elif ext == ".xlsx":
        _apply_xlsx_fills(template_path, usable_fills)
    if output_path != template_path:
        shutil.copy2(template_path, output_path)


def _extract_docx_lines(path: Path) -> List[str]:
    doc = Document(path)
    lines: List[str] = []
    for paragraph in doc.paragraphs:
        text = _clean(paragraph.text)
        if text:
            lines.append(text)
    for table_index, table in enumerate(doc.tables, start=1):
        for row_index, row in enumerate(table.rows, start=1):
            cells = [_clean(cell.text) for cell in row.cells]
            row_text = " | ".join(cell for cell in cells if cell)
            if row_text:
                lines.append(f"表{table_index} 第{row_index}行：{row_text}")
    return lines


def _extract_xlsx_lines(path: Path) -> List[str]:
    wb = load_workbook(path, data_only=True)
    lines: List[str] = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            cells = []
            for cell in row:
                value = _cell_text(cell.value)
                if value:
                    cells.append(f"{cell.coordinate}={value}")
            if cells:
                lines.append(f"{ws.title}: " + " | ".join(cells))
    return lines


def _extract_pdf_lines(path: Path) -> List[str]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError("PDF 解析依赖未安装，请先安装 pypdf。") from exc

    reader = PdfReader(str(path))
    lines: List[str] = []
    for page_index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        for line in text.splitlines():
            clean = _clean(line)
            if clean:
                lines.append(f"PDF第{page_index}页：{clean}")
    return lines


def _detect_docx_slots(path: Path) -> List[FillSlot]:
    doc = Document(path)
    slots: List[FillSlot] = []

    for paragraph_index, paragraph in enumerate(doc.paragraphs):
        text = _clean(paragraph.text)
        if not text:
            continue
        kind = _text_slot_kind(text)
        if kind:
            slots.append(
                FillSlot(
                    id=f"docx:p:{paragraph_index}",
                    file_type="docx",
                    kind=kind,
                    context=text,
                    label_hint=_label_hint(text),
                    location={"paragraph_index": paragraph_index},
                )
            )

    for table_index, table in enumerate(doc.tables):
        for row_index, row in enumerate(table.rows):
            row_texts = [_clean(cell.text) for cell in row.cells]
            for col_index, cell in enumerate(row.cells):
                text = _clean(cell.text)
                left = row_texts[col_index - 1] if col_index > 0 else ""
                above = _clean(table.rows[row_index - 1].cells[col_index].text) if row_index > 0 else ""
                context_parts = [
                    f"当前单元格：{text or '空白'}",
                    f"左侧：{left}" if left else "",
                    f"上方：{above}" if above else "",
                    "本行：" + " | ".join(item for item in row_texts if item),
                ]
                context = "；".join(item for item in context_parts if item)
                if not text and (left or above):
                    if row == 1 and left and not above and TITLE_GAP_RE.search(left):
                        continue
                    slots.append(
                        FillSlot(
                            id=f"docx:cell:{table_index}:{row_index}:{col_index}",
                            file_type="docx",
                            kind="empty_cell",
                            context=context,
                            label_hint=left or above,
                            location={
                                "table_index": table_index,
                                "row_index": row_index,
                                "col_index": col_index,
                            },
                        )
                    )
                elif _text_slot_kind(text):
                    slots.append(
                        FillSlot(
                            id=f"docx:cell-text:{table_index}:{row_index}:{col_index}",
                            file_type="docx",
                            kind=_text_slot_kind(text) or "text_blank",
                            context=context,
                            label_hint=_label_hint(text) or left or above,
                            location={
                                "table_index": table_index,
                                "row_index": row_index,
                                "col_index": col_index,
                            },
                        )
                    )
    return _dedupe_slots(slots)


def _is_merged_cell(ws, row: int, col: int) -> bool:
    """检查单元格是否为合并单元格的一部分"""
    for merged_range in ws.merged_cells.ranges:
        if merged_range.min_row <= row <= merged_range.max_row and merged_range.min_col <= col <= merged_range.max_col:
            return True
    return False


def _detect_xlsx_slots(path: Path) -> List[FillSlot]:
    wb = load_workbook(path)
    slots: List[FillSlot] = []
    for ws in wb.worksheets:
        max_row = min(ws.max_row, 200)
        max_col = min(ws.max_column + 1, 80)
        for row in range(1, max_row + 1):
            for col in range(1, max_col + 1):
                if _is_merged_cell(ws, row, col):
                    continue
                cell = ws.cell(row=row, column=col)
                text = _cell_text(cell.value)
                left = _nearest_left_text(ws, row, col)
                above = _nearest_above_text(ws, row, col)
                label_hint = _xlsx_label_hint(left, above)
                address = f"{get_column_letter(col)}{row}"
                context_parts = [
                    f"工作表：{ws.title}",
                    f"单元格：{address}",
                    f"当前值：{text or '空白'}",
                    f"左侧：{left}" if left else "",
                    f"上方：{above}" if above else "",
                ]
                context = "；".join(item for item in context_parts if item)
                if not text and (left or above):
                    if row == 1 and left and not above and TITLE_GAP_RE.search(left):
                        continue
                    slots.append(
                        FillSlot(
                            id=f"xlsx:cell:{ws.title}:{address}",
                            file_type="xlsx",
                            kind="empty_cell",
                            context=context,
                            label_hint=label_hint,
                            location={"sheet": ws.title, "cell": address},
                        )
                    )
                elif _text_slot_kind(text):
                    slots.append(
                        FillSlot(
                            id=f"xlsx:text:{ws.title}:{address}",
                            file_type="xlsx",
                            kind=_text_slot_kind(text) or "text_blank",
                            context=context,
                            label_hint=_label_hint(text),
                            location={"sheet": ws.title, "cell": address},
                        )
                    )
    return _dedupe_slots(slots)


def _nearest_left_text(ws, row: int, col: int) -> str:
    for candidate_col in range(col - 1, 0, -1):
        value = _cell_text(ws.cell(row=row, column=candidate_col).value)
        if value:
            return value
    return ""


def _nearest_above_text(ws, row: int, col: int) -> str:
    for candidate_row in range(row - 1, 0, -1):
        value = _cell_text(ws.cell(row=candidate_row, column=col).value)
        if value:
            return value
    return ""


def _xlsx_label_hint(left: str, above: str) -> str:
    if left and above in {"负责人", "项目负责人", "证书编号", "注册号"}:
        return f"{left}{above}"
    return left or above


def _apply_docx_fills(path: Path, fills: Iterable[FillMapping]) -> None:
    doc = Document(path)
    fill_by_id = {fill.slot_id: fill for fill in fills}

    for paragraph_index, paragraph in enumerate(doc.paragraphs):
        fill = fill_by_id.get(f"docx:p:{paragraph_index}")
        if fill:
            _replace_paragraph_text(paragraph, _filled_text(paragraph.text, fill.value))

    for table_index, table in enumerate(doc.tables):
        for row_index, row in enumerate(table.rows):
            for col_index, cell in enumerate(row.cells):
                empty_fill = fill_by_id.get(f"docx:cell:{table_index}:{row_index}:{col_index}")
                text_fill = fill_by_id.get(f"docx:cell-text:{table_index}:{row_index}:{col_index}")
                if empty_fill:
                    cell.text = empty_fill.value
                elif text_fill:
                    cell.text = _filled_text(cell.text, text_fill.value)

    doc.save(path)


def _apply_xlsx_fills(path: Path, fills: Iterable[FillMapping]) -> None:
    wb = load_workbook(path)
    for fill in fills:
        parts = fill.slot_id.split(":", 3)
        if len(parts) != 4 or parts[0] != "xlsx":
            continue
        kind = parts[1]
        sheet = parts[2]
        address = parts[3]
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        cell = ws[address]
        if _is_merged_cell(ws, cell.row, cell.col_idx):
            continue
        if kind == "cell":
            cell.value = fill.value
        elif kind == "text":
            cell.value = _filled_text(str(cell.value or ""), fill.value)
    wb.save(path)


def _filled_text(original: str, value: str) -> str:
    text = str(original or "")
    if BLANK_RE.search(text):
        return BLANK_RE.sub(value, text, count=1)
    if TRAILING_LABEL_RE.search(text):
        return text + value
    return value


def _replace_paragraph_text(paragraph: Paragraph, text: str) -> None:
    if paragraph.runs:
        paragraph.runs[0].text = text
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(text)


def _text_slot_kind(text: str) -> Optional[str]:
    if BLANK_RE.search(text):
        return "inline_blank"
    if TRAILING_LABEL_RE.search(text):
        return "trailing_label"
    return None


def _label_hint(text: str) -> str:
    cleaned = _clean(text)
    if not cleaned:
        return ""
    if BLANK_RE.search(cleaned):
        return _clean(BLANK_RE.split(cleaned, maxsplit=1)[0]).rstrip("：:")
    match = TRAILING_LABEL_RE.search(cleaned)
    if match:
        return _clean(match.group(1).rstrip("：:"))
    return cleaned[:40]


def _dedupe_slots(slots: List[FillSlot]) -> List[FillSlot]:
    seen = set()
    result = []
    for slot in slots:
        key = slot.id
        if key not in seen:
            result.append(slot)
            seen.add(key)
    return result


def _cell_text(value) -> str:
    if value is None:
        return ""
    return _clean(str(value))


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip())


def iter_block_items(parent) -> Iterable[object]:
    # Reserved for future nested-table handling.
    if isinstance(parent, DocxDocument):
        for paragraph in parent.paragraphs:
            yield paragraph
        for table in parent.tables:
            yield table
    elif isinstance(parent, _Cell):
        for paragraph in parent.paragraphs:
            yield paragraph
        for table in parent.tables:
            yield table
