# 建筑资料智能填写助手技术文档

## 1. 技术目标

本地插件读取用户提供的参考资料和待填写资料，根据待填写资料中的字段需求，从参考资料中提取匹配内容，并写入待填写资料本身。

设计重点：

- 本地运行，不依赖云部署。
- 参考资料支持 Word `.docx`、PDF `.pdf` 和 Excel `.xlsx`，最多 3 个文件。
- 待填写资料支持 Word `.docx` 和 Excel `.xlsx`，一次 1 个文件。
- 写入前创建备份。
- 匹配过程可视化。
- AI 匹配可选，规则匹配兜底。

## 2. 总体架构

```text
用户
  |
  v
本地 Web 界面 static/
  |
  v
FastAPI 服务 app.main
  |
  +--> document_parser：解析参考资料和待填写资料
  |
  +--> ai_matcher：字段提取与智能匹配
  |       |
  |       +--> OpenAI 兼容接口（可选）
  |
  +--> fill_service：备份并写入待填写资料
  |
  +--> progress：向前端推送进度
```

## 3. 文件输入模型

目标形态需要使用真实本地文件路径，而不是浏览器上传副本。

建议输入结构：

```json
{
  "sourcePaths": [
    "/Users/example/完整资料.xlsx",
    "/Users/example/补充说明.pdf"
  ],
  "targetPath": "/Users/example/待填写资料.docx",
  "options": {
    "backupBeforeWrite": true,
    "writeLowConfidence": false,
    "openAfterWrite": true
  }
}
```

说明：

- `sourcePaths` 是参考资料路径数组，数量为 1-3。
- `targetPath` 是待填写资料路径。
- `backupBeforeWrite` 默认必须开启。
- `writeLowConfidence` 默认关闭。
- `openAfterWrite` 用于写入后打开或刷新目标文件。

## 4. 核心模块

### 4.1 static/ 本地界面

职责：

- 选择参考资料和待填写资料。
- 展示当前文件状态。
- 展示处理进度。
- 展示匹配摘要和低置信度字段。
- 触发智能填写。

页面不负责解析文件，也不直接写文件。

### 4.2 app.main FastAPI 服务

职责：

- 提供本地 API。
- 校验请求参数。
- 调度解析、匹配、写入流程。
- 将进度事件返回给前端。

建议接口：

```text
GET  /api/health
POST /api/fill-in-place
GET  /api/progress/{job_id}
```

如果需要原生文件选择能力，可后续增加：

```text
POST /api/select-source
POST /api/select-target
```

### 4.3 document_parser

职责：

- 读取参考资料 `.docx`、`.pdf` 和 `.xlsx`。
- 读取待填写资料 `.docx` 和 `.xlsx`。
- 从参考资料中提取候选字段和值。
- 从待填写资料中识别待填写字段、空位和上下文。

输出结构示例：

```json
{
  "targetSlots": [
    {
      "slotId": "slot_001",
      "label": "建设单位",
      "context": "工程概况表 > 建设单位",
      "location": {
        "type": "docx_table_cell",
        "tableIndex": 0,
        "rowIndex": 2,
        "cellIndex": 1
      }
    }
  ],
  "sourceFields": [
    {
      "fieldId": "field_001",
      "label": "建设单位",
      "value": "某某建设有限公司",
      "source": "完整资料.xlsx Sheet1 B3"
    }
  ]
}
```

### 4.4 ai_matcher

职责：

- 将待填写字段与参考资料候选值进行匹配。
- 优先使用 AI 语义匹配。
- 未配置 API 时使用规则匹配。
- 输出置信度和匹配原因。

输出结构示例：

```json
{
  "matches": [
    {
      "slotId": "slot_001",
      "fieldId": "field_001",
      "value": "某某建设有限公司",
      "confidence": 0.94,
      "status": "ready_to_write"
    }
  ]
}
```

### 4.5 fill_service

职责：

- 写入前创建目标文件备份。
- 根据 `location` 将匹配值写入目标文件。
- 跳过低置信度字段。
- 保存目标文件。
- 返回写入结果。

写入策略：

- `.docx` 使用 `python-docx` 定位段落、表格单元格和占位符。
- `.xlsx` 使用 `openpyxl` 定位工作表、行列和空单元格。
- 写入前校验备份存在。
- 写入失败时返回错误，不继续处理后续文件。

## 5. 进度事件

建议使用 SSE 或轮询。MVP 可以先用轮询，后续升级为 SSE。

事件示例：

```json
{
  "jobId": "job_001",
  "stage": "matching",
  "message": "正在匹配字段",
  "current": 18,
  "total": 42
}
```

阶段枚举：

- `validating`
- `backup`
- `parsing_source`
- `parsing_target`
- `matching`
- `writing`
- `done`
- `failed`

## 6. 安全与隐私

- 文件默认只在本机读取和写入。
- AI 匹配只发送字段名、上下文和候选值，不发送完整文件。
- `.env` 不进入插件包。
- 写入前必须备份。
- 低置信度字段默认不写入。

## 7. 错误处理

| 错误 | 处理方式 |
| --- | --- |
| 参考资料格式不支持 | 阻止开始，提示参考资料仅支持 `.docx`、`.pdf` 和 `.xlsx` |
| 待填写资料格式不支持 | 阻止开始，提示待填写资料仅支持 `.docx` 和 `.xlsx` |
| 参考资料超过 3 个 | 阻止开始，提示最多选择 3 个参考文件 |
| 文件路径不存在 | 提示重新选择 |
| 备份失败 | 停止写入 |
| 文件被占用 | 提示关闭文件或稍后重试 |
| AI 接口失败 | 降级为规则匹配 |
| 低置信度匹配 | 标记待确认，不默认写入 |

## 8. 当前代码适配点

当前项目已有：

- `app/document_parser.py`
- `app/ai_matcher.py`
- `app/fill_service.py`
- `app/main.py`
- `static/`

需要调整的点：

- 现有接口偏向上传文件副本并返回下载结果。
- 新方案需要支持真实本地路径输入。
- 新方案默认写入待填写资料本身。
- README 中旧的“生成新文件”描述需要同步更新。
