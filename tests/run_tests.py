"""
测试运行器脚本

提供多种测试运行模式：
1. 运行所有测试
2. 运行特定模块测试
3. 运行快速单元测试
4. 运行集成测试
5. 生成测试报告
"""
import argparse
import subprocess
import sys
from pathlib import Path


def run_command(cmd: list, description: str) -> int:
    """运行命令并打印结果"""
    print(f"\n{'=' * 60}")
    print(f"  {description}")
    print('=' * 60)
    result = subprocess.run(cmd, cwd=Path(__file__).parent.parent)
    return result.returncode


def run_all_tests(verbose: bool = False) -> int:
    """运行所有测试"""
    cmd = ["pytest", "-v"]
    if verbose:
        cmd.append("-vv")
    cmd.extend([
        "--tb=short",
        "--cov=app",
        "--cov-report=term-missing",
        "--cov-report=html"
    ])
    return run_command(cmd, "运行所有测试")


def run_unit_tests() -> int:
    """运行单元测试"""
    cmd = [
        "pytest",
        "tests/test_document_parser.py",
        "tests/test_ai_matcher.py",
        "-v",
        "--tb=short"
    ]
    return run_command(cmd, "运行单元测试")


def run_edge_case_tests() -> int:
    """运行边界测试"""
    cmd = [
        "pytest",
        "tests/test_edge_cases.py",
        "-v",
        "--tb=short"
    ]
    return run_command(cmd, "运行边界测试")


def run_integration_tests() -> int:
    """运行集成测试"""
    cmd = [
        "pytest",
        "tests/test_e2e_scenarios.py",
        "-v",
        "--tb=short"
    ]
    return run_command(cmd, "运行集成测试")


def run_performance_tests() -> int:
    """运行性能测试"""
    cmd = [
        "pytest",
        "tests/test_performance.py",
        "-v",
        "--tb=short"
    ]
    return run_command(cmd, "运行性能测试")


def run_specific_test(test_path: str) -> int:
    """运行特定测试文件或测试类"""
    cmd = ["pytest", test_path, "-v", "--tb=short"]
    return run_command(cmd, f"运行测试: {test_path}")


def run_with_coverage() -> int:
    """运行测试并生成覆盖率报告"""
    cmd = [
        "pytest",
        "--cov=app",
        "--cov-report=term-missing",
        "--cov-report=html",
        "--cov-report=xml",
        "-v"
    ]
    return run_command(cmd, "运行测试并生成覆盖率报告")


def run_quick_tests() -> int:
    """运行快速测试（跳过慢速测试）"""
    cmd = [
        "pytest",
        "-v",
        "--tb=short",
        "-m", "not slow"
    ]
    return run_command(cmd, "运行快速测试")


def run_regression_tests() -> int:
    """运行回归测试"""
    cmd = [
        "pytest",
        "-v",
        "--tb=short",
        "-m", "regression"
    ]
    return run_command(cmd, "运行回归测试")


def generate_test_report() -> int:
    """生成测试报告"""
    cmd = [
        "pytest",
        "--html=html_report.html",
        "--self-contained-html",
        "--cov=app",
        "--cov-report=html",
        "-v"
    ]
    return run_command(cmd, "生成测试报告")


def list_test_cases() -> int:
    """列出所有测试用例"""
    cmd = ["pytest", "--collect-only", "-q"]
    return run_command(cmd, "列出所有测试用例")


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description="建筑资料智能填写助手 - 测试运行器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python tests/run_tests.py all           # 运行所有测试
  python tests/run_tests.py unit         # 运行单元测试
  python tests/run_tests.py integration  # 运行集成测试
  python tests/run_tests.py edge          # 运行边界测试
  python tests/run_tests.py performance   # 运行性能测试
  python tests/run_tests.py quick         # 运行快速测试
  python tests/run_tests.py coverage     # 运行测试并生成覆盖率
  python tests/run_tests.py regression    # 运行回归测试
  python tests/run_tests.py list         # 列出所有测试用例
  python tests/run_tests.py report        # 生成 HTML 报告
  python tests/run_tests.py test tests/test_ai_matcher.py::TestFieldExtraction  # 运行特定测试
        """
    )

    parser.add_argument(
        "mode",
        nargs="?",
        default="all",
        choices=[
            "all", "unit", "edge", "integration", "performance",
            "quick", "coverage", "regression", "list", "report"
        ],
        help="测试运行模式"
    )

    parser.add_argument(
        "test_path",
        nargs="?",
        help="特定测试路径（可选）"
    )

    parser.add_argument(
        "--verbose", "-vv",
        action="store_true",
        help="详细输出"
    )

    args = parser.parse_args()

    if args.test_path:
        return run_specific_test(args.test_path)

    mode = args.mode
    verbose = args.verbose

    if mode == "all":
        return run_all_tests(verbose)
    elif mode == "unit":
        return run_unit_tests()
    elif mode == "edge":
        return run_edge_case_tests()
    elif mode == "integration":
        return run_integration_tests()
    elif mode == "performance":
        return run_performance_tests()
    elif mode == "quick":
        return run_quick_tests()
    elif mode == "coverage":
        return run_with_coverage()
    elif mode == "regression":
        return run_regression_tests()
    elif mode == "list":
        return list_test_cases()
    elif mode == "report":
        return generate_test_report()
    else:
        print(f"未知模式: {mode}")
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())
