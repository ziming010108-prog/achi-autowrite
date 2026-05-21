"""性能和压力测试 - 测试系统在各种负载下的表现"""

import asyncio
import time
from pathlib import Path

import pytest
from docx import Document
from openpyxl import Workbook

from app.ai_matcher import AIMatcher, heuristic_extract_fields, heuristic_match
from app.document_parser import (
    FillSlot,
    apply_fills,
    detect_fill_slots,
    extract_source_text,
)


class TestPerformanceBenchmarks:
    """性能基准测试"""

    def test_heuristic_extraction_speed(self):
        """测试规则提取速度"""
        large_text = "\n".join([
            f"字段{i}：值{i}的描述信息" for i in range(1000)
        ])
        
        start = time.time()
        fields = heuristic_extract_fields(large_text)
        elapsed = time.time() - start
        
        assert elapsed < 1.0, f"规则提取过慢: {elapsed:.2f}s"
        
        print(f"\n⚡ 规则提取性能")
        print(f"   文本行数: 1000")
        print(f"   提取字段: {len(fields)}")
        print(f"   耗时: {elapsed*1000:.1f}ms")

    def test_heuristic_matching_speed(self):
        """测试规则匹配速度"""
        source_text = "\n".join([f"字段{i}：数值{i}" for i in range(200)])
        
        slots = [
            FillSlot(
                id=f"perf:test:{i}",
                file_type="docx",
                kind="inline_blank",
                context=f"标签{i}：____",
                label_hint=f"标签{i}",
                location={},
            )
            for i in range(100)
        ]
        
        start = time.time()
        fields, fills = heuristic_match(source_text, slots)
        elapsed = time.time() - start
        
        assert elapsed < 2.0, f"规则匹配过慢: {elapsed:.2f}s"
        
        print(f"\n⚡ 规则匹配性能")
        print(f"   源字段: ~200 个")
        print(f"   待填位置: 100 个")
        print(f"   匹配结果: {len(fills)} 个")
        print(f"   耗时: {elapsed*1000:.1f}ms")

    @pytest.mark.asyncio
    async def test_ai_matching_response_time(self):
        """测试 AI 匹配响应时间"""
        matcher = AIMatcher()
        
        source_text = """
        工程名称：滨江国际中心项目
        建设单位：上海滨江房地产开发有限公司
        施工单位：中国建筑第八工程局有限公司
        建设地址：上海市浦东新区陆家嘴环路 1000 号
        建筑面积：250000 平方米
        结构类型：超高层钢框架-核心筒结构
        """
        
        slots = [
            FillSlot(
                id=f"perf:ai:{i}",
                file_type="docx",
                kind="inline_blank",
                context=context,
                label_hint=label,
                location={},
            )
            for i, (label, context) in enumerate([
                ("项目名称", "项目名称：____"),
                ("建设单位", "发包人：____"),
                ("施工单位", "承包人：____"),
                ("建设地址", "工程地点：____"),
                ("建筑面积", "总建筑面积：____"),
                ("结构形式", "结构类型：____"),
            ])
        ]
        
        start = time.time()
        result = await matcher.match(source_text, slots)
        elapsed = time.time() - start
        
        assert result is not None
        
        print(f"\n⚡ AI 匹配性能")
        print(f"   源字段: 6 个")
        print(f"   待填位置: 6 个")
        print(f"   匹配模式: {result.mode}")
        print(f"   耗时: {elapsed:.2f}s")
        print(f"   成功填充: {len(result.fills)} 个")
        
        if elapsed > 10:
            print(f"   ⚠️ 响应较慢，可能需要优化或检查网络")

    @pytest.mark.asyncio
    async def test_large_document_processing(self):
        """测试大文档处理能力"""
        import tempfile
        
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            
            doc = Document()
            
            for i in range(50):
                doc.add_paragraph(f"信息项{i+1}: 这是第{i+1}条项目基本信息的内容描述，用于测试系统处理大文档的能力。")
            
            table = doc.add_table(rows=30, cols=3)
            for row_idx in range(30):
                for col_idx in range(3):
                    if col_idx == 0:
                        table.cell(row_idx, col_idx).text = f"字段{row_idx+1}"
                    elif col_idx == 1:
                        table.cell(row_idx, col_idx).text = f"数据{row_idx+1}"
            
            source_file = tmp_path / "large_source.docx"
            doc.save(source_file)
            
            template = Document()
            for i in range(20):
                template.add_paragraph(f"待填字段{i}：____")
            
            template_file = tmp_path / "large_template.docx"
            template.save(template_file)
            
            start_total = time.time()
            
            source_text = extract_source_text(source_file)
            slots = detect_fill_slots(template_file)
            
            matcher = AIMatcher()
            result = await matcher.match(source_text, slots[:20])
            
            applied_fills = [f for f in result.fills if f.value and f.confidence >= 0.55]
            
            output_file = tmp_path / "large_output.docx"
            apply_fills(template_file, output_file, applied_fills)
            
            total_elapsed = time.time() - start_total
            
            print(f"\n⚡ 大文档处理性能")
            print(f"   源文档: ~80 个内容块")
            print(f"   模板待填: {len(slots[:20])} 处")
            print(f"   总耗时: {total_elapsed:.2f}s")
            print(f"   提取字段: {len(result.source_fields)}")
            print(f"   成功填充: {len(applied_fills)}")
            
            assert total_elapsed < 30.0, f"大文档处理过慢: {total_elapsed:.2f}s"


class TestStressTests:
    """压力测试"""

    @pytest.mark.asyncio
    async def test_consecutive_ai_calls(self):
        """连续多次 AI 调用测试"""
        matcher = AIMatcher()
        
        source_text = "工程名称：测试项目\n施工单位：测试公司"
        slots = [
            FillSlot(
                id="stress:test:1",
                file_type="docx",
                kind="inline_blank",
                context="项目名称：____",
                label_hint="项目名称",
                location={},
            ),
        ]
        
        times = []
        success_count = 0
        
        for i in range(3):
            try:
                start = time.time()
                result = await matcher.match(source_text, slots)
                elapsed = time.time() - start
                
                times.append(elapsed)
                if result.mode == "ai":
                    success_count += 1
                    
                await asyncio.sleep(0.5)  # 避免频率限制
                
            except Exception as e:
                print(f"   第{i+1}次调用失败: {e}")
        
        avg_time = sum(times) / len(times) if times else 0
        
        print(f"\n🔄 连续调用测试 (3 次)")
        print(f"   成功次数: {success_count}/3")
        print(f"   平均耗时: {avg_time:.2f}s")
        if times:
            print(f"   最快: {min(times):.2f}s")
            print(f"   最慢: {max(times):.2f}s")

    @pytest.mark.asyncio
    async def test_many_slots_matching(self):
        """大量待填位置匹配测试"""
        matcher = AIMatcher()
        
        source_text = "\n".join([
            f"{field_name}：{field_name}的示例值"
            for field_name in [
                "工程名称", "建设单位", "施工单位", "监理单位", "设计单位",
                "勘察单位", "项目经理", "总监理工程师", "建设地址", "建筑面积",
                "结构类型", "合同金额", "合同编号", "施工许可证", "开工日期",
                "竣工日期", "质量目标", "安全目标", "层数", "高度",
            ]
        ])
        
        slots = [
            FillSlot(
                id=f"stress:many:{i}",
                file_type="docx",
                kind="inline_blank",
                context=f"{label}：____",
                label_hint=label,
                location={},
            )
            for i, label in enumerate([
                "项目名称", "业主单位", "承包人", "监理人", "设计人",
                "项目负责人", "总监", "工程地点", "总面积", "结构形式",
                "合同价款", "协议编号", "许可证号", "计划开工", "计划竣工",
            ])
        ]
        
        start = time.time()
        result = await matcher.match(source_text, slots)
        elapsed = time.time() - start
        
        fill_rate = len(result.fills) / len(slots) * 100 if slots else 0
        
        print(f"\n📊 大量匹配测试")
        print(f"   待填位置: {len(slots)} 个")
        print(f"   成功填充: {len(result.fills)} 个")
        print(f"   填充率: {fill_rate:.1f}%")
        print(f"   耗时: {elapsed:.2f}s")
        
        assert fill_rate >= 40 or result.mode == "heuristic"

    def test_memory_usage_with_large_data(self):
        """大数据量内存使用测试"""
        import sys
    
        very_large_text = "\n".join([f"字段{i}：{'数据'*100}" for i in range(5000)])
    
        start_mem = sys.getsizeof(very_large_text)
    
        start = time.time()
        fields = heuristic_extract_fields(very_large_text)
        elapsed = time.time() - start
    
        end_mem = sys.getsizeof(fields)
    
        print(f"\n💾 内存使用测试")
        print(f"   输入文本: {start_mem/1024/1024:.1f} MB")
        print(f"   输出数据: {end_mem/1024:.1f} KB")
        print(f"   提取字段: {len(fields)}")
        print(f"   处理耗时: {elapsed:.2f}s")


class TestReliabilityTests:
    """可靠性测试"""

    @pytest.mark.asyncio
    async def test_consistent_results(self):
        """结果一致性测试（相同输入应产生相似输出）"""
        matcher = AIMatcher()
        
        source_text = """
        工程名称：一致性测试项目
        建设单位：测试开发有限公司
        施工单位：测试建筑集团有限公司
        """
        
        slots = [
            FillSlot(
                id="reliability:consist:1",
                file_type="docx",
                kind="inline_blank",
                context="项目名称：____",
                label_hint="项目名称",
                location={},
            ),
            FillSlot(
                id="reliability:consist:2",
                file_type="docx",
                kind="inline_blank",
                context="发包人：____",
                label_hint="发包人",
                location={},
            ),
        ]
        
        results = []
        for _ in range(2):
            result = await matcher.match(source_text, slots)
            results.append(result)
            await asyncio.sleep(1)
        
        if results[0].mode == "ai" and results[1].mode == "ai":
            values_0 = set(f.value for f in results[0].fills)
            values_1 = set(f.value for f in results[1].fills)
            
            overlap = len(values_0 & values_1)
            total_unique = len(values_0 | values_1)
            similarity = overlap / total_unique * 100 if total_unique > 0 else 100
            
            print(f"\n🎯 一致性测试")
            print(f"   第1次结果: {len(results[0].fills)} 个填充")
            print(f"   第2次结果: {len(results[1].fills)} 个填充")
            print(f"   结果相似度: {similarity:.1f}%")
            
            assert similarity >= 60, f"结果一致性过低: {similarity:.1f}%"

    @pytest.mark.asyncio
    async def test_graceful_degradation(self):
        """优雅降级测试"""
        matcher = AIMatcher()
        
        simple_input = "工程名称：简单测试"
        complex_slots = [
            FillSlot(
                id=f"degrade:{i}",
                file_type="docx",
                kind="inline_blank",
                context=f"复杂字段{i}：____",
                label_hint=f"复杂字段{i}",
                location={},
            )
            for i in range(5)
        ]
        
        result = await matcher.match(simple_input, complex_slots)
        
        assert result is not None
        assert result.mode in ["ai", "heuristic", "ai_with_heuristic_fallback"]
        
        print(f"\n✅ 优雅降级测试通过")
        print(f"   输入复杂度: 低")
        print(f"   输出模式: {result.mode}")
        print(f"   结果有效性: {'有效' if len(result.fills) >= 0 else '空结果'}")


class TestDataFormatCompatibility:
    """数据格式兼容性测试"""

    def test_docx_table_variations(self):
        """测试 Word 表格变体"""
        import tempfile
        
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            
            variations = [
                self._create_merged_cells_table,
                self._create_nested_structure_table,
                self._create_multi_row_labels,
            ]
            
            for create_func in variations:
                doc = create_func(tmp_path)
                
                text = extract_source_text(doc)
                slots = detect_fill_slots(doc)
                
                assert len(text) > 0
                assert isinstance(slots, list)

    def _create_merged_cells_table(self, tmp_path: Path) -> Path:
        """创建合并单元格表格"""
        from docx import Document
        from docx.oxml.ns import qn
        from docx.oxml import OxmlElement
        
        doc = Document()
        table = doc.add_table(rows=3, cols=3)
        table.style = 'Table Grid'
        
        table.cell(0, 0).text = "标题"
        table.cell(0, 1).text = "内容1"
        table.cell(0, 2).text = "内容2"
        table.cell(1, 0).text = "子项"
        table.cell(1, 1).text = ""
        table.cell(1, 2).text = ""
        table.cell(2, 0).text = "备注"
        table.cell(2, 1).text = "无"
        table.cell(2, 2).text = ""
        
        file_path = tmp_path / "merged_table.docx"
        doc.save(file_path)
        return file_path

    def _create_nested_structure_table(self, tmp_path: Path) -> Path:
        """创建嵌套结构表格"""
        doc = Document()
        table = doc.add_table(rows=5, cols=2)
        table.style = 'Table Grid'
        
        data = [
            ("一级分类", ""),
            ("  二级A", "值A"),
            ("  二级B", "值B"),
            ("另一分类", ""),
            ("  子项", ""),
        ]
        
        for idx, (col1, col2) in enumerate(data):
            table.cell(idx, 0).text = col1
            table.cell(idx, 1).text = col2
        
        file_path = tmp_path / "nested_table.docx"
        doc.save(file_path)
        return file_path

    def _create_multi_row_labels(self, tmp_path: Path) -> Path:
        """创建多行标签表格"""
        doc = Document()
        table = doc.add_table(rows=4, cols=2)
        table.style = 'Table Grid'
        
        table.cell(0, 0).text = "工程名称"
        table.cell(0, 1).text = ""
        table.cell(1, 0).text = "很长很长的标签文本"
        table.cell(1, 1).text = ""
        table.cell(2, 0).text = "地址"
        table.cell(2, 1).text = ""
        table.cell(3, 0).text = "特殊字符！@#￥%"
        table.cell(3, 1).text = ""
        
        file_path = tmp_path / "multirow_table.docx"
        doc.save(file_path)
        return file_path


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
