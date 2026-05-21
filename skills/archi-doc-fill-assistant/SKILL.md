---
name: archi-doc-fill-assistant
description: Use when the user wants to run the local construction document fill assistant plugin, fill Word/Excel files, or check its local setup.
---

# 建筑资料填写助手

这个插件只提供本地运行形态。它启动仓库内的 FastAPI 服务，使用 `static/` 页面上传完整资料和待填写资料，生成新的 Word/Excel 文件。

## 本地启动

1. 确认依赖已安装：

```bash
python3 -m pip install -r requirements.txt
```

2. 启动服务：

```bash
python3 scripts/start_local_plugin.py
```

3. 打开本地地址：

```text
http://127.0.0.1:8000
```

可用环境变量：

- `ARCHI_APP_HOST`：默认 `127.0.0.1`
- `ARCHI_APP_PORT`：默认 `8000`
- `ARCHI_APP_RELOAD`：设置为 `1`、`true` 或 `yes` 时启用热重载

## AI 配置

在插件目录创建或编辑 `.env`，填写 OpenAI 兼容接口：

```env
OPENAI_API_KEY=你的DeepSeek API Key
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_MODEL=deepseek-v4-flash
```

如需更强能力，可将 `OPENAI_MODEL` 改为 `deepseek-v4-pro`。未配置 `OPENAI_API_KEY` 时，服务会使用规则兜底匹配。
