# ppt-agent

在网页里和 agent 对话生成 PPT：输入主题或上传资料 → agent 澄清要求 → 确认大纲 → 生成 16:9 演示文稿 → 网页里预览、标注让 agent 改、自己做简单编辑 → 导出可在 PowerPoint / WPS 里继续编辑的 PPTX（可嵌入字体），或 PDF / 每页图片。

- 左边对话，右边 PPT（参考 Kimi 的交互）；单用户、无登录，数据存在本机 SQLite。
- 主 agent：OpenAI `gpt-6.2-sol`（Responses API，无状态）；画图：`gpt-image-2.6-sunburst`（模板背景）/ `gpt-image-2.6-flare`（配图）；搜索：DeepSeek。
- 模板 = 三张无字背景图 + 配色 + 字体，文字全是真正的文本框。模板工坊可以按风格描述或参考图生成新模板。
- 协议：Apache-2.0。字体全部是 SIL OFL 1.1。

## 环境要求

- Python ≥ 3.11（开发时用 3.13）
- Node.js ≥ 20 和 npm
- 能访问 OpenAI 的代理（只给 OpenAI 用，见下）；DeepSeek 直连

## 安装

```bash
git clone <repo> ppt-agent && cd ppt-agent

# 1. 后端依赖
pip install -e "./backend[dev]"

# 2. 字体（约 130 MB，不在仓库里）
python scripts/fetch_fonts.py
# 下载失败可以走本机代理：python scripts/fetch_fonts.py --proxy http://127.0.0.1:7890

# 3. 前端依赖
cd web && npm install && cd ..
```

## 配置

复制 `.env.example` 为 `.env` 并填写：

| 变量 | 说明 |
|---|---|
| `OPENAI_API_KEY` | OpenAI 密钥 |
| `OPENAI_PROXY_URL` | 访问 OpenAI 的代理，形如 `http://user:pass@host:port`。只挂在 OpenAI 的 HTTP 客户端上，不会设成全局代理 |
| `OPENAI_TEXT_MODEL` / `OPENAI_IMAGE_MODEL` / `OPENAI_IMAGE_MODEL_FAST` | 默认 `gpt-6.2-sol` / `gpt-image-2.6-sunburst` / `gpt-image-2.6-flare` |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` | 搜索工具，直连 |
| `DATA_DIR` | 运行时数据目录，默认 `./data`（数据库、上传文件、图片、生成的模板） |
| `CONTEXT_COMPACT_TOKENS` | 上一次请求输入超过这个 token 数就压缩旧对话，默认 150000 |
| `IMAGE_CALL_LIMIT` | 可选，图像模型调用总次数上限（0 = 不限），按 `data/image_calls.jsonl` 计数 |

密钥只放在 `.env`（已在 `.gitignore` 里），不要写进代码或提交。

## 启动

开发模式（两个终端）：

```bash
# 终端 1：后端 http://127.0.0.1:8000
cd backend
python -m uvicorn app.main:app --port 8000

# 终端 2：前端 http://localhost:5173（/api、/assets、/fonts 代理到后端）
cd web
npm run dev
```

浏览器打开 http://localhost:5173 。

单进程模式（先构建前端，后端会直接提供页面）：

```bash
cd web && npm run build && cd ../backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 http://127.0.0.1:8000 。

## 使用

1. 首页写主题（可上传 PDF / Word / PPT / Excel / CSV / Markdown / TXT / 图片），可选模板，点"开始"。
2. 信息不够时 agent 会问一轮（最多 3 个问题，带默认值）。
3. 在大纲卡上改标题、增删页、换模板、选配图方式（AI 生成 / 从相关新闻里找图 / 不配图），点"确认并生成"。
4. 右侧逐页出现 PPT。编辑模式：单击选中、拖动缩放、双击改字、浮动条改字体字号颜色加粗对齐、换图、Delete 删除、Ctrl+Z / Ctrl+Y；缩略图列可新增、复制、删除、拖动排序；下方改备注。修改 2 秒后自动保存。
5. 标注模式：在页面上点一下写"这里怎么改"，可以连续标多处，一次发给 agent。也可以直接在对话里说"第 3 页改成……"。
6. 顶栏：版本历史（查看、回退）、放映、导出（PPTX 可嵌入字体 / PDF / 图片）。
7. 左侧"模板库"：浏览、预览、删除自己生成的模板；"模板工坊"按风格描述或参考图生成新模板。

## 测试

```bash
cd backend
python -m pytest -q             # 离线测试（不调外部接口）
python -m pytest -m live -q     # 连通性测试：真实调用 OpenAI（走代理）和 DeepSeek
```

`experiments/` 里是 Phase 0 的技术验证脚本。进度和验证记录见 `PROGRESS.md`，需求和技术方案见 `docs/`。

## 目录

```
backend/app/    FastAPI：agent 循环和工具、排版引擎、服务（解析、搜索、取图、模板生成、PPTX 导出）
web/src/        React + TypeScript + Vite + Tailwind v4
assets/fonts/   字体清单和协议（字体文件由脚本下载）
assets/templates/ 内置模板（背景图 + template.json）
scripts/        字体下载、样例数据、安全区重算
docs/           需求清单和技术方案（todolist-v0.1.md、todolist-task-v0.1.md）
experiments/    Phase 0 验证脚本
```

## 已知限制

- 开发机上没有 Microsoft PowerPoint，导出的 PPTX 只在 WPS 里验证过（打开、文字可编辑、背景和备注、嵌入字体显示）。
- PDF 和图片导出是浏览器截图，PDF 里的文字不能选中。
- 新闻图片可能有版权，v0.1 只记录并显示图源，公开发布前需要重新评估。
