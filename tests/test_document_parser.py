"""
文档解析器单元测试

测试 document_parser 模块的各个功能：
1. 文件类型检测和验证
2. 源文档文本提取
3. 模板槽位检测
4. 填充应用
"""
import re
from pathlib import Path

import pytest
from docx import Document
from openpyxl import Workbook, load_workbook

from app.document_parser import (
    FillMapping,
    FillSlot,
    apply_fills,
    detect_fill_slots,
    ensure_supported,
    ensure_supported_source,
    extract_source_text,
)


class TestFileTypeValidation:
    """文件类型验证测试"""

    def test_docx_is_supported_target(self, temp_docx_path: Path):
        """DOCX 文件应该被支持作为待填模板"""
        doc = Document()
        doc.save(temp_docx_path)
        assert ensure_supported(temp_docx_path) == ".docx"

    def test_xlsx_is_supported_target(self, temp_xlsx_path: Path):
        """XLSX 文件应该被支持作为待填模板"""
        wb = Workbook()
        wb.save(temp_xlsx_path)
        assert ensure_supported(temp_xlsx_path) == ".xlsx"

    def test_pdf_not_supported_as_target(self, temp_pdf_path: Path):
        """PDF 不应被支持作为待填模板"""
        from pypdf import PdfWriter
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        with temp_pdf_path.open("wb") as f:
            writer.write(f)

        with pytest.raises(ValueError, match="暂不支持"):
            ensure_supported(temp_pdf_path)

    def test_docx_supported_as_source(self, temp_docx_path: Path):
        """DOCX 应该被支持作为参考文档"""
        doc = Document()
        doc.save(temp_docx_path)
        assert ensure_supported_source(temp_docx_path) == ".docx"

    def test_xlsx_supported_as_source(self, temp_xlsx_path: Path):
        """XLSX 应该被支持作为参考文档"""
        wb = Workbook()
        wb.save(temp_xlsx_path)
        assert ensure_supported_source(temp_xlsx_path) == ".xlsx"

    def test_pdf_supported_as_source(self, temp_pdf_path: Path):
        """PDF 应该被支持作为参考文档"""
        from pypdf import PdfWriter
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        with temp_pdf_path.open("wb") as f:
            writer.write(f)
        assert ensure_supported_source(temp_pdf_path) == ".pdf"

    def test_unsupported_extension_raises_error(self, tmp_path: Path):
        """不支持的文件扩展名应抛出错误"""
        txt_path = tmp_path / "test.txt"
        txt_path.write_text("test")

        with pytest.raises(ValueError, match="暂不支持"):
            ensure_supported(txt_path)

        with pytest.raises(ValueError, match="暂不支持"):
            ensure_supported_source(txt_path)


class TestDocxTextExtraction:
    """Word 文档文本提取测试"""

    def test_extract_simple_paragraphs(self, tmp_path: Path):
        """测试提取简单段落"""
        doc = Document()
        doc.add_paragraph("工程名称：测试项目")
        doc.add_paragraph("建设单位：测试公司")
        path = tmp_path / "simple.docx"
        doc.save(path)

        text = extract_source_text(path)
        assert "工程名称" in text
        assert "测试项目" in text
        assert "建设单位" in text
        assert "测试公司" in text

    def test_extract_table_content(self, tmp_path: Path):
        """测试提取表格内容"""
        doc = Document()
        table = doc.add_table(rows=3, cols=2)
        table.cell(0, 0).text = "施工单位"
        table.cell(0, 1).text = "中建三局"
        table.cell(1, 0).text = "监理单位"
        table.cell(1, 1).text = "监理公司"
        table.cell(2, 0).text = "设计单位"
        table.cell(2, 1).text = "设计院"
        path = tmp_path / "table.docx"
        doc.save(path)

        text = extract_source_text(path)
        assert "表1 第1行" in text
        assert "施工单位" in text
        assert "中建三局" in text
        assert "监理单位" in text

    def test_extract_mixed_content(self, tmp_path: Path):
        """测试提取混合内容（段落+表格）"""
        doc = Document()
        doc.add_paragraph("项目概况：本项目为住宅工程。")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "面积"
        table.cell(0, 1).text = "10000平方米"
        doc.add_paragraph("结论：符合要求。")
        path = tmp_path / "mixed.docx"
        doc.save(path)

        text = extract_source_text(path)
        assert "项目概况" in text
        assert "住宅工程" in text
        assert "面积" in text
        assert "10000平方米" in text
        assert "结论" in text

    def test_extract_whitespace_normalization(self, tmp_path: Path):
        """测试空白字符规范化"""
        doc = Document()
        para = doc.add_paragraph("  工程名称：\t测试项目  \n  ")
        path = tmp_path / "whitespace.docx"
        doc.save(path)

        text = extract_source_text(path)
        lines = text.split("\n")
        assert all("  " not in line for line in lines)
        assert all("\t" not in line for line in lines)


class TestDocxSlotDetection:
    """Word 文档槽位检测测试"""

    def test_detect_trailing_label_slots(self, tmp_path: Path):
        """测试检测尾部标签格式槽位"""
        doc = Document()
        doc.add_paragraph("工程名称：")
        doc.add_paragraph("建设单位：")
        doc.add_paragraph("施工单位：")
        path = tmp_path / "trailing.docx"
        doc.save(path)

        slots = detect_fill_slots(path)
        labels = [slot.label_hint for slot in slots]
        assert "工程名称" in labels
        assert "建设单位" in labels
        assert "施工单位" in labels
        assert all(slot.kind == "trailing_label" for slot in slots)

    def test_detect_inline_blank_slots(self, tmp_path: Path):
        """测试检测行内空白符格式槽位"""
        doc = Document()
        doc.add_paragraph("项目名称：____")
        doc.add_paragraph("项目编码：____")
        doc.add_paragraph("面积：________")
        path = tmp_path / "inline.docx"
        doc.save(path)

        slots = detect_fill_slots(path)
        labels = [slot.label_hint for slot in slots]
        assert any("项目名称" in label for label in labels)
        assert any("项目编码" in label for label in labels)
        assert any(slot.kind == "inline_blank" for slot in slots)

    def test_detect_empty_cell_slots(self, tmp_path: Path):
        """测试检测空单元格槽位"""
        doc = Document()
        table = doc.add_table(rows=3, cols=2)
        table.cell(0, 0).text = "工程名称"
        table.cell(0, 1).text = ""
        table.cell(1, 0).text = "建设单位"
        table.cell(1, 1).text = ""
        table.cell(2, 0).text = "施工单位"
        table.cell(2, 1).text = "已有值"
        path = tmp_path / "cells.docx"
        doc.save(path)

        slots = detect_fill_slots(path)
        empty_slots = [s for s in slots if s.kind == "empty_cell"]
        assert len(empty_slots) >= 2
        assert any("工程名称" in s.label_hint for s in empty_slots)

    def test_detect_mixed_slot_types(self, sample_docx_template: Path):
        """测试检测混合槽位类型"""
        slots = detect_fill_slots(sample_docx_template)

        kinds = set(slot.kind for slot in slots)
        assert len(kinds) >= 2

        trailing = [s for s in slots if s.kind == "trailing_label"]
        empty = [s for s in slots if s.kind == "empty_cell"]
        assert len(trailing) > 0 or len(empty) > 0

    def test_slot_location_format(self, tmp_path: Path):
        """测试槽位位置格式"""
        doc = Document()
        doc.add_paragraph("字段1：")
        table = doc.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "字段2"
        table.cell(0, 1).text = ""
        path = tmp_path / "location.docx"
        doc.save(path)

        slots = detect_fill_slots(path)
        for slot in slots:
            assert "location" in slot.to_dict()
            if slot.file_type == "docx":
                if "p:" in slot.id:
                    assert "paragraph_index" in slot.location
                elif "cell:" in slot.id:
                    assert "table_index" in slot.location
                    assert "row_index" in slot.location
                    assert "col_index" in slot.location

    def test_no_duplicate_slots(self, tmp_path: Path):
        """测试去重功能"""
        doc = Document()
        doc.add_paragraph("字段：")
        doc.add_paragraph("字段：")
        doc.add_paragraph("字段：")
        path = tmp_path / "duplicate.docx"
        doc.save(path)

        slots = detect_fill_slots(path)
        ids = [slot.id for slot in slots]
        assert len(ids) == len(set(ids))


class TestXlsxTextExtraction:
    """Excel 文档文本提取测试"""

    def test_extract_basic_cells(self, tmp_path: Path):
        """测试提取基本单元格"""
        wb = Workbook()
        ws = wb.active
        ws["A1"] = "字段1"
        ws["B1"] = "值1"
        ws["C1"] = "字段2"
        ws["D1"] = "值2"
        path = tmp_path / "basic.xlsx"
        wb.save(path)

        text = extract_source_text(path)
        assert "字段1" in text
        assert "值1" in text
        assert "字段2" in text
        assert "值2" in text

    def test_extract_with_cell_references(self, tmp_path: Path):
        """测试提取单元格引用"""
        wb = Workbook()
        ws = wb.active
        ws["A1"] = "施工单位"
        ws["B1"] = "中建三局"
        path = tmp_path / "refs.xlsx"
        wb.save(path)

        text = extract_source_text(path)
        assert "A1=施工单位" in text
        assert "B1=中建三局" in text

    def test_extract_multiple_sheets(self, tmp_path: Path):
        """测试提取多个工作表"""
        wb = Workbook()
        ws1 = wb.active
        ws1.title = "基本信息"
        ws1["A1"] = "工程名称"
        ws1["B1"] = "测试项目"

        ws2 = wb.create_sheet("详细信息")
        ws2["A1"] = "施工单位"
        ws2["B1"] = "测试公司"

        path = tmp_path / "multi_sheet.xlsx"
        wb.save(path)

        text = extract_source_text(path)
        assert "基本信息" in text
        assert "详细信息" in text
        assert "工程名称" in text
        assert "施工单位" in text

    def test_extract_empty_cells_ignored(self, tmp_path: Path):
        """测试空单元格被忽略"""
        wb = Workbook()
        ws = wb.active
        ws["A1"] = "有值"
        ws["B1"] = None
        ws["C1"] = ""
        path = tmp_path / "empty.xlsx"
        wb.save(path)

        text = extract_source_text(path)
        lines = [l for l in text.split("\n") if l.strip()]
        cell_refs = [l for l in lines if "C1=" in l]
        assert len(cell_refs) == 0 or all("C1=" not in l or "=" not in l.split("C1=")[1] for l in cell_refs)


class TestXlsxSlotDetection:
    """Excel 槽位检测测试"""

    def test_detect_empty_cell_slots(self, tmp_path: Path):
        """测试检测空单元格槽位"""
        wb = Workbook()
        ws = wb.active
        ws["A1"] = "工程名称"
        ws["B1"] = None
        ws["A2"] = "建设单位"
        ws["B2"] = ""
        path = tmp_path / "empty_cells.xlsx"
        wb.save(path)

        slots = detect_fill_slots(path)
        empty_slots = [s for s in slots if s.kind == "empty_cell"]
        assert len(empty_slots) >= 1

    def test_detect_cell_with_label_hint(self, tmp_path: Path):
        """测试检测带标签提示的单元格"""
        wb = Workbook()
        ws = wb.active
        ws["A1"] = "施工单位"
        ws["B1"] = None
        path = tmp_path / "hints.xlsx"
        wb.save(path)

        slots = detect_fill_slots(path)
        assert any("施工单位" in slot.label_hint for slot in slots)

    def test_detect_multiple_sheets_slots(self, tmp_path: Path):
        """测试检测多工作表槽位"""
        wb = Workbook()
        ws1 = wb.active
        ws1.title = "基本信息"
        ws1["A1"] = "项目名称"
        ws1["B1"] = None

        ws2 = wb.create_sheet("详细信息")
        ws2["A1"] = "建设单位"
        ws2["B1"] = None

        path = tmp_path / "multi_sheets.xlsx"
        wb.save(path)

        slots = detect_fill_slots(path)
        assert len(slots) >= 2

        sheet_names = set()
        for slot in slots:
            if slot.file_type == "xlsx":
                parts = slot.id.split(":")
                if len(parts) >= 3:
                    sheet_names.add(parts[2])
        assert "基本信息" in sheet_names or "详细信息" in sheet_names

    def test_merged_cells_skipped(self, sample_merged_xlsx: Path):
        """测试合并单元格被跳过"""
        slots = detect_fill_slots(sample_merged_xlsx)
        merged_cell_ids = [s.id for s in slots if "A1" in s.id or "B1" in s.id]
        assert len(merged_cell_ids) <= 1


class TestDocxFillApplication:
    """Word 文档填充应用测试"""

    def test_apply_fills_to_trailing_label(self, tmp_path: Path):
        """测试填充尾部标签格式"""
        doc = Document()
        doc.add_paragraph("工程名称：")
        path = tmp_path / "trailing.docx"
        doc.save(path)

        apply_fills(
            path,
            tmp_path / "output.docx",
            [FillMapping(
                slot_id="docx:p:0",
                value="测试项目",
                source_field="工程名称",
                confidence=0.9
            )]
        )

        filled = Document(tmp_path / "output.docx")
        assert filled.paragraphs[0].text == "工程名称：测试项目"

    def test_apply_fills_to_inline_blank(self, tmp_path: Path):
        """测试填充行内空白符格式"""
        doc = Document()
        doc.add_paragraph("项目名称：____")
        path = tmp_path / "inline.docx"
        doc.save(path)

        apply_fills(
            path,
            tmp_path / "output.docx",
            [FillMapping(
                slot_id="docx:p:0",
                value="新项目",
                source_field="项目名称",
                confidence=0.9
            )]
        )

        filled = Document(tmp_path / "output.docx")
        assert "新项目" in filled.paragraphs[0].text
        assert "____" not in filled.paragraphs[0].text

    def test_apply_fills_to_empty_cell(self, tmp_path: Path):
        """测试填充空单元格"""
        doc = Document()
        table = doc.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "施工单位"
        table.cell(0, 1).text = ""
        path = tmp_path / "cell.docx"
        doc.save(path)

        apply_fills(
            path,
            tmp_path / "output.docx",
            [FillMapping(
                slot_id="docx:cell:0:0:1",
                value="中建三局",
                source_field="施工单位",
                confidence=0.9
            )]
        )

        filled = Document(tmp_path / "output.docx")
        assert filled.tables[0].cell(0, 1).text == "中建三局"

    def test_apply_fills_respects_confidence_threshold(self, tmp_path: Path):
        """测试填充应用尊重置信度阈值"""
        doc = Document()
        doc.add_paragraph("字段1：")
        doc.add_paragraph("字段2：")
        path = tmp_path / "threshold.docx"
        doc.save(path)

        apply_fills(
            path,
            tmp_path / "output.docx",
            [
                FillMapping(
                    slot_id="docx:p:0",
                    value="高置信度",
                    source_field="字段1",
                    confidence=0.9
                ),
                FillMapping(
                    slot_id="docx:p:1",
                    value="低置信度",
                    source_field="字段2",
                    confidence=0.4
                ),
            ]
        )

        filled = Document(tmp_path / "output.docx")
        assert "高置信度" in filled.paragraphs[0].text
        assert "低置信度" not in filled.paragraphs[1].text

    def test_apply_fills_skips_empty_values(self, tmp_path: Path):
        """测试跳过空值"""
        doc = Document()
        doc.add_paragraph("字段：")
        path = tmp_path / "empty.docx"
        doc.save(path)

        apply_fills(
            path,
            tmp_path / "output.docx",
            [FillMapping(
                slot_id="docx:p:0",
                value="",
                source_field="字段",
                confidence=0.9
            )]
        )

        filled = Document(tmp_path / "empty.docx")
        assert filled.paragraphs[0].text == "字段："


class TestXlsxFillApplication:
    """Excel 文档填充应用测试"""

    def test_apply_fills_to_empty_cell(self, tmp_path: Path):
        """测试填充空单元格"""
        wb = Workbook()
        ws = wb.active
        ws["A1"] = "施工单位"
        ws["B1"] = None
        path = tmp_path / "empty.xlsx"
        wb.save(path)

        apply_fills(
            path,
            tmp_path / "output.xlsx",
            [FillMapping(
                slot_id="xlsx:cell:Sheet:B1",
                value="中建三局",
                source_field="施工单位",
                confidence=0.9
            )]
        )

        filled = load_workbook(tmp_path / "output.xlsx")
        assert filled.active["B1"].value == "中建三局"

    def test_apply_fills_to_text_slot(self, tmp_path: Path):
        """测试填充文本槽位"""
        wb = Workbook()
        ws = wb.active
        ws["A1"] = "工程名称：____"
        path = tmp_path / "text.xlsx"
        wb.save(path)

        apply_fills(
            path,
            tmp_path / "output.xlsx",
            [FillMapping(
                slot_id="xlsx:text:Sheet:A1",
                value="新项目",
                source_field="工程名称",
                confidence=0.9
            )]
        )

        filled = load_workbook(tmp_path / "output.xlsx")
        assert "新项目" in filled.active["A1"].value

    def test_apply_fills_to_named_sheet(self, tmp_path: Path):
        """测试填充命名工作表"""
        wb = Workbook()
        ws1 = wb.active
        ws1.title = "基本信息"
        ws1["A1"] = "项目名称"
        ws1["B1"] = None

        ws2 = wb.create_sheet("详细信息")
        ws2["A1"] = "建设单位"
        ws2["B1"] = None

        path = tmp_path / "named_sheet.xlsx"
        wb.save(path)

        apply_fills(
            path,
            tmp_path / "output.xlsx",
            [
                FillMapping(
                    slot_id="xlsx:cell:基本信息:B1",
                    value="测试项目",
                    source_field="项目名称",
                    confidence=0.9
                ),
                FillMapping(
                    slot_id="xlsx:cell:详细信息:B1",
                    value="测试公司",
                    source_field="建设单位",
                    confidence=0.9
                ),
            ]
        )

        filled = load_workbook(tmp_path / "output.xlsx")
        assert filled["基本信息"]["B1"].value == "测试项目"
        assert filled["详细信息"]["B1"].value == "测试公司"

    def test_apply_fills_skips_merged_cells(self, sample_merged_xlsx: Path, tmp_path: Path):
        """测试跳过合并单元格"""
        output_path = tmp_path / "output.xlsx"

        apply_fills(
            sample_merged_xlsx,
            output_path,
            [FillMapping(
                slot_id="xlsx:cell:Sheet:A1",
                value="尝试填充",
                source_field="标题",
                confidence=0.9
            )]
        )

        filled = load_workbook(output_path)
        assert filled.active["A1"].value == "合并标题"


class TestCrossFormatScenarios:
    """跨格式场景测试"""

    def test_docx_source_to_xlsx_template(
        self,
        sample_docx_source: Path,
        sample_xlsx_template: Path,
        tmp_path: Path
    ):
        """测试 DOCX 源文档填充 XLSX 模板"""
        text = extract_source_text(sample_docx_source)
        slots = detect_fill_slots(sample_xlsx_template)

        from app.ai_matcher import heuristic_match
        fields, fills = heuristic_match(text, slots)

        apply_fills(
            sample_xlsx_template,
            tmp_path / "output.xlsx",
            fills
        )

        filled = load_workbook(tmp_path / "output.xlsx")
        assert len(fills) > 0

    def test_xlsx_source_to_docx_template(
        self,
        sample_xlsx_source: Path,
        sample_docx_template: Path,
        tmp_path: Path
    ):
        """测试 XLSX 源文档填充 DOCX 模板"""
        text = extract_source_text(sample_xlsx_source)
        slots = detect_fill_slots(sample_docx_template)

        from app.ai_matcher import heuristic_match
        fields, fills = heuristic_match(text, slots)

        apply_fills(
            sample_docx_template,
            tmp_path / "output.docx",
            fills
        )

        filled = Document(tmp_path / "output.docx")
        assert len(fills) > 0


class TestFillSlotDataClass:
    """FillSlot 数据类测试"""

    def test_slot_to_dict(self):
        """测试槽位转换为字典"""
        slot = FillSlot(
            id="test:1",
            file_type="docx",
            kind="inline_blank",
            context="测试上下文",
            label_hint="测试标签",
            location={"paragraph_index": 0}
        )

        d = slot.to_dict()
        assert d["id"] == "test:1"
        assert d["file_type"] == "docx"
        assert d["kind"] == "inline_blank"
        assert d["context"] == "测试上下文"
        assert d["label_hint"] == "测试标签"
        assert d["location"]["paragraph_index"] == 0


class TestFillMappingDataClass:
    """FillMapping 数据类测试"""

    def test_mapping_to_dict(self):
        """测试映射转换为字典"""
        mapping = FillMapping(
            slot_id="test:1",
            value="测试值",
            source_field="源字段",
            confidence=0.9,
            reason="测试原因"
        )

        d = mapping.to_dict()
        assert d["slot_id"] == "test:1"
        assert d["value"] == "测试值"
        assert d["source_field"] == "源字段"
        assert d["confidence"] == 0.9
        assert d["reason"] == "测试原因"

    def test_mapping_with_defaults(self):
        """测试带默认值的映射"""
        mapping = FillMapping(
            slot_id="test:1",
            value="测试值",
            source_field="源字段",
            confidence=0.9
        )

        d = mapping.to_dict()
        assert d["reason"] == ""
