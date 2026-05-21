# 建筑项目资料自动填写助手

本项目是一个本地插件形式的建筑项目资料自动填写助手。选择 1-3 份参考资料和一份待填写资料，系统通过 AI 语义识别字段并将内容填入待填写资料。

## 支持格式

- 参考资料：Word `.docx`、PDF `.pdf`、Excel `.xlsx`，一次最多 3 个文件
- 待填写资料：Word `.docx`、Excel `.xlsx`，一次 1 个文件

参考资料和待填写资料可以交叉组合使用：

- Word/PDF/Excel 参考资料 → Word 待填资料
- Word/PDF/Excel 参考资料 → Excel 待填资料

## AI 配置

使用 OpenAI 兼容接口。可以直接编辑项目根目录的 `.env` 文件：

```env
OPENAI_API_KEY=你的DeepSeek API Key
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_MODEL=deepseek-v4-flash
```

如需更强能力，可将 `OPENAI_MODEL` 改为 `deepseek-v4-pro`。`OPENAI_BASE_URL` 和 `OPENAI_MODEL` 也可替换为其他 OpenAI 兼容服务。未配置 `OPENAI_API_KEY` 时，系统会使用规则兜底匹配，适合本地验证流程。

## 本地插件启动

安装依赖：

```bash
python3 -m pip install -r requirements.txt
```

启动本地插件服务：

```bash
python3 scripts/start_local_plugin.py
```

打开：

```text
http://127.0.0.1:8000
```

也可以指定端口：

```bash
ARCHI_APP_PORT=8765 python3 scripts/start_local_plugin.py
```

本地插件使用 `static/` 目录下的页面资源，处理完成后会把匹配内容写回待填写资料。

## 插件结构

- `.codex-plugin/plugin.json`：本地插件清单
- `skills/archi-doc-fill-assistant/SKILL.md`：插件使用说明
- `app/`：FastAPI 后端和文档处理逻辑
- `static/`：本地网页界面
- `scripts/start_local_plugin.py`：本地插件启动入口

本项目不再提供 Vercel 部署版本、Electron 桌面版或 DMG 安装包。

## 打包本地插件

生成本地插件源码包：

```bash
python3 scripts/pack_plugin.py
```

检查插件包是否包含 `.env` 或明显密钥片段：

```bash
python3 scripts/verify_no_secrets.py dist/archi-doc-fill-assistant-local-plugin-0.1.0.zip
```

插件包不包含构建产物、`.env` 或 Node/Electron 依赖，接收方安装 Python 依赖后即可本地运行。

## 测试

```bash
pytest -v
```
