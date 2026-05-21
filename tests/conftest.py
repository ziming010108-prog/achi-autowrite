"""
测试配置和共享 fixtures
"""
import sys
from pathlib import Path
from typing import Generator

import pytest
from docx import Document
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture
def temp_docx_path(tmp_path: Path) -> Path:
    """创建临时 docx 文件路径"""
    return tmp_path / "test.docx"


@pytest.fixture
def temp_xlsx_path(tmp_path: Path) -> Path:
    """创建临时 xlsx 文件路径"""
    return tmp_path / "test.xlsx"


@pytest.fixture
def temp_pdf_path(tmp_path: Path) -> Path:
    """创建临时 pdf 文件路径"""
    return tmp_path / "test.pdf"


@pytest.fixture
def sample_docx_source(tmp_path: Path) -> Path:
    """创建示例 Word 源文档"""
    doc = Document()
    doc.add_paragraph("项目全称为滨江智慧产业园二期工程，项目代码为 BJZHY-2026-02。")
    doc.add_paragraph("项目位于南京市江北新区研创园浦滨路 199 号。")
    doc.add_paragraph("工程建设内容包括地上12层、地下2层的研发办公，总建筑面积为 128,560.35 平方米。")
    doc.add_paragraph("结构形式为框架-核心筒结构。")
    doc.add_paragraph("施工合同编号为 BJZHY-SG-2026-018，施工许可证编号为 320111202606180101。")
    doc.add_paragraph("合同造价为 486,320,000 元。")
    doc.add_paragraph("计划开工日期为 2026年06月18日，计划竣工日期为 2028年03月30日。")
    doc.add_paragraph("质量目标为确保扬子杯，争创鲁班奖；安全文明目标为省级标准化文明工地。")

    table1 = doc.add_table(rows=5, cols=2)
    table1.style = 'Table Grid'
    table1.cell(0, 0).text = "建设单位"
    table1.cell(0, 1).text = "南京滨江科创发展有限公司"
    table1.cell(1, 0).text = "施工总承包单位"
    table1.cell(1, 1).text = "中国建筑第八工程局有限公司"
    table1.cell(2, 0).text = "监理单位"
    table1.cell(2, 1).text = "江苏建科工程咨询有限公司"
    table1.cell(3, 0).text = "设计单位"
    table1.cell(3, 1).text = "东南大学建筑设计研究院有限公司"
    table1.cell(4, 0).text = "勘察单位"
    table1.cell(4, 1).text = "江苏省地质工程勘察院"

    table2 = doc.add_table(rows=4, cols=2)
    table2.style = 'Table Grid'
    table2.cell(0, 0).text = "项目经理"
    table2.cell(0, 1).text = "周明远"
    table2.cell(1, 0).text = "项目经理执业证书号"
    table2.cell(1, 1).text = "苏1322023202401188"
    table2.cell(2, 0).text = "总监理工程师"
    table2.cell(2, 1).text = "李建国"
    table2.cell(3, 0).text = "总监注册号"
    table2.cell(3, 1).text = "32009876"

    path = tmp_path / "source.docx"
    doc.save(path)
    return path


@pytest.fixture
def sample_docx_template(tmp_path: Path) -> Path:
    """创建示例 Word 待填模板"""
    doc = Document()
    doc.add_paragraph("开工申请")
    doc.add_paragraph("本次申请开工的工程名称为：____")
    doc.add_paragraph("工程代码为：____")
    doc.add_paragraph("本工程位于：____，周边市政道路已具备施工条件。")
    doc.add_paragraph("施工许可证号：____")
    doc.add_paragraph("施工合同编号为：____")
    doc.add_paragraph("合同价款为：____")
    doc.add_paragraph("计划开工日期为：____")
    doc.add_paragraph("计划竣工日期为：____")

    table = doc.add_table(rows=8, cols=4)
    table.style = 'Table Grid'
    table.cell(0, 0).text = "建设单位"
    table.cell(0, 2).text = "施工单位"
    table.cell(1, 0).text = "监理单位"
    table.cell(1, 2).text = "设计单位"
    table.cell(2, 0).text = "勘察单位"
    table.cell(2, 2).text = "项目经理"
    table.cell(3, 0).text = "项目经理证书编号"
    table.cell(3, 2).text = "总监理工程师"
    table.cell(4, 0).text = "总监注册号"
    table.cell(4, 2).text = "资料员复核日期"
    table.cell(4, 3).text = "监理审核日期"
    table.cell(5, 0).text = "开工条件核查结论"
    table.cell(5, 2).text = "签发人"
    table.cell(6, 0).text = "备注"
    table.cell(7, 0).text = ""

    path = tmp_path / "template.docx"
    doc.save(path)
    return path


@pytest.fixture
def sample_xlsx_source(tmp_path: Path) -> Path:
    """创建示例 Excel 源文档"""
    wb = Workbook()

    ws1 = wb.active
    ws1.title = "工程概况"
    ws1["A1"] = "基础信息"
    ws1["B1"] = "工程项目名称"
    ws1["C1"] = "临港海洋装备研发基地一期"
    ws1["D1"] = "立项批复"
    ws1["E1"] = "已核"
    ws1["A2"] = "基础信息"
    ws1["B2"] = "项目编号"
    ws1["C2"] = "LGHY-2026-RD01"
    ws1["A3"] = "基础信息"
    ws1["B3"] = "建设地点"
    ws1["C3"] = "上海市临港新片区海港大道 588 号"
    ws1["A4"] = "建设内容"
    ws1["B4"] = "建设规模"
    ws1["C4"] = "3栋研发楼、1栋试验厂房、地下车库及室外总体"
    ws1["A5"] = "建设内容"
    ws1["B5"] = "总建筑面积"
    ws1["C5"] = "92,430.80 平方米"

    ws2 = wb.create_sheet("责任主体")
    ws2["A1"] = "业主单位"
    ws2["B1"] = "上海临港海洋科技发展有限公司"
    ws2["C1"] = "赵海峰"
    ws2["D1"] = "021-60000001"
    ws2["A2"] = "施工方"
    ws2["B2"] = "上海建工一建集团有限公司"
    ws2["C2"] = "陈立新"
    ws2["D2"] = "021-60000002"
    ws2["A3"] = "监理人"
    ws2["B3"] = "上海同济工程项目管理咨询有限公司"
    ws2["C3"] = "黄志强"
    ws2["D3"] = "021-60000003"

    path = tmp_path / "source.xlsx"
    wb.save(path)
    return path


@pytest.fixture
def sample_xlsx_template(tmp_path: Path) -> Path:
    """创建示例 Excel 待填模板"""
    wb = Workbook()
    ws = wb.active
    ws.title = "工程报审汇总"

    ws["A2"] = "复核意见"
    ws["B2"] = "填写内容"
    ws["C2"] = ""
    ws["D2"] = "审核状态"
    ws["E2"] = "待复核"

    ws["A3"] = "工程名称"
    ws["C3"] = ""
    ws["E3"] = "待复核"
    ws["A4"] = "项目代码"
    ws["C4"] = ""
    ws["E4"] = "待复核"
    ws["A5"] = "工程地址"
    ws["C5"] = ""
    ws["E5"] = "待复核"
    ws["A6"] = "建设规模"
    ws["C6"] = ""
    ws["E6"] = "待复核"
    ws["A7"] = "建筑面积"
    ws["C7"] = ""
    ws["E7"] = "待复核"

    ws2 = wb.create_sheet("责任主体复核")
    ws2["A2"] = "单位名称"
    ws2["B2"] = ""
    ws2["C2"] = "负责人"
    ws2["D2"] = "复核结论"
    ws2["E2"] = "待复核"
    ws2["A3"] = "建设单位"
    ws2["C3"] = ""
    ws2["E3"] = "待复核"
    ws2["A4"] = "施工单位"
    ws2["C4"] = ""
    ws2["E4"] = "待复核"

    path = tmp_path / "template.xlsx"
    wb.save(path)
    return path


@pytest.fixture
def sample_merged_xlsx(tmp_path: Path) -> Path:
    """创建包含合并单元格的 Excel 文件"""
    wb = Workbook()
    ws = wb.active

    ws.merge_cells('A1:B1')
    ws['A1'] = "合并标题"
    ws['C1'] = "内容"
    ws['A2'] = "标签1"
    ws['B2'] = ""
    ws['A3'] = "标签2"
    ws['B3'] = ""
    ws['C2'] = "独立内容"

    path = tmp_path / "merged.xlsx"
    wb.save(path)
    return path
