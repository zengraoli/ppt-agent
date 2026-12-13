# AGENTS.md

给在这个仓库里工作的 coding agent 看的说明。当前版本 v0.2：需求见 `docs/todolist-v0.2.md`，技术方案见 `docs/todolist-task-v0.2.md`（没提到的地方沿用 `docs/todolist-v0.1.md` / `docs/todolist-task-v0.1.md`），进度见 `PROGRESS.md`。

## 常用命令

```bash
# 后端（在 backend/ 下）
python -m uvicorn app.main:app --port 8000        # 启动（改了代码需要重启；--reload 在 Windows 上偶尔卡住）
python -m pytest -q                                 # 离线测试，必须全部通过
python -m pytest -m live -q tests/test_live.py      # 真实调用 OpenAI / DeepSeek

# 前端（在 web/ 下）
npm run dev        # http://localhost:5173，代理 /api /assets /fonts 到 8000
npx tsc -b         # 类型检查
npm run build      # 输出到 web/dist（assetsDir=static），后端会自动提供

# 其他
python scripts/fetch_fonts.py [--proxy http://127.0.0.1:7890]   # 下载字体
python scripts/seed_sample_deck.py [--template ID|--all] [--layouts a,b]  # 16 种版式的样例对话
python scripts/relayout_deck.py DECK_ID [--copy]                # 旧 deck 按当前排版引擎重排
python scripts/build_icons.py                                   # 只在改图标集时运行（需要 web/ 的 lucide-static 开发依赖）
```

## 约定

- 协议 Apache-2.0，不引入 GPL / AGPL 代码或依赖；npm 依赖安装时用 `--before=<7 天前的日期>`。字体只收 SIL OFL 1.1。
- 密钥只从 `.env` 读，不写进代码、日志、文档。OpenAI 的 HTTP 客户端单独挂 `OPENAI_PROXY_URL`；DeepSeek 和其他请求一律 `trust_env=False` 直连。
- 图像模型要花钱：测试用 low / medium 质量，所有调用记录在 `data/image_calls.jsonl`（实验阶段在 `experiments/image_calls.jsonl`）。
- Deck JSON（`docs/todolist-task-v0.1.md` 第 4 节）是权威数据，存在 `deck_versions`。浏览器渲染（`web/src/deck/SlideView.tsx` + `index.css` 的 `.slide-text`）和 PPTX 导出（`backend/app/services/pptx_export.py`）必须遵守同一套文字规则：内边距 0、固定行距 `line_height × size`、要点悬挂缩进 1.1em、段间距 0.5em。改其中一边要同步改另一边，并用 `experiments/03-layout/v3.py` 复测。
- 排版引擎（`backend/app/layout/`）是纯函数；量字用 `assets/fonts/` 里同一份 TTF，宽度按 96% 算。
- agent 每轮的修改只生成一个版本（`tools_deck.commit`）。手动编辑的自动保存覆盖同一个"手动编辑"版本。
- 字体 family 名以字体文件的 name 表为准（得意黑是 `Smiley Sans Oblique`），界面显示中文名。
- 本机的 `PowerPoint.Application` COM 实际是 WPS，没有真正的 PowerPoint；PowerPoint 打开 / 改字已由用户在另一台电脑上确认过。
- Windows Git Bash 下 `sort` 可能是 Windows 自带的 sort.exe，脚本里别用 `sort -u`。
- 界面主题：颜色全部来自 `web/src/index.css` 的 `@theme` 变量（深色，只有一种）。主按钮 / 选中态用 `primary` / `on-primary`，画布选框、手柄、侧栏拖动线用 `select`，红色 `laser` 只给 logo 红点、标注图钉和删除；`board*` 只给侧边栏。不要写死颜色；幻灯片、缩略图、模板封面、放映和导出用的离屏渲染不受主题影响。
- DeepSeek 的每次 search / fetch 都由 `services/deepseek.py` 写进 `data/search_calls.jsonl`（用于计算积分），对话 id 和工具名来自 `deepseek.CALL_CONTEXT`（`loop._run_tool` 在工具线程里设置）；新的搜索调用要走 `deepseek.search / fetch`，不要绕开。汇总：`python scripts/search_usage.py`。
- 让模型看文件：工具结果里返回 `_attach`（`[{"file_id", "kind": "image"|"pdf", "pages"}]`），`loop._run_tool` 只把引用存进消息，`context.history_items` 在本轮把它展开成 `input_image` / `input_file`（`services/file_parts.py`，PDF 用 pypdf 切页），之前的轮次只留一句说明。不要把 base64 存进数据库。PDF 渲染成图片用 `pypdfium2`（`file_parts.render_pages`），不要引入 PyMuPDF（AGPL）。
- 测试一律用临时数据目录（`conftest.py` 的 autouse fixture），不要写真实的 `data/`。
- `loop.py` 里 `_wait_files()` 会 `expire_all()`：在它之前改过的对话字段必须先 `commit`。
- 界面字号（`web/src/store/ui.ts`，localStorage 键 `ppt-agent.ui`，100% / 112% / 125%）：CSS `zoom` 加在 AppShell 根节点上，不加在 `<html>` 上（Radix 的弹出层定位不支持 `<html>` 缩放）。弹出层渲染在 `<body>`，由 `ui/overlay.tsx` 给内容单独加 zoom；放映页不在 AppShell 里，导出的离屏渲染挂在 `<body>`，都不受影响。缩放后 `clientX/Y` 是屏幕像素，拖动的位移要除以 `uiZoom()`（画布再除以画布比例）；新增弹出层要走 `ui/overlay.tsx`。本机复测脚本 `e2e/ui_scale.py`。
- 侧边栏状态在 `web/src/store/sidebar.ts`（localStorage 键 `ppt-agent.sidebar`），任何页面都不自动收起。
- 版式：16 种，内容版式 10 种（`schemas/content.py` 的 `CONTENT_LAYOUTS`）。所有内容版式先调用 `layouts/base.py` 的 `page_frame()`（标题 / 导语 / 页码 / 结论条 / 来源），字号只用 `base.FS` 里的常量（正文 12–16 pt、内容页标题 27–30 pt）。新版式要在 `engine.LAYOUT_MODULES`、`routers/decks.py` 的 `PLACEHOLDER`、`web/src/deck/layouts.ts` 的中文名里登记，并补 `tests/test_layout.py` 的 MIN / MAX。
- 校验：`validate()` 只返回硬性问题；字数超出参考上限 20% 以内交给排版的 overflow 判断；"内容太少"保存后提醒、每页一次。
- 页码是 `role = page_number` 的文本元素，增删移页后必须重新编号：后端 `deck_ops.renumber()`，前端 `lib/utils.ts` 的 `renumber()`。
- 模板 v2（`template.json` 有 `version: 2`）：`decor`（每类页面的部件，排版时变成 `locked` 元素，导出命名 `decor:<id>`）、`slots.content`（标题框 / 页码 / 正文区域）、`components`（卡片、色带、结论条、强调色）。没有 `version` 的旧模板按 v1 读。`locked` 元素在网页里点不中、拖不动、删不掉。
- 导入 PPTX 模板：`services/template_import.py`（检查、提取）+ `template_build.py`（缩略图、识别、组装）+ `pptx_render.py`（COM / 结构预览）。导入的模板只写 `data/templates/`；测试夹具用 python-pptx 现场生成，`kimi/` 只读、不进仓库。设置环境变量 `PPT_AGENT_NO_COM=1` 可以强制走结构预览。同一个文件按 SHA-256 去重（`origin_sha256` + `import_version`，改了组装逻辑要把 `template_build.IMPORT_VERSION` 加 1）。贴边装饰图缩到角上，正文区域不让列，`slots.content.avoid` 由 `engine.layout_slide` 处理。
- 图标：`assets/icons/` 是 Lucide 子集（ISC，`LICENSE` 一起提交），`services/icons.py` 按颜色换色后缓存到 `data/cache/icons/`，网页（`/icons/<name>.png?color=`）和 PPTX 用同一张 PNG；不认识的图标名排版时丢掉。
- 箭头：网页里画成 SVG 三角形（不用 marker，html-to-image 截图也正常），PPTX 用 `a:tailEnd type="triangle"`。
- `e2e/` 下的浏览器脚本只在本机用、不进仓库；v0.2 新增 `v02_steps.py`、`thumb_current.py`、`ui_scale.py`（主题截图和对比度、侧栏、大纲卡、锁定和页码、模板导入）、`outline_live.py`、`deck_stats.py`、`deck_shots.py`、`c1_kimi.py`、`compare_kimi.py`。

## 提交信息

- 格式：标题 + 空一行 + 正文（标题和正文之间必须空一整行，只换一行 GitHub 会把两行拼成一个标题）。可以写成 `git commit -m "标题" -m "正文"`，两个 `-m` 之间 Git 会自动空一行。
- 标题：发版提交写"vX.Y 一句话概括"（不超过 50 个字左右）；日常提交写一句话概括这次改了什么。
- 正文：每条用"- "开头，一行一条，写用户能感知的改动；不写文件列表。
- 发版时把这一版的提交合成一个提交再推送（例：v0.1、v0.2 各一个提交）。
