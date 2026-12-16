# ppt-agent

在网页里和 agent 对话生成 PPT：输入主题或上传资料 → agent 澄清要求 → 确认大纲 → 生成 16:9 演示文稿 → 网页里预览、标注让 agent 改、自己做简单编辑 → 导出可在 PowerPoint / WPS 里继续编辑的 PPTX（可嵌入字体），或 PDF / 每页图片。

- 左边对话，右边 PPT（参考 Kimi 的交互）；单用户、无登录，数据存在本机 SQLite。
- 主 agent：OpenAI `gpt-6.2-sol`（Responses API，无状态）；画图：`gpt-image-2.6-sunburst`（模板背景）/ `gpt-image-2.6-flare`（配图）；搜索：DeepSeek。
- 模板 = 背景图 + 部件（外框、标题框、页码位置、装饰图）+ 卡片 / 色带 / 结论条的配色 + 字体，文字全是真正的文本框。模板工坊可以按风格描述或参考图生成新模板，也可以导入自己的 PPTX 模板（只取风格）。
- 两种生成方式（v0.3.1）：**模板**（选一套模板或自动选择，按固定版式排）和 **HTML 自由设计**（不用模板，模型按主题定一套配色和字体，再逐页设计版面，系统把每页的 HTML 转成 PPT 里的文本框、形状和图片）。两种方式导出的都是可编辑的 PPTX。
- 16 种版式：封面、目录、章节页、结束页、结论、大图，以及 10 种内容版式（要点、卡片、图文、流程、时间线、表格、左右对比、分阶段、图标卡片、数字指标）。默认做信息密的 PPT：内容页 200–300 字，正文 12–16 磅，可以带导语、结论条、来源和页码。
- 界面是深色的，侧边栏常驻、可收起、可拖宽。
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
| `OPENAI_REASONING_EFFORT` / `OPENAI_REASONING_EFFORT_PLAN` | 推理强度：生成后的修改默认 `low`；提问、规划大纲、生成整份 PPT 默认 `medium` |
| `OPENAI_REASONING_EFFORT_DESIGN` | HTML 自由设计的风格调用和逐页设计的推理强度，默认 `medium` |
| `FREE_DESIGN_WORKERS` / `FREE_DESIGN_TIMEOUT` / `FREE_DESIGN_BUDGET` | HTML 自由设计：同时设计几页（默认 4）、单次调用超时（默认 90 秒）、一次生成所有页面的总时限（默认 300 秒） |
| `OPENAI_PROXY_URL` | 访问 OpenAI 的代理，形如 `http://user:pass@host:port`。只挂在 OpenAI 的 HTTP 客户端上，不会设成全局代理 |
| `OPENAI_TEXT_MODEL` / `OPENAI_IMAGE_MODEL` / `OPENAI_IMAGE_MODEL_FAST` | 默认 `gpt-6.2-sol` / `gpt-image-2.6-sunburst` / `gpt-image-2.6-flare` |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` | 搜索工具，直连 |
| `DATA_DIR` | 运行时数据目录，默认 `./data`（数据库、上传文件、图片、生成的模板） |
| `CONTEXT_COMPACT_TOKENS` | 上一次请求输入超过这个 token 数就压缩旧对话，默认 150000 |
| `IMAGE_CALL_LIMIT` | 可选，图像模型调用总次数上限（0 = 不限），按 `data/image_calls.jsonl` 计数 |

密钥只放在 `.env`（已在 `.gitignore` 里），不要写进代码或提交。

调用记录：图像模型的每次调用记在 `data/image_calls.jsonl`；HTML 自由设计的每次风格调用和设计调用记在 `data/design_calls.jsonl`（页码、第几次、用时、token、发现的问题、是否采用）；DeepSeek 的每次搜索 / 抓取网页记在 `data/search_calls.jsonl`（时间、对话 id、工具、搜索词或网址、返回条数、是否成功、耗时、DeepSeek 的 trace id），后端日志里也各有一行。按对话、按天或按工具汇总：

```bash
python scripts/search_usage.py --by conversation   # 或 --by day / --by tool，可加 --since 2026-12-01 --until 2026-12-31 --json
```

## 启动

开发模式（两个终端）：

```bash
# 终端 1：后端 http://127.0.0.1:8000
cd backend
python -m uvicorn app.main:app --port 8000

# 终端 2：前端 http://localhost:5173（/api、/assets、/fonts、/icons 代理到后端）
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

1. 首页写主题（可上传 PDF / Word / PPT / Excel / CSV / Markdown / TXT / 图片），选生成方式（模板：可选一套或自动选择；HTML 自由设计），点"开始"。第一次打开首页会弹出两种方式的说明，点"？"可以再看。
   agent 会自己决定怎么看文件：文档读文字；截图里的公式、表格直接看图；PDF 要看版式、配色或图表时直接看页面（资料可以整份看）。
   PDF 当模板用时（例如"ppt 的模板是 pdf 的"），agent 会挑几页渲染成图片，按它的风格生成新模板。没有文字层的 PDF（扫描件、图片导出的设计稿）也能上传。
2. 信息不够时 agent 会问一轮（最多 3 个问题，带默认值）。
3. 主题涉及事实和数据时，agent 先搜索资料再出大纲。大纲卡上能看到并修改听众、目标、主线，每页的结论式标题、要点和建议版式，底部列出参考来源；可以增删页、切换生成方式、换模板或填风格说明（HTML 自由设计，留空由模型决定）、选配图方式（AI 生成 / 从相关新闻里找图 / 不配图），点"确认并生成"。HTML 自由设计会显示"正在设计 3 / 12 页"，个别页面设计不好时自动改用固定版式。
4. 右侧逐页出现 PPT。编辑模式：单击选中、拖动缩放、双击改字、浮动条改字体字号颜色加粗对齐、换图、Delete 删除、Ctrl+Z / Ctrl+Y；缩略图列可新增、复制、删除、拖动排序；下方改备注。修改 2 秒后自动保存。
5. 标注模式：在页面上点一下写"这里怎么改"，可以连续标多处，一次发给 agent。也可以直接在对话里说"第 3 页改成……"。HTML 自由设计的 PPT 还可以说"这一页换个排法""这一页改成固定版式""整体换成暖色调"，或者"套用某个模板"切到模板方式（再说"改成 HTML 自由设计"能切回来）。文本框里可以有局部加粗和局部颜色，网页和 PPTX 一致。
6. 顶栏：版本历史（查看、回退）、放映、导出（PPTX 可嵌入字体 / PDF / 图片）。
7. 左侧"模板库"：浏览、预览、删除自己生成或导入的模板；"模板工坊"按风格描述或参考图生成新模板；"导入 PPTX"把常用的 PPTX 模板导进来（也可以在对话里上传 PPTX 并说"用我给的模板做"）。
8. 侧边栏：顶部按钮收起 / 展开，拖右边缘调宽度（200–480 像素，双击复位），刷新后保持。旧 PPT 不会自动换成新排版，可以用 `python scripts/relayout_deck.py DECK_ID --copy` 重排成一份新的。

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
assets/icons/   Lucide 图标子集（ISC 协议，PNG + icons.json）
scripts/        字体下载、图标生成、样例数据（16 种版式）、重新排版
docs/           需求清单和技术方案（v0.3.1：todolist-v0.3.1.md、todolist-task-v0.3.1.md；之前版本的也在）
experiments/    Phase 0 验证脚本
```

## 已知限制

- 开发机上没有 Microsoft PowerPoint，导出的 PPTX 只在 WPS 里验证过（打开、文字可编辑、背景和备注、嵌入字体显示）。
- PDF 和图片导出是浏览器截图，PDF 里的文字不能选中。
- 新闻图片可能有版权，只记录并显示图源，公开发布前需要重新评估。
- 表格用文本框和线条拼成，不是 PPT 原生表格：每一格都能改字，但不能整行整列调整。图标导出后是图片，可以替换，不能改线条。
- 导入 PPTX 模板只取风格（背景、外框、标题框、装饰图、配色），不复刻模板里每一页的图示，示例照片和占位文字会丢掉；模板里的字体（微软雅黑等）会换成开源字体。
- 没有 Office 的机器（例如 Linux）上导入模板时，缩略图是程序画的结构预览，组合、自由曲线、图示这类装饰可能取不全。
- 导入的模板只存在本机的 `data/templates/` 下，不进仓库，也不提供给别人。
- 默认字号偏小（适合发给别人看），投影演讲时可能需要自己放大。
- HTML 自由设计比模板方式慢：每页要调用一次模型（几页同时做），一份 10–12 页的 `write_slides` 实测 43–65 秒，模板方式不到 1 秒；还要多花一些 token。
- HTML 自由设计的版面由模型决定，偶尔有卡片下半部分空着、装饰位置不理想的页面；版面不合格的页面会自动改用固定版式。这一版不生成背景图。
- HTML 自由设计暂时不用得意黑（带嵌入导出后在 WPS 里不生效）。
- 网页和 WPS 的文字排版有细微差别：同一行文字在 WPS 里可能宽几个像素；行末是标点时 WPS 会把标点挂在框外，换行位置可能和网页不同。
