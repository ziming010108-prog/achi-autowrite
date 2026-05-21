from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

import httpx
from dotenv import load_dotenv

from app.document_parser import FillMapping, FillSlot


def load_runtime_env() -> None:
    paths = []
    explicit = os.getenv("ARCHI_CONFIG_PATH", "").strip()
    if explicit:
        paths.append(Path(explicit))
    if hasattr(sys, "_MEIPASS"):
        paths.append(Path(sys._MEIPASS) / ".env")
    paths.append(Path(__file__).resolve().parent.parent / ".env")
    paths.append(Path.cwd() / ".env")
    for path in paths:
        if path.exists():
            load_dotenv(path, override=False)


load_runtime_env()

SOURCE_LIMIT = 14000
SLOT_LIMIT = 120


@dataclass
class SourceField:
    name: str
    value: str
    evidence: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class MatchResult:
    source_fields: List[SourceField]
    fills: List[FillMapping]
    mode: str
    warning: str = ""


class AIMatcher:
    def __init__(self) -> None:
        self.api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.model = os.getenv("OPENAI_MODEL", "").strip()
        self.timeout_seconds = parse_timeout(os.getenv("OPENAI_TIMEOUT_SECONDS", "20"))

    async def match(self, source_text: str, slots: Iterable[FillSlot], require_ai: bool = False) -> MatchResult:
        slot_list = list(slots)[:SLOT_LIMIT]

        if require_ai and not self.api_key:
            raise ValueError("严格 AI 模式要求配置 OPENAI_API_KEY。")
        if require_ai and not self.model:
            raise ValueError("严格 AI 模式要求配置 OPENAI_MODEL。")

        # 先获取规则兜底结果（备用）
        fallback_fields: List[SourceField] = []
        fallback_fills: List[FillMapping] = []
        if not require_ai:
            fallback_fields, fallback_fills = heuristic_match(source_text, slot_list)
        
        # 检查 AI 配置
        if not self.api_key:
            return MatchResult(
                source_fields=fallback_fields,
                fills=fallback_fills,
                mode="heuristic",
                warning="未配置 OPENAI_API_KEY，已使用规则兜底匹配。",
            )
        if not self.model:
            return MatchResult(
                source_fields=fallback_fields,
                fills=fallback_fills,
                mode="heuristic",
                warning="未配置 OPENAI_MODEL，已使用规则兜底匹配。",
            )

        try:
            # 优先调用 AI 进行智能提取和匹配
            ai_fields, ai_fills = await self._call_ai(source_text, slot_list, require_ai=require_ai)

            if require_ai:
                if not ai_fields:
                    raise ValueError("AI 未从参考资料中提取到带来源证据的字段。")
                if not ai_fills:
                    raise ValueError("AI 未返回任何可用填充结果。")
                return MatchResult(source_fields=ai_fields, fills=ai_fills, mode="ai", warning="")

            if not ai_fills:
                # AI 未返回结果，使用规则兜底
                return MatchResult(
                    source_fields=ai_fields or fallback_fields,
                    fills=fallback_fills,
                    mode="ai_with_heuristic_fallback",
                    warning="AI 未返回可用填充结果，已使用规则兜底匹配。",
                )
            
            # AI 返回了结果，合并 AI 结果和规则结果（AI 优先）
            merged_fills = merge_fills(ai_fills, fallback_fills)
            
            # 判断是否需要规则补齐
            warning = ""
            if len(merged_fills) > len(ai_fills):
                warning = "AI 结果已用规则兜底补齐缺失项。"
            elif len(ai_fills) > len(fallback_fills):
                warning = "AI 智能匹配成功，识别到更多字段。"
            
            return MatchResult(
                source_fields=ai_fields or fallback_fields, 
                fills=merged_fills, 
                mode="ai", 
                warning=warning
            )
        except Exception as exc:
            if require_ai:
                raise
            # AI 调用失败，使用规则兜底
            return MatchResult(
                source_fields=fallback_fields,
                fills=fallback_fills,
                mode="ai_with_heuristic_fallback",
                warning=f"AI 调用失败，已使用规则兜底匹配：{exc}",
            )

    async def _call_ai(
        self,
        source_text: str,
        slots: List[FillSlot],
        require_ai: bool = False,
    ) -> Tuple[List[SourceField], List[FillMapping]]:
        # 优先使用 AI 智能提取字段
        limited_source_text = prepare_ai_extraction_text(source_text[:SOURCE_LIMIT])
        ai_fields = await self._ai_extract_fields(limited_source_text, require_evidence=require_ai)

        # 如果 AI 提取失败，使用规则提取作为备用
        if not ai_fields and not require_ai:
            ai_fields = heuristic_extract_fields(source_text[:SOURCE_LIMIT])

        if not ai_fields:
            return [], []

        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        match_timeout = max(self.timeout_seconds, 90.0) if require_ai else self.timeout_seconds
        async with httpx.AsyncClient(timeout=match_timeout) as client:
            url = f"{self.base_url}/chat/completions"
            if require_ai:
                fills = await match_slots_with_ai_batch(client, url, headers, self.model, ai_fields, slots)
                filled_slot_ids = {fill.slot_id for fill in fills}
                missing_slots = [
                    slot
                    for slot in slots
                    if infer_slot_label(slot) != "__SKIP__" and slot.id not in filled_slot_ids
                ]
                if missing_slots:
                    supplemental_fills = await match_slots_with_ai(
                        client,
                        url,
                        headers,
                        self.model,
                        ai_fields,
                        missing_slots,
                    )
                    fills = merge_fills(fills, supplemental_fills)
            else:
                fills = await match_slots_with_ai(client, url, headers, self.model, ai_fields, slots)
        return ai_fields, fills

    async def _ai_extract_fields(self, source_text: str, require_evidence: bool = False) -> List[SourceField]:
        """使用 AI 智能提取字段"""
        if not self.api_key or not self.model:
            return []
        
        prompt = f"""从以下建筑项目资料中提取所有可用于填写目标表单的字段信息。

资料内容：
{source_text[:12000]}

提取要求：
1. 只能提取资料内容中明确出现的信息，不能推测、补写或改写。
2. 优先提取“自动填写字段”“字段名称/字段值”“信息项/内容”“条目/数值”等结构化字段。
3. 覆盖项目基本信息、合同许可信息、单位信息、人员信息、质量安全目标、责任主体负责人等可填写字段。
4. 如果原文出现“工程建设内容包括...，总建筑面积为...”，必须把“工程建设内容包括”后到“总建筑面积”前的内容提取为“建设规模”。
5. 如果原文出现“总建筑面积为...”，同时可提取“建筑面积”或“总建筑面积”，字段值保持面积本身。
6. 每个字段必须给出 evidence，evidence 必须是资料内容中的原文短句或原始表格片段，能证明 value 的来源。

返回严格的 JSON 格式：
{{
    "fields": [
        {{"name": "字段名称", "value": "字段值", "evidence": "来源原文或表格片段"}},
        ...
    ]
}}

注意：
- 只返回 JSON，不要其他文字
- 如果没有某个字段，不要包含它
- 字段名称尽量使用资料中的原字段名或常见标准名称
- 日期格式保持原文
- evidence 不能为空
"""

        try:
            headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
            payload = {
                "model": self.model,
                "temperature": 0,
                "max_tokens": 8000,
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
            }

            async with httpx.AsyncClient(timeout=max(self.timeout_seconds, 45.0)) as client:
                content = ""
                last_exc: Exception | None = None
                for _ in range(2):
                    try:
                        response = await client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
                        response.raise_for_status()
                        message = response.json()["choices"][0]["message"]
                        content = message.get("content", "") or message.get("reasoning_content", "")
                        break
                    except Exception as exc:
                        last_exc = exc
                if not content and last_exc:
                    raise last_exc
            
            # 解析 AI 返回的 JSON
            data = parse_json_object(content)
            fields = []
            normalized_source = normalize_source_text(source_text)
            for field_data in data.get("fields", []):
                name = field_data.get("name", "").strip()
                value = field_data.get("value", "").strip()
                evidence = field_data.get("evidence", "").strip()
                if not evidence and not require_evidence:
                    evidence = "AI提取"
                if (
                    name
                    and value
                    and evidence
                    and (not require_evidence or is_source_backed(value, evidence, normalized_source))
                ):
                    fields.append(SourceField(name=name, value=value, evidence=evidence))
            
            return fields
        except Exception as exc:
            print(f"AI 字段提取失败: {exc}")
            return []


def parse_json_object(content: str) -> dict:
    text = content.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end >= start:
        text = text[start : end + 1]
    return json.loads(text)


def normalize_source_text(text: str) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def prepare_ai_extraction_text(source_text: str) -> str:
    lines = [line for line in source_text.splitlines() if line.strip()]
    priority_markers = (
        "自动填写字段",
        "字段名称",
        "字段值",
        "信息项",
        "内容",
        "条目",
        "数值",
        "工程建设内容包括",
    )
    priority = [line for line in lines if any(marker in line for marker in priority_markers)]
    remaining = [line for line in lines if line not in priority]
    ordered = priority + remaining
    text = "\n".join(ordered)
    return text[:SOURCE_LIMIT]


def is_source_backed(value: str, evidence: str, normalized_source: str) -> bool:
    normalized_value = normalize_source_text(value)
    normalized_evidence = normalize_source_text(evidence)
    if normalized_evidence and normalized_evidence in normalized_source:
        return True
    if normalized_value and normalized_value in normalized_source:
        return True
    return False


def parse_timeout(value: str) -> float:
    try:
        timeout = float(value)
    except (TypeError, ValueError):
        return 20.0
    return min(max(timeout, 3.0), 60.0)


def merge_fills(primary: Iterable[FillMapping], fallback: Iterable[FillMapping]) -> List[FillMapping]:
    merged: List[FillMapping] = []
    used_slots = set()
    primary_count = 0
    fallback_count = 0
    
    # 先添加 AI 结果（primary）
    for fill in primary:
        if fill.slot_id and fill.value and fill.confidence >= 0.55:
            merged.append(fill)
            used_slots.add(fill.slot_id)
            primary_count += 1
    
    # 再添加规则结果（fallback），但跳过已有 AI 结果的 slot
    for fill in fallback:
        if fill.slot_id not in used_slots and fill.value and fill.confidence >= 0.55:
            merged.append(fill)
            used_slots.add(fill.slot_id)
            fallback_count += 1
    
    print(f"[merge_fills] AI结果: {primary_count}个, 规则补齐: {fallback_count}个, 总计: {len(merged)}个")
    return merged


async def match_slots_with_ai(
    client: httpx.AsyncClient,
    url: str,
    headers: dict,
    model: str,
    fields: List[SourceField],
    slots: List[FillSlot],
) -> List[FillMapping]:
    semaphore = asyncio.Semaphore(4)
    
    # 统计
    total_slots = len(slots)
    success_count = 0
    fail_count = 0
    error_count = 0

    async def match_one(slot: FillSlot) -> Optional[FillMapping]:
        nonlocal success_count, fail_count, error_count

        if infer_slot_label(slot) == "__SKIP__":
            fail_count += 1
            return None

        candidates = candidate_fields_for_slot(slot, fields)
        if not candidates:
            fail_count += 1
            return None
        prompt = build_slot_match_prompt(slot, candidates)
        payload = {
            "model": model,
            "temperature": 0,
            "max_tokens": 100,
            "messages": [{"role": "user", "content": prompt}],
        }
        try:
            async with semaphore:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                message = response.json()["choices"][0]["message"]
                content = message.get("content", "") or message.get("reasoning_content", "")
            selected = parse_candidate_index(content, len(candidates))
            if selected is None:
                fail_count += 1
                return None
            field = candidates[selected]
            success_count += 1
            return FillMapping(
                slot_id=slot.id,
                value=field.value,
                source_field=field.name,
                confidence=0.9,
                reason="AI 语义选择候选字段",
            )
        except Exception as exc:
            error_count += 1
            print(f"[AI匹配错误] {slot.id}: {exc}")
            return None

    results = await asyncio.gather(*(match_one(slot) for slot in slots), return_exceptions=True)
    fills: List[FillMapping] = []
    for result in results:
        if isinstance(result, FillMapping):
            fills.append(result)
    
    print(f"[match_slots_with_ai] 总槽位: {total_slots}, 成功: {success_count}, 失败: {fail_count}, 错误: {error_count}")
    return fills


async def match_slots_with_ai_batch(
    client: httpx.AsyncClient,
    url: str,
    headers: dict,
    model: str,
    fields: List[SourceField],
    slots: List[FillSlot],
) -> List[FillMapping]:
    fillable_slots = [slot for slot in slots if infer_slot_label(slot) != "__SKIP__"]
    if not fillable_slots or not fields:
        return []

    slot_lines = []
    for index, slot in enumerate(fillable_slots, start=1):
        label = clean_value(slot.label_hint or infer_slot_label(slot) or slot.context)[:80]
        context = clean_value(slot.context)[:160]
        slot_lines.append(f"{index}. slot_id={slot.id}；待填={label}；上下文={context}")

    field_lines = []
    for index, field in enumerate(fields, start=1):
        evidence = clean_value(field.evidence)[:120]
        field_lines.append(f"{index}. {field.name}={field.value[:100]}；证据={evidence}")

    prompt = f"""你要完成建筑资料自动填写的 AI 匹配步骤。

要求：
1. 只能从“参考字段”中选择值填入“待填槽位”，不得自由生成。
2. 每个待填槽位如果存在同义或明显对应的参考字段，必须选择该字段。
3. 复核意见、审核结论、核验结论、复核/审核日期这类人工审批字段不在待填槽位列表中，不需要处理。
4. 返回严格 JSON，不要 Markdown，不要解释。

待填槽位：
{chr(10).join(slot_lines)}

参考字段：
{chr(10).join(field_lines)}

返回格式：
{{
  "fills": [
    {{"slot_id": "待填槽位slot_id", "field_index": 1, "confidence": 0.95, "reason": "AI识别待填字段并选择参考来源"}}
  ]
}}
"""
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 8000,
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"},
    }
    content = ""
    last_exc: Exception | None = None
    for _ in range(2):
        try:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            message = response.json()["choices"][0]["message"]
            content = message.get("content", "") or message.get("reasoning_content", "")
            break
        except Exception as exc:
            last_exc = exc
    if not content and last_exc:
        raise last_exc
    data = parse_json_object(content)

    field_by_index = {index: field for index, field in enumerate(fields, start=1)}
    valid_slot_ids = {slot.id for slot in fillable_slots}
    fills: List[FillMapping] = []
    used_slots = set()
    for item in data.get("fills", []):
        slot_id = str(item.get("slot_id", "")).strip()
        try:
            field_index = int(item.get("field_index", 0))
        except (TypeError, ValueError):
            continue
        field = field_by_index.get(field_index)
        if not slot_id or slot_id not in valid_slot_ids or slot_id in used_slots or not field:
            continue
        try:
            confidence = float(item.get("confidence", 0.9))
        except (TypeError, ValueError):
            confidence = 0.9
        fills.append(
            FillMapping(
                slot_id=slot_id,
                value=field.value,
                source_field=field.name,
                confidence=min(max(confidence, 0.0), 1.0),
                reason="AI识别待填字段并选择参考来源",
            )
        )
        used_slots.add(slot_id)

    print(f"[match_slots_with_ai_batch] 总槽位: {len(slots)}, 可填: {len(fillable_slots)}, 成功: {len(fills)}")
    return fills


def candidate_fields_for_slot(slot: FillSlot, fields: List[SourceField], limit: int = 40) -> List[SourceField]:
    label = normalize_label(infer_slot_label(slot) or slot.label_hint or slot.context)
    ranked = sorted(
        fields,
        key=lambda field: semantic_score(label, normalize_label(field.name)),
        reverse=True,
    )
    candidates = [field for field in ranked if field.name and field.value][:limit]
    return candidates


def build_slot_match_prompt(slot: FillSlot, candidates: List[SourceField]) -> str:
    label = clean_value(slot.label_hint or slot.context)[:60]
    context = clean_value(slot.context)[:80]
    candidate_text = "；".join(
        f"{index}.{field.name}={field.value[:60]}" for index, field in enumerate(candidates, start=1)
    )
    return (
        f"待填：{label or context}。上下文：{context}。候选：{candidate_text}。"
        "请先理解待填字段含义，再从候选中选择唯一来源字段。"
        "如果候选字段名称与待填字段同义或字段值明显对应，不要返回0。"
        "只返回最匹配候选编号，确实没有来源才返回0。"
    )


def parse_candidate_index(content: str, candidate_count: int) -> Optional[int]:
    text = str(content or "").strip()
    match = re.search(r"\b([0-9]+)\b", text)
    if not match:
        return None
    value = int(match.group(1))
    if value <= 0 or value > candidate_count:
        return None
    return value - 1


def heuristic_match(source_text: str, slots: Iterable[FillSlot]) -> Tuple[List[SourceField], List[FillMapping]]:
    fields = heuristic_extract_fields(source_text)
    fills: List[FillMapping] = []
    for slot in slots:
        inferred_label = infer_slot_label(slot)
        if inferred_label == "__SKIP__":
            continue
        label = normalize_label(inferred_label or slot.label_hint or slot.context)
        best_field = None
        best_score = 0.0
        for field in fields:
            score = semantic_score(label, normalize_label(field.name))
            if score > best_score:
                best_score = score
                best_field = field
        if best_field and best_score >= 0.58:
            fills.append(
                FillMapping(
                    slot_id=slot.id,
                    value=best_field.value,
                    source_field=best_field.name,
                    confidence=min(0.95, best_score),
                    reason="规则兜底：字段标签语义相近",
                )
            )
    return fields, fills


def infer_slot_label(slot: FillSlot) -> str:
    # 跳过不需要填写的字段：复核意见、审核结论、待复核（无对应数据源）
    if any(word in slot.label_hint for word in ["复核意见", "审核意见", "审核结论", "核验结论", "复核结论", "复核状态", "待复核", "复核日期", "审核日期", "填写说明", "人工填写"]):
        return "__SKIP__"
    normalized_hint = normalize_label(slot.label_hint)
    if synonym_group(normalized_hint):
        return normalized_hint
    text = f"{slot.label_hint} {slot.context}"
    phrase_rules = [
        ("建设单位负责人", ["建设单位负责人", "业主单位负责人", "发包人负责人"]),
        ("施工单位负责人", ["施工单位负责人", "施工方负责人", "承包单位负责人", "承包人负责人"]),
        ("监理单位负责人", ["监理单位负责人", "监理人负责人"]),
        ("设计单位负责人", ["设计单位负责人", "设计人负责人"]),
        ("勘察单位负责人", ["勘察单位负责人", "勘察人负责人"]),
        ("项目经理证书编号", ["项目经理证书", "项目经理证号"]),
        ("总监注册号", ["总监注册号"]),
        ("工程名称", ["项目名称", "工程名称", "项目全称", "工程项目名称"]),
        ("项目代码", ["项目代码", "工程代码", "项目编号", "项目编码"]),
        ("施工许可证", ["施工许可证"]),
        ("工程地点", ["工程地点", "工程地址", "建设地点", "建设地址", "位于"]),
        ("建设规模", ["建设规模", "工程规模"]),
        ("建筑面积", ["建筑面积", "总建筑面积"]),
        ("结构类型", ["结构类型", "结构形式"]),
        ("合同金额", ["合同价款", "合同金额", "合同总价", "合同造价"]),
        ("合同编号", ["合同编号", "施工合同", "协议编号"]),
        ("开工日期", ["开工日期", "开工时间", "计划开工"]),
        ("竣工日期", ["竣工日期", "完工日期", "计划竣工", "计划完成"]),
        ("质量目标", ["质量目标", "质量标准"]),
        ("安全文明目标", ["安全文明目标", "安全目标"]),
        ("建设单位", ["建设单位", "发包人", "业主单位", "作为建设单位"]),
        ("施工单位", ["施工单位", "承包人", "承包单位", "施工总承包", "承担施工"]),
        ("监理单位", ["监理单位", "监理人"]),
        ("设计单位", ["设计单位", "设计人"]),
        ("勘察单位", ["勘察单位", "勘察人"]),
        ("项目经理", ["项目经理"]),
        ("总监理工程师", ["总监理工程师"]),
        ("负责人", ["负责人", "责任人"]),
    ]
    for label, phrases in phrase_rules:
        if any(phrase in text for phrase in phrases):
            return label
    return ""


def heuristic_extract_fields(source_text: str) -> List[SourceField]:
    fields: List[SourceField] = []
    seen = set()
    for raw_line in source_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        candidates = split_line_candidates(line) + extract_prose_candidates(line)
        for name, value in candidates:
            name = clean_label(name)
            value = clean_value(value)
            key = (normalize_label(name), value)
            if (
                name
                and value
                and key not in seen
                and 1 <= len(name) <= 30
                and len(value) <= 120
                and not should_ignore_candidate(name, value)
            ):
                fields.append(SourceField(name=name, value=value, evidence=line[:160]))
                seen.add(key)
    return fields[:80]


def split_line_candidates(line: str) -> List[Tuple[str, str]]:
    line = re.sub(r"^[^：:=]*第\d+行[:：]\s*", "", line).strip()
    chunks = re.split(r"\s+\|\s+|；|;", line)
    candidates: List[Tuple[str, str]] = []
    cell_values = []
    plain_values = []
    for chunk in chunks:
        text = chunk.strip()
        cell_match = re.match(r"^[^:：]*:?\s*([A-Z]{1,3}\d+)=(.+)$", text)
        if cell_match:
            cell_values.append(cell_match.group(2).strip())
        text = re.sub(r"^[^:：]*:?\s*[A-Z]{1,3}\d+=\s*", "", text).strip()
        if not text:
            continue
        match = re.match(r"(.{2,30}?)[：:=]\s*(.{1,120})$", text)
        if match:
            candidates.append((match.group(1), match.group(2)))
        else:
            plain_values.append(text)
    for index in range(0, len(cell_values) - 1):
        left = cell_values[index]
        right = cell_values[index + 1]
        if is_domain_label(left) and right and not is_generic_header(right):
            candidates.append((left, right))
    if len(cell_values) >= 4:
        role, unit, person, cert = cell_values[:4]
        if is_build_owner_role(role) and unit:
            candidates.append(("建设单位", unit))
        if is_constructor_role(role) and unit:
            candidates.append(("施工单位", unit))
            if person and not is_generic_header(person):
                candidates.append(("项目经理", person))
            if cert and not is_generic_header(cert):
                candidates.append(("项目经理证书编号", cert))
        if is_supervisor_role(role) and unit:
            candidates.append(("监理单位", unit))
            if person and not is_generic_header(person):
                candidates.append(("总监理工程师", person))
            if cert and not is_generic_header(cert):
                candidates.append(("总监注册号", cert))
        if is_survey_role(role) and unit:
            candidates.append(("勘察单位", unit))
        if is_designer_role(role) and unit:
            candidates.append(("设计单位", unit))
    for index in range(0, len(plain_values) - 1, 2):
        left = plain_values[index]
        right = plain_values[index + 1]
        if is_domain_label(left) and right and not is_generic_header(right):
            candidates.append((left, right))
    return candidates


def extract_prose_candidates(line: str) -> List[Tuple[str, str]]:
    patterns = [
        ("工程名称", r"(?:项目全称|工程名称|工程项目名称)为([^，。；;]+)"),
        ("项目代码", r"(?:项目代码|工程代码|项目编号|项目编码)为\s*([A-Za-z0-9-]+)"),
        ("工程地点", r"(?:项目位于|工程位于|建设地点为|建设地址为)([^，。；;]+)"),
        ("建设规模", r"(?:工程建设内容包括|建设规模为)([^，。；;]+)"),
        ("建筑面积", r"(?:总建筑面积为|建筑面积为)\s*([^，。；;]+)"),
        ("结构类型", r"(?:结构形式为|结构类型为)\s*([^，。；;]+)"),
        ("合同编号", r"(?:施工合同编号为|合同编号为)\s*([A-Za-z0-9-]+)"),
        ("施工许可证", r"施工许可证编号为\s*([A-Za-z0-9-]+)"),
        ("合同金额", r"(?:合同造价为|合同金额为|合同总价为|合同价款为)\s*([^，。；;]+)"),
        ("开工日期", r"(?:计划开工日期为|计划开工时间为)\s*([^，。；;]+)"),
        ("竣工日期", r"(?:计划竣工日期为|计划完成时间为)\s*([^，。；;]+)"),
        ("质量目标", r"质量目标为([^；;。]+)"),
        ("安全文明目标", r"安全文明目标为([^；;。]+)"),
        ("复核状态", r"(?:复核状态|审核状态|审查状态)为\s*([^，。；;]+)"),
        ("负责人", r"(?:负责人|责任人)为\s*([^，。；;]+)"),
    ]
    candidates: List[Tuple[str, str]] = []
    for name, pattern in patterns:
        for match in re.finditer(pattern, line):
            value = clean_value(match.group(1))
            if value:
                candidates.append((name, value))
    return candidates


def looks_like_label(text: str) -> bool:
    value = clean_label(text)
    return 1 <= len(value) <= 30 and not re.search(r"\d{4}|\w+@\w+|[。；;]", value)


def should_ignore_candidate(name: str, value: str) -> bool:
    if re.fullmatch(r"P\d+", value, re.IGNORECASE):
        return True
    if clean_label(name) in {"文件依据", "页码", "来源文件", "复核状态"}:
        return True
    return False


def is_domain_label(text: str) -> bool:
    value = clean_label(text)
    if is_generic_header(value):
        return False
    return bool(synonym_group(normalize_label(value)))


def is_build_owner_role(text: str) -> bool:
    value = clean_label(text)
    return value in {"建设单位", "业主单位", "发包人", "甲方", "项目法人"}


def is_constructor_role(text: str) -> bool:
    value = clean_label(text)
    return value in {"施工单位", "施工方", "施工总承包单位", "承包单位", "承包人", "乙方"}


def is_supervisor_role(text: str) -> bool:
    value = clean_label(text)
    return value in {"监理单位", "监理人", "监理公司"}


def is_designer_role(text: str) -> bool:
    value = clean_label(text)
    return value in {"设计单位", "设计人", "设计公司"}


def is_survey_role(text: str) -> bool:
    value = clean_label(text)
    return value in {"勘察单位", "勘查单位", "勘察人"}


def is_generic_header(text: str) -> bool:
    return clean_label(text) in {
        "字段",
        "内容",
        "备注",
        "角色",
        "单位名称",
        "负责人",
        "联系电话",
        "信息项",
        "责任主体",
        "项目负责人",
        "证书编号",
        "条目",
        "数值",
    }


def semantic_score(target: str, source: str) -> float:
    if not target or not source:
        return 0.0
    if target == source:
        return 0.98
    if target in source or source in target:
        return 0.82
    target_group = synonym_group(target)
    source_group = synonym_group(source)
    if target_group and target_group == source_group:
        return 0.88
    target_chars = set(target)
    source_chars = set(source)
    overlap = len(target_chars & source_chars) / max(len(target_chars | source_chars), 1)
    return overlap * 0.75


def synonym_group(label: str) -> str:
    groups = {
        "项目经理证书编号": ["项目经理证书编号", "项目经理执业证书号", "项目经理证号"],
        "总监注册号": ["总监注册号", "总监注册编号"],
        "工程名称": ["工程名称", "项目名称", "项目全称", "单位工程名称", "工程项目名称"],
        "项目代码": ["项目代码", "工程代码", "项目编号", "项目编码"],
        "工程地点": ["工程地点", "建设地点", "建设地址", "项目地址", "工程地址", "施工地点"],
        "建设规模": ["建设规模", "工程规模"],
        "建设单位": ["建设单位", "发包人", "甲方", "业主单位", "项目法人"],
        "建设单位负责人": ["建设单位负责人", "业主单位负责人", "发包人负责人"],
        "施工单位": ["施工单位", "承包人", "承包单位", "乙方", "施工方"],
        "施工单位负责人": ["施工单位负责人", "施工方负责人", "承包单位负责人", "承包人负责人"],
        "监理单位": ["监理单位", "监理人", "监理公司"],
        "监理单位负责人": ["监理单位负责人", "监理人负责人"],
        "设计单位": ["设计单位", "设计人", "设计公司"],
        "设计单位负责人": ["设计单位负责人", "设计人负责人"],
        "勘察单位": ["勘察单位", "勘查单位", "勘察人"],
        "勘察单位负责人": ["勘察单位负责人", "勘查单位负责人", "勘察人负责人"],
        "合同编号": ["合同编号", "施工合同编号", "施工合同号", "合同号", "协议编号"],
        "施工许可证": ["施工许可证", "施工许可证编号", "施工许可证号"],
        "合同金额": ["合同金额", "合同造价", "合同总价", "合同价款"],
        "开工日期": ["开工日期", "计划开工日期", "开工时间", "计划开工", "计划开工时间"],
        "竣工日期": ["竣工日期", "计划竣工日期", "完工日期", "竣工时间", "计划完成时间", "计划竣工"],
        "建筑面积": ["建筑面积", "总建筑面积", "面积"],
        "结构类型": ["结构类型", "结构形式", "结构形式"],
        "层数": ["层数", "层数情况", "地上地下层数"],
        "项目经理": ["项目经理", "项目负责人"],
        "总监理工程师": ["总监理工程师", "总监"],
        "质量目标": ["质量目标", "质量标准"],
        "安全文明目标": ["安全文明目标", "安全目标", "安全文明施工目标"],
        "复核状态": ["复核状态", "审核状态", "审查状态", "待复核", "已复核"],
        "负责人": ["负责人", "责任人", "项目经理", "总监理工程师"],
    }
    for group, aliases in groups.items():
        if any(alias in label for alias in aliases):
            return group
    return ""


def normalize_label(text: str) -> str:
    text = clean_label(text)
    text = re.sub(r"(当前单元格|当前值|左侧|上方|本行|工作表|单元格|空白)", "", text)
    text = re.sub(r"[\s：:：=（）()【】\[\]_\-—]+", "", text)
    return text


def clean_label(text: str) -> str:
    text = str(text or "").strip()
    text = re.sub(r"^[A-Z]{1,3}\d+=\s*", "", text)
    text = text.strip(" ：:=|")
    return text


def clean_value(text: str) -> str:
    text = str(text or "").strip()
    text = text.strip(" ：:=|")
    return text
