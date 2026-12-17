# AGENTS.md

给在这个仓库里工作的 coding agent 看的说明。分两段：**通用约定**在作者的各个项目里完全相同，可以整段复制；**本项目**只属于这个仓库，不要复制到别的项目，也不要被别的项目的内容覆盖。

<!-- 通用约定：开始。各项目相同，要改就所有项目一起改；不要在这一段里写某个项目特有的内容 -->
## 通用约定

### 文档

- 每个版本在 `docs/` 下有两份文档，版本号写在文件名里：
  - `todolist-v<版本号>.md`：给人看。写需求、做法、验收方式；每条需求前的勾选框就是进度，做完并验收后才打勾。
  - `todolist-task-v<版本号>.md`：给负责实现的模型看。写已验证的事实、技术方案、任务列表和每个任务的验收。
- 两份冲突时以给人看的那份为准。新文档只写改动，没提到的地方沿用上一版的文档。
- 当前是哪个版本、文档在哪，见"本项目"一段。

### 出需求

用户说"讨论""聊一下""你觉得""先不出文档"时，只讨论：给看法、可选的做法和代价、需要用户定的问题，不建文件、不改文档。等用户说"出需求""可以写了""按这个写"，再写文档。

用户让你"出需求""规划下一版""写 todolist""按需求建两个 md 文档"时：

- 只写上面两份文档，再给一句可以直接发给实现模型的话。不写产品代码，不提交。
- 写之前先读代码核实现状。文档里引用的文件名、函数名、数字都要是查过的。
- 需求有歧义时先问，一次最多 3 个问题，给出选项。重点问清楚：入口在哪、是新增还是替换现有的做法、哪些东西不能变。
- 需要实测才能定方案时，不要自己做完：把它写成任务文档的第 0 阶段，写明不达标就停下来的标准。
- 详细做法在 skill `todolist-docs` 里。用的工具没有这个 skill 时，按这一节做。

### 实现

- 开工前读当前版本的两份文档和这个文件。
- 按任务文档的阶段顺序做，前一个阶段验收通过后再做下一个。
- 实测和文档不一致时，先改任务文档并记下原因，再往下做。
- 没跑过的不要写通过，结果不好也如实写。状态只有三种：通过、不通过、没验证。
- 遇到阻塞（密钥失效、余额不足、验证走不通又没有替代方案）就停下来说明，不要绕过去。

### 工作规则

- 只在本地提交。不 push、不 force push、不改 git 配置，除非用户明确要求。
- 密钥只从 `.env` 读，不写进代码、日志、文档和回复。
- 不要停掉不是你启动的进程。不要改、不要提交和当前任务无关的文件。
- 花钱的调用（图像模型、付费接口）先看"本项目"里的上限，并记录每一次调用。
- 在本机用 agent 的命令行工具时，单条命令超过约 8000 个字符会被截断。长文件用写文件的工具，不要用 heredoc。

### 提交信息

- 格式：标题 + 空一行 + 正文（标题和正文之间必须空一整行，只换一行 GitHub 会把两行拼成一个标题）。可以写成 `git commit -m "标题" -m "正文"`，两个 `-m` 之间 Git 会自动空一行。
- 标题：发版提交写"v<版本号> 一句话概括"（不超过 50 个字左右）；日常提交写一句话概括这次改了什么。
- 正文：每条用"- "开头，一行一条，写用户能感知的改动；不写文件列表。
- 发版时把这一版的提交合成一个提交再推送，每个版本一个提交。

### 推送

用户说"推送""发版"时：

- 先看清现状再动手：有哪些提交还没推送、有没有没提交的改动、有没有配置远端。没有远端或没有权限时先问用户。
- 版本做完了就按发版处理：把这一版的提交合成一个提交再推送。合并会改写本地历史，动手前把计划（合并哪些提交、提交信息怎么写）给用户看，得到确认后再做。
- 版本没做完、用户只是想备份时，原样推送，不合并。分不清是哪一种就问。
- 不要带上 `.env`、数据目录和与任务无关的未跟踪文件。不 force push，除非用户明确要求。
<!-- 通用约定：结束 -->

## 本项目

ppt-agent：输入主题或资料，生成可以在网页和 PowerPoint 里编辑的 PPT。

- 当前版本 v0.3.2（已发版）：需求见 `docs/todolist-v0.3.2.md`，技术方案见 `docs/todolist-task-v0.3.2.md`。没提到的地方沿用 v0.3.1、v0.2、v0.1 的文档。Phase 0 的试验在 `experiments/10-template-check/`（模板体检）和 `experiments/11-skills/`（技能挂载，`server.py` 在运行时替换 `build_input` 和风格 / 设计调用，不改产品文件）。
- 各版本的文档都留在 `docs/` 下，不归档（新文档会按路径引用旧文档）。
- 进度写在 `PROGRESS.md`，每个版本一节。

### 常用命令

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
python scripts/check_templates.py [模板目录 ...] [--no-model]   # 批量模板体检（内置模板只报告不写回）
python scripts/publish_demo.py SHOWCASE_ID --slug 名字 [--allow-user-images]  # 把本机收藏的示例发布进 assets/demos/
python scripts/build_icons.py                                   # 只在改图标集时运行（需要 web/ 的 lucide-static 开发依赖）
```

### 约定

- 协议 Apache-2.0，不引入 GPL / AGPL 代码或依赖；npm 依赖安装时用 `--before=<7 天前的日期>`。字体只收 SIL OFL 1.1。
- 密钥只从 `.env` 读，不写进代码、日志、文档。所有 HTTP 客户端都 `trust_env=False`，不设全局代理。OpenAI 的客户端单独挂 `OPENAI_PROXY_URL`；DeepSeek 直连；`services/webfetch.py`（DeepSeek 读不到网页时自己读）先直连、连不上再走 `WEB_FETCH_PROXY`（空 = `OPENAI_PROXY_URL`，`off` = 不走代理），只读公网（`is_global`）的 http / https，每一跳都检查地址；`news_images` 下载网页和图片同样逐跳检查（`safe_get`）。
- 图像模型要花钱：测试用 low / medium 质量，所有调用记录在 `data/image_calls.jsonl`（实验阶段在 `experiments/image_calls.jsonl`）。
- Deck JSON（`docs/todolist-task-v0.1.md` 第 4 节）是权威数据，存在 `deck_versions`。浏览器渲染（`web/src/deck/SlideView.tsx` + `index.css` 的 `.slide-text`）和 PPTX 导出（`backend/app/services/pptx_export.py`）必须遵守同一套文字规则：内边距 0、固定行距 `line_height × size`、要点悬挂缩进 1.1em、段间距 0.5em。改其中一边要同步改另一边，并用 `experiments/03-layout/v3.py` 复测。
- 排版引擎（`backend/app/layout/`）是纯函数；量字用 `assets/fonts/` 里同一份 TTF，宽度按 96% 算。
- agent 每轮的修改只生成一个版本（`tools_deck.commit`）。手动编辑的自动保存覆盖同一个"手动编辑"版本。
- 字体 family 名以字体文件的 name 表为准（得意黑是 `Smiley Sans Oblique`），界面显示中文名。
- 本机的 `PowerPoint.Application` COM 实际是 WPS，没有真正的 PowerPoint；PowerPoint 打开 / 改字已由用户在另一台电脑上确认过。
- Windows Git Bash 下 `sort` 可能是 Windows 自带的 sort.exe，脚本里别用 `sort -u`。
- 界面主题：颜色全部来自 `web/src/index.css` 的 `@theme` 变量（深色，只有一种）。主按钮 / 选中态用 `primary` / `on-primary`，画布选框、手柄、侧栏拖动线用 `select`，红色 `laser` 只给 logo 红点、标注图钉和删除；`board*` 只给侧边栏。不要写死颜色；幻灯片、缩略图、模板封面、放映和导出用的离屏渲染不受主题影响。
- DeepSeek 的每次 search / fetch 都由 `services/deepseek.py` 写进 `data/search_calls.jsonl`（用于计算积分；自己读网页的记录 `endpoint` 是 `fetch_direct` / `fetch_proxy`，`search_usage.py` 单列为 `own_fetch`，不计费），对话 id 和工具名来自 `deepseek.CALL_CONTEXT`（`loop._run_tool` 在工具线程里设置）；新的搜索调用要走 `deepseek.search / fetch`，不要绕开。汇总：`python scripts/search_usage.py`。
- 让模型看文件：工具结果里返回 `_attach`（`[{"file_id", "kind": "image"|"pdf", "pages"}]`），`loop._run_tool` 只把引用存进消息，`context.history_items` 在本轮把它展开成 `input_image` / `input_file`（`services/file_parts.py`，PDF 用 pypdf 切页），之前的轮次只留一句说明。不要把 base64 存进数据库。PDF 渲染成图片用 `pypdfium2`（`file_parts.render_pages`），不要引入 PyMuPDF（AGPL）。
- 测试一律用临时数据目录（`conftest.py` 的 autouse fixture），不要写真实的 `data/`。
- `loop.py` 里 `_wait_files()` 会 `expire_all()`：在它之前改过的对话字段必须先 `commit`。
- 界面字号（`web/src/store/ui.ts`，localStorage 键 `ppt-agent.ui`，100% / 112% / 125%）：CSS `zoom` 加在 AppShell 根节点上，不加在 `<html>` 上（Radix 的弹出层定位不支持 `<html>` 缩放）。弹出层渲染在 `<body>`，由 `ui/overlay.tsx` 给内容单独加 zoom；放映页不在 AppShell 里，导出的离屏渲染挂在 `<body>`，都不受影响。缩放后 `clientX/Y` 是屏幕像素，拖动的位移要除以 `uiZoom()`（画布再除以画布比例）；新增弹出层要走 `ui/overlay.tsx`。本机复测脚本 `e2e/ui_scale.py`。
- HTML 方式整份一种底色（第 9 轮）：`style_brief` / 风格的 `brief` 只写一种底色；整页设计里不透明形状盖住画布一半以上且深浅和页面底色不同算硬性问题。用户明确要封面用不同底色时，风格调用填 `cover_bg`（`deck.style.cover_bg`，`deck_template()` 设封面背景，结束页沿用封面），旧 deck 没有这个字段按空处理。
- 配图来源（v0.3.1 第 7 轮）：大纲和确认请求用 `image_sources`（`user` / `web` / `ai`，可多选，空 = 不配图），旧数据只有 `image_mode`，用 `tools_flow.outline_sources()` / `conv_sources()` 换算；对话的 `image_mode` 列存逗号分隔的来源。生成阶段 `find_news_images`（网上找图，工具名没改）只在含 `web` 时提供，`generate_image` 只在含 `ai` 时提供、每份最多 4 张。`find_news_images` 不按域名丢结果，国外站直连不通走 `WEB_FETCH_PROXY`，`allow_figures` 为真时可以选官方图表和截图，返回 `stats`。HTML 方式给了图片的页面没用上图算硬性问题。
- 模板体检（v0.3.2）：`layout/tplcheck.py`（规则检查、候选区域、模型选区域，模型调用可注入）+ `services/template_check.py`（`run_check()` 写回 `template.json` 的 `text_area` 和 `check`；内置模板只做规则检查、不写文件）。导入和生成模板后自动体检（`IMPORT_VERSION = 4`），`POST /api/templates/{tid}/check` 重新检查，`scripts/check_templates.py` 批量。引擎只在背景有 `text_area` 时改排法（`area_for` / `background_color` / `ctx.align` / 目录窄时 1 列），没有时和 9e4a0d3 逐字节相同（`tests/fixtures/layout_9e4a0d3.json` 钉住）。测试里 `conftest.py` 把 `tplcheck.model_chooser` 换成离线的，`-m live` 除外。
- 技能（v0.3.2）：`services/skills.py`（技能文件的解析和校验、`sync_builtin()`、增删改查、快照、`design_notes()`、`is_sparse()`、`tidy()`）+ `routers/skills.py`（`/api/skills`）+ `models.Skill`。内置技能是 `assets/skills/<id>.md`，启动时同步进 `skills` 表；自定义技能只在表里。对话挂载时把快照冻结在 `conversations.skill_json`（`loop._mount_skill()`：有 PPT 或正在生成时忽略；换技能时没确认的大纲作废）。`context.build_input()` 在状态块后面加一条技能消息（`prompts.SKILL_PREFACE` + 快照 JSON），`SYSTEM` 不改；HTML 方式的风格调用和设计调用带 `skill_notes`（存进 `deck.style.notes`），`density: sparse` 时设计调用末尾加 `SPARSE_RULE`、不提示"内容太少"。没挂技能时模型输入和 9e4a0d3 逐字相同：`tests/goldens.py` + `tests/fixtures/inputs_9e4a0d3.json` 钉住（这个夹具是在 9e4a0d3 的代码上生成的，不要随手重写）。技能的规则正文只当文字交给模型，任何情况下都不执行。
- 内置技能（v0.3.2 Phase 3）：`assets/skills/` 下 10 个 `.md`（正文 ≤ 5,000 字、7 节、检查清单 ≥ 8 条不挂技能时做不到的可数项目，点名页面用"名称：结论"的标题），来源记录 `assets/skills/NOTICES.md`，上游许可证在 `assets/skills/licenses/`。借鉴上游时只取方法、用自己的话写，不复制原文。可数项目的统计在 `experiments/11-skills/checks.py`（`SKILL_CHECKS`），不进产品代码；`baseline_scores.py` 用不挂这些技能做的 PPT 验证这些项目默认做不到。本机的真实验证脚本 `e2e/v032_b3_all.sh`（后端 `e2e/v032_b3_server.py`，每份最多 2 张 AI 图）和 `e2e/v032_b3_eval.py`。
- 技能的界面（v0.3.2 Phase 4）：技能库 `pages/Skills.tsx`（`/skills`，分类分组、搜索、详情弹层、新建 / 上传 / 复制 / 编辑 / 删除），编辑器 `skills/SkillEditor.tsx`（上传预览和"整理成标准格式"也用它），下拉 `skills/SkillPicker.tsx`（首页和对话里共用）。首页读 `location.state` 的 `skillId / genMode / templateId / styleHint`，第一条消息带 `skill_id`、`style_hint`；对话页输入框上方 `chat/SkillBar.tsx`，有 PPT 之前换技能存在 `useChat.nextSkill`，随下一条消息发 `skill_id`。规则正文一律按纯文本显示（`<pre>`），不渲染成 HTML。本机复测脚本 `e2e/v032_ui_skills.py`（U3 会真实调用模型出两次大纲）。
- 保存为技能、精品示例（v0.3.2 Phase 5）：`POST /api/conversations/{id}/skill-draft`（`skills.draft()`，只给模型要求、大纲和成品的结构，不给正文和上传的文件）+ PPT 面板"更多"菜单 `deck/MoreMenu.tsx`。精品示例 `services/showcase.py` + `routers/showcase.py`（`/api/showcase`）：本机收藏在 `data/showcase/<id>/`，随产品发布的在 `assets/demos/<slug>/`（`demo.json` + `deck.json` + `img/`，图片来源写在 `assets/demos/NOTICE.md`），不进 `decks` 表、只读；`resolve_src()` 认 `/assets/demos/…`、`/assets/showcase/…`。发布只能用 `scripts/publish_demo.py SHOWCASE_ID --slug 名字 [--allow-user-images] [--force]`（拒绝网上的图、导入的模板、没确认的用户图、超过 3 MB）。页面 `pages/Showcase.tsx`、`pages/ShowcaseView.tsx`；随产品发布的查看页标"数字和来源没有逐条核实"。`relayout_deck.py --copy` 会带上原对话的技能快照和大纲。本机复测 `e2e/v032_phase5.py`（K1 真实调用一次）、`e2e/v032_d4_collect.py`、`e2e/v032_d4_verify.py`。
- 停止后撤回确认、输入"继续"当确认、改页数、搜索对话（v0.3.2 Phase 7）：`POST /api/conversations/{id}/withdraw-approval`（`stage` 是 `generating`、没有 PPT、不在运行时：清空 `outline_json`、`stage` 改回 `outline`、加一条 `approval_withdrawn` 用户消息；运行中 409，其余 400），`context.user_text()` 给它一句固定的话。大纲卡片只有最后一张、而且 `conv.stage === 'outline'` 时可编辑，后面有确认消息时显示最后确认的那一版（`Messages.tsx`，key 带确认消息的 seq）；停止后的按钮行在 `stage === 'generating'`、没有 PPT、不在运行时出现。可编辑的卡片把"按当前内容确认"登记到 `useChat.approver`，`Composer` 遇到 `lib/continueWords.ts` 的 12 种说法（没带文件、没有待生效的技能更换）就调它。`find_news_images` 被停止时返回 `stopped: true`，`earlier_news_images()` 不算它；note 要写清"没有找完、还要图就重新调用"，写成"用户停止了"时 agent 会以为用户不要图。页数和列出的页数不同时卡片上有说明（`page-count-hint`），`user_text()` 在确认的 JSON 后加一句"按 M 页生成"，相同时文字和以前逐字相同。搜索对话 `components/SearchDialog.tsx` + `lib/searchTitles.ts`，`AppShell` 监听 Ctrl/Cmd+K，只搜标题、不改后端。本机复测 `e2e/v032_p7.py`（种子数据 `v032_p7_seed.py`，消息接口用假的应答）和 `e2e/v032_p7_r5.py`（真实生成，种子 `v032_p7_r5_seed.py`）。
- 首页和对话的输入框可以粘贴文件（`web/src/lib/paste.ts`）：剪贴板里有纯文字时按文字粘贴。
- 侧边栏状态在 `web/src/store/sidebar.ts`（localStorage 键 `ppt-agent.sidebar`），任何页面都不自动收起。
- 版式：16 种，内容版式 10 种（`schemas/content.py` 的 `CONTENT_LAYOUTS`）。所有内容版式先调用 `layouts/base.py` 的 `page_frame()`（标题 / 导语 / 页码 / 结论条 / 来源），字号只用 `base.FS` 里的常量（正文 12–16 pt、内容页标题 27–30 pt）。新版式要在 `engine.LAYOUT_MODULES`、`routers/decks.py` 的 `PLACEHOLDER`、`web/src/deck/layouts.ts` 的中文名里登记，并补 `tests/test_layout.py` 的 MIN / MAX。
- 校验：`validate()` 只返回问题清单，其中短字段超长是 `TooLong`（`split_problems()` 分开）：`write_slides` 遇到它照常保存并在 `too_long` 里列出，HTML 方式这些页标 `pending_design`、等 `update_slide` 改完再设计；其余是硬性问题；字数超出参考上限 20% 以内交给排版的 overflow 判断；"内容太少"保存后提醒、每页一次。
- 页码是 `role = page_number` 的文本元素，增删移页后必须重新编号：后端 `deck_ops.renumber()`，前端 `lib/utils.ts` 的 `renumber()`。
- 模板 v2（`template.json` 有 `version: 2`）：`decor`（每类页面的部件，排版时变成 `locked` 元素，导出命名 `decor:<id>`）、`slots.content`（标题框 / 页码 / 正文区域）、`components`（卡片、色带、结论条、强调色）。没有 `version` 的旧模板按 v1 读。`locked` 元素在网页里点不中、拖不动、删不掉。
- 导入 PPTX 模板：`services/template_import.py`（检查、提取）+ `template_build.py`（缩略图、识别、组装）+ `pptx_render.py`（COM / 结构预览）。导入的模板只写 `data/templates/`；测试夹具用 python-pptx 现场生成，`kimi/` 只读、不进仓库。设置环境变量 `PPT_AGENT_NO_COM=1` 可以强制走结构预览。同一个文件按 SHA-256 去重（`origin_sha256` + `import_version`，改了组装逻辑要把 `template_build.IMPORT_VERSION` 加 1）。贴边装饰图缩到角上，正文区域不让列，`slots.content.avoid` 由 `engine.layout_slide` 处理。
- 图标：`assets/icons/` 是 Lucide 子集（ISC，`LICENSE` 一起提交），`services/icons.py` 按颜色换色后缓存到 `data/cache/icons/`，网页（`/icons/<name>.png?color=`）和 PPTX 用同一张 PNG；不认识的图标名排版时丢掉。
- 箭头：网页里画成 SVG 三角形（不用 marker，html-to-image 截图也正常），PPTX 用 `a:tailEnd type="triangle"`。
- 两种生成方式（v0.3.1）：`gen_mode` 是 `template`（缺省）或 `html`，存在对话（`conversations.gen_mode`，旧库由 `db._add_missing_columns()` 补列）、大纲和 Deck 上。HTML 方式：`services/free_design.py` 先做风格调用（`free.sanitize_style()` 整理；字体列表用 `free.style_fonts()`，不含得意黑），再逐页设计（`design_page()`：调用失败原样重发，检查出问题带清单和 `RETRY_KEEP` 重做，两次都不行用兜底的固定版式），几页同时做（`design_pages()`，封面先做）。HTML 到元素的转换、修正、检查在 `layout/free.py`（纯函数）；系统放的标题、页码、导语、结论条、来源仍由 `engine.free_frame()` 给出。模型设计的页面带 `free`，`relayout_deck.py` 保留它们。推理强度 `OPENAI_REASONING_EFFORT_DESIGN`（默认 medium）。
- 混排文字：段落可以带 `size / color / bold / font / line_height / space_before`，段落里可以有 `runs`（`text / bold / color`）。网页（`SlideView.tsx` 的 `TextBody`）和 PPTX（`pptx_export._add_text()`）逐段逐片段输出，规则在 `layout/richtext.py` 和 `web/src/lib/richtext.ts`，两边要一起改；没有这些字段的普通文本导出的 XML 和 v0.2 逐字节相同（`experiments/08-richtext/baseline.py compare` 复测）。
- 导出的 PPTX 能不能编辑：`python scripts/check_pptx_editable.py DECK.json DECK.pptx`（每个元素是原生文本框 / 形状 / 线条 / 图片，没有整页图片和组合）。
- HTML 方式的每次风格调用和设计调用记在 `data/design_calls.jsonl`（采用的那一版不记 HTML）。
- 测试保护：`tests/conftest.py` 导入时就把 `DATA_DIR` 设成临时目录，测试结束时检查真实 `data/` 下的文件有没有被改动，有就让整次测试失败（也可能是正在用 `data/` 的后端在写）。
- 导出时每个段落写 `hangingPunct="0"`：WPS / PowerPoint 默认把行末标点挂在文本框外，浏览器不会，不关掉时贴着文字宽度的文本框两边换行不同。网页和 PPTX 一致性的标准是行数相同、文字起点偏差 ≤ 6 像素（垂直居中的文本框 ≤ 8 像素）（`v3.py` 的 `lines_same` / `start_dev`），单行右端的宽度差只记录。`v3.py` 量带产品图片（`/assets/...`）的 deck 时要设 `DATA_DIR`。
- `e2e/` 下的浏览器脚本只在本机用、不进仓库；v0.2 新增 `v02_steps.py`、`thumb_current.py`、`ui_scale.py`（主题截图和对比度、侧栏、大纲卡、锁定和页码、模板导入）、`outline_live.py`、`deck_stats.py`、`deck_shots.py`、`c1_kimi.py`、`compare_kimi.py`；v0.3.1 新增 `r4_editor.py`（混排文本的编辑和工具条）、`u_gen_mode.py`（首页的选择、引导、大纲卡片、进度、停止、大纲上切换方式）、`v031_accept.py`（验收：真实生成和统计）、`wps_accept.py`（WPS 里改字、改字号、移动和改色、删除、移动和替换图片）、`v031_modify.py`（验收的修改）、`v031_manual_rich.py`、`v031_version_shots.py`、`v3_hang.py`；`deck_shots.py`、`ui_flow.py` 可以用 `PPT_BASE` 指定后端。
