"""AI 集成测试 - 测试实际 AI API 调用和智能匹配功能"""

import asyncio

import pytest

from app.ai_matcher import AIMatcher, heuristic_extract_fields, heuristic_match, parse_json_object
from app.document_parser import FillSlot


class TestAIAPIIntegration:
    """AI API 集成测试"""

    @pytest.mark.asyncio
    async def test_ai_matcher_initialization(self):
        """测试 AI 匹配器初始化"""
        matcher = AIMatcher()
        
        assert matcher is not None
        assert hasattr(matcher, 'api_key')
        assert hasattr(matcher, 'base_url')
        assert hasattr(matcher, 'model')

    @pytest.mark.asyncio
    async def test_ai_basic_field_matching(self):
        """测试 AI 基本字段匹配能力"""
        matcher = AIMatcher()
        
        source_text = """
        工程名称：星河湾一期住宅项目
        建设单位：上海星河湾房地产开发有限公司
        施工单位：中建三局集团有限公司
        建设地址：上海市浦东新区花木路 888 号
        建筑面积：125000 平方米
        结构类型：框架剪力墙结构
        """
        
        slots = [
            FillSlot(
                id="test:slot:1",
                file_type="docx",
                kind="inline_blank",
                context="项目名称：____",
                label_hint="项目名称",
                location={"paragraph_index": 0},
            ),
            FillSlot(
                id="test:slot:2",
                file_type="docx",
                kind="empty_cell",
                context="工程地点 | ",
                label_hint="工程地点",
                location={"table_index": 0, "row_index": 0, "col_index": 1},
            ),
        ]
        
        result = await matcher.match(source_text, slots)
        
        assert result is not None
        assert result.mode in ["ai", "heuristic", "ai_with_heuristic_fallback"]
        assert len(result.source_fields) > 0
        print(f"\n✅ AI 匹配模式: {result.mode}")
        print(f"   提取字段数: {len(result.source_fields)}")
        print(f"   匹配填充数: {len(result.fills)}")
        if result.warning:
            print(f"   ⚠️ 警告: {result.warning}")

    @pytest.mark.asyncio
    async def test_ai_semantic_understanding(self):
        """测试 AI 语义理解能力（同义词、近义词）"""
        matcher = AIMatcher()
        
        source_text = """
        发包人：万科企业股份有限公司
        承包人：中国建筑第八工程局有限公司
        项目地点：深圳市南山区科技园
        合同总价：人民币伍亿元整
        计划开工日期：2024年3月15日
        """
        
        slots = [
            FillSlot(
                id="test:semantic:1",
                file_type="docx",
                kind="inline_blank",
                context="建设单位：____",
                label_hint="建设单位",
                location={"paragraph_index": 0},
            ),
            FillSlot(
                id="test:semantic:2",
                file_type="docx",
                kind="inline_blank",
                context="施工单位：____",
                label_hint="施工单位",
                location={"paragraph_index": 1},
            ),
            FillSlot(
                id="test:semantic:3",
                file_type="docx",
                kind="inline_blank",
                context="建设地址：____",
                label_hint="建设地址",
                location={"paragraph_index": 2},
            ),
            FillSlot(
                id="test:semantic:4",
                file_type="docx",
                kind="inline_blank",
                context="合同金额：____",
                label_hint="合同金额",
                location={"paragraph_index": 3},
            ),
        ]
        
        result = await matcher.match(source_text, slots)
        
        assert len(result.fills) >= 2
        
        fills_dict = {fill.slot_id: fill for fill in result.fills}
        
        if "test:semantic:1" in fills_dict:
            assert "万科" in fills_dict["test:semantic:1"].value or "发包人" in fills_dict["test:semantic:1"].source_field
        
        if "test:semantic:2" in fills_dict:
            assert "中建" in fills_dict["test:semantic:2"].value or "承包人" in fills_dict["test:semantic:2"].source_field
        
        print(f"\n✅ 语义匹配成功")
        for fill in result.fills:
            print(f"   {fill.slot_id}: {fill.value} (置信度: {fill.confidence:.2f})")

    @pytest.mark.asyncio
    async def test_ai_complex_document_structure(self):
        """测试 AI 处理复杂文档结构"""
        matcher = AIMatcher()
        
        source_text = """
        表1 第1行：工程项目名称 | 临港海洋装备研发基地建设项目
        表1 第2行：建设单位 | 上海临港海洋高新技术产业发展有限公司
        表1 第3行：施工单位 | 上海建工集团股份有限公司
        表1 第4行：监理单位 | 上海同济工程咨询有限公司
        表1 第5行：设计单位 | 同济大学建筑设计研究院
        表1 第6行：勘察单位 | 上海岩土工程勘察设计研究院
        表1 第7行：项目经理 | 张明远
        表1 第8行：项目经理证书编号 | 沪1312022202301001
        表1 第9行：总监理工程师 | 李建国
        表1 第10行：总监注册号 | 沪JL20230001
        表1 第11行：建筑面积 | 85000 平方米
        表1 第12行：结构形式 | 钢筋混凝土框架-核心筒结构
        表1 第13行：合同价款 | 12.8 亿元
        表1 第14行：施工许可证号 | 沪建施(2024)0100号
        """
        
        slots = []
        field_names = [
            ("工程名称", "项目全称：____"),
            ("建设单位", "业主单位：____"),
            ("施工单位", "承包人：____"),
            ("监理单位", "监理人：____"),
            ("项目经理", "项目负责人：____"),
            ("建筑面积", "总建筑面积：____"),
        ]
        
        for idx, (label, context) in enumerate(field_names):
            slots.append(
                FillSlot(
                    id=f"test:complex:{idx}",
                    file_type="docx",
                    kind="inline_blank",
                    context=context,
                    label_hint=label,
                    location={"paragraph_index": idx},
                )
            )
        
        result = await matcher.match(source_text, slots)
        
        assert len(result.source_fields) >= 5
        assert len(result.fills) >= 3
        
        print(f"\n✅ 复杂文档处理成功")
        print(f"   源字段数: {len(result.source_fields)}")
        print(f"   成功填充: {len(result.fills)}")
        print(f"   匹配模式: {result.mode}")
        
        for field in result.source_fields[:5]:
            print(f"   📝 {field.name}: {field.value}")

    @pytest.mark.asyncio
    async def test_ai_confidence_scoring(self):
        """测试 AI 置信度评分"""
        matcher = AIMatcher()
        
        source_text = """
        工程名称：测试项目A
        建设地址：北京市朝阳区测试路123号
        施工单位：测试建筑公司
        """
        
        slots = [
            FillSlot(
                id="test:conf:1",
                file_type="docx",
                kind="inline_blank",
                context="工程名称：____",
                label_hint="工程名称",
                location={},
            ),
            FillSlot(
                id="test:conf:2",
                file_type="docx",
                kind="inline_blank",
                context="不相关字段：____",
                label_hint="不相关字段",
                location={},
            ),
        ]
        
        result = await matcher.match(source_text, slots)
        
        if len(result.fills) > 0:
            for fill in result.fills:
                assert 0 <= fill.confidence <= 1.0
                assert fill.value
            
            high_conf_fills = [f for f in result.fills if f.confidence >= 0.8]
            
            print(f"\n✅ 置信度评分正常")
            print(f"   总填充数: {len(result.fills)}")
            print(f"   高置信度(>=0.8): {len(high_conf_fills)}")
            
            for fill in result.fills:
                emoji = "🟢" if fill.confidence >= 0.8 else "🟡" if fill.confidence >= 0.55 else "🔴"
                print(f"   {emoji} {fill.slot_id}: 置信度={fill.confidence:.2f}, 值={fill.value}")

    @pytest.mark.asyncio
    async def test_ai_narrative_text_extraction(self):
        """测试 AI 从叙述性文本中提取信息"""
        matcher = AIMatcher()
        
        source_text = """
        本工程位于上海市浦东新区张江高科技园区，东至科苑路，西至哈雷路，
        南至蔡伦路，北至龙东大道。项目总占地面积约50000平方米，
        总建筑面积为120000平方米，其中地上建筑面积90000平方米，
        地下建筑面积30000平方米。本工程由上海浦东发展集团投资建设，
        由上海建筑设计研究院设计，中建八局负责施工总承包。
        项目计划于2024年6月开工，预计2026年12月竣工。
        工程质量目标为确保达到国家优质工程标准。
        """
        
        slots = [
            FillSlot(
                id="test:narrative:1",
                file_type="docx",
                kind="trailing_label",
                context="本工程位于",
                label_hint="本工程位于",
                location={},
            ),
            FillSlot(
                id="test:narrative:2",
                file_type="docx",
                kind="trailing_label",
                context="建筑面积",
                label_hint="建筑面积",
                location={},
            ),
            FillSlot(
                id="test:narrative:3",
                file_type="docx",
                kind="trailing_label",
                context="施工单位",
                label_hint="施工单位",
                location={},
            ),
        ]
        
        result = await matcher.match(source_text, slots)
        
        assert len(result.source_fields) > 0
        
        print(f"\n✅ 叙述文本提取成功")
        print(f"   提取字段:")
        for field in result.source_fields:
            print(f"      • {field.name}: {field.value[:50]}...")

    @pytest.mark.asyncio
    async def test_ai_error_handling_and_fallback(self):
        """测试 AI 错误处理和降级机制"""
        matcher = AIMatcher()
        
        source_text = "工程名称：测试"
        slots = [
            FillSlot(
                id="test:error:1",
                file_type="docx",
                kind="inline_blank",
                context="项目名称：____",
                label_hint="项目名称",
                location={},
            ),
        ]
        
        try:
            result = await matcher.match(source_text, slots)
            
            assert result is not None
            assert result.mode in ["ai", "heuristic", "ai_with_heuristic_fallback", "heuristic_after_ai_error"]
            
            if result.mode == "heuristic_after_ai_error":
                assert result.warning
                print(f"\n⚠️ AI 调用失败，已降级到规则匹配")
                print(f"   错误信息: {result.warning}")
            elif result.mode == "heuristic":
                print(f"\nℹ️ 使用规则兜底匹配")
                if result.warning:
                    print(f"   原因: {result.warning}")
            else:
                print(f"\n✅ AI 匹配成功，模式: {result.mode}")
                
        except Exception as e:
            pytest.fail(f"AI 匹配器未正确处理错误: {e}")


class TestHeuristicFallbackQuality:
    """测试规则兜底质量（当 AI 不可用时）"""

    def test_heuristic_exact_match(self):
        """测试精确匹配"""
        fields, fills = heuristic_match(
            "工程名称：星河湾一期\n建设地址：上海市浦东新区",
            [
                FillSlot(
                    id="test:exact:1",
                    file_type="docx",
                    kind="inline_blank",
                    context="工程名称：____",
                    label_hint="工程名称",
                    location={},
                ),
            ]
        )
        
        assert len(fills) == 1
        assert fills[0].value == "星河湾一期"
        assert fills[0].confidence >= 0.95

    def test_heuristic_synonym_match(self):
        """测试同义词匹配"""
        fields, fills = heuristic_match(
            "发包人：万科地产\n承包人中建三局",
            [
                FillSlot(
                    id="test:synonym:1",
                    file_type="docx",
                    kind="empty_cell",
                    context="建设单位 | ",
                    label_hint="建设单位",
                    location={},
                ),
                FillSlot(
                    id="test:synonym:2",
                    file_type="docx",
                    kind="empty_cell",
                    context="施工单位 | ",
                    label_hint="施工单位",
                    location={},
                ),
            ]
        )
        
        assert len(fills) >= 1
        fills_dict = {f.slot_id: f for f in fills}
        
        if "test:synonym:1" in fills_dict:
            assert "万科" in fills_dict["test:synonym:1"].value

    def test_heuristic_partial_match(self):
        """测试部分匹配"""
        fields, fills = heuristic_match(
            "项目位于北京市海淀区中关村大街1号",
            [
                FillSlot(
                    id="test:partial:1",
                    file_type="docx",
                    kind="inline_blank",
                    context="建设地址：____",
                    label_hint="建设地址",
                    location={},
                ),
            ]
        )
        
        if len(fills) > 0:
            assert "北京" in fills[0].value

    def test_heuristic_no_false_positive(self):
        """测试避免误匹配"""
        fields, fills = heuristic_match(
            "工程名称：测试项目\n备注：无特殊说明",
            [
                FillSlot(
                    id="test:false:1",
                    file_type="docx",
                    kind="inline_blank",
                    context="项目经理：____",
                    label_hint="项目经理",
                    location={},
                ),
            ]
        )
        
        if len(fills) > 0:
            assert fills[0].confidence < 0.9 or "测试项目" not in fills[0].value


class TestJSONParsingRobustness:
    """测试 JSON 解析鲁棒性"""

    def test_parse_clean_json(self):
        """解析标准 JSON"""
        parsed = parse_json_object('{"fills": [{"slot_id": "1", "value": "test"}]}')
        assert "fills" in parsed
        assert len(parsed["fills"]) == 1

    def test_parse_markdown_fenced_json(self):
        """解析 Markdown 围栏 JSON"""
        parsed = parse_json_object('```json\n{"source_fields": []}\n```')
        assert parsed == {"source_fields": []}

    def test_parse_json_with_extra_text(self):
        """解析带额外文本的 JSON"""
        text = '这是额外的文本\n{"key": "value"}\n更多文本'
        parsed = parse_json_object(text)
        assert parsed == {"key": "value"}

    def test_parse_malformed_json_handling(self):
        """处理畸形 JSON"""
        with pytest.raises(Exception):
            parse_json_object('这不是 JSON')

    def test_parse_empty_content(self):
        """处理空内容"""
        with pytest.raises(Exception):
            parse_json_object("")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
