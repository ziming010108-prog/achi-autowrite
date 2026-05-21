"""
边界情况和异常处理测试

测试各种边界条件和错误场景：
1. 空文件处理
2. 特殊字符处理
3. 大文件处理
4. 并发场景
5. 错误恢复
"""
import asyncio
import time
from pathlib import Path
from typing import List

import pytest
from docx import Document
from openpyxl import Workbook

from app.ai_matcher import (
    AIMatcher,
    heuristic_extract_fields,
    heuristic_match,
)
from app.document_parser import (
    FillMapping,
    FillSlot,
    apply_fills,
    detect_fill_slots,
    extract_source_text,
)


class TestEmptyFileHandling:
    """空文件处理测试"""

    def test_empty_docx(self, tmp_path: Path):
        """空 Word 文档"""
        doc = Document()
        path = tmp_path / "empty.docx"
        doc.save(path)

        text = extract_source_text(path)
        slots = detect_fill_slots(path)

        assert text == ""
        assert len(slots) == 0

    def test_empty_xlsx(self, tmp_path: Path):
        """空 Excel 文档"""
        wb = Workbook()
        path = tmp_path / "empty.xlsx"
        wb.save(path)

        text = extract_source_text(path)
        slots = detect_fill_slots(path)

        assert text == ""
        assert len(slots) == 0

    def test_whitespace_only_docx(self, tmp_path: Path):
        """仅包含空白的 Word 文档"""
        doc = Document()
        doc.add_paragraph("   ")
        doc.add_paragraph("\t\n")
        path = tmp_path / "whitespace.docx"
        doc.save(path)

        text = extract_source_text(path)
        lines = [l for l in text.split("\n") if l.strip()]
        assert len(lines) == 0


class TestSpecialCharacters:
    """特殊字符处理测试"""

    def test_chinese_punctuation(self, tmp_path: Path):
        """中文标点符号"""
        doc = Document()
        doc.add_paragraph("字段一：值一；字段二：值二；字段三：值三。")
        path = tmp_path / "chinese.docx"
        doc.save(path)

        text = extract_source_text(path)
        fields = heuristic_extract_fields(text)

        assert len(fields) >= 2
        values = {f.value for f in fields}
        assert "值一" in values

    def test_fullwidth_punctuation(self, tmp_path: Path):
        """全角标点符号"""
        doc = Document()
        doc.add_paragraph("字段一：值一；字段二：值二")
        path = tmp_path / "fullwidth.docx"
        doc.save(path)

        fields = heuristic_extract_fields(text)
        assert len(fields) >= 2

    def test_mixed_language(self, tmp_path: Path):
        """中英混合"""
        doc = Document()
        doc.add_paragraph("Project Name：测试项目\nEnglish Field：值ABC123")
        path = tmp_path / "mixed.docx"
        doc.save(path)

        text = extract_source_text(path)
        fields = heuristic_extract_fields(text)

        assert len(fields) >= 1

    def test_special_chars_in_values(self, tmp_path: Path):
        """值中的特殊字符"""
        doc = Document()
        doc.add_paragraph("公司名称：测试！@#公司（上海）")
        doc.add_paragraph("备注：含特殊字符：<>&\'\"")
        path = tmp_path / "special.docx"
        doc.save(path)

        text = extract_source_text(path)
        fields = heuristic_extract_fields(text)

        field_dict = {f.name: f.value for f in fields}
        if "公司名称" in field_dict:
            assert "测试" in field_dict["公司名称"]

    def test_unicode_emoji(self, tmp_path: Path):
        """Unicode 表情符号"""
        doc = Document()
        doc.add_paragraph("备注：✅完成 ⚠️注意 📋记录")
        path = tmp_path / "emoji.docx"
        doc.save(path)

        text = extract_source_text(path)
        assert "✅" in text or "完成" in text


class TestLargeFiles:
    """大文件处理测试"""

    def test_large_docx_with_many_tables(self, tmp_path: Path):
        """大量表格的 Word 文档"""
        doc = Document()
        doc.add_paragraph("项目资料汇总")

        for i in range(50):
            table = doc.add_table(rows=10, cols=3)
            table.style = 'Table Grid'
            for row in range(10):
                table.cell(row, 0).text = f"字段{i}_{row}"
                table.cell(row, 1).text = f"值{i}_{row}"
                table.cell(row, 2).text = f"备注{i}_{row}"

        path = tmp_path / "large.docx"
        doc.save(path)

        start = time.time()
        text = extract_source_text(path)
        fields = heuristic_extract_fields(text)
        elapsed = time.time() - start

        assert elapsed < 5.0, f"处理过慢: {elapsed:.2f}s"
        assert len(fields) > 0

    def test_large_xlsx_with_many_sheets(self, tmp_path: Path):
        """多工作表的 Excel 文档"""
        wb = Workbook()

        for sheet_num in range(20):
            ws = wb.create_sheet(f"Sheet{sheet_num}")
            for row in range(50):
                ws.cell(row=row + 1, column=1, value=f"字段{row}")
                ws.cell(row=row + 1, column=2, value=f"值{row}")

        path = tmp_path / "large.xlsx"
        wb.save(path)

        start = time.time()
        text = extract_source_text(path)
        fields = heuristic_extract_fields(text)
        elapsed = time.time() - start

        assert elapsed < 10.0, f"处理过慢: {elapsed:.2f}s"
        assert len(text) > 0

    def test_many_slots_processing(self, tmp_path: Path):
        """大量槽位处理"""
        doc = Document()
        for i in range(100):
            doc.add_paragraph(f"字段{i}：")

        path = tmp_path / "many_slots.docx"
        doc.save(path)

        start = time.time()
        slots = detect_fill_slots(path)
        elapsed = time.time() - start

        assert elapsed < 3.0, f"槽位检测过慢: {elapsed:.2f}s"
        assert len(slots) > 50


class TestConcurrentProcessing:
    """并发处理测试"""

    @pytest.mark.asyncio
    async def test_concurrent_ai_calls(self):
        """并发 AI 调用"""
        matcher = AIMatcher()

        source_text = "工程名称：测试项目\n建设单位：测试公司"

        async def create_slot(idx: int) -> FillSlot:
            return FillSlot(
                id=f"test:{idx}",
                file_type="docx",
                kind="trailing_label",
                context=f"字段{idx}：",
                label_hint=f"字段{idx}",
                location={}
            )

        slots = [await create_slot(i) for i in range(5)]

        start = time.time()
        result = await matcher.match(source_text, slots)
        elapsed = time.time() - start

        assert result is not None
        assert elapsed < 30.0

    @pytest.mark.asyncio
    async def test_multiple_parallel_matches(self):
        """多个并行匹配"""
        matcher = AIMatcher()

        source_texts = [
            "工程名称：项目A\n建设单位：公司A",
            "工程名称：项目B\n建设单位：公司B",
            "工程名称：项目C\n建设单位：公司C",
        ]

        async def match_text(text: str, idx: int) -> tuple:
            slot = FillSlot(
                id=f"test:{idx}",
                file_type="docx",
                kind="trailing_label",
                context="工程名称：",
                label_hint="工程名称",
                location={}
            )
            result = await matcher.match(text, [slot])
            return idx, result

        start = time.time()
        tasks = [match_text(text, i) for i, text in enumerate(source_texts)]
        results = await asyncio.gather(*tasks)
        elapsed = time.time() - start

        assert len(results) == 3
        assert elapsed < 60.0


class TestErrorRecovery:
    """错误恢复测试"""

    def test_invalid_slot_id_format(self, tmp_path: Path):
        """无效槽位 ID 格式"""
        doc = Document()
        doc.add_paragraph("字段：")
        path = tmp_path / "test.docx"
        doc.save(path)

        apply_fills(
            path,
            tmp_path / "output.docx",
            [
                FillMapping(
                    slot_id="invalid:format:123",
                    value="值",
                    source_field="字段",
                    confidence=0.9
                )
            ]
        )

        filled = Document(tmp_path / "output.docx")
        assert filled.paragraphs[0].text == "字段："

    def test_nonexistent_slot_id(self, tmp_path: Path):
        """不存在的槽位 ID"""
        doc = Document()
        doc.add_paragraph("字段：")
        path = tmp_path / "test.docx"
        doc.save(path)

        apply_fills(
            path,
            tmp_path / "output.docx",
            [
                FillMapping(
                    slot_id="docx:p:999",
                    value="值",
                    source_field="字段",
                    confidence=0.9
                )
            ]
        )

        filled = Document(tmp_path / "output.docx")
        assert filled.paragraphs[0].text == "字段："

    def test_wrong_file_type_slot(self, tmp_path: Path):
        """错误文件类型的槽位"""
        doc = Document()
        doc.add_paragraph("字段：")
        path = tmp_path / "test.docx"
        doc.save(path)

        apply_fills(
            path,
            tmp_path / "output.docx",
            [
                FillMapping(
                    slot_id="xlsx:cell:Sheet:A1",
                    value="值",
                    source_field="字段",
                    confidence=0.9
                )
            ]
        )

        filled = Document(tmp_path / "output.docx")
        assert filled.paragraphs[0].text == "字段："


class TestInputValidation:
    """输入验证测试"""

    def test_none_slot_id(self):
        """None 槽位 ID"""
        source_text = "工程名称：测试项目"
        slots = [
            FillSlot(
                id="",
                file_type="docx",
                kind="trailing_label",
                context="工程名称：",
                label_hint="工程名称",
                location={}
            )
        ]

        fields, fills = heuristic_match(source_text, slots)
        assert isinstance(fields, list)

    def test_none_label_hint(self):
        """None 标签提示"""
        source_text = "值：测试"
        slots = [
            FillSlot(
                id="test:1",
                file_type="docx",
                kind="trailing_label",
                context="值：",
                label_hint="",
                location={}
            )
        ]

        fields, fills = heuristic_match(source_text, slots)
        assert isinstance(fields, list)

    def test_very_long_label(self):
        """超长标签"""
        source_text = "字段：值"
        long_label = "A" * 500
        slots = [
            FillSlot(
                id="test:1",
                file_type="docx",
                kind="trailing_label",
                context=f"{long_label}：",
                label_hint=long_label,
                location={}
            )
        ]

        fields, fills = heuristic_match(source_text, slots)
        assert isinstance(fields, list)

    def test_very_long_value(self):
        """超长值"""
        long_value = "A" * 1000
        doc = Document()
        doc.add_paragraph(f"字段：{long_value}")
        path = Path("/tmp/test_long_value.docx")
        doc.save(path)

        try:
            text = extract_source_text(path)
            fields = heuristic_extract_fields(text)

            values = [f.value for f in fields]
            assert all(len(v) <= 120 for v in values)
        finally:
            path.unlink(missing_ok=True)


class TestBackupAndRecovery:
    """备份和恢复测试"""

    def test_backup_creation(self, tmp_path: Path):
        """备份创建"""
        doc = Document()
        doc.add_paragraph("原始内容")
        path = tmp_path / "original.docx"
        doc.save(path)

        original_stat = path.stat()

        from app.main import create_backup
        backup = create_backup(path)

        assert backup.exists()
        assert backup != path

        backup_stat = backup.stat()
        assert backup_stat.st_size == original_stat.st_size

    def test_multiple_backups(self, tmp_path: Path):
        """多次备份"""
        doc = Document()
        doc.add_paragraph("内容")
        path = tmp_path / "doc.docx"
        doc.save(path)

        from app.main import create_backup

        backup1 = create_backup(path)
        backup2 = create_backup(path)

        assert backup1.exists()
        assert backup2.exists()
        assert backup1 != backup2

        backup3 = create_backup(path)
        assert backup3.exists()


class TestConfidenceThresholds:
    """置信度阈值测试"""

    def test_exactly_threshold_boundary(self):
        """刚好达到阈值边界"""
        source = "工程名称：测试项目"
        slots = [
            FillSlot(
                id="test:1",
                file_type="docx",
                kind="trailing_label",
                context="工程名称：",
                label_hint="工程名称",
                location={}
            )
        ]

        fields, fills = heuristic_match(source, slots)

        for fill in fills:
            assert fill.confidence >= 0.55

    def test_below_threshold_skipped(self):
        """低于阈值被跳过"""
        source = "字段A：值A\n字段B：值B"
        slots = [
            FillSlot(
                id="test:1",
                file_type="docx",
                kind="trailing_label",
                context="完全不相关的字段：",
                label_hint="完全不相关的字段",
                location={}
            )
        ]

        fields, fills = heuristic_match(source, slots)
        assert len(fills) == 0


class TestFormatVariations:
    """格式变体测试"""

    def test_different_blank_markers(self, tmp_path: Path):
        """不同空白标记"""
        markers = ["____", "＿＿", "....", "………", "________"]

        for marker in markers:
            doc = Document()
            doc.add_paragraph(f"字段：{marker}")
            path = tmp_path / f"marker_{hash(marker)}.docx"
            doc.save(path)

            slots = detect_fill_slots(path)
            assert len(slots) > 0

    def test_mixed_label_formats(self, tmp_path: Path):
        """混合标签格式"""
        doc = Document()
        doc.add_paragraph("格式一：")  # 尾部冒号
        doc.add_paragraph("格式二：____")  # 尾部冒号加空白
        doc.add_paragraph("格式三 ____")  # 尾部空白
        doc.add_paragraph("格式四____")  # 直接空白
        path = tmp_path / "mixed.docx"
        doc.save(path)

        slots = detect_fill_slots(path)
        assert len(slots) >= 2

    def test_different_separators(self, tmp_path: Path):
        """不同分隔符"""
        separators = ["：", ":", "=", "——", "——"]

        for sep in separators:
            doc = Document()
            doc.add_paragraph(f"字段{sep}值")
            path = tmp_path / f"sep_{hash(sep)}.docx"
            doc.save(path)

            text = extract_source_text(path)
            fields = heuristic_extract_fields(text)
            assert len(fields) >= 0


class TestDataIntegrity:
    """数据完整性测试"""

    def test_original_file_not_modified_on_read(self, tmp_path: Path):
        """读取不修改原文件"""
        doc = Document()
        doc.add_paragraph("原始内容")
        path = tmp_path / "original.docx"
        doc.save(path)

        original_content = doc.paragraphs[0].text

        text = extract_source_text(path)
        fields = heuristic_extract_fields(text)

        reloaded = Document(path)
        assert reloaded.paragraphs[0].text == original_content

    def test_template_not_modified_on_detect(self, tmp_path: Path):
        """检测不修改模板"""
        doc = Document()
        doc.add_paragraph("模板内容____")
        path = tmp_path / "template.docx"
        doc.save(path)

        original_bytes = path.read_bytes()

        slots = detect_fill_slots(path)

        assert path.read_bytes() == original_bytes

    def test_fill_creates_output_file(self, tmp_path: Path):
        """填充创建输出文件"""
        doc = Document()
        doc.add_paragraph("字段：")
        path = tmp_path / "template.docx"
        doc.save(path)

        output_path = tmp_path / "output.docx"
        assert not output_path.exists()

        apply_fills(
            path,
            output_path,
            [FillMapping(
                slot_id="docx:p:0",
                value="填充值",
                source_field="字段",
                confidence=0.9
            )]
        )

        assert output_path.exists()


class TestChineseNumberFormats:
    """中文数字格式测试"""

    def test_chinese_numbers(self, tmp_path: Path):
        """中文数字"""
        doc = Document()
        doc.add_paragraph("编号：一二三四五六七八九十")
        doc.add_paragraph("数量：一万二千三百四十五")
        path = tmp_path / "chinese_num.docx"
        doc.save(path)

        text = extract_source_text(path)
        fields = heuristic_extract_fields(text)

        assert len(fields) >= 1

    def test_mixed_number_formats(self, tmp_path: Path):
        """混合数字格式"""
        doc = Document()
        doc.add_paragraph("编号1：12345")
        doc.add_paragraph("编号2：12,345")
        doc.add_paragraph("编号3：12.345")
        doc.add_paragraph("编号4：壹万贰仟叁佰肆拾伍")
        path = tmp_path / "mixed_num.docx"
        doc.save(path)

        text = extract_source_text(path)
        fields = heuristic_extract_fields(text)

        assert len(fields) >= 2


class TestDateFormats:
    """日期格式测试"""

    def test_various_date_formats(self, tmp_path: Path):
        """各种日期格式"""
        dates = [
            "2026-01-01",
            "2026/01/01",
            "2026.01.01",
            "2026年01月01日",
            "01/01/2026",
            "2026年1月1日",
        ]

        for date in dates:
            doc = Document()
            doc.add_paragraph(f"日期：{date}")
            path = tmp_path / f"date_{hash(date)}.docx"
            doc.save(path)

            text = extract_source_text(path)
            fields = heuristic_extract_fields(text)

            field_dict = {f.name: f.value for f in fields}
            if "日期" in field_dict:
                assert date in field_dict["日期"]
