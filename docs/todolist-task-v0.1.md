# ppt-agent v0.1 实现任务文档

界面设计稿：https://www.figma.com/design/U1dsRl7tjsYfCFgwO6MfEK （8 个界面，配色、字号和组件以设计稿为准）。

给负责实现的模型看。需求来源是 `todolist-v0.1.md`（给人看的功能清单），本文档把它展开成可以直接动手的技术方案和任务列表。两份文档冲突时，以 `todolist-v0.1.md` 的需求为准，并回头修正本文档。

标记约定：
- **【已验证】**：2026-12-06 在本机实测或查官方文档确认过。
- **【待验证】**：方案依赖它，但还没实测。对应 Phase 0 的验证任务，验证不通过要先改方案再往下做。

## 1. 目标、范围和原则

用户在网页里输入主题或上传资料，agent 澄清要求、给出大纲，确认后生成一份 16:9 的 PPT。用户可以在网页里预览、标注、做简单编辑，导出 PPTX / PDF / 图片。

约束：
- **协议 Apache 2.0，代码从零写。** 不得引入 GPL / AGPL 代码（包括 PPTist）。依赖只用 MIT / Apache / BSD 协议；字体只用 SIL OFL 1.1。
- **做简单。** GPT 和 gpt-image 能看懂图片，判断类的事（风格、留白区域、选图、哪里要改）交给模型；程序只做确定性的事（排版计算、渲染、导出、存储）。能少写一个功能就少写。
- 单用户，无登录。先在 Windows 本机运行，之后迁到 Linux，主流程不允许依赖 Windows 独有能力。
- 数据库 SQLite。主 agent 是 OpenAI `gpt-6.2-sol`；DeepSeek 只作为搜索工具。

不做：登录和多用户、复杂编辑（插入形状和表格、裁剪、图层、旋转）、数据图表、动画、PPTX 导入成模板、移动端、.doc / .ppt 老格式。

## 2. 已验证的事实

### 2.1 本机环境【已验证】
- Windows，bash 为 Git Bash。Python 3.13.9（anaconda base），Node v26.13.1，npm 11.20.0，git 2.54。
- 已装 Python 包：python-pptx 1.0.2、Pillow 12.0.0、requests 2.32.5、httpx 0.28.1、openai 2.43.0、python-dotenv、fontTools 4.60.1、lxml 5.3.0、pywin32。
- **【V2 实测修正】本机没有真正的 Microsoft PowerPoint，只有 WPS。** `PowerPoint.Application` 和 `KWPP.Application` 两个 COM 类都指向 WPS（`Name` 报 "Microsoft PowerPoint 12.0"，`Build` 12.1.0.29690，路径在 `C:\soft\Kingsoft\WPS Office`），即 WPS 的兼容接口。因此本机只能验证 WPS 的打开和渲染效果；"在 PowerPoint 里打开"无法在本机验证。没有 LibreOffice。
- `experiments/01-template-gen/render_pptx.py` 可以用 COM（实际是 WPS）把 pptx 渲染成逐页 PNG 和总览图，用来检查导出效果。它只是验证工具，不进主流程。
- 已装 Python 版 Playwright 和 Chromium（Apache-2.0），只用于实验和端到端测试里的浏览器截图，不进主流程依赖。
- 目录还不是 git 仓库。远端 `https://github.com/zengraoli/ppt-agent` 是空仓库。

### 2.2 OpenAI【已验证】
- 必须走代理：`.env` 的 `OPENAI_PROXY_URL`。只给 OpenAI 的 HTTP 客户端挂代理，不要设成全局 `HTTPS_PROXY`。
- `POST /v1/responses` 调 `gpt-6.2-sol` 成功。模型参数（官方模型页）：上下文窗口 1,050,000，最大输入 922,000，最大输出 128,000；输入超过 272K token 时整次请求的输入价格翻倍、输出 1.5 倍；`reasoning.effort` 不能设 `none`；支持 function calling、structured outputs、图片输入、流式。
- 图像模型 `gpt-image-2.6-sunburst`（精细，medium 质量约 22–28 秒）和 `gpt-image-2.6-flare`（快，约 6–8 秒）在可用列表里。**【V1 实测】** sunburst `1536x864` medium：generations 约 15–17 秒、edits 约 12–18 秒；每张输出 924 个 image token，edits 输入约 1300 个 image token（`usage` 字段有返回，可用于记账）。接口参数（官方文档）：
  - `POST /v1/images/generations` 文生图；`POST /v1/images/edits` 带参考图生成或编辑。
  - `size`：`auto` 或 `WIDTHxHEIGHT`，宽高为 16 的倍数，比例 1:3 到 3:1，单边不超过 3840，总像素 655,360–8,294,400。16:9 用 `1536x864`。
  - `quality`：`low | medium | high | xhigh | max | auto`；`complexity`：`low | medium | high`（默认 high，调低更快）。
  - `output_format`：`png | jpeg | webp`；返回 base64。

### 2.3 DeepSeek【已验证】
- 直连，不走代理。`.env`：`DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL=https://api.deepseek.com`。实测一次搜索 0.5 秒。
- `POST /v1/tools/search`，请求 `{query(1–128字符), count(1–50,默认10), need_content(bool), ori_question?}`，返回 `results[]`：`title, url, snippet(100–200字符), summary(600–800字符), content, site_name, date, rerank_score(0–3, ≥1.5 优质), authority(0–4)`。`query` 支持 `site:`、`-site:`、`lang:`、`after:`、`before:` 语法。
- `POST /v1/tools/fetch`，请求 `{url}`，返回 `{title, content(Markdown)}`。
- 错误码：401 key 无效，402 余额不足，429 超 QPS，404 抓取不到。
- **Fetch 返回的 Markdown 里没有图片**（实测 4 个新闻页，图片数都是 0）。要拿新闻配图，必须后端自己下载网页 HTML 再提取 `<img>`。实测 3 个站：2 个取到可用大图（1035×582、1203×837），1 个返回 403。

### 2.4 参考产品 Kimi 的做法【已验证，只读观察】
- 左对话右 PPT。PPT 面板里每页由文本、形状、线条、图片元素组成，画布 960×540。
- Edit 模式：选中元素出浮动工具条；Comment 模式：点页面任意位置落图钉，弹出输入框，发给 agent 改，该模式下导出和新建页禁用。
- 顶栏：Export（Slides / Image / PDF，PPTX 带 "Embed fonts" 开关）、放映、全屏、版本历史（每次 agent 修改一版）。
- 字体用思源宋体、思源黑体等可免费使用的字体，网页加载同一套。
- 我们只参考交互，不做它那么完整的编辑器。

### 2.5 稻壳样例模板分析【已验证】
样例 `莫兰迪清新水彩风通用PPT模板.pptx`（21 页，仅作结构参考，不得进仓库）：
- 只有两类背景：封面 / 章节 / 结束页共用一张（四角水彩笔触，中间大留白加细金线框）；内容页共用一张（更淡，四周细金边框）。
- 内容页结构固定：顶部标题，下面是 2–4 栏并列、图文、步骤等排法。文字都是普通文本框。
- 结论：一套模板 = 2–3 张无字背景图 + 配色 + 字体。排法是通用的，不属于某一套模板。

### 2.6 字体嵌入【部分已验证】
- 之前 codex 生成的成品 pptx 没有嵌入字体（无 `ppt/fonts/`，`presentation.xml` 无 `embeddedFontLst`）。
- PPTX 嵌入字体的结构：`ppt/fonts/fontN.fntdata` + `ppt/_rels/presentation.xml.rels` 里的 font 关系 + `presentation.xml` 的 `p:embeddedFontLst`（每个字体含 `p:font typeface` 和 `p:regular / p:bold` 的 `r:id`）+ `[Content_Types].xml` 里 `fntdata` 的类型声明。python-pptx 没有现成 API，要直接改包。
- **【V2 实测】`.fntdata` 是 EOT（Embedded OpenType）格式。** WPS 自己嵌入时写的是 EOT v0x00020002、flags=5（子集 + MicroType 压缩）。我们直接写包时用 **EOT v0x00020001、flags=0（不压缩、不混淆）+ 原始 TrueType 数据**，WPS 能识别：字体卸载后打开，渲染与装了字体时一致（灰度平均差 0.28，对比回退字体是 3.9），文字可编辑、可保存。
- 子集字体必须保留 OS/2 的 `ulUnicodeRange` / `ulCodePageRange`（fontTools `prune_unicode_ranges=False, prune_codepage_ranges=False`），否则 GB2312 位被清掉，WPS 会忽略这个中文字体、回退到宋体。
- 体积：霞鹜文楷整字体 25 MB，子集（GB2312 一级 3755 字 + ASCII + 标点）1.7 MB；思源黑体 Regular/Bold 子集各 1.2 MB，思源宋体 Bold 子集 1.6 MB。
- 嵌入后的显示效果在真正的 PowerPoint 里没有验证（本机没有 PowerPoint，见 2.1）。

## 3. 架构

```
浏览器 (React SPA)
 ├─ 对话区：消息、提问卡、大纲卡、文件卡、输入框
 └─ PPT 面板：页面渲染、简单编辑、标注层、导出 / 放映 / 版本
        │  REST + SSE
FastAPI 后端
 ├─ agent 循环 (OpenAI Responses API + function tools)
 ├─ 排版引擎：语义内容 + 模板 → 元素坐标
 ├─ 服务：文件解析、搜索、新闻取图、图像生成、模板生成、PPTX 导出
 └─ SQLite + data/ 目录 (上传文件、图片资产、模板)
```

关键决定：
- **deck 的权威数据是后端的 Deck JSON**（第 4 节）。浏览器只负责显示和简单编辑。
- **排版在后端做**：agent 只输出"这一页用什么版式、放什么内容"，排版引擎算出每个元素的位置和字号。量文字宽度用 Pillow 加同一份字体文件。
- **PPTX 在后端用 python-pptx 导出**；PDF 和图片在浏览器里用页面截图导出，不依赖 Office。
- **预览在浏览器里完成**，不需要服务端渲染。

目录结构：
```
ppt-agent/
├─ backend/
│  ├─ app/
│  │  ├─ main.py  config.py  db.py  models.py
│  │  ├─ routers/      conversations.py files.py decks.py templates.py fonts.py assets.py
│  │  ├─ agent/        loop.py context.py tools/ prompts/
│  │  ├─ layout/       engine.py measure.py layouts/ (每个版式一个文件)
│  │  ├─ services/     openai_client.py deepseek.py parsing/ image_gen.py news_images.py
│  │  │                template_gen.py pptx_export.py pptx_fonts.py deck_ops.py
│  │  └─ schemas/      deck.py content.py events.py
│  ├─ tests/
│  └─ pyproject.toml
├─ web/                 React + TypeScript + Vite
│  └─ src/  pages/ chat/ deck/ (SlideView, editor, annotate) templates/ api/ store/
├─ assets/fonts/        开源字体 (ttf + woff2) 和 LICENSE
├─ assets/templates/    内置模板 (template.json + 背景图)
├─ data/                运行时数据，需加入 .gitignore：app.db uploads/ assets/ templates/
├─ experiments/         Phase 0 验证脚本
├─ .env  .env.example  .gitignore  LICENSE (Apache-2.0)
└─ todolist-v0.1.md  todolist-task-v0.1.md
```

技术选型：
- 后端：Python ≥ 3.11，FastAPI，SQLAlchemy 2.x，pydantic v2 / pydantic-settings，openai SDK（给 `httpx.Client(proxy=OPENAI_PROXY_URL)`），httpx，python-pptx，Pillow，fontTools，pytest。
- 前端：React + TypeScript + Vite，Tailwind CSS v4 + shadcn/ui，zustand，react-router；html-to-image（截图）、jsPDF（PDF）、JSZip（图片打包）。包管理用 npm。
- 流式：`POST /api/conversations/{id}/messages` 直接返回 `text/event-stream`。

## 4. Deck 数据格式

画布固定 1280×720 像素（16:9）。导出 PPTX 时页面为 13.333×7.5 英寸，1 像素 = 0.75 磅 = 9525 EMU。

```ts
Deck   { id, title, template_id, theme: Theme, slides: Slide[] }
Theme  { palette: { bg, primary, secondary, accent, text, text_muted },
         fonts: { title: string, body: string } }           // 字体 family 名
Slide  { id, layout: LayoutName, content: SlideContent,      // content 留着，方便重新排版
         background: { image?: string, color?: string },
         elements: Element[], notes: string }
Element {
  id, type: 'text' | 'image' | 'shape',
  x, y, w, h,                                                // 像素，左上角为原点
  role?: 'title' | 'subtitle' | 'body' | 'item_title' | 'item_text' | 'number' | 'caption',
  text?:  { paragraphs: { text: string, bullet?: boolean }[],
            font: string, size: number, color: string, bold?: boolean, italic?: boolean,
            align: 'left' | 'center' | 'right', valign: 'top' | 'middle' | 'bottom',
            line_height: number },
  image?: { src: string, fit: 'cover' | 'contain', radius?: number,
            source?: { page_url, page_title, site_name } },
  shape?: { kind: 'rect' | 'ellipse' | 'line', fill?: string, stroke?: string,
            stroke_width?: number, radius?: number, opacity?: number }
}
```
- 一个文本元素内只有一种字体、字号、颜色。不支持同一段里混排样式。
- 图片一律存文件，JSON 里只放 URL（`/assets/...`），不放 base64。
- 元素按数组顺序叠放，后面的在上层。

语义内容（agent 输出的就是它）：
```ts
SlideContent {
  layout: 'cover' | 'toc' | 'section' | 'bullets' | 'cards' | 'image_text'
        | 'big_image' | 'statement' | 'end',
  title?: string, subtitle?: string,
  points?: string[],                          // bullets, image_text, toc
  items?: { title: string, text: string }[],  // cards，2–4 个
  statement?: string,                         // statement：一句结论或一个大数字加说明
  image?: { asset_id: string },               // image_text, big_image, cover(可选)
  image_side?: 'left' | 'right',
  caption?: string,
  notes: string                               // 演讲备注，80–200 字
}
```
文字长度上限（写进提示词，后端校验，超长退回让模型缩写；初值，按排版效果调）：标题 ≤ 24 字；副标题 ≤ 40 字；`points` 每条 ≤ 50 字，bullets 最多 6 条，image_text 最多 4 条，toc 最多 8 条；`items` 标题 ≤ 12 字、正文 ≤ 60 字；`statement` ≤ 40 字。

## 5. 排版引擎（`backend/app/layout/`）

- 入口：`layout_slide(content: SlideContent, template: Template, theme: Theme) -> Slide`。纯函数，无网络调用。
- 每个版式一个函数，在对应背景的安全区（第 8 节）里摆放元素：

| 版式 | 背景 | 元素 |
|---|---|---|
| `cover` | cover | 标题、副标题；可选一张图 |
| `toc` | content | 标题"目录"，编号 + 条目，超过 4 条分两列 |
| `section` | section | 章节编号、章节标题、可选一句说明 |
| `bullets` | content | 标题 + 1–6 条要点 |
| `cards` | content | 标题 + 2–4 个并列卡片（小标题 + 正文，卡片底色用 shape） |
| `image_text` | content | 标题 + 一侧图片 + 另一侧 1–4 条要点，图片下方可有图源说明 |
| `big_image` | content | 标题 + 大图 + 一行说明 |
| `statement` | content | 一句大字结论，可带一行说明 |
| `end` | cover | "谢谢"或用户指定的结束语 |

- 量字：`measure.py` 用 Pillow 的 `ImageFont.truetype` 加载 `assets/fonts/` 里同一份 ttf 计算宽度并折行。中文可在任意字符间断行，行首不放标点；英文按单词断行。计算时文本框宽度按 96% 算，给浏览器和 PowerPoint 的差异留余量。
- 自适应：每类文本有默认字号和最小字号（标题 40→28，正文 22→16，卡片正文 18→14）。放不下就逐级缩小字号；到最小字号仍放不下，在返回的 Slide 上标 `overflow: true`，后端把这一页退回给模型让它缩写。
- 颜色取自 `theme.palette`；背景 `is_dark` 时文字用浅色。【评审修改】实际底色取背景图安全区的平均色，按 WCAG 对比度检查：正文和次要文字 ≥ 4.5:1，编号（目录、章节页）≥ 3:1——深色背景优先用强调色，浅色背景用主色，不够就向黑/白调整。
- 【评审修改】版面密度：正文字号上限 30 px（原 22），卡片正文 24、卡片标题 30、内容页标题 44；标题下方的内容块（要点、卡片行、目录、图文）在剩余留白里按上 38% / 下 62% 分配空白；卡片高度随内容收缩。
- 排版一致性【V3 已验证】：9 种版式、38 个文本元素，浏览器（Chromium）和导出 PPTX 后 WPS 渲染对比，同一元素墨迹包围盒最大偏差 4 px（限值 12.8 px），两处都无溢出、无重叠。PowerPoint 未验证（本机没有）。
- 渲染约定（浏览器和导出必须一致）：文本框内边距 0；行高用固定值 `line_height × size`（CSS 无单位 `line-height`，PPTX 用 `spcPts` 精确行距）；要点段落悬挂缩进 1.1em、段间距 0.5em（CSS `padding-left` + `::before` 圆点，PPTX `marL/indent` + `buChar`）；垂直对齐用 flex（CSS）/ `anchor`（PPTX）；CSS 用 `white-space: pre-wrap; overflow-wrap: anywhere; line-break: strict`。

## 6. 数据库表

```
conversations(id PK, title, stage, summary, requirements_json, outline_json,
              image_mode, template_id, deck_id, created_at, updated_at)
  stage: intake | clarify | outline | generating | ready
  image_mode: ai | news | none | user

messages(id PK, conversation_id, seq, role, kind, content_json, compacted, tokens, created_at)
  role: user | assistant | tool
  kind: text | questions | answers | outline | outline_approval | annotations
        | tool_call | tool_result | deck_card | error

files(id PK, conversation_id, name, mime, size, path, kind, role, text_path, summary,
      meta_json, status, created_at)
  kind: document | image      role: content | template_ref | unknown
  status: parsing | ready | failed

decks(id PK, conversation_id, title, template_id, current_version_id, created_at, updated_at)

deck_versions(id PK, deck_id, seq, author, label, deck_json, created_at)
  author: agent | user

templates(id PK, name, source, style_brief, dir_path, origin_conversation_id, created_at)
  source: builtin | generated | from_image

assets(id PK, kind, path, mime, width, height, source_json, prompt, created_at)
  kind: upload | generated_image | news_image | template_bg | snapshot

fonts(id PK, family, display_name, category, weight, ttf_path, woff2_path, license, source_url)
  category: sans | serif | kai | display | brush
```
ID 用 uuid 或 nanoid 字符串。SQLite 开 WAL。

## 7. 后端接口

```
POST   /api/conversations                      新建对话
GET    /api/conversations                      列表 (id, title, updated_at, stage)
GET    /api/conversations/{id}                 详情 + 给界面看的消息 (不含 tool_call / tool_result)
PATCH  /api/conversations/{id}                 改标题
DELETE /api/conversations/{id}
POST   /api/conversations/{id}/files           上传 (multipart)，异步解析
POST   /api/conversations/{id}/messages        发消息，返回 SSE
POST   /api/conversations/{id}/cancel          中止当前 agent 运行

GET    /api/decks/{id}                         当前版本的 Deck JSON
PUT    /api/decks/{id}                         手动编辑后保存整份 Deck JSON
GET    /api/decks/{id}/versions
POST   /api/decks/{id}/versions/{vid}/restore
GET    /api/decks/{id}/export.pptx?embed_fonts=1

GET    /api/templates        GET /api/templates/{id}        DELETE /api/templates/{id}
POST   /api/templates/generate                 {style_text, reference_file_id?, name?}，返回 SSE 进度

GET    /api/fonts
POST   /api/assets                             编辑时上传图片 → {asset_id, url, width, height}
静态:  /assets/*  /fonts/*
```

发消息的请求体：`{ text, file_ids?, answers?, outline_approval?, annotations?, snapshots? }`。

SSE 事件：
```
message_delta    {text}                          助手文字增量
tool_start       {name, label}                   label 是给用户看的中文说明
tool_end         {name, ok}
questions        {message_id, questions[]}       渲染提问卡，本轮结束
outline          {message_id, outline}           渲染大纲卡，本轮结束
slide_ready      {deck_id, index, slide}         生成过程中逐页推送
deck_updated     {deck_id, version_id, changed_slide_ids}
template_created {template_id}
done             {stage}
error            {message}
```

## 8. 模板

### 8.1 模板格式
`data/templates/{id}/template.json`（内置的放 `assets/templates/{id}/`），同目录放三张背景图：
```json
{ "id": "", "name": "", "source": "generated", "style_brief": "",
  "palette": { "bg": "", "primary": "", "secondary": "", "accent": "", "text": "", "text_muted": "" },
  "fonts": { "title": "", "body": "" },
  "backgrounds": {
    "cover":   { "src": "cover.png",   "safe_area": { "x": 0, "y": 0, "w": 1, "h": 1 }, "is_dark": false },
    "section": { "src": "section.png", "safe_area": {}, "is_dark": false },
    "content": { "src": "content.png", "safe_area": {}, "is_dark": false } } }
```
`safe_area` 是 0–1 的相对坐标，表示可以放文字的最大干净矩形。版式是通用的（第 5 节），模板里不存版式。

另有一套不带背景图的"纯色简约"模板，完全由代码定义，作为默认和兜底。

### 8.2 生成流程（`services/template_gen.py`）【V1 / V4 已验证，按实测修改】
输入：风格描述文字，和（可选）一张参考图。
1. **风格规格**（`gpt-6.2-sol`，structured output，有参考图就带上）：输出 `{ name, style_brief, palette, font_pair{title_category, body_category}, bg_prompts{cover, section, content} }`。要求只提炼风格，不复述参考图里的文字、logo、水印。**bg_prompts 只写底色、材质、笔触、装饰元素，不写构图位置和占比**（构图规则由程序追加，避免模型写出互相矛盾的占比）。
2. **封面背景**（`gpt-image-2.6-sunburst`，`1536x864`）：无参考图走 generations，有参考图走 edits。提示词固定追加约束：画面里不能有任何文字、字母、logo、水印；**装饰只放在四角，每角不超过画面宽 20%、高 30%，各边中段和中央全部留空**。【V1 实测】原写法"中央约 60% 干净、装饰在四角和边缘"生成的装饰会沿边伸进中段，最大干净矩形只有 37%。
3. **章节页背景、内容页背景**（edits，以第 2 步的封面图为参考）：同一套配色和笔触；章节页装饰只在左上和右下两角（每角 ≤ 宽 22%、高 35%）；内容页更淡，**只在四角放很小的点缀（每角 ≤ 宽 9%、高 12%），不要边框线**。【V1 实测】原写法"装饰在边缘 12% 以内"在几何上把最大干净矩形限制在 76%×76% ≈ 58%，不可能达到 75% 的验收线。
4. **安全区识别**：【V1 实测修改】`safe_area` 改由程序计算（确定性）：图缩到 512×288 并高斯模糊，与局部背景（半径 24 的强模糊）色差 > 22 或边缘强度 > 14 的像素算"有装饰"（Phase 5 修改：原来和全图中位色比较，深色渐变底会被整片误判为装饰，深蓝模板封面只测出 22%，改后 67%），按 128×72 网格统计并外扩 1 格作余量，求最大的无装饰矩形。模型看图给出的安全区明显偏保守（同一张内容页模型给 58%，程序测得 77%），不再采用。`is_dark`、`has_text` 仍由 `gpt-6.2-sol` 看图判断，`has_text` 为真就重新生成一次。
   【V1 实测】莫兰迪水彩：封面干净矩形 54.6%（不含外扩余量 57.7%），内容页 77.4%（81.3%），3 张均无文字，风格一致，耗时 67 秒。【V4 实测】参考图分支风格接近，原图的标题、英文段落、角标文字都没有带出；封面 52.1%、内容页 80.4%。
5. 按 `font_pair` 的类别从字体库选字体，存文件和 `templates` 表，返回 `template_id`。

共 3 次图像调用加 2 次模型调用，预计 1.5–2 分钟，要推送进度。

### 8.3 内置模板
- "纯色简约"（代码定义）加 Phase 0 / Phase 5 里用 8.2 生成的 3–4 套，背景图提交进仓库。
- 稻壳模板不得进仓库。外部开源 PPTX 模板 v0.1 不导入。

## 9. Agent 设计

### 9.1 流程
```
intake ──(信息不足)──> clarify ──> outline ──(用户确认)──> generating ──> ready ⇄ 修改
   └────(信息足够)──────────────────┘
```
1. **intake**：用户发文字和附件。小文件（估算 < 8k token）全文进上下文，大文件只进摘要。
2. **clarify**：模型调用 `ask_user`，最多 3 个问题，每题带选项和默认值。**代码层强制**：大纲确认前 `ask_user` 只能用一次，用过后从工具列表里移除。回答存入 `requirements_json`。
3. **outline**：模型可先搜索或读文件，再调用 `propose_outline`。大纲卡上用户可以改标题、增删页、选模板、改页数；如果用户没上传可用图片，卡片上带配图方式选择（AI 生成 / 从相关新闻里找图 / 不配图）。确认后把最终大纲存入 `outline_json`。
4. **generating**：模型先按配图方式准备图片（`generate_image` 或 `find_news_images`），再调用 `write_slides`。后端逐页排版，每排好一页推送 `slide_ready`，全部完成后存为版本 1 并推送 `deck_updated`。有页面 `overflow` 时把这些页退回模型缩写，最多重试 2 次。
5. **ready**：之后的消息（文字或标注）进入修改流程。agent 运行期间前端把编辑器设为只读。

### 9.2 工具（function tools）
| 工具 | 参数 | 说明 |
|---|---|---|
| `ask_user` | `questions[{id, question, options[{label, value}], default, allow_custom}]` | ≤ 3 题，调用后本轮结束 |
| `web_search` | `query, count=5, need_content=false` | DeepSeek search，返回 title / url / summary / date |
| `web_fetch` | `url` | DeepSeek fetch，正文超长时截断并提示 |
| `read_file` | `file_id, offset=0, limit=6000` | 按字符分段读已解析的文档 |
| `find_news_images` | `topic, count=6` | 见 9.4，返回 `[{asset_id, caption, width, height, site_name, page_title}]` |
| `generate_image` | `prompt, aspect(16:9 / 4:3 / 1:1 / 3:4)` | 默认 flare，返回 `asset_id` |
| `list_templates` | 无 | 返回 `id, name, style_brief` |
| `create_template` | `style_text, reference_file_id?` | 跑 8.2 的流程，返回 `template_id` |
| `propose_outline` | `outline`（见下） | 调用后本轮结束，等用户确认 |
| `write_slides` | `slides: SlideContent[]` | 只在大纲确认后可用；整份生成 |
| `get_deck` | 无 | 每页 `slide_id, index, layout, title` |
| `get_slide` | `slide_id` | 该页的 `content` 和元素列表（id、role、位置、文字、图片） |
| `update_slide` | `slide_id, content: SlideContent` | 用新内容重新排版这一页（首选的修改方式） |
| `patch_elements` | `slide_id, ops[]`（见 9.3） | 元素级微调 |
| `add_slide` / `delete_slide` / `move_slide` | `after_slide_id, content` / `slide_id` / `slide_id, to_index` | |
| `set_deck_style` | `template_id?, title_font?, body_font?` | 整份换模板或字体，全部页面重新排版 |

大纲结构：
```json
{ "title": "", "audience": "", "page_count": 12, "template_id": "", "image_mode": "ai",
  "sections": [ { "title": "", "slides": [ { "title": "", "points": ["", ""] } ] } ] }
```

### 9.3 元素级补丁
`patch_elements` 的 `ops`：
```
set_text       {element_id, paragraphs: [string]}
set_style      {element_id, font?, size?, color?, bold?, align?}
set_box        {element_id, x?, y?, w?, h?}
replace_image  {element_id, asset_id}
delete_element {element_id}
set_notes      {text}
```
补丁改过的页面，`content` 与元素可能不再一致；之后如果对这一页调用 `update_slide`，以新的 `content` 重新排版为准。每次 agent 修改生成一个新版本，推送 `deck_updated`。

### 9.4 从新闻里找图（`services/news_images.py`）【V5 已验证，按实测修改】
【V5 实测】10 个主题中 8 个拿到 ≥ 3 张可用图（只搜一次、取 8 页时是 6/10）；平均每个主题 15–40 秒。失败原因分布（页面级）：页面里的图都被尺寸/体积过滤 36 次，连接失败 5 次，403 / 412 / 404 / 521 共 8 次，页面无 `<img>` 6 次；图片下载失败 23 次。少量图表截图会混进候选，挑图提示词要明确排除图表和信息图。
1. DeepSeek search 搜 `topic 新闻`、`topic`、`topic 新闻 图片`，合并去重后新闻站点（白名单）排在前面，最多取 24 页（凑够 20 张候选即停，每页最多取 3 张）。【评审修改】候选少于需要张数的 1.5 倍时，让模型给 3 个更宽泛的搜索词再搜一轮。agent 按大纲里适合配图的页数设 count（最多 10），尽量让这些页都有图。
2. 后端直接下载每个网页的 HTML（浏览器 UA，超时 10 秒，不走代理），提取 `og:image` 和 `<img>` 的 `src / data-src`。403、超时等失败直接跳过。
3. 过滤：去掉 gif / svg 和文件名含 logo、icon、qrcode、avatar、sprite 的；下载图片（带 Referer），只留宽 ≥ 600、高 ≥ 350、宽高比在 1:2 到 3:1 之间、体积 ≥ 30 KB 的；按内容哈希去重。
4. 把最多 12 张候选缩到 512 像素，连同所在文章标题交给 `gpt-6.2-sol` 看图，选出与主题相关、清晰、无明显水印、不是图表/信息图/广告/二维码的，并给每张写一句说明。
5. 入库为 `news_image` 资产，`source_json` 记 `page_url, page_title, site_name`。排版时在图片下方自动加一行"图源：站点名"的说明文字，用户可以删。

### 9.5 标注消息
前端在标注模式收集 `{ id, slide_id, x, y, element_id?, text }`（x、y 是 0–1 的相对坐标，`element_id` 是图钉命中的元素）。点"发送给 agent"时，把每个被标注的页面截成带编号图钉的 PNG（html-to-image，宽 1280），和标注一起提交。后端拼成一条用户消息：文字部分逐条列出页码、命中元素（id、role、文字摘要）和要求；图片部分用 `input_image` 附上截图。

### 9.6 提示词要点
- 中文回复，简洁。不向用户暴露工具名和内部 ID。
- 澄清只问会改变结果的问题，能合理默认的不问。
- 大纲阶段不生成正文；用户确认前不调用 `write_slides`。
- 版式要有变化，不要连续多页都是 `bullets`；有图的页面用 `image_text` 或 `big_image`。
- 用了搜索结果，就在回复末尾列出来源标题和链接。
- 修改时只动用户指定的页面和元素，不顺手改别的。

## 10. 上下文管理

- Responses API 用无状态方式（`store: false`），历史全部存 SQLite，每次请求自己拼输入。这样隔几天继续对话不依赖 OpenAI 侧的保存。
- 每次请求的输入 = 系统提示词 + **固定状态块** + 历史摘要 + 最近若干轮原文。
- 固定状态块每次从数据库重建，永不压缩：已确认的要求、已确认的大纲、deck 索引（每页 `slide_id`、版式、标题）、模板名、配图方式、文件清单（名称 + 摘要）。
- 压缩触发：上一次响应的 `usage.input_tokens` 超过 `CONTEXT_COMPACT_TOKENS`（默认 150000，远低于 272K 的涨价线）。做法：把最近 6 轮之前的消息交给模型总结成一段摘要，写入 `conversations.summary`，被总结的消息标 `compacted = 1`，之后不再发送。
- 工具结果瘦身：一轮结束后，搜索正文、文件正文等大块工具结果在历史里替换成短摘要（前 500 字 + 可重新读取的提示）。
- 图片（用户上传的、标注截图）只在当轮以 `input_image` 发送，之后用文字描述代替。

## 11. 字体和导出

### 11.1 字体库
- 只收 SIL OFL 1.1 协议的字体，下载时把 LICENSE 一起放进 `assets/fonts/`，并逐个核对协议。初始清单：思源黑体（Regular / Bold）、思源宋体（Regular / Bold）、霞鹜文楷、得意黑、站酷小薇体、站酷庆科黄油体、马善政毛笔楷书。用静态字重的 TTF。
- 【Phase 0 实测修改】思源黑体 / 思源宋体用 Google Fonts 的 **Noto Sans SC / Noto Serif SC**（与思源同一套字形，OFL 1.1，TrueType 轮廓），从可变字体用 fontTools 实例化出 400 / 700 两个静态字重。Adobe 发布的思源是 CFF 轮廓的 OTF，不适合 EOT 嵌入。Deck JSON、CSS、PPTX 里用字体名表里的 family：`Noto Sans SC`、`Noto Serif SC`、`LXGW WenKai`、`Smiley Sans Oblique`（得意黑的 family 名带 Oblique）、`ZCOOL XiaoWei`、`ZCOOL QingKe HuangYou`、`Ma Shan Zheng`；界面上显示中文名。
- 字体文件共约 130 MB，**不提交进仓库**，由 `scripts/fetch_fonts.py` 下载（可加 `--proxy`），生成 `assets/fonts/fonts.json` 清单；LICENSE 文本和清单提交。
- 每个字体存 ttf（量字和导出用）和 woff2（网页加载用）。前端用 `@font-face` 注册。
- 风格到字体的搭配（生成模板和 `set_deck_style` 时参考）：

| 风格 | 标题 | 正文 |
|---|---|---|
| 商务、简约、科技 | 思源黑体 Bold | 思源黑体 Regular |
| 学术、文艺、清新 | 思源宋体 Bold | 思源黑体 Regular |
| 国风、人文 | 思源宋体 Bold 或马善政 | 霞鹜文楷 |
| 活泼、创意 | 得意黑或站酷庆科黄油体 | 思源黑体 Regular |

### 11.2 PPTX 导出（`services/pptx_export.py`，python-pptx）
- 页面 13.333×7.5 英寸，每页用空白版式。
- 背景图设为幻灯片背景填充（改 XML：`p:cSld` 下插入 `p:bg/p:bgPr/a:blipFill`），这样在 PowerPoint 里不会被误选中。
- 文本元素 → 文本框：关闭自动调整大小，内边距设 0，按元素的字体、字号（像素 × 0.75 = 磅）、颜色、粗体、对齐、行距写入；同时写 `latin` 和 `ea` 字体名，保证中文字体在 WPS 里生效。
- 图片元素 → 图片，`cover` 用裁剪实现，圆角用圆角矩形的图片填充或忽略（v0.1 可忽略圆角）。
- 形状元素 → 矩形、椭圆、线条。
- `slide.notes` → 备注页。
- 嵌入字体【待验证，见 V2】：`pptx_fonts.py` 在导出后的包里写入 `ppt/fonts/*.fntdata`、关系和 `embeddedFontLst`。为控制体积嵌入子集字体，用 fontTools 裁剪，字符集 = 文档已用字符 ∪ GB2312 一级汉字（3755 字，代替"常用 3500 字"，可由编码直接算出，不需要额外字表）∪ ASCII ∪ 常用标点。【V2 已验证】见 2.6。
- 备选（仅 Windows）：COM 另存嵌入。【V2 实测】本机 COM 实际是 WPS，需要先把字体装到系统里，并在 `presentation.xml` 上设 `embedTrueTypeFonts="1"` 才会嵌入（`SaveAs` 的嵌入参数无效），还会顺带嵌入 Calibri 等无关字体（657 KB vs 直接写包 65 KB）。直接写包已经可行，**不启用这个备选**。

### 11.3 PDF 和图片导出（浏览器）
- 用 html-to-image 把每页 `SlideView` 截成 1920×1080 的 PNG。图片导出打成 zip；PDF 用 jsPDF 每页放一张图。PDF 里的文字不可选，v0.1 接受。

## 12. 前端

页面（react-router）：

| 路由 | 内容 |
|---|---|
| `/` | 新对话：输入框、上传、模板快捷入口；左侧历史对话列表 |
| `/c/:id` | 对话页：左对话区，右 PPT 面板（可收起、可拖宽） |
| `/templates` | 模板库：卡片网格、预览、删除、"生成新模板" |
| `/templates/new` | 模板工坊：风格描述、参考图上传、生成进度、三张背景和样例页预览、保存 |
| `/present/:deckId` | 放映：全屏逐页，方向键翻页，Esc 退出 |

对话区组件：消息列表、用户消息（带附件）、助手消息（Markdown）、工具步骤（可折叠）、提问卡、大纲卡（可编辑，带模板选择、页数、配图方式）、PPT 文件卡（缩略图 + 打开）、输入框（上传、发送、停止）。

`SlideView`：把一页 Deck JSON 渲染成 1280×720 的绝对定位 DOM，再用 CSS `transform: scale()` 缩放。缩略图、编辑画布、放映、截图导出都用这一个组件。

PPT 面板：
- 顶栏：标题、撤销重做、缩放、导出、放映、版本历史。
- 左侧缩略图列：新增（选版式）、复制、删除、拖动排序。
- 画布，底部"编辑 / 标注"切换，下方备注栏（显示和编辑当前页 `notes`）。
- **编辑模式只做这些**：单击选中元素，出现选框，可拖动和拉伸；双击文本进入编辑；选中文本时浮动条提供字体、字号、颜色（取模板配色）、加粗、对齐；选中图片时浮动条提供替换（上传）和填充方式切换；Delete 删除元素；撤销重做（保存最近 50 步 Deck 快照）。
- **标注模式**：盖在画布上的一层，点击落图钉并弹输入框；待发送的标注在列表里，可删除，可一次发送。标注模式下禁用编辑、导出和新增页。
- agent 运行时面板只读，新页面随 `slide_ready` 逐页出现。

数据同步：
- 打开对话时 `GET /api/decks/{id}`。
- 手动编辑后防抖 2 秒 `PUT /api/decks/{id}`。版本规则：agent 版本之后的第一次手动改动新建一个"手动编辑"版本，之后的自动保存覆盖这个版本，直到下一次 agent 修改。
- 收到 `deck_updated` 时重新拉取并替换本地数据。

## 13. 文件解析（`services/parsing/`）

| 类型 | 做法 |
|---|---|
| PDF | 提取文字（pypdf 或 pdfplumber）；扫描件没有文字层时提示无法读取 |
| docx | python-docx，保留标题层级 |
| pptx | python-pptx，逐页提取标题和文字 |
| xlsx / csv | openpyxl / csv，每个表转成 Markdown 表格，超过 200 行截断并注明 |
| md / txt | 直接读，自动识别编码 |
| png / jpg | 记录宽高；用 `gpt-6.2-sol` 生成一句描述并判断用途（配图 / 内容资料 / 模板参考） |

解析结果存 `text_path`，再让模型生成不超过 800 字的摘要存 `summary`。单文件上限 50 MB。不支持的格式（含 .doc / .ppt）直接返回明确的错误提示。

## 14. 配置（`.env`）

已有：`GITHUB_REPO_URL`、`OPENAI_API_KEY`、`OPENAI_TEXT_MODEL=gpt-6.2-sol`、`OPENAI_IMAGE_MODEL=gpt-image-2.6-sunburst`、`PROXY_HOST / PROXY_PORT / PROXY_USERNAME / PROXY_PASSWORD`、`OPENAI_PROXY_URL`、`DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`。

实现时新增（同步更新 `.env.example`）：
```
OPENAI_IMAGE_MODEL_FAST=gpt-image-2.6-flare
DATA_DIR=./data
CONTEXT_COMPACT_TOKENS=150000
```
密钥只放 `.env`，不得写进代码、日志、文档或提交记录。`.gitignore` 已排除 `.env` 和 `.devin/*.local.json`，实现时再加上 `data/`。

## 15. 任务列表

按阶段顺序做。每个任务完成后跑对应验收，不通过不往下走。

### Phase 0 技术验证（脚本放 `experiments/`）
- **V1 模板背景生成**：按 8.2 用一段风格描述生成 3 张背景并识别安全区，拼一份样例 deck。
  验收：3 张图都没有文字；风格一致；封面安全区 ≥ 画面 55%，内容页 ≥ 75%；记录耗时和费用。
- **V2 字体嵌入**：选一个本机未安装的 OFL 字体，分别用"直接写包"和 PowerPoint COM 另存两种方式嵌入，在 PowerPoint 和 WPS 里打开。
  验收：给出 2×2 的结果表（是否按嵌入字体显示、是否可编辑）；测整字体与子集字体；记录文件体积。结论写回 11.2。
- **V3 排版一致性**：手写一份覆盖 9 种版式的 Deck JSON，分别在浏览器渲染、导出 PPTX 后用 PowerPoint 和 WPS 打开。
  验收：三处都没有文字溢出或重叠；同一元素的位置偏差不超过 1% 画面宽度。
- **V4 参考图生成模板**：拿一张模板截图走 8.2 的有参考图分支。
  验收：风格接近，没有带出原图的文字和 logo。
- **V5 新闻取图**：对 10 个不同主题跑 9.4。
  验收：至少 6 个主题拿到 3 张以上可用图；记录失败原因分布。

### Phase 1 后端骨架
- **B1** 初始化仓库（git init、README、Apache-2.0 LICENSE）、`backend/` 工程、配置读取、健康检查。验收：`uvicorn` 起得来，`/api/health` 返回 ok。
- **B2** 建表和基础 CRUD（conversations / messages）。验收：pytest 覆盖新建、列表、删除。
- **B3** OpenAI 客户端（走代理）和 DeepSeek 客户端（直连）。验收：各有一个可手动运行的连通性测试。
- **B4** 文件上传和解析（第 13 节）。验收：六类样例文件都能解析出文字和摘要；.doc 返回明确错误。

### Phase 2 前端骨架
- **F1** 初始化 `web/`（React + TS + Vite + Tailwind v4 + shadcn/ui），应用外壳：历史列表、新对话页、对话页分栏。验收：能新建对话并发出消息。
- **F2** 对话区组件和 SSE 接入。验收：文字流式显示，工具步骤可折叠，可中止。
- **F3** `SlideView`、缩略图列、deck 加载。验收：用 V3 的样例 Deck JSON 能正确显示全部版式。

### Phase 3 排版和生成
- **L1** 排版引擎和 9 个版式（第 5 节），含量字和自适应。验收：pytest 覆盖每个版式的最少和最多内容；V3 通过。
- **A1** agent 循环和工具注册，接 `web_search`、`web_fetch`、`read_file`。验收：能回答需要搜索的问题并列出来源。
- **A2** 澄清：`ask_user` + 提问卡。验收：信息不足时只问一轮且不超过 3 题；信息充分时不问。
- **A3** 大纲：`propose_outline` + 大纲卡（含模板选择和配图方式）。验收：编辑后的大纲被用于生成。
- **A4** 生成：`write_slides`、逐页推送、溢出重试、存版本 1。验收：从一句主题生成 10–15 页 deck，版式有变化，无溢出，每页有备注。
- **A5** 配图：`generate_image`、`find_news_images`、用户上传图片。验收：三种配图方式的结果都符合选择；新闻图带图源说明。

### Phase 4 编辑和修改
- **E1** 编辑模式（第 12 节列出的那些操作）和自动保存。验收：改字、换图、拖动后刷新不丢。
- **E2** 标注层和标注消息（9.5）。验收：两页各标一处，一次发送，两处都被正确修改。
- **E3** 修改工具：`get_deck` / `get_slide` / `update_slide` / `patch_elements` / 增删移页 / `set_deck_style`。验收："第 3 页标题改成 X"只改该页该元素。
- **E4** 版本历史：列表、预览、回退。验收：回退后内容与该版本一致。

### Phase 5 模板
- **T1** 模板库后端和页面，内置模板入库。验收：能预览、选用、删除（内置的不可删）。
- **T2** 模板生成服务和模板工坊页面（8.2）。验收：输入风格描述，2 分钟左右得到可用模板并入库。
- **T3** 对话内按参考图建模板（`create_template`）。验收：上传模板图并说"照这个做"，生成的 deck 使用新模板，模板出现在模板库。

### Phase 6 字体和导出
- **X1** 字体库：下载字体和协议文件、入库、网页注册。验收：编辑器里能选到全部字体并正确显示。
- **X2** PPTX 导出（11.2）。验收：PowerPoint 和 WPS 打开后文字可编辑、背景和备注正确。
- **X3** 字体嵌入开关。验收：在未安装这些字体的电脑上打开嵌入版 PPTX，显示正确。
- **X4** PDF 和图片导出、放映模式。验收：PDF 页数正确；放映可翻页和退出。

### Phase 7 收尾
- **C1** 上下文压缩和工具结果瘦身（第 10 节）。验收：构造超阈值的长对话，压缩后仍记得已确认的大纲并能继续修改。
- **C2** 错误处理：模型或网络失败时给出可读提示并可重试；402 / 429 单独提示。
- **C3** 文档：README（安装、配置、启动）、`AGENTS.md`（常用命令、约定）。
- **C4** 用 `Downloads/ppt-11-23` 里的大纲和代码做一次端到端验收（课程汇报场景）。样例文件不进仓库。

## 16. 备注

- V1–V5 的结果可能改变第 5、8、9.4、11 节的方案，验证后先更新本文档。
- 新闻图片可能有版权，v0.1 的处理是记录并显示图源；面向公众发布前需要重新评估。
