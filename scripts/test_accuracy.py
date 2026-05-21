#!/usr/bin/env python3
"""测试智能提取的准确性和完整度"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Dict, List, Any

from app.document_parser import detect_fill_slots, extract_source_text
from app.fill_service import fill_document_pair

TEST_CASES_DIR = Path(__file__).parent.parent / "test_cases_formal"
REQUIRE_AI = True


def load_test_case(case_name: str) -> Dict[str, Path]:
    """加载测试用例"""
    case_dir = TEST_CASES_DIR / case_name
    source_files = [f for f in case_dir.glob("完整资料.*") if f.suffix.lower() in (".docx", ".xlsx")]
    template_files = [f for f in case_dir.glob("待填写资料.*") if f.suffix.lower() in (".docx", ".xlsx")]
    expected_files = [f for f in case_dir.glob("已填写结果.*") if f.suffix.lower() in (".docx", ".xlsx")]

    if not source_files or not template_files:
        raise ValueError(f"测试用例 {case_name} 缺少必要文件")

    result = {
        "name": case_name,
        "source": source_files[0],
        "template": template_files[0],
    }
    if expected_files:
        result["expected"] = expected_files[0]

    api_json = case_dir / "接口返回.json"
    if api_json.exists():
        result["api_json"] = api_json

    return result


def analyze_text_extraction(source_path: Path) -> Dict[str, Any]:
    """分析文本提取质量"""
    print(f"\n=== 分析文本提取: {source_path.name} ===")
    source_text = extract_source_text(source_path)

    # 分析文本内容
    lines = source_text.splitlines()
    non_empty_lines = [line for line in lines if line.strip()]

    # 尝试提取字段
    from app.ai_matcher import heuristic_extract_fields
    fields = heuristic_extract_fields(source_text)

    return {
        "total_lines": len(lines),
        "non_empty_lines": len(non_empty_lines),
        "chars_count": len(source_text),
        "extracted_fields": len(fields),
        "fields": [field.to_dict() for field in fields],
    }


def analyze_slot_detection(template_path: Path) -> Dict[str, Any]:
    """分析待填位置检测质量"""
    print(f"\n=== 分析待填位置检测: {template_path.name} ===")
    slots = detect_fill_slots(template_path)

    # 统计待填位置类型
    empty_cell_count = sum(1 for s in slots if s.kind == "empty_cell")
    inline_blank_count = sum(1 for s in slots if s.kind == "inline_blank")
    trailing_label_count = sum(1 for s in slots if s.kind == "trailing_label")

    return {
        "total_slots": len(slots),
        "empty_cell_count": empty_cell_count,
        "inline_blank_count": inline_blank_count,
        "trailing_label_count": trailing_label_count,
        "slots": [s.to_dict() for s in slots],
    }


def audit_ai_result(result) -> Dict[str, Any]:
    from app.ai_matcher import infer_slot_label

    evidence_by_field = {
        field.name: field.evidence
        for field in result.source_fields
        if field.name and field.value and field.evidence
    }
    filled_slots = {fill.slot_id for fill in result.fills}
    skipped_slots = [slot for slot in result.slots if infer_slot_label(slot) == "__SKIP__"]
    fillable_slots = [slot for slot in result.slots if infer_slot_label(slot) != "__SKIP__"]
    missing_slots = [slot for slot in fillable_slots if slot.id not in filled_slots]

    non_ai_fills = [
        fill.to_dict()
        for fill in result.fills
        if "AI" not in fill.reason
    ]
    fills_without_evidence = [
        fill.to_dict()
        for fill in result.fills
        if fill.source_field not in evidence_by_field
    ]

    errors = []
    if REQUIRE_AI and result.mode != "ai":
        errors.append(f"严格 AI 模式要求 mode=ai，实际为 {result.mode}")
    if non_ai_fills:
        errors.append(f"存在非 AI 填充：{len(non_ai_fills)} 项")
    if fills_without_evidence:
        errors.append(f"存在无来源证据填充：{len(fills_without_evidence)} 项")
    if missing_slots:
        errors.append(f"存在可填写但未填充槽位：{len(missing_slots)} 项")

    return {
        "errors": errors,
        "skipped_slots": [slot.to_dict() for slot in skipped_slots],
        "missing_slots": [slot.to_dict() for slot in missing_slots],
        "non_ai_fills": non_ai_fills,
        "fills_without_evidence": fills_without_evidence,
        "evidence_by_field": evidence_by_field,
        "fillable_count": len(fillable_slots),
        "skipped_count": len(skipped_slots),
    }


async def test_case_accuracy(case_name: str, job_dir: Path) -> Dict[str, Any]:
    """测试单个用例的准确性"""
    test_case = load_test_case(case_name)
    source_path = test_case["source"]
    template_path = test_case["template"]

    job_path = job_dir / case_name
    job_path.mkdir(parents=True, exist_ok=True)

    # 创建待填文件副本
    import shutil
    template_copy = job_path / f"template{template_path.suffix}"
    shutil.copy(template_path, template_copy)
    source_copy = job_path / f"source{source_path.suffix}"
    shutil.copy(source_path, source_copy)

    output_name = f"test_output_{template_path.name}"
    output_path = job_path / output_name

    try:
        # 运行填写
        result = await fill_document_pair(
            source_copy,
            template_copy,
            output_path,
            output_name,
            require_ai=REQUIRE_AI,
        )

        audit = audit_ai_result(result)
        fillable_count = audit["fillable_count"]
        fill_rate = (len(result.fills) / fillable_count) * 100 if fillable_count > 0 else 0
        success = not audit["errors"]
        
        # 收集结果
        accuracy_report = {
            "case": case_name,
            "success": success,
            "ai_required": REQUIRE_AI,
            "source_file": source_path.name,
            "template_file": template_path.name,
            "mode": result.mode,
            "warning": result.warning,
            "source_fields": len(result.source_fields),
            "ai_source_fields": [field.to_dict() for field in result.source_fields],
            "total_slots": len(result.slots),
            "fillable_slots": fillable_count,
            "skipped_slots": audit["skipped_count"],
            "filled_count": len(result.fills),
            "fill_rate": fill_rate,
            "fills": [fill.to_dict() for fill in result.fills],
            "ai_audit": audit,
        }

        return accuracy_report
    except Exception as e:
        return {
            "case": case_name,
            "error": str(e),
            "success": False,
            "ai_required": REQUIRE_AI,
        }


async def main():
    """主函数：运行所有测试"""
    import tempfile
    from datetime import datetime

    print("=" * 60)
    print("建筑项目资料自动填写助手 - 准确性与完整度测试")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmpdir:
        job_dir = Path(tmpdir)

        # 加载所有测试用例
        manifest_path = TEST_CASES_DIR / "manifest.json"
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)

        # 逐个测试用例
        results = []
        for case_info in manifest:
            case_name = case_info["case"]
            print(f"\n{'=' * 60}")
            print(f"测试用例: {case_name}")
            print(f"目的: {case_info['purpose']}")
            print('=' * 60)

            # 分析源文件提取
            test_case = load_test_case(case_name)
            extraction_report = analyze_text_extraction(test_case["source"])

            # 分析待填位置检测
            slot_report = analyze_slot_detection(test_case["template"])

            # 执行完整测试
            accuracy_result = await test_case_accuracy(case_name, job_dir)

            # 合并结果
            result = {
                **accuracy_result,
                "extraction": extraction_report,
                "slot_detection": slot_report,
            }
            results.append(result)

            # 打印简要结果
            print(f"\n--- {case_name} 测试结果 ---")
            if "error" in result:
                print(f"❌ 失败: {result['error']}")
            else:
                if result.get("success"):
                    print(f"✅ 成功")
                else:
                    print("❌ 失败")
                print(f"   匹配模式: {result['mode']}")
                print(f"   提取字段: {result['source_fields']}")
                print(f"   待填位置: {result['total_slots']}")
                print(f"   已填数量: {result['filled_count']}")
                print(f"   填写率: {result['fill_rate']:.1f}%")
                for error in result.get("ai_audit", {}).get("errors", []):
                    print(f"   ❌ {error}")
                if result["warning"]:
                    print(f"   ⚠️ 警告: {result['warning']}")

        # 生成总结报告
        print("\n" + "=" * 60)
        print("完整度与准确性测试总结")
        print("=" * 60)

        successful_cases = sum(1 for r in results if r.get("success") is True)
        total_cases = len(results)
        total_fields = sum(r.get("source_fields", 0) for r in results if "error" not in r)
        total_slots = sum(r.get("total_slots", 0) for r in results if "error" not in r)
        total_filled = sum(r.get("filled_count", 0) for r in results if "error" not in r)
        avg_fill_rate = (total_filled / total_slots) * 100 if total_slots > 0 else 0

        print(f"\n测试用例: {successful_cases}/{total_cases} 成功")
        print(f"总提取字段数: {total_fields}")
        print(f"总待填位置数: {total_slots}")
        print(f"总成功填写: {total_filled}")
        print(f"平均填写率: {avg_fill_rate:.1f}%")

        # 保存详细报告
        report = {
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total_cases": total_cases,
                "successful_cases": successful_cases,
                "total_fields": total_fields,
                "total_slots": total_slots,
                "total_filled": total_filled,
                "avg_fill_rate": avg_fill_rate,
                "ai_required": REQUIRE_AI,
            },
            "cases": results,
        }

        report_path = TEST_CASES_DIR / "accuracy_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        print(f"\n详细报告已保存至: {report_path}")

        return report


if __name__ == "__main__":
    final_report = asyncio.run(main())
    if final_report["summary"]["successful_cases"] != final_report["summary"]["total_cases"]:
        sys.exit(1)
