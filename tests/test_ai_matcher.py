"""
AI 匹配器单元测试

测试 ai_matcher 模块的各个功能：
1. 字段提取（规则提取和 AI 提取）
2. 字段匹配（规则匹配和 AI 匹配）
3. 同义词组和语义评分
4. 匹配结果合并
"""
import re
from pathlib import Path
from typing import List

import pytest

from app.ai_matcher import (
    AIMatcher,
    SourceField,
    heuristic_extract_fields,
    heuristic_match,
    infer_slot_label,
    normalize_label,
    semantic_score,
    synonym_group,
    candidate_fields_for_slot,
    build_slot_match_prompt,
    merge_fills,
)
from app.document_parser import FillMapping, FillSlot


class TestSemanticScoring:
    """语义评分测试"""

    def test_exact_match_returns_high_score(self):
        """完全匹配应返回高分"""
        score = semantic_score("工程名称", "工程名称")
        assert score >= 0.95

    def test_partial_match_returns_acceptable_score(self):
        """部分匹配应返回可接受的分数"""
        score = semantic_score("工程名称", "项目名称")
        assert 0.7 <= score < 0.98

    def test_contains_match_returns_high_score(self):
        """包含匹配应返回高分"""
        score1 = semantic_score("工程名称", "工程名称补充")
        score2 = semantic_score("工程名称补充", "工程名称")
        assert score1 >= 0.8
        assert score2 >= 0.8

    def test_different_meanings_return_low_score(self):
        """不同含义应返回低分"""
        score = semantic_score("工程名称", "建筑面积")
        assert score < 0.5

    def test_empty_inputs_return_zero(self):
        """空输入应返回零分"""
        assert semantic_score("", "工程名称") == 0.0
        assert semantic_score("工程名称", "") == 0.0
        assert semantic_score("", "") == 0.0

    def test_synonym_group_match(self):
        """同义词组匹配应返回高分"""
        score1 = semantic_score("项目经理", "项目负责人")
        score2 = semantic_score("建设单位", "发包人")
        assert score1 >= 0.85
        assert score2 >= 0.85


class TestSynonymGroups:
    """同义词组测试"""

    def test_project_name_synonyms(self):
        """项目名称相关同义词"""
        labels = ["工程名称", "项目名称", "项目全称", "工程项目名称"]
        for label in labels:
            assert synonym_group(label) == "工程名称"

    def test_location_synonyms(self):
        """地点相关同义词"""
        labels = ["工程地点", "建设地点", "建设地址", "项目地址", "工程地址"]
        for label in labels:
            assert synonym_group(label) == "工程地点"

    def test_unit_synonyms(self):
        """单位相关同义词"""
        assert synonym_group("建设单位") == "建设单位"
        assert synonym_group("发包人") == "建设单位"
        assert synonym_group("甲方") == "建设单位"

        assert synonym_group("施工单位") == "施工单位"
        assert synonym_group("承包人") == "施工单位"
        assert synonym_group("乙方") == "施工单位"

    def test_no_synonym_returns_empty(self):
        """无同义词应返回空字符串"""
        assert synonym_group("随机文本") == ""
        assert synonym_group("不存在") == ""

    def test_cert_number_synonyms(self):
        """证书编号相关同义词"""
        labels = ["项目经理证书编号", "项目经理执业证书号", "项目经理证号"]
        for label in labels:
            assert synonym_group(label) == "项目经理证书编号"

        labels = ["总监注册号", "总监注册编号"]
        for label in labels:
            assert synonym_group(label) == "总监注册号"


class TestLabelNormalization:
    """标签规范化测试"""

    def test_removes_extra_whitespace(self):
        """移除多余空白"""
        assert normalize_label("  工程  名称  ") == "工程名称"

    def test_removes_special_markers(self):
        """移除特殊标记"""
        assert normalize_label("当前单元格工程名称") == "工程名称"
        assert normalize_label("左侧建设单位") == "建设单位"
        assert normalize_label("空白") == ""

    def test_removes_brackets(self):
        """移除括号"""
        assert normalize_label("工程名称（补充）") == "工程名称补充"
        assert normalize_label("项目[名称]") == "项目名称"

    def test_removes_dashes(self):
        """移除短横线"""
        assert normalize_label("工程-名称") == "工程名称"
        assert normalize_label("项目——名称") == "项目名称"


class TestFieldExtraction:
    """字段提取测试"""

    def test_extract_from_label_value_format(self):
        """从标签:值格式提取"""
        text = "工程名称：测试项目\n建设单位：测试公司"
        fields = heuristic_extract_fields(text)

        field_dict = {f.name: f.value for f in fields}
        assert "工程名称" in field_dict
        assert field_dict["工程名称"] == "测试项目"

    def test_extract_from_table_format(self):
        """从表格格式提取"""
        text = "表1 第1行：项目全称 | 滨江智慧产业园二期工程"
        fields = heuristic_extract_fields(text)

        assert any(f.name == "项目全称" and f.value == "滨江智慧产业园二期工程" for f in fields)

    def test_extract_from_role_table_format(self):
        """从角色表格格式提取"""
        text = "参建责任主体: A2=施工总承包单位 | B2=浙江省三建建设集团有限公司 | C2=何伟 | D2=浙1332022202307788"
        fields = heuristic_extract_fields(text)

        field_dict = {f.name: f.value for f in fields}
        assert field_dict.get("施工单位") == "浙江省三建建设集团有限公司"
        assert field_dict.get("项目经理") == "何伟"
        assert field_dict.get("项目经理证书编号") == "浙1332022202307788"

    def test_extract_from_classified_row(self):
        """从分类行格式提取"""
        text = "工程概况: A2=基础信息 | B2=工程项目名称 | C2=临港海洋装备研发基地一期 | D2=立项批复 | E2=已核"
        fields = heuristic_extract_fields(text)

        assert any("工程项目名称" in f.name and "临港海洋装备研发基地" in f.value for f in fields)

    def test_extract_from_narrative_format(self):
        """从叙述格式提取"""
        text = "项目全称为滨江智慧产业园二期工程，项目代码为 BJZHY-2026-02。"
        fields = heuristic_extract_fields(text)

        field_dict = {f.name: f.value for f in fields}
        assert "项目全称" in field_dict or "工程名称" in field_dict
        assert "BJZHY-2026-02" in field_dict.values()

    def test_extract_deduplicates_fields(self):
        """去重字段"""
        text = "工程名称：项目A\n工程名称：项目B"
        fields = heuristic_extract_fields(text)

        names = [f.name for f in fields]
        assert names.count("工程名称") <= 1

    def test_ignores_generic_headers(self):
        """忽略通用表头"""
        text = "字段：内容\n备注：测试\n角色：管理员"
        fields = heuristic_extract_fields(text)

        names = [f.name for f in fields]
        assert "字段" not in names
        assert "备注" not in names
        assert "角色" not in names

    def test_respects_field_name_length(self):
        """尊重字段名长度限制"""
        text = "短：值1\n非常长的字段名称超过三十个字符：这个值应该被忽略"
        fields = heuristic_extract_fields(text)

        names = [f.name for f in fields]
        assert all(len(n) <= 30 for n in names)

    def test_respects_value_length(self):
        """尊重值长度限制"""
        text = "字段：正常值\n另一个字段：" + "x" * 200
        fields = heuristic_extract_fields(text)

        values = [f.value for f in fields]
        assert all(len(v) <= 120 for v in values)

    def test_extracts_from_multiple_lines(self):
        """从多行提取"""
        text = """
        工程名称：项目A
        建设单位：公司A
        施工单位：公司B
        监理单位：公司C
        """
        fields = heuristic_extract_fields(text)

        assert len(fields) >= 4
        names = {f.name for f in fields}
        assert "工程名称" in names
        assert "建设单位" in names


class TestSlotLabelInference:
    """槽位标签推断测试"""

    def test_infer_exact_match(self):
        """推断精确匹配"""
        slot = FillSlot(
            id="test:1",
            file_type="docx",
            kind="inline_blank",
            context="工程名称：____",
            label_hint="工程名称",
            location={}
        )
        assert infer_slot_label(slot) == "工程名称"

    def test_infer_from_synonyms(self):
        """从同义词推断"""
        slot = FillSlot(
            id="test:1",
            file_type="docx",
            kind="inline_blank",
            context="项目名称：____",
            label_hint="项目名称",
            location={}
        )
        assert infer_slot_label(slot) == "工程名称"

    def test_infer_from_context(self):
        """从上下文推断"""
        slot = FillSlot(
            id="test:1",
            file_type="docx",
            kind="trailing_label",
            context="本工程位于____，周边市政道路已具备施工条件。",
            label_hint="本工程位于",
            location={}
        )
        result = infer_slot_label(slot)
        assert result in ["工程地点", ""]

    def test_skip_review_related_slots(self):
        """跳过审核相关槽位"""
        slot = FillSlot(
            id="test:1",
            file_type="docx",
            kind="empty_cell",
            context="复核意见",
            label_hint="复核意见",
            location={}
        )
        assert infer_slot_label(slot) == "__SKIP__"

    def test_infer_from_phrase_rules(self):
        """从短语规则推断"""
        slot = FillSlot(
            id="test:1",
            file_type="docx",
            kind="trailing_label",
            context="施工许可证：",
            label_hint="施工许可证",
            location={}
        )
        assert infer_slot_label(slot) == "施工许可证"


class TestHeuristicMatching:
    """规则匹配测试"""

    def test_match_simple_fields(self):
        """匹配简单字段"""
        source = "工程名称：测试项目\n建设单位：测试公司"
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

        assert len(fields) > 0
        assert len(fills) > 0
        assert fills[0].value == "测试项目"
        assert fills[0].confidence >= 0.55

    def test_match_with_semantic_similarity(self):
        """语义相似性匹配"""
        source = "建设地址：上海市浦东新区"
        slots = [
            FillSlot(
                id="test:1",
                file_type="docx",
                kind="inline_blank",
                context="工程地点：____",
                label_hint="工程地点",
                location={}
            )
        ]

        fields, fills = heuristic_match(source, slots)

        assert len(fills) > 0
        assert "上海" in fills[0].value or "浦东" in fills[0].value

    def test_match_with_low_similarity_skipped(self):
        """低相似度跳过"""
        source = "建筑面积：10000平方米"
        slots = [
            FillSlot(
                id="test:1",
                file_type="docx",
                kind="trailing_label",
                context="项目经理：",
                label_hint="项目经理",
                location={}
            )
        ]

        fields, fills = heuristic_match(source, slots)

        assert len(fills) == 0

    def test_match_respects_threshold(self):
        """匹配尊重阈值"""
        source = "工程名称：项目A\n建设单位：公司B"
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

    def test_match_skips_review_slots(self):
        """跳过审核槽位"""
        source = "复核意见：通过"
        slots = [
            FillSlot(
                id="test:1",
                file_type="docx",
                kind="empty_cell",
                context="复核意见",
                label_hint="复核意见",
                location={}
            )
        ]

        fields, fills = heuristic_match(source, slots)

        assert len(fills) == 0

    def test_match_multiple_slots(self):
        """匹配多个槽位"""
        source = """
        工程名称：项目A
        建设单位：公司B
        施工单位：公司C
        监理单位：公司D
        设计单位：公司E
        """
        slots = [
            FillSlot(id=f"test:{i}", file_type="docx", kind="trailing_label",
                    context=f"{label}：", label_hint=label, location={})
            for i, label in enumerate(["工程名称", "建设单位", "施工单位"])
        ]

        fields, fills = heuristic_match(source, slots)

        assert len(fills) >= 2


class TestCandidateSelection:
    """候选选择测试"""

    def test_select_relevant_candidates(self):
        """选择相关候选"""
        fields = [
            SourceField(name="工程名称", value="项目A"),
            SourceField(name="建设单位", value="公司A"),
            SourceField(name="建筑面积", value="10000"),
            SourceField(name="项目经理", value="张三"),
        ]

        slot = FillSlot(
            id="test:1",
            file_type="docx",
            kind="trailing_label",
            context="项目名称：",
            label_hint="项目名称",
            location={}
        )

        candidates = candidate_fields_for_slot(slot, fields)

        assert len(candidates) <= 4
        assert any("工程名称" in c.name or "项目名称" in c.name for c in candidates)

    def test_limit_candidate_count(self):
        """限制候选数量"""
        fields = [
            SourceField(name=f"字段{i}", value=f"值{i}")
            for i in range(20)
        ]

        slot = FillSlot(
            id="test:1",
            file_type="docx",
            kind="trailing_label",
            context="测试：",
            label_hint="测试",
            location={}
        )

        candidates = candidate_fields_for_slot(slot, fields, limit=4)
        assert len(candidates) <= 4


class TestSlotMatchPrompt:
    """槽位匹配提示测试"""

    def test_build_prompt_format(self):
        """构建提示格式"""
        slot = FillSlot(
            id="test:1",
            file_type="docx",
            kind="trailing_label",
            context="工程名称：____",
            label_hint="工程名称",
            location={}
        )

        candidates = [
            SourceField(name="工程名称", value="测试项目"),
            SourceField(name="建设单位", value="测试公司"),
        ]

        prompt = build_slot_match_prompt(slot, candidates)

        assert "工程名称" in prompt
        assert "1.工程名称=测试项目" in prompt
        assert "2.建设单位=测试公司" in prompt

    def test_truncate_long_context(self):
        """截断长上下文"""
        long_context = "A" * 200
        slot = FillSlot(
            id="test:1",
            file_type="docx",
            kind="trailing_label",
            context=long_context,
            label_hint="测试",
            location={}
        )

        candidates = [SourceField(name="字段", value="值")]
        prompt = build_slot_match_prompt(slot, candidates)

        assert len(prompt) <= 200


class TestFillMerging:
    """填充合并测试"""

    def test_merge_ai_and_fallback(self):
        """合并 AI 和规则结果"""
        ai_fills = [
            FillMapping(slot_id="test:1", value="AI值", source_field="字段1", confidence=0.9),
            FillMapping(slot_id="test:2", value="AI值2", source_field="字段2", confidence=0.9),
        ]

        fallback_fills = [
            FillMapping(slot_id="test:1", value="规则值", source_field="字段1", confidence=0.8),
            FillMapping(slot_id="test:3", value="规则值3", source_field="字段3", confidence=0.8),
        ]

        merged = merge_fills(ai_fills, fallback_fills)

        assert len(merged) == 3
        assert any(f.slot_id == "test:1" and f.value == "AI值" for f in merged)
        assert any(f.slot_id == "test:2" for f in merged)
        assert any(f.slot_id == "test:3" for f in merged)

    def test_skip_low_confidence_in_merge(self):
        """合并时跳过低置信度"""
        ai_fills = [
            FillMapping(slot_id="test:1", value="AI值", source_field="字段1", confidence=0.4),
        ]

        fallback_fills = [
            FillMapping(slot_id="test:2", value="规则值", source_field="字段2", confidence=0.9),
        ]

        merged = merge_fills(ai_fills, fallback_fills)

        assert len(merged) == 1
        assert merged[0].slot_id == "test:2"

    def test_empty_primary_uses_fallback(self):
        """主列表为空时使用备用"""
        ai_fills: List[FillMapping] = []
        fallback_fills = [
            FillMapping(slot_id="test:1", value="规则值", source_field="字段1", confidence=0.9),
        ]

        merged = merge_fills(ai_fills, fallback_fills)

        assert len(merged) == 1
        assert merged[0].value == "规则值"


class TestAIMatcherConfiguration:
    """AI 匹配器配置测试"""

    def test_missing_api_key_uses_fallback(self):
        """缺少 API key 使用规则匹配"""
        import os
        original_key = os.environ.get("OPENAI_API_KEY", "")

        try:
            os.environ["OPENAI_API_KEY"] = ""

            matcher = AIMatcher()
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

            import asyncio
            result = asyncio.run(matcher.match(source, slots))

            assert result.mode == "heuristic"
            assert "未配置" in result.warning or "OPENAI_API_KEY" in result.warning
        finally:
            os.environ["OPENAI_API_KEY"] = original_key

    def test_missing_model_uses_fallback(self):
        """缺少模型使用规则匹配"""
        import os
        original_key = os.environ.get("OPENAI_API_KEY", "")
        original_model = os.environ.get("OPENAI_MODEL", "")

        try:
            os.environ["OPENAI_API_KEY"] = "fake-key"
            os.environ["OPENAI_MODEL"] = ""

            matcher = AIMatcher()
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

            import asyncio
            result = asyncio.run(matcher.match(source, slots))

            assert result.mode == "heuristic"
        finally:
            os.environ["OPENAI_API_KEY"] = original_key
            os.environ["OPENAI_MODEL"] = original_model

    def test_timeout_parsing(self):
        """超时解析"""
        from app.ai_matcher import parse_timeout

        assert parse_timeout("20") == 20.0
        assert parse_timeout("30.5") == 30.5
        assert parse_timeout("invalid") == 20.0
        assert parse_timeout("1") == 3.0
        assert parse_timeout("100") == 60.0


class TestSourceFieldDataClass:
    """SourceField 数据类测试"""

    def test_source_field_to_dict(self):
        """测试 SourceField 转换为字典"""
        field = SourceField(
            name="工程名称",
            value="测试项目",
            evidence="测试证据"
        )

        d = field.to_dict()
        assert d["name"] == "工程名称"
        assert d["value"] == "测试项目"
        assert d["evidence"] == "测试证据"

    def test_source_field_defaults(self):
        """测试 SourceField 默认值"""
        field = SourceField(name="字段", value="值")

        assert field.evidence == ""


class TestRealWorldScenarios:
    """真实场景测试"""

    def test_construction_project_scenario(self):
        """建筑项目场景"""
        source_text = """
        项目全称为滨江智慧产业园二期工程，项目代码为 BJZHY-2026-02。
        项目位于南京市江北新区研创园浦滨路 199 号。
        工程建设内容包括地上12层、地下2层的研发办公，总建筑面积为 128,560.35 平方米。
        结构形式为框架-核心筒结构。
        施工合同编号为 BJZHY-SG-2026-018，施工许可证编号为 320111202606180101。
        合同造价为 486,320,000 元。
        计划开工日期为 2026年06月18日，计划竣工日期为 2028年03月30日。

        表1 第1行：建设单位 | 南京滨江科创发展有限公司
        表1 第2行：施工总承包单位 | 中国建筑第八工程局有限公司
        表1 第3行：监理单位 | 江苏建科工程咨询有限公司
        表1 第4行：设计单位 | 东南大学建筑设计研究院有限公司
        表1 第5行：勘察单位 | 江苏省地质工程勘察院

        表2 第1行：项目经理 | 周明远
        表2 第2行：项目经理执业证书号 | 苏1322023202401188
        表2 第3行：总监理工程师 | 李建国
        表2 第4行：总监注册号 | 32009876
        """

        expected_fields = [
            "工程名称", "项目代码", "工程地点", "建筑面积", "结构类型",
            "合同编号", "施工许可证", "合同金额", "开工日期", "竣工日期",
            "建设单位", "施工单位", "监理单位", "设计单位", "勘察单位",
            "项目经理", "总监理工程师"
        ]

        fields = heuristic_extract_fields(source_text)
        field_names = {f.name for f in fields}

        matched_count = sum(1 for expected in expected_fields if any(expected in name for name in field_names))
        match_rate = matched_count / len(expected_fields)

        assert match_rate >= 0.7, f"匹配率过低: {match_rate:.1%}"

    def test_multiple_role_types_extraction(self):
        """多角色类型提取"""
        source_text = """
        参建责任主体: A2=业主单位 | B2=上海临港海洋科技发展有限公司 | C2=赵海峰 | D2=有效
        参建责任主体: A3=施工方 | B3=上海建工一建集团有限公司 | C3=陈立新 | D3=有效
        参建责任主体: A4=监理人 | B4=上海同济工程项目管理咨询有限公司 | C4=黄志强 | D4=有效
        参建责任主体: A5=设计人 | B5=华东建筑设计研究院有限公司 | C5=孙亦安 | D5=有效
        参建责任主体: A6=勘察人 | B6=上海岩土工程勘察设计研究院有限公司 | C6=吴启明 | D6=有效
        """

        fields = heuristic_extract_fields(source_text)
        field_dict = {f.name: f.value for f in fields}

        assert field_dict.get("建设单位") == "上海临港海洋科技发展有限公司"
        assert field_dict.get("施工单位") == "上海建工一建集团有限公司"
        assert field_dict.get("监理单位") == "上海同济工程项目管理咨询有限公司"
        assert field_dict.get("设计单位") == "华东建筑设计研究院有限公司"
        assert field_dict.get("勘察单位") == "上海岩土工程勘察设计研究院有限公司"

        assert field_dict.get("项目经理") == "陈立新"
        assert field_dict.get("总监理工程师") == "黄志强"
