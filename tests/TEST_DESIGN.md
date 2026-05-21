# 测试文档

## 概述

本项目采用全面的测试策略，包括单元测试、集成测试、边界测试和性能测试。测试覆盖了文档解析、AI 匹配、服务层和端到端流程。

## 测试结构

```
tests/
├── conftest.py              # pytest fixtures 和共享配置
├── test_document_parser.py  # 文档解析器测试
├── test_ai_matcher.py      # AI 匹配器测试
├── test_edge_cases.py       # 边界情况和异常测试
├── test_e2e_scenarios.py   # 端到端集成测试
├── test_performance.py      # 性能测试
├── test_ai_integration.py   # AI 集成测试
└── run_tests.py             # 测试运行器脚本
```

## 测试分类

### 1. 单元测试

#### test_document_parser.py
- **TestFileTypeValidation**: 文件类型验证
  - DOCX/XLSX/PDF 支持性测试
  - 不支持文件类型错误处理

- **TestDocxTextExtraction**: Word 文本提取
  - 简单段落提取
  - 表格内容提取
  - 混合内容提取
  - 空白字符规范化

- **TestDocxSlotDetection**: Word 槽位检测
  - 尾部标签格式检测
  - 行内空白符检测
  - 空单元格检测
  - 混合槽位类型检测
  - 槽位位置格式验证
  - 重复槽位去重

- **TestXlsxTextExtraction**: Excel 文本提取
  - 基本单元格提取
  - 单元格引用提取
  - 多工作表提取
  - 空单元格忽略

- **TestXlsxSlotDetection**: Excel 槽位检测
  - 空单元格检测
  - 标签提示检测
  - 多工作表检测
  - 合并单元格跳过

- **TestDocxFillApplication**: Word 填充应用
  - 尾部标签填充
  - 行内空白符填充
  - 空单元格填充
  - 置信度阈值尊重
  - 空值跳过

- **TestXlsxFillApplication**: Excel 填充应用
  - 空单元格填充
  - 文本槽位填充
  - 命名工作表填充
  - 合并单元格跳过

- **TestCrossFormatScenarios**: 跨格式场景
  - DOCX → XLSX
  - XLSX → DOCX

#### test_ai_matcher.py
- **TestSemanticScoring**: 语义评分
  - 完全匹配评分
  - 部分匹配评分
  - 包含匹配评分
  - 不同含义评分
  - 空输入处理
  - 同义词组匹配

- **TestSynonymGroups**: 同义词组
  - 项目名称同义词
  - 地点同义词
  - 单位同义词
  - 证书编号同义词

- **TestLabelNormalization**: 标签规范化
  - 空白移除
  - 特殊标记移除
  - 括号移除
  - 短横线移除

- **TestFieldExtraction**: 字段提取
  - 标签值格式提取
  - 表格格式提取
  - 角色表格格式提取
  - 分类行格式提取
  - 叙述格式提取
  - 字段去重
  - 通用表头忽略
  - 长度限制尊重

- **TestSlotLabelInference**: 槽位标签推断
  - 精确匹配推断
  - 同义词推断
  - 上下文推断
  - 审核相关跳过
  - 短语规则推断

- **TestHeuristicMatching**: 规则匹配
  - 简单字段匹配
  - 语义相似性匹配
  - 低相似度跳过
  - 阈值尊重
  - 审核槽位跳过
  - 多槽位匹配

- **TestCandidateSelection**: 候选选择
  - 相关候选选择
  - 候选数量限制

- **TestSlotMatchPrompt**: 槽位匹配提示
  - 提示格式构建
  - 长上下文截断

- **TestFillMerging**: 填充合并
  - AI 和规则结果合并
  - 低置信度跳过
  - 备用列表使用

- **TestAIMatcherConfiguration**: AI 匹配器配置
  - API key 缺失处理
  - 模型缺失处理
  - 超时解析

- **TestRealWorldScenarios**: 真实场景
  - 建筑项目场景
  - 多角色类型提取

### 2. 边界测试 (test_edge_cases.py)

- **TestEmptyFileHandling**: 空文件处理
- **TestSpecialCharacters**: 特殊字符处理
- **TestLargeFiles**: 大文件处理
- **TestConcurrentProcessing**: 并发处理
- **TestErrorRecovery**: 错误恢复
- **TestInputValidation**: 输入验证
- **TestBackupAndRecovery**: 备份和恢复
- **TestConfidenceThresholds**: 置信度阈值
- **TestFormatVariations**: 格式变体
- **TestDataIntegrity**: 数据完整性
- **TestChineseNumberFormats**: 中文数字格式
- **TestDateFormats**: 日期格式

### 3. 集成测试 (test_e2e_scenarios.py)

- **TestCompleteWorkflow**: 完整工作流
  - DOCX → DOCX
  - XLSX → XLSX
  - XLSX → DOCX

- **TestMultiFileScenarios**: 多文件场景
- **TestFieldMatchingAccuracy**: 字段匹配准确性
- **TestServiceLayerIntegration**: 服务层集成
- **TestErrorScenarios**: 错误场景
- **TestDocumentPreview**: 文档预览
- **TestPerformanceBenchmarks**: 性能基准
- **TestRegressionScenarios**: 回归场景

### 4. 性能测试 (test_performance.py)

- **TestPerformanceBenchmarks**: 性能基准
- **TestStressTests**: 压力测试
- **TestReliabilityTests**: 可靠性测试
- **TestDataFormatCompatibility**: 数据格式兼容性

## 运行测试

### 基本用法

```bash
# 运行所有测试
python tests/run_tests.py all

# 运行单元测试
python tests/run_tests.py unit

# 运行集成测试
python tests/run_tests.py integration

# 运行边界测试
python tests/run_tests.py edge

# 运行性能测试
python tests/run_tests.py performance

# 运行快速测试（跳过慢速测试）
python tests/run_tests.py quick

# 运行回归测试
python tests/run_tests.py regression

# 列出所有测试用例
python tests/run_tests.py list
```

### 高级用法

```bash
# 运行特定测试文件
pytest tests/test_ai_matcher.py -v

# 运行特定测试类
pytest tests/test_ai_matcher.py::TestFieldExtraction -v

# 运行特定测试方法
pytest tests/test_ai_matcher.py::TestFieldExtraction::test_extract_from_label_value_format -v

# 运行带覆盖率的测试
pytest --cov=app --cov-report=term-missing -v

# 生成 HTML 覆盖率报告
pytest --cov=app --cov-report=html -v
python tests/run_tests.py report

# 运行标记的测试
pytest -m "not slow" -v
pytest -m regression -v
```

## 测试数据

### Fixtures (conftest.py)

- `temp_docx_path`: 临时 DOCX 文件路径
- `temp_xlsx_path`: 临时 XLSX 文件路径
- `temp_pdf_path`: 临时 PDF 文件路径
- `sample_docx_source`: 示例 Word 源文档
- `sample_docx_template`: 示例 Word 待填模板
- `sample_xlsx_source`: 示例 Excel 源文档
- `sample_xlsx_template`: 示例 Excel 待填模板
- `sample_merged_xlsx`: 包含合并单元格的 Excel 文件

### 测试数据文件

测试用例存放在 `test_cases_formal/` 目录：

- `formal_case_01_word_to_word/`: Word 到 Word 案例
- `formal_case_02_excel_to_excel/`: Excel 到 Excel 案例
- `formal_case_03_excel_to_word/`: Excel 到 Word 案例

## 覆盖率目标

- **语句覆盖率**: ≥ 80%
- **分支覆盖率**: ≥ 70%
- **关键路径覆盖率**: 100%

## 测试原则

1. **独立性**: 每个测试应该独立运行，不依赖其他测试
2. **可重复性**: 相同的测试应该产生相同的结果
3. **快速性**: 单元测试应该快速执行
4. **可维护性**: 测试代码应该清晰、易于理解
5. **真实性**: 测试应该反映真实使用场景

## CI/CD 集成

测试可以在 CI/CD 管道中自动运行：

```yaml
# 示例 GitHub Actions 配置
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: 3.10
      - name: Install dependencies
        run: pip install -r requirements.txt
      - name: Run tests
        run: pytest -v --cov=app
```

## 持续改进

测试套件应该持续改进：

1. 定期审查测试覆盖率
2. 添加新的边界情况测试
3. 更新测试以反映代码变化
4. 删除过时或无效的测试
5. 优化慢速测试以提高执行速度
