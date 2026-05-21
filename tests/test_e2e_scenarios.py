"""
端到端集成测试

测试完整的文档填写流程：
1. 完整流程测试
2. 多文件组合测试
3. 服务层集成测试
4. API 层测试（模拟）
"""
import asyncio
import shutil
from pathlib import Path
from typing import List

import pytest
from docx import Document
from openpyxl import Workbook, load_workbook

from app.ai_matcher import AIMatcher
from app.document_parser import (
    FillMapping,
    FillSlot,
    apply_fills,
    detect_fill_slots,
    extract_source_text,
)
from app.fill_service import fill_document_pair


class TestCompleteWorkflow:
    """完整工作流测试"""

    @pytest.mark.asyncio
    async def test_complete_docx_to_docx_flow(self, tmp_path: Path):
        """完整的 DOCX 到 DOCX 流程"""
        source_doc = Document()
        source_doc.add_paragraph("项目全称为滨江智慧产业园二期工程，项目代码为 BJZHY-2026-02。")
        source_doc.add_paragraph("项目位于南京市江北新区研创园浦滨路 199 号。")
        source_doc.add_paragraph("施工合同编号为 BJZHY-SG-2026-018，合同造价为 486,320,000 元。")
        source_doc.add_paragraph("计划开工日期为 2026年06月18日，计划竣工日期为 2028年03月30日。")

        table1 = source_doc.add_table(rows=4, cols=2)
        table1.cell(0, 0).text = "建设单位"
        table1.cell(0, 1).text = "南京滨江科创发展有限公司"
        table1.cell(1, 0).text = "施工单位"
        table1.cell(1, 1).text = "中国建筑第八工程局有限公司"
        table1.cell(2, 0).text = "监理单位"
        table1.cell(2, 1).text = "江苏建科工程咨询有限公司"
        table1.cell(3, 0).text = "设计单位"
        table1.cell(3, 1).text = "东南大学建筑设计研究院有限公司"

        source_path = tmp_path / "source.docx"
        source_doc.save(source_path)

        template_doc = Document()
        template_doc.add_paragraph("开工申请")
        template_doc.add_paragraph("本次申请开工的工程名称为：____")
        template_doc.add_paragraph("工程代码为：____")
        template_doc.add_paragraph("本工程位于：____")
        template_doc.add_paragraph("施工合同编号为：____")
        template_doc.add_paragraph("合同价款为：____")
        template_doc.add_paragraph("计划开工日期为：____")
        template_doc.add_paragraph("计划竣工日期为：____")

        table2 = template_doc.add_table(rows=4, cols=2)
        table2.cell(0, 0).text = "建设单位"
        table2.cell(0, 1).text = ""
        table2.cell(1, 0).text = "施工单位"
        table2.cell(1, 1).text = ""
        table2.cell(2, 0).text = "监理单位"
        table2.cell(2, 1).text = ""
        table2.cell(3, 0).text = "设计单位"
        table2.cell(3, 1).text = ""

        template_path = tmp_path / "template.docx"
        template_doc.save(template_path)

        output_path = tmp_path / "output.docx"

        result = await fill_document_pair(
            source_paths=[source_path],
            template_path=template_path,
            output_path=output_path,
            output_name="已填写_开工申请.docx"
        )

        assert result is not None
        assert len(result.fills) > 0
        assert output_path.exists()

        filled_doc = Document(output_path)
        filled_text = "\n".join(p.text for p in filled_doc.paragraphs)

        assert "滨江智慧产业园" in filled_text
        assert "BJZHY-2026-02" in filled_text
        assert "南京" in filled_text

    @pytest.mark.asyncio
    async def test_complete_xlsx_to_xlsx_flow(self, tmp_path: Path):
        """完整的 XLSX 到 XLSX 流程"""
        source_wb = Workbook()
        ws1 = source_wb.active
        ws1.title = "工程概况"
        ws1["A1"] = "工程项目名称"
        ws1["B1"] = "临港海洋装备研发基地一期"
        ws1["A2"] = "项目编号"
        ws1["B2"] = "LGHY-2026-RD01"
        ws1["A3"] = "建设地点"
        ws1["B3"] = "上海市临港新片区海港大道 588 号"

        ws2 = source_wb.create_sheet("责任主体")
        ws2["A1"] = "业主单位"
        ws2["B1"] = "上海临港海洋科技发展有限公司"
        ws2["A2"] = "施工方"
        ws2["B2"] = "上海建工一建集团有限公司"
        ws2["A3"] = "监理人"
        ws2["B3"] = "上海同济工程项目管理咨询有限公司"

        source_path = tmp_path / "source.xlsx"
        source_wb.save(source_path)

        template_wb = Workbook()
        ws = template_wb.active
        ws.title = "报审表"
        ws["A1"] = "工程名称"
        ws["B1"] = ""
        ws["A2"] = "项目代码"
        ws["B2"] = ""
        ws["A3"] = "工程地址"
        ws["B3"] = ""
        ws["A4"] = "建设单位"
        ws["B4"] = ""
        ws["A5"] = "施工单位"
        ws["B5"] = ""
        ws["A6"] = "监理单位"
        ws["B6"] = ""

        template_path = tmp_path / "template.xlsx"
        template_wb.save(template_path)

        output_path = tmp_path / "output.xlsx"

        result = await fill_document_pair(
            source_paths=[source_path],
            template_path=template_path,
            output_path=output_path,
            output_name="已填写_报审表.xlsx"
        )

        assert result is not None
        assert len(result.fills) > 0
        assert output_path.exists()

        filled_wb = load_workbook(output_path)
        filled_ws = filled_wb["报审表"]

        assert filled_ws["B1"].value is not None
        assert filled_ws["B4"].value is not None

    @pytest.mark.asyncio
    async def test_complete_xlsx_to_docx_flow(self, tmp_path: Path):
        """完整的 XLSX 到 DOCX 流程"""
        source_wb = Workbook()
        ws = source_wb.active
        ws["A1"] = "项目名称"
        ws["B1"] = "西溪未来社区安置房三期"
        ws["A2"] = "项目编码"
        ws["B2"] = "XXWL-2026-AZF03"
        ws["A3"] = "建设单位"
        ws["B3"] = "杭州西溪城市更新有限公司"
        ws["A4"] = "施工单位"
        ws["B4"] = "浙江省三建建设集团有限公司"

        source_path = tmp_path / "source.xlsx"
        source_wb.save(source_path)

        template_doc = Document()
        template_doc.add_paragraph("项目名称：____")
        template_doc.add_paragraph("项目编码：____")

        table = template_doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "建设单位"
        table.cell(0, 1).text = ""
        table.cell(1, 0).text = "施工单位"
        table.cell(1, 1).text = ""

        template_path = tmp_path / "template.docx"
        template_doc.save(template_path)

        output_path = tmp_path / "output.docx"

        result = await fill_document_pair(
            source_paths=[source_path],
            template_path=template_path,
            output_path=output_path,
            output_name="已填写_项目.docx"
        )

        assert result is not None
        assert len(result.fills) > 0
        assert output_path.exists()


class TestMultiFileScenarios:
    """多文件场景测试"""

    @pytest.mark.asyncio
    async def test_multiple_source_files(self, tmp_path: Path):
        """多个源文件"""
        doc1 = Document()
        doc1.add_paragraph("工程名称：项目A")
        doc1.add_paragraph("建设单位：公司A")
        path1 = tmp_path / "source1.docx"
        doc1.save(path1)

        doc2 = Document()
        doc2.add_paragraph("施工单位：公司B")
        doc2.add_paragraph("监理单位：公司C")
        path2 = tmp_path / "source2.docx"
        doc2.save(path2)

        template_doc = Document()
        template_doc.add_paragraph("工程名称：____")
        template_doc.add_paragraph("建设单位：____")
        template_doc.add_paragraph("施工单位：____")
        template_doc.add_paragraph("监理单位：____")
        template_path = tmp_path / "template.docx"
        template_doc.save(template_path)

        output_path = tmp_path / "output.docx"

        result = await fill_document_pair(
            source_paths=[path1, path2],
            template_path=template_path,
            output_path=output_path,
            output_name="已填写_多源.docx"
        )

        assert len(result.fills) >= 3


class TestFieldMatchingAccuracy:
    """字段匹配准确性测试"""

    @pytest.mark.asyncio
    async def test_synonym_matching_accuracy(self, tmp_path: Path):
        """同义词匹配准确性"""
        source_doc = Document()
        source_doc.add_paragraph("项目名称：测试项目")
        source_doc.add_paragraph("建设地址：上海浦东")
        source_doc.add_paragraph("施工方：中建公司")
        source_doc.add_paragraph("发包人：甲方公司")

        source_path = tmp_path / "source.docx"
        source_doc.save(source_path)

        template_doc = Document()
        template_doc.add_paragraph("工程名称：____")
        template_doc.add_paragraph("工程地点：____")
        template_doc.add_paragraph("施工单位：____")
        template_doc.add_paragraph("建设单位：____")

        template_path = tmp_path / "template.docx"
        template_doc.save(template_path)

        output_path = tmp_path / "output.docx"

        result = await fill_document_pair(
            source_paths=[source_path],
            template_path=template_path,
            output_path=output_path,
            output_name="已填写_同义.docx"
        )

        field_map = {f.source_field: f.value for f in result.fills}

        assert field_map.get("工程名称") == "测试项目"
        assert "上海" in field_map.get("工程地点", "")
        assert field_map.get("施工单位") == "中建公司"

    @pytest.mark.asyncio
    async def test_context_aware_matching(self, tmp_path: Path):
        """上下文感知匹配"""
        source_doc = Document()
        source_doc.add_paragraph("项目经理：张三，联系电话：123456")
        source_doc.add_paragraph("总监理工程师：李四，联系电话：654321")

        source_path = tmp_path / "source.docx"
        source_doc.save(source_path)

        template_doc = Document()
        template_doc.add_paragraph("项目经理：____")
        template_doc.add_paragraph("总监理工程师：____")

        template_path = tmp_path / "template.docx"
        template_doc.save(template_path)

        output_path = tmp_path / "output.docx"

        result = await fill_document_pair(
            source_paths=[source_path],
            template_path=template_path,
            output_path=output_path,
            output_name="已填写_上下文.docx"
        )

        field_map = {f.source_field: f.value for f in result.fills}

        assert field_map.get("项目经理") == "张三"
        assert field_map.get("总监理工程师") == "李四"


class TestServiceLayerIntegration:
    """服务层集成测试"""

    @pytest.mark.asyncio
    async def test_fill_result_structure(self, tmp_path: Path):
        """填充结果结构"""
        source_doc = Document()
        source_doc.add_paragraph("工程名称：测试项目")
        source_path = tmp_path / "source.docx"
        source_doc.save(source_path)

        template_doc = Document()
        template_doc.add_paragraph("项目名称：____")
        template_path = tmp_path / "template.docx"
        template_doc.save(template_path)

        output_path = tmp_path / "output.docx"

        result = await fill_document_pair(
            source_paths=[source_path],
            template_path=template_path,
            output_path=output_path,
            output_name="测试.docx"
        )

        assert hasattr(result, "output_name")
        assert hasattr(result, "output_path")
        assert hasattr(result, "match_result")
        assert hasattr(result, "slots")
        assert hasattr(result, "fills")
        assert hasattr(result, "mode")
        assert hasattr(result, "warning")
        assert hasattr(result, "source_fields")

        payload = result.to_response_payload()
        assert "downloadName" in payload
        assert "sourceFields" in payload
        assert "slots" in payload
        assert "fills" in payload

    @pytest.mark.asyncio
    async def test_match_mode_reporting(self, tmp_path: Path):
        """匹配模式报告"""
        source_doc = Document()
        source_doc.add_paragraph("工程名称：测试项目")
        source_path = tmp_path / "source.docx"
        source_doc.save(source_path)

        template_doc = Document()
        template_doc.add_paragraph("项目名称：____")
        template_path = tmp_path / "template.docx"
        template_doc.save(template_path)

        output_path = tmp_path / "output.docx"

        result = await fill_document_pair(
            source_paths=[source_path],
            template_path=template_path,
            output_path=output_path,
            output_name="测试.docx"
        )

        assert result.mode in ["ai", "heuristic", "ai_with_heuristic_fallback"]


class TestErrorScenarios:
    """错误场景测试"""

    @pytest.mark.asyncio
    async def test_empty_source_text_handling(self, tmp_path: Path):
        """空源文本处理"""
        source_doc = Document()
        source_path = tmp_path / "empty_source.docx"
        source_doc.save(source_path)

        template_doc = Document()
        template_doc.add_paragraph("字段：____")
        template_path = tmp_path / "template.docx"
        template_doc.save(template_path)

        output_path = tmp_path / "output.docx"

        with pytest.raises(Exception):
            await fill_document_pair(
                source_paths=[source_path],
                template_path=template_path,
                output_path=output_path,
                output_name="测试.docx"
            )

    @pytest.mark.asyncio
    async def test_no_slots_detected_handling(self, tmp_path: Path):
        """未检测到槽位处理"""
        source_doc = Document()
        source_doc.add_paragraph("工程名称：测试项目")
        source_path = tmp_path / "source.docx"
        source_doc.save(source_path)

        template_doc = Document()
        template_doc.add_paragraph("这是一个没有待填字段的文档")
        template_doc.add_paragraph("所有内容都已填写完整")
        template_path = tmp_path / "template.docx"
        template_doc.save(template_path)

        output_path = tmp_path / "output.docx"

        with pytest.raises(Exception):
            await fill_document_pair(
                source_paths=[source_path],
                template_path=template_path,
                output_path=output_path,
                output_name="测试.docx"
            )


class TestDocumentPreview:
    """文档预览测试"""

    def test_docx_preview_generation(self, tmp_path: Path):
        """DOCX 预览生成"""
        from app.fill_service import build_document_preview

        doc = Document()
        doc.add_paragraph("第一段文字")
        doc.add_paragraph("第二段文字")

        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "单元格1"
        table.cell(0, 1).text = "单元格2"
        table.cell(1, 0).text = "单元格3"
        table.cell(1, 1).text = "单元格4"

        path = tmp_path / "preview.docx"
        doc.save(path)

        preview = build_document_preview(path)

        assert preview["type"] == "docx"
        assert "blocks" in preview

        paragraphs = [b for b in preview["blocks"] if b["type"] == "paragraph"]
        tables = [b for b in preview["blocks"] if b["type"] == "table"]

        assert len(paragraphs) >= 2
        assert len(tables) >= 1

    def test_xlsx_preview_generation(self, tmp_path: Path):
        """XLSX 预览生成"""
        from app.fill_service import build_document_preview

        wb = Workbook()
        ws = wb.active
        ws["A1"] = "标题1"
        ws["B1"] = "标题2"
        ws["A2"] = "数据1"
        ws["B2"] = "数据2"

        ws2 = wb.create_sheet("第二页")
        ws2["A1"] = "第二页数据"

        path = tmp_path / "preview.xlsx"
        wb.save(path)

        preview = build_document_preview(path)

        assert preview["type"] == "xlsx"
        assert "sheets" in preview
        assert len(preview["sheets"]) >= 2


class TestPerformanceBenchmarks:
    """性能基准测试"""

    @pytest.mark.asyncio
    async def test_end_to_end_performance(self, tmp_path: Path):
        """端到端性能"""
        import time

        source_doc = Document()
        for i in range(20):
            source_doc.add_paragraph(f"字段{i}：值{i}的内容描述")
        source_path = tmp_path / "source.docx"
        source_doc.save(source_path)

        template_doc = Document()
        for i in range(20):
            template_doc.add_paragraph(f"待填字段{i}：____")
        template_path = tmp_path / "template.docx"
        template_doc.save(template_path)

        output_path = tmp_path / "output.docx"

        start = time.time()
        result = await fill_document_pair(
            source_paths=[source_path],
            template_path=template_path,
            output_path=output_path,
            output_name="性能测试.docx"
        )
        elapsed = time.time() - start

        print(f"\n⏱️ 端到端性能测试")
        print(f"   源文档字段: 20 个")
        print(f"   模板槽位: 20 个")
        print(f"   总耗时: {elapsed:.2f}s")
        print(f"   匹配填充: {len(result.fills)} 个")

        assert elapsed < 30.0, f"处理过慢: {elapsed:.2f}s"


class TestRegressionScenarios:
    """回归测试场景"""

    @pytest.mark.asyncio
    async def test_case_01_regression(self, tmp_path: Path):
        """案例 01 回归测试"""
        import shutil
        original_source = Path(__file__).parent.parent / "test_cases_formal" / "formal_case_01_word_to_word" / "完整资料.docx"
        original_template = Path(__file__).parent.parent / "test_cases_formal" / "formal_case_01_word_to_word" / "待填写资料.docx"

        if original_source.exists() and original_template.exists():
            source_path = tmp_path / "source.docx"
            template_path = tmp_path / "template.docx"
            shutil.copy(original_source, source_path)
            shutil.copy(original_template, template_path)

            output_path = tmp_path / "output.docx"

            result = await fill_document_pair(
                source_paths=[source_path],
                template_path=template_path,
                output_path=output_path,
                output_name="formal_case_01_result.docx"
            )

            assert len(result.fills) >= 5, f"匹配数量过低: {len(result.fills)}"

    @pytest.mark.asyncio
    async def test_case_02_regression(self, tmp_path: Path):
        """案例 02 回归测试"""
        import shutil
        original_source = Path(__file__).parent.parent / "test_cases_formal" / "formal_case_02_excel_to_excel" / "完整资料.xlsx"
        original_template = Path(__file__).parent.parent / "test_cases_formal" / "formal_case_02_excel_to_excel" / "待填写资料.xlsx"

        if original_source.exists() and original_template.exists():
            source_path = tmp_path / "source.xlsx"
            template_path = tmp_path / "template.xlsx"
            shutil.copy(original_source, source_path)
            shutil.copy(original_template, template_path)

            output_path = tmp_path / "output.xlsx"

            result = await fill_document_pair(
                source_paths=[source_path],
                template_path=template_path,
                output_path=output_path,
                output_name="formal_case_02_result.xlsx"
            )

            assert len(result.fills) >= 10, f"匹配数量过低: {len(result.fills)}"
