# ppt-agent v0.2 实现任务文档

这份文档给负责实现的模型看。需求清单在 `todolist-v0.2.md`，两份冲突时以需求清单为准。v0.1 的方案在 `todolist-task-v0.1.md`，这里只写改动；没提到的地方保持 v0.1 的做法。四份文档都在 `docs/` 下。

- 界面设计稿：https://www.figma.com/design/U1dsRl7tjsYfCFgwO6MfEK （页面"v0.2 界面"，10 个界面，见 2.4）
- 进度写进 `PROGRESS.md`，在文件末尾新开"v0.2"一节，格式和 v0.1 一样（状态只有通过 / 不通过 / 没验证）。
- 标【已验证】的内容是评审时实测过的；标【待验证】的以你的实测为准。实测和文档不一致时先改这份文档，再往下做，并记进 PROGRESS.md。

## 1. 目标、范围和规则

**目标**：同一句提示词加同一套模板，生成的 PPT 在信息量、版式变化、模板还原上接近 `kimi/如果RSA被AI攻破以后有什么影响.pptx`；界面改成全黑，侧边栏常驻、可拖宽。验收标准在第 11 节。

**四块工作**（按这个顺序做）：
1. 界面：全黑主题、侧边栏、大纲卡片和大纲规划。
2. 版式库和内容密度：7 种新版式、页面部件、图标。
3. 模板 v2：模板带部件；PPTX 导入。
4. 收尾：对照 Kimi 验收、文档、回归。

**规则**（v0.1 的规则全部有效，另加几条）：
1. Apache 2.0，不引入 GPL / AGPL 的代码或依赖（包括 PyMuPDF、poppler 的绑定、PPTist）。npm 依赖安装时用 `--before=<7 天前的日期>`。
2. 密钥只从 `.env` 读，不写进代码、日志、文档、回复。OpenAI 走 `OPENAI_PROXY_URL`，其余请求 `trust_env=False` 直连。
3. `kimi/` 目录只读，已在 `.gitignore` 里。不要把里面的文件复制进仓库的任何位置，测试夹具也不行（测试用程序生成的 PPTX）。导入的模板只写到 `data/templates/`。
4. 图像模型：这一版的开发和测试最多调用 10 次，只用 low / medium，记进 `data/image_calls.jsonl` 和 PROGRESS.md。模板导入不调用图像模型。
5. 在本地 `main` 分支上开发，每个阶段做完提交一次。不要 push，不要 force push，不要改动 `release-v0.1` 分支，不改 git 配置。v0.2 怎么发布到 GitHub，做完后由用户决定。
6. Deck JSON 仍是权威数据。浏览器渲染和 PPTX 导出必须同步修改，并用 `experiments/03-layout/v3.py` 复测。
7. 旧数据不迁移：数据库里已有的 Deck、大纲、模板必须还能打开、编辑、导出。新增字段一律可选。
8. 没跑过的不要写通过。遇到阻塞（密钥失效、余额不足、某项验证走不通且没有替代方案）就停下来说明。

## 2. 已验证的事实

### 2.1 现状【已验证】
- 本地 `main` 分支有完整的开发历史，最新提交 `ede1f4c`。GitHub 上的 `main` 是把 v0.1 压成一个提交后推上去的（本地分支 `release-v0.1`，提交 `6a85005`），内容和本地 `main` 相同，但历史不相连。本地没有配置远端。后端 108 个测试通过。
- `e2e/` 已经在 `.gitignore` 里：浏览器端到端脚本只在本机使用，不进仓库。本文档提到的 `e2e/*.py` 都是本地文件，新写的也不提交。
- 大纲：`propose_outline` 的 schema 里每页有 `title` 和可选的 `points`，模型实际给了 1–3 条；`web/src/chat/OutlineCard.tsx` 只渲染了 `title`。
- RSA 那次对话的工具调用只有 `list_templates → propose_outline → generate_image ×1 → write_slides`，没有搜索。`openai_reasoning_effort` 默认 `low`，`.env` 没有覆盖。
- 侧边栏：`web/src/components/AppShell.tsx` 里是 `inConversation ? <Rail /> : <FullSidebar />`，宽度写死 240。对话标题在 `backend/app/agent/loop.py` 里取第一条消息首行的前 24 个字。
- 颜色：全部来自 `web/src/index.css` 的 `@theme` 变量。写死的绿色只有 `Canvas.tsx` 的两处 `#17332d`、四处阴影 `rgba(23,51,45,…)` 和滚动条颜色。`(bg|text|border|ring)-board` 在 `AppShell.tsx` 之外有 16 处，含义都是"主按钮 / 选中态"。
- 模板：`template.json` 只有三张背景（cover / section / content）、6 个颜色、2 个字体、安全区。`create_template` 只接受图片。上传的 PPTX 在 `services/files.py` 里只解析文字，`role` 固定为 `content`。
- 元素模型：`text` / `image` / `shape`（rect、ellipse、line）。矩形已经支持 `stroke`、`radius`、`opacity`。
- 命令行长度：在本机用 agent 的命令行工具执行时，单条命令超过约 8000 个字符会被截断（实测用 heredoc 写长文件被截断）。长文件用写文件的工具。

### 2.2 两份 PPT 的对比【已验证】
渲染图在 `e2e/out/kimi/`（`ours/`、`rsa/`、`template/` 三个目录，各有一张 `_sheet.png` 总览）。

| | 我们（deck `836b50e258ef4b68`） | Kimi |
|---|---|---|
| 内容页平均字数（去掉空白） | 79 | 287 |
| 每页形状数 | 2–10 | 9–28 |
| 正文字号 | 18–22.5 pt | 14–15 pt（标题 30 pt，小标题 20 pt，来源 11 pt） |
| 内容页形式 | image_text ×1、cards ×4、bullets ×2 | 流程、图标卡片、表格、时间线、链式流程加标签、左右对比、三阶段 |
| 来源 | 无 | NIST IR 8547、FIPS 203 / 204 / 205 |
| 演讲备注 | 每页都有 | 没有 |

Kimi 那份的做法：
- 全部是原生形状：`rect`、`roundRect`、文本框、1 个原生表格、少量自定义路径（图标和箭头）。字体只用微软雅黑，没有嵌入。
- 内容页共同的骨架：外框（距边 9 pt 的矩形描边）、左上角圆角标题框（宽度随标题长短变化）、右上角页码、底部一条结论或来源。
- 颜色：文字 `#263022`，标题 `#49600B`，橄榄绿 `#5E7A02` / `#8E9B03`，浅绿 `#B5C18A` / `#E9EEDF` / `#DCE3D2`，页面底色 `#F7F6F1`，强调色 `#B85C4B`、`#C3913C`。

### 2.3 "绿色小清新"模板的结构【已验证】
`kimi/绿色小清新通用PPT模板.pptx`：16:9，18 页，WPS 制作，来源和授权不明。
- 所有页面都用"空白"版式，内容直接画在页面上；母版和版式里没有装饰。主题色是 Office 默认值，真实颜色写在各个形状里。
- 封面、目录、4 张章节页的背景是图片填充。内容页是纯色或无填充背景，上面有：外框矩形（960×540 坐标下 `x=9 y=9 w=945 h=521`）、圆角标题框（`x=34 y=28 w=346 h=63`）、1–2 张植物图片、占位文字（"单击添加标题"、Lorem ipsum）、示例照片。
- 有组合（子元素的坐标在组合自己的坐标系里，用 python-pptx 直接读出来是 0）、自由曲线、1 个图示（SmartArt，python-pptx 的 `shape_type` 为 None）。
- 字体：微软雅黑、微软雅黑 Light、Calibri，都不是 OFL 协议。媒体共 6.3 MB（10 张 PNG、12 张 JPEG）。
- Kimi 从它里面只用了 2 张背景图（封面和目录共用一张，结束页用章节页那张）、1 张植物 PNG、配色、外框和标题框。

### 2.4 Figma 设计稿【已验证】
文件 `U1dsRl7tjsYfCFgwO6MfEK`，页面"v0.2 界面"。所有界面颜色绑定在变量集合 `ppt-agent`（模式"深色"）上，取值和 3.1 的表一致。

| 界面 | node id | v0.2 的变化 |
|---|---|---|
| 01 首页 | `3:2` | 深色；侧栏顶部有收起按钮 |
| 02 提问和大纲（长页面） | `4:22` | 完整侧栏；步骤里有搜索；大纲卡片有听众 / 目标 / 主线、每页要点、版式标签、参考来源 |
| 03 PPT 面板：编辑模式（侧栏可拖动调宽） | `5:72` | 完整侧栏、右边缘的拖动手柄和提示；选框是蓝色 |
| 04 PPT 面板：标注模式（侧栏已收起） | `5:369` | 收起后的图标条，带展开按钮 |
| 05 导出 | `5:656` | 深色 |
| 06 版本历史 | `5:972` | 深色 |
| 07 模板库 | `6:220` | "导入 PPTX"按钮、"导入的"筛选项、导入的模板卡片 |
| 08 模板工坊 | `6:397` | 深色 |
| 09 导入 PPTX 模板 | `19:258` | 新界面 |
| 10 新版式和页面部件 | `20:275` | 7 种新版式和页面部件的示意图 |

设计稿里的幻灯片是用色块画的示意，尺寸和文字以本文档为准。

## 3. 界面

### 3.1 全黑主题
`web/src/index.css` 的 `@theme` 改成下面的值，并新增 3 个变量：

| 变量 | 值 | 用途 |
|---|---|---|
| `--color-board` | `#000000` | 侧边栏底色，只给侧边栏用 |
| `--color-board-raised` | `#232323` | 侧边栏里的悬停和当前项 |
| `--color-on-board` | `#ededed` | 侧边栏文字 |
| `--color-on-board-muted` | `#8c8c8c` | 侧边栏次要文字 |
| `--color-screen` | `#0f0f0f` | 页面底色 |
| `--color-chalk` | `#181818` | 卡片、面板、顶栏 |
| `--color-paper` | `#222222` | 悬停、次级底色、代码底色 |
| `--color-ink` | `#f0f0f0` | 正文 |
| `--color-graphite` | `#a6a6a6` | 次要文字 |
| `--color-mist` | `#858585` | 提示文字 |
| `--color-line` | `#2c2c2c` | 边框、分隔线 |
| `--color-laser` | `#f0503f` | logo 红点、标注图钉、删除 |
| `--color-primary`（新） | `#f2f2f2` | 主按钮、选中的选项、打开的开关、当前缩略图的边框 |
| `--color-on-primary`（新） | `#000000` | 主按钮上的文字和图标 |
| `--color-select`（新） | `#4c8dff` | 画布选框和手柄、侧栏拖动手柄、模板的正文区域标记 |

要改的地方：
- `AppShell.tsx` 之外所有 `bg-board text-on-board` 改成 `bg-primary text-on-primary`；`hover:bg-board-raised` 改成 `hover:bg-primary/85`；`ring-board`、`border-board`、`focus-visible:ring-board/30` 改成对应的 `primary`。用 `rg -n "(bg|text|border|ring|outline)-board" web/src` 找全。
- `.markdown a` 的颜色改成 `var(--color-ink)`，保留下划线。
- `Canvas.tsx`：选框和手柄的 `#17332d` 改成 `var(--color-select)`，悬停描边同样；手柄保持白色填充。
- 四处绿色阴影改成 `rgba(0,0,0,0.5)` 或去掉，卡片靠 1 px 的 `border-line` 区分层次。滚动条颜色改成 `#3a3a3a`。
- `html` 加 `color-scheme: dark`，让原生滚动条和输入控件也是深色。
- 侧边栏右侧加 1 px 的 `border-line`（纯黑的侧栏和 `#0f0f0f` 的对话区需要一条线分开）。
- 幻灯片画布、缩略图、模板封面、放映页、导出用的离屏渲染（`snapshot.tsx`）不受主题影响，保持原来的颜色。

验收时用这条命令查绿色残留，应该没有结果：

```bash
rg -n "17332d|24483f|rgba\(23, ?51, ?45" web/src
```

### 3.2 侧边栏
- `AppShell` 不再按路由切换侧栏。新增一个状态 `{ collapsed: boolean, width: number }`：`collapsed` 为假时所有页面都渲染 `FullSidebar`，为真时渲染 `Rail`。任何情况下都不自动收起。
- 状态用 zustand 的 `persist`（`zustand/middleware`，不加新依赖）存进 `localStorage`，键名 `ppt-agent.sidebar`，默认 `{ collapsed: false, width: 240 }`。
- `FullSidebar`：顶部一行是 logo 和"收起侧栏"按钮（lucide 的 `PanelLeftClose`）；宽度用 `style={{ width }}`。
- `Rail`：logo 下面第一个按钮是"展开侧栏"（`PanelLeftOpen`），其余不变。
- 拖动手柄：侧栏右边缘 6 px 宽的命中区，`cursor-col-resize`；悬停和拖动时显示 2 px 的 `select` 色竖线；宽度限制在 200–480；双击恢复 240。拖动时给 `body` 加 `user-select: none`。写法参考 `Conversation.tsx` 里已有的 `startDrag`。
- 历史列表每一项加 `title={c.title}`。
- 对话页三栏的最小宽度：对话区 320，PPT 面板 420。窗口再窄时 PPT 面板继续变窄，画布按容器缩小，不出现横向滚动条。【已验证：`Canvas` 的 100% 就是"适应容器宽度"，容器变窄时画布跟着缩小（最小 240 px 宽），不需要改。】

### 3.3 对话标题
- 用户确认大纲时（`loop.py` 的 `outline_approval` 分支），如果当前标题还是自动生成的（等于"新对话"，或等于第一条用户消息首行的前 24 个字），把它改成 `outline["title"]`，截到 40 个字。用户手动改过名的不动。
- 前端每轮结束后已经会刷新对话列表（`store/chat.ts` 的 `refresh`），不用另加事件。

## 4. 大纲

### 4.1 数据
`backend/app/agent/tools_flow.py` 的 `OUTLINE` 和 `web/src/api/types.ts` 的 `Outline` 增加字段。全部可选，旧大纲照常显示。

```ts
Outline {
  title, audience?, page_count, template_id, image_mode,
  goal?: string,                // 听完要记住什么，一句话
  storyline?: string,           // 一句话主线
  sources?: { title: string, url?: string, site_name?: string }[],   // 出大纲时用到的来源
  sections: { title: string, slides: OutlineSlide[] }[]
}
OutlineSlide {
  title: string,                // 结论式标题
  layout?: LayoutName,          // 建议版式，取值见 6.1
  points?: string[],            // 内容页 3–5 条具体要点；封面、目录、章节页、结束页可以为空
  visual?: string               // 需要配图时写明配什么图
}
```
`propose_outline` 里做兜底：`layout` 不在版式列表里就删掉这个字段；`sources` 去重后最多保留 8 条。

### 4.2 规划流程和提示词
改 `backend/app/agent/prompts.py` 工作流程的第 3、4、5 步，要点：
- **先研究**：主题涉及事实、数据、专业知识或近期事件时，出大纲前先 `web_search` 2–4 次，必要时 `web_fetch` 1–2 篇，把用上的来源写进 `outline.sources`。用户上传了资料的，先 `read_file` 读到够写要点为止。内容完全来自用户资料或个人经历的可以不搜。搜索失败不阻塞，继续出大纲。
- **每页的要求**：
  - 标题写结论，格式是"主题：结论"或一句完整的判断。不用问句，不用"概述""背景""简介""总结"这类没有信息的标题（封面、目录、结束页除外）。
  - 内容页 3–5 条要点，每条包含事实、数字、例子或对比中的至少一样。不写"介绍……""说明……的重要性"这类空话。
  - 给出建议版式。相邻两页不用同一种内容版式；10 页以上至少用到 4 种内容版式。
- **整份的要求**：`audience`、`goal`、`storyline` 都要填。
- 第 5 步补一句：写页面时按大纲的建议版式来，内容确实不合适才换。

### 4.3 推理强度
- `config.py` 新增 `openai_reasoning_effort_plan: str = "medium"`。
- `loop.py` 发请求时按阶段选：`conv.stage` 是 `intake`、`clarify`、`outline`、`generating` 时用它；`ready`（生成后的修改）仍用 `openai_reasoning_effort`。
- `.env.example` 加 `OPENAI_REASONING_EFFORT_PLAN=medium`。

【待验证】实测同一个主题在 low 和 medium 下，出大纲和生成 10 页各自的用时和输出 token，写进 PROGRESS.md。如果 medium 下生成 10 页超过 5 分钟，记录下来并停下来问用户。

### 4.4 大纲卡片
`web/src/chat/OutlineCard.tsx`，样子见 Figma `4:22`：
- 标题下面一行显示听众、目标、主线，双击可改。
- 每页：编号、标题（可改）、版式标签；标题下面是要点列表（可改、可增删）。版式标签点开是一个下拉，列出内容版式的中文名。
- 封面、目录、章节页、结束页不显示要点输入，版式标签不可改。
- 列表下面是"参考来源"，有 `url` 的可以在新标签页打开。
- "加一页"插入 `{ title: '新的一页', layout: 'bullets', points: [] }`。
- 版式的中文名放在一个共享的映射里，`Thumbnails.tsx` 的新增页面菜单也用它。

## 5. Deck 数据格式的增量

在 v0.1 第 4 节的基础上增加，全部可选：

```ts
Element {
  type: 'text' | 'image' | 'shape' | 'icon',     // 新增 icon
  locked?: boolean,                               // 模板部件：网页里不能选中、拖动、删除
  role?: ... | 'decor' | 'page_number' | 'lead' | 'takeaway' | 'source'
        | 'step_title' | 'step_text' | 'label' | 'header' | 'cell' | 'stat_value',
  shape?: { ..., arrow?: 'end' },                 // 只对 kind = 'line' 有效：终点带箭头
  icon?:  { name: string, color: string }         // 图标名（见 6.7）和颜色
}
```
- `locked` 的元素在 `Canvas.tsx` 里不响应点击和悬停，点击落到下面的元素或空白处；标注模式的命中测试也跳过它们；`Delete` 键和拖动对它们无效。导出时和普通元素一样。
- 页码是 `role = 'page_number'` 的文本元素，内容是两位页码。增删、移动页面后要重新编号，两处都要做：
  - 后端 `services/deck_ops.py` 加 `renumber(deck)`，在 `write_slides`、`add_slide`、`delete_slide`、`move_slide` 之后调用。
  - 前端 `Thumbnails.tsx` 的增、删、复制、拖动之后做同样的事。
- 矩形描边：浏览器里 CSS 边框画在盒子内侧，PPTX 的线条压在边上。2 px 以内的差别可以接受，不用处理。

## 6. 版式库 v2

### 6.1 版式列表
`backend/app/schemas/content.py` 的 `LAYOUTS` 从 9 个变成 16 个，新增 `flow`、`timeline`、`table`、`compare`、`phases`、`icon_cards`、`stats`。

"内容版式"指这 10 个：`bullets`、`cards`、`image_text`、`flow`、`timeline`、`table`、`compare`、`phases`、`icon_cards`、`stats`。"相邻不重复""至少 4 种""内容太少"这些规则只对它们生效。

各版式的样子见 Figma `20:275`。

### 6.2 SlideContent 的新字段

```ts
SlideContent {
  ...v0.1 的字段,
  lead?: string,        // 导语：标题下面的一句话
  takeaway?: string,    // 结论条：这一页最想让人记住的一句话
  source?: string,      // 来源说明，例如"来源：NIST IR 8547"
  steps?:   { label?: string, title: string, text?: string, points?: string[], icon?: string }[],   // flow, timeline, phases
  items?:   { title: string, text: string, icon?: string }[],    // cards, icon_cards；toc 也可以用它给每个章节加一句说明
  columns?: { title: string, items: { title: string, text?: string }[] }[],   // compare，固定 2 栏
  table?:   { columns: string[], rows: string[][] },             // table，rows 不含表头
  stats?:   { value: string, label: string, text?: string }[]    // stats
}
```

| 版式 | 用到的字段 | 数量 | 字数上限（参考值） |
|---|---|---|---|
| `flow` | `steps[].title / text / icon` | 3–5 步 | title 10，text 40 |
| `timeline` | `steps[].label / title / text` | 3–5 个 | label 8，title 12，text 56 |
| `phases` | `steps[].label / title / points` | 2–4 栏 | label 12，title 14，每栏最多 4 条、每条 30 |
| `compare` | `columns[].title / items` | 2 栏，每栏 2–4 条 | 栏标题 16，条目 title 14、text 44 |
| `table` | `table.columns / rows` | 2–4 列，2–5 行 | 表头 8，首列 10，其他单元格 30 |
| `icon_cards` | `items[].title / text / icon` | 2–4 张 | title 14，text 80 |
| `stats` | `stats[].value / label / text` | 2–4 个 | value 8，label 14，text 36 |
| `bullets`（改） | `points` | 最多 6 条 | 每条 70 |
| `cards`（改） | `items` | 2–4 张 | title 14，text 80 |
| `image_text`（改） | `points` | 最多 5 条 | 每条 60 |
| 所有内容版式 | `title / lead / takeaway / source` | | title 28，lead 60，takeaway 60，source 80 |

### 6.3 校验
改 `content.py` 的 `validate()` 和 `tools_deck.py` 的 `write_slides`：
- **硬性问题**（退回重写）：版式名不对、缺必需字段、数量超出范围、表格某一行的列数和表头不一致、图片不存在。
- **字数上限改成软性**：超过上限 20% 以内不报错，由排版结果决定。放不下的页面会标 `overflow`，沿用现有的退回缩写流程。超过 20% 才算硬性问题。
- **新增"内容太少"**：内容版式的页面，标题之外的文字少于 90 字时，返回"这一页内容太少（N 字），补充具体的事实、数字或例子，或者改用 statement 版式"。
- `write_slides` 现在是"有一页不合格就整份不保存"。改成：有硬性问题才整份退回；只有"内容太少"时照常排版保存，在返回值里列出这些页，让模型用 `update_slide` 补，处理方式和 `overflow` 一样，每页最多提醒一次。

### 6.4 页面骨架
`backend/app/layout/layouts/base.py` 新增 `page_frame(ctx, c) -> Rect`。所有内容版式（包括原有的 bullets、cards、image_text）都先调用它，再在返回的正文区域里排自己的内容。
1. 标题：模板有 `slots.content.title` 时按插槽排（见 7.2），否则沿用 `ctx.title()`。
2. 导语 `lead`：标题下方 14 px，正文字体，颜色用 `muted`，最多 2 行，`role='lead'`。
3. 底部自下而上：来源 `source`（一行，`role='source'`）；结论条 `takeaway`（一个圆角矩形加一段文字，高度随文字，`role='takeaway'`）。
4. 页码：两位数字，`role='page_number'`。位置取 `slots.content.page_number`；没有就放在正文区域的右上角，和标题同一行。封面、章节页、结束页不放页码。
5. 返回的正文区域 = 标题和导语以下、结论条和来源以上，上下各留 20–24 px。

内容比正文区域矮时，用现有的 `place()` 做垂直分布。

### 6.5 各版式的画法
下面的尺寸是起点，以排版测试和截图效果为准，可以调。每个版式一个文件，放在 `backend/app/layout/layouts/`，并在 `engine.py` 的 `LAYOUT_MODULES` 里登记。

| 版式 | 画法（在正文区域内） |
|---|---|
| `flow` | n 个等宽的框排成一行，框之间留 56 px（5 步时 44 px）放箭头。框用卡片样式，框内自上而下是图标（44 px，可以没有）、小标题、说明，都居中，说明最多 3 行；所有框同高。箭头是带箭头的直线，用强调色，线宽 3 px。 |
| `timeline` | 一条横轴，n 个节点等距。节点是直径 56 px 的圆，里面是白色的两位序号。`label` 不为空时写在节点上方（例如"2019"）。节点下方是标题（用这个节点的强调色）和说明，居中，说明最多 4 行。 |
| `table` | 表头是一条色带，高 56 px。列宽按每列最长内容的字数加权（每列按 8–22 个字取值；实测首列再乘 0.8 会让 10 字的首列折成 3 行，已去掉）。单元格内边距左右 16、上下 12；行高取这一行最高的单元格。整张表用同一个字号，放不下就整体缩小。行与行之间一条 1.5 px 的细线。首列加粗。每个单元格是一个文本元素。 |
| `compare` | 两栏等宽，间距 40 px。每栏一张卡片，顶部是色带放栏标题（左栏用第 1 个强调色，右栏用第 2 个）。下面每条是"加粗的小标题"和"一行说明"两个文本元素。两栏同高。 |
| `phases` | n 栏等宽，间距 28 px。每栏一张卡片：大编号（01、02……，40 px，强调色）、一行"label｜title"（加粗）、带圆点的要点列表。各栏同高。 |
| `icon_cards` | 2 张或 3 张排成一行，4 张排成 2×2。每张卡片左边是图标（44 px，强调色轮流用），右边是小标题和说明。没有图标或图标名不认识时，用带序号的圆代替。 |
| `stats` | n 栏等宽，栏之间一条竖线。每栏居中放：大数字（强调色轮流用）、名称（加粗）、一句解释。 |

颜色统一从 `Ctx` 取，模板没有给 `components` 时按配色推导（见 7.1）：
- `ctx.accents`：强调色列表，默认是 `[编号色, palette.accent, palette.secondary]`，每个都用 `ensure_contrast` 保证对背景不低于 3:1。
- `ctx.band` / `ctx.band_text`：色带的底色和文字色。默认底色取第 1 个强调色，文字取白色或深色里对比度高的那个（不低于 4.5:1）。
- `ctx.card` / `ctx.card_stroke`：卡片的底色和描边。底色沿用现有算法，默认没有描边。
- `ctx.callout`：结论条的底色，默认 `blend(bg, primary, 0.14)`。

### 6.6 字号
把字号集中成一组常量放在 `base.py`，方便统一调。单位是画布像素，1 px = 0.75 pt。

| 用途 | 最大 | 最小 |
|---|---|---|
| 内容页标题 | 40 | 36（实测改：第 11 节要求标题 26–30 pt，28 px 只有 21 pt；单行放不下时直接用 36 排两行） |
| 导语 | 20 | 18 |
| 要点（bullets、image_text） | 21 | 17（实测改：24 px = 18 pt 超出第 11 节"正文 12–16 pt"） |
| 卡片、步骤、阶段的小标题 | 24 | 20 |
| 卡片、步骤、对比、阶段的正文 | 20 | 16 |
| 表头 | 20 | 17 |
| 表格单元格 | 19 | 16（实测改：15 px = 11.25 pt，低于 12 pt） |
| 结论条 | 19 | 16 |
| 来源、页码、图注 | 15 | 13 |
| 大数字（stats） | 96 | 56 |

封面、章节页、结束页、statement 的字号不变。原有的 bullets、cards、image_text 改用这张表，正文从 30 降到 21 / 20。

### 6.7 图标
- 图标集：Lucide（ISC 协议）。挑 60 个左右常用的，名字和中文关键词写进 `assets/icons/icons.json`，例如 `{ "name": "shield-alert", "zh": "风险 安全 警告" }`。范围覆盖：安全（key、lock、unlock、shield、shield-alert、alert-triangle、eye）、文档（file-text、file-check、book-open）、人和机构（user、users、building、landmark、graduation-cap）、技术（cpu、server、database、cloud、network、code、link、unlink）、时间（clock、calendar、timer）、数据（trending-up、trending-down、bar-chart、pie-chart、target）、动作（search、settings、wrench、rocket、lightbulb、flag、refresh-cw、check-circle、x-circle）、其他（globe、map-pin、package、truck、credit-card、coins、heart、leaf、sun、zap、message-circle、mail、star、layers）。
- 文件：每个图标一张 256×256 的白色透明底 PNG，放在 `assets/icons/`，连同 `LICENSE`（ISC 原文）一起提交。生成脚本 `scripts/build_icons.py`：从 `lucide-static`（npm 开发依赖）读 SVG，用 Playwright 渲染成 PNG。脚本只在更新图标集时运行。
- 着色：`backend/app/services/icons.py` 的 `tinted_icon(name, color) -> Path`，用 Pillow 把白色换成指定颜色，结果缓存在 `data/cache/icons/`。
- 浏览器：`GET /icons/{name}.png?color=RRGGBB` 返回着色后的 PNG，`SlideView` 用 `<img>` 显示。Vite 的代理列表加上 `/icons`。
- 导出：`pptx_export.py` 用同一个 `tinted_icon` 得到 PNG，按图片插入。这样网页和 PPT 里的像素完全一样。
- 不认识的图标名：排版时丢掉这个图标，不报错。

也可以换成别的实现，只要满足三点：网页和 PPTX 里显示一致、不引入 GPL 依赖、图标文件和协议一起进仓库。

### 6.8 渲染和导出
- `web/src/deck/SlideView.tsx`：支持 `icon` 元素；`line` 带 `arrow: 'end'` 时用 SVG `marker` 画箭头；`locked` 的元素加 `data-locked`。
- `backend/app/services/pptx_export.py`：`icon` 元素按图片插入；带箭头的线在连接线的 `a:ln` 里加 `<a:tailEnd type="triangle"/>`；`locked` 的形状命名为 `decor:<id>`。
- PDF 和图片导出走浏览器截图，图标是 `<img>`，不需要另外处理。【已验证：箭头直接画成 SVG 里的三角形多边形（不用 marker），尖端在终点，大小为线宽的 3 倍，和 PPTX 的 `tailEnd w=med len=med` 一致；PDF 和图片导出里箭头、图标都正常。】
- `routers/decks.py` 的 `PLACEHOLDER`（手动新增页面时的占位内容）和 `Thumbnails.tsx` 的版式菜单补上 7 个新版式。
- `Canvas.tsx` 标注弹层里的元素名称映射补上新的 `role`。

### 6.9 提示词
重写 `prompts.py` 里"写页面内容的规则"一节，要点：
- 列出 16 个版式和各自适合的内容：步骤或因果链用 `flow`；按时间发展用 `timeline`；多个对象按同样几个维度比较用 `table`；两种情况对照用 `compare`；计划和路线图用 `phases`；并列的几个方面用 `icon_cards` 或 `cards`；有明确数字用 `stats`。
- 标题写结论（同 4.2）。
- 内容页每页 200–300 字（评审第 2 轮从 150–300 提高），要具体：写事实、数字、例子、对比；lead / takeaway 各自最多用在一半的内容页。
- `lead`、`takeaway`、`source` 按需要用，不是每页都要。`source` 只能写大纲 `sources` 里有的，或用户资料里的；没有来源就不写，不编造。
- `icon` 从图标列表里选（把 `icons.json` 的名字和关键词拼进提示词）。
- 每页仍然要写 `notes`。
- 字数上限按 6.2 的表更新。

## 7. 模板 v2

### 7.1 格式
`template.json` 加 `version: 2`，新增 `decor`、`slots`、`components`，`backgrounds` 可以多两个键。没有 `version` 的旧模板按 v1 读，行为不变。坐标都是 1280×720 的画布像素。

```jsonc
{
  "version": 2,
  "id": "...", "name": "...", "source": "builtin | generated | from_image | imported",
  "style_brief": "...", "palette": { ... }, "fonts": { "title": "...", "body": "..." },
  "backgrounds": {                 // cover / section / content 必有；toc / end 可选
    "cover":   { "src": "cover.jpg", "color": "#F7F6F1", "safe_area": { ... }, "is_dark": false },
    "toc": { ... }, "section": { ... }, "content": { ... }, "end": { ... }
  },
  "decor": {                       // 每类页面固定带上的装饰，格式和 Deck 的 Element 一样，不用写 id
    "content": [
      { "type": "shape", "x": 12, "y": 12, "w": 1256, "h": 696, "shape": { "kind": "rect", "stroke": "#8E9B03", "stroke_width": 2 } },
      { "type": "image", "x": 1090, "y": 560, "w": 166, "h": 140, "image": { "src": "decor/plant-1.png", "fit": "contain" } }
    ]
  },
  "slots": {                       // 可选；没有时引擎按 safe_area 推算
    "content": {
      "title": { "x": 46, "y": 32, "w": 900, "h": 78, "align": "left", "color": "#49600B",
                 "box": { "fill": "#E9EEDF", "stroke": "#8E9B03", "stroke_width": 2, "radius": 14, "pad_x": 28, "hug": true } },
      "page_number": { "x": 1150, "y": 44, "w": 70, "h": 28, "align": "right" },
      "body": { "x": 70, "y": 140, "w": 1140, "h": 520 }
    }
  },
  "components": {                  // 可选；没有时按配色推导（见 6.5）
    "card":    { "fill": "#FFFFFF", "stroke": "#B5C18A", "stroke_width": 2, "radius": 24 },
    "band":    { "fill": "#5E7A02", "text": "#FFFFFF" },
    "callout": { "fill": "#DCE3D2", "radius": 14 },
    "accents": ["#5E7A02", "#B85C4B", "#C3913C"]
  },
  "font_map": { "微软雅黑": "Noto Sans SC" },   // 只有导入的模板有
  "origin_file": "绿色小清新通用PPT模板.pptx"    // 只有导入的模板有
}
```

### 7.2 排版引擎怎么用
改 `backend/app/layout/engine.py` 和 `base.py`：
- 背景：`toc` 用 `backgrounds.toc`，没有就用 `content`；`end` 用 `backgrounds.end`，没有就用 `cover`。
- 部件：排版一页时，先把 `decor[kind]` 的元素加进 `ctx.elements`（生成新的 id，`locked: true`，`role: 'decor'`）。图片的 `src` 换成 `/assets/templates/<id>/<src>`。【已验证：`resolve_src` 本来就把模板 id 之后的整段路径拼到模板目录下（并检查不越界），子目录可以直接用。】
- 标题插槽：
  - 有 `box` 时先画标题框（圆角矩形），再把标题放进去，垂直居中。
  - `hug: true` 时框的宽度 = 文字宽度 + 2 × `pad_x`，最小 240，最大为插槽的宽度。
  - 标题先按单行排，放不下就缩字号到下限；还放不下就排成两行，并把框加高。
- 正文区域：有 `slots.content.body` 就用它，否则用现有的 `area_for()`。
- `components` 里给了值的，覆盖 6.5 里推导出来的颜色和圆角。
- `services/templates.py` 的 `info()` 把 `decor`、`slots`、`components` 一起返回，前端的 `TemplateInfo` 类型同步加上。

### 7.3 内置模板
`plain`（写在 `templates.py` 里）、`deep-blue-tech`、`mist-paper`、`morandi-watercolor` 补成 v2：
- 加 `components`（卡片、色带、结论条、强调色），按各自的配色手写，注意深色模板上的对比度。
- 加 `slots.content.page_number`。
- `plain` 加一个部件：标题左侧 6 px 宽的竖条，用主色。
- 不加新的背景图，不调用图像模型。

`template_gen.py` 生成的新模板直接写成 v2（内容和现在一样，多一个 `version`）。

## 8. PPTX 导入

### 8.1 流程
新文件 `backend/app/services/template_import.py`（第 1–2 步）和 `template_build.py`（第 3–5 步、入口 `import_pptx`），渲染在 `pptx_render.py`；分五步，每一步都是可以单独测试的函数。

**第 1 步，检查**：只接受 `.pptx`；不超过 50 MB；解压后不超过 300 MB；不超过 60 页。`.ppt` 和 `.pptm` 拒绝，并提示另存为 `.pptx`。

**第 2 步，提取** `extract(path) -> dict`，只用 python-pptx 和 lxml，不联网：
- 页面尺寸换算到 1280×720。
- 每页的背景：图片填充就取出图片；纯色就记颜色；无填充就沿用版式或母版的背景，都没有就是白色。
- 每页的形状，组合要展开，子元素按组合的 `a:chOff` / `a:chExt` 换算到页面坐标。每个形状记录：
  - 类型：picture / rect / roundRect / ellipse / line / textbox / freeform / graphic（图示、图表等读不了的）。
  - 位置和大小、填充色、线条颜色和线宽、圆角。
  - 文字：前 40 个字、字号、颜色、字体。
  - 图片：sha1、像素尺寸、有没有透明通道、占页面面积的比例。
  - 是不是占位符。
- 版式和母版上的非占位形状也算进每一页，并标明来源。
- 形状用主题色（`schemeClr`）时，从主题 XML 里查出实际颜色。
- 程序先给形状打标签，供下一步参考：
  - `recurring`：同一位置（±8 px）、同一类型的形状出现在 40% 以上的页面上。
  - `placeholder_text`：文字匹配"单击""点击""Click""Lorem""ipsum""Vestibulum""ADD YOUR""TEXT1"这类占位词。
  - `photo`：没有透明通道、面积占页面 8% 以上的图片。
  - `edge_art`：有透明通道、贴着页面边缘或角落的图片。

**第 3 步，缩略图** `render(path) -> list[png]`：
- Windows 上能用 COM 时，用现有的做法渲染每一页（把 `experiments/01-template-gen/render_pptx.py` 的逻辑挪进 `services/pptx_render.py`）。
- 其他情况画"结构预览"：用 Pillow 按提取结果画出背景图、矩形、图片和文字的位置。测试和 Linux 走这条路。

**第 4 步，识别** `classify(structure, thumbnails) -> dict`：一次文本模型调用（`structured`），输入是一张缩略图总览（最多 24 页）和精简后的结构 JSON，输出：

```jsonc
{
  "name": "绿色小清新", "style_brief": "……",
  "pages": { "cover": 1, "toc": 2, "section": 3, "content": 4, "end": 3 },   // 页码；没有就是 null；end 可以借用章节页
  "palette": { "bg": "...", "primary": "...", "secondary": "...", "accent": "...", "text": "...", "text_muted": "..." },
  "content": {
    "title_box_shape_id": 12,        // 标题框，没有就是 null
    "title_text_shape_id": 13,
    "decor_shape_ids": [3, 7],       // 保留成部件的形状：外框、装饰图
    "drop_shape_ids": [5, 8, 9]      // 占位文字、示例照片
  },
  "notes": "取不出来的东西，一两句话"
}
```

角上的装饰图优先选能完整放下的小图：四条边都透明的剪影（整株小盆栽这类），可以来自模板的任意一页；没有才退回模型选的图。按图片本身的比例缩到高度不超过页面的 25%，钉到离它最近的角上、外框线以内；正文区域不为它让出一整列（评审第 1、2 轮修改）。装饰图的实际位置写进 `slots.content.avoid`，排版时先按整页宽度排，碰到才依次试：结论条和来源留在底部、只把一端缩到装饰图旁边 → 正文结束在装饰图上方（结论条和来源不动）→ 让出装饰图那一侧。

同一个文件（按内容 SHA-256）再导入时直接复用原来的模板，不渲染、不调用模型；`template.json` 记 `origin_sha256` 和 `import_version`，组装方式变了就加 `import_version`，旧版本的导入不复用。接口和工具支持 `force` 强制重新导入（界面上的"重新识别"）。

模型调用失败或被关掉时（测试里），用规则兜底：
- 封面是第 1 页。
- 目录是文字里有"目录"或"CONTENTS"的页。
- 内容页是 `recurring` 形状最多的那一类页面里的第一页。
- 章节页是背景为图片、文字少、同样结构出现 2 次以上的页。
- 配色按颜色出现的次数统计。

**第 5 步，组装** `build(structure, decision, out_dir) -> dict`：
- **封面、目录、章节页、结束页**：背景做成一张图。
  - 有 COM 时：复制一份文件，把这一页上的文字、占位符、示例照片删掉，再渲染成图片。这样自由曲线、组合、图示都留在背景图里。
  - 没有 COM 时：只用页面本身的背景图片；没有背景图片就用纯色，并在导入结果里说明"装饰没有取出来"。
  - 安全区用 `template_gen.safe_area` 计算。
- **内容页**：
  - 背景是纯色或图片，处理同上。
  - 外框、装饰图这类简单形状（矩形、圆角矩形、线、图片）转成 `decor.content` 里的原生元素。
  - 标题框转成 `slots.content.title.box`。
  - 自由曲线、组合、图示这类复杂形状：有 COM 时并进内容页的背景图，没有就丢弃并说明。
  - 示例照片和占位文字全部丢弃。
  - 装饰图片存到模板目录的 `decor/` 下，PNG 保留透明，单张压到 600 KB 以内，每类页面最多 6 张。
  - 正文区域 = 标题框以下、外框以内，再减去贴边装饰图占的地方；用 `safe_area` 对内容页背景核对一次。
- **配色**：用识别结果，再用 `ensure_contrast` 保证文字对背景不低于 4.5:1。
- **字体**：按映射表换成库里的字体，把"原字体 → 换成"记进 `font_map`。
  - 微软雅黑、黑体、等线、Arial、Calibri、PingFang、Helvetica → Noto Sans SC。
  - 宋体、Times、Georgia → Noto Serif SC。
  - 楷体 → LXGW WenKai。
  - 其余 → Noto Sans SC。
- `source` 写 `imported`，`origin_file` 写文件名。写入 `data/templates/<id>/`，登记到 `templates` 表。

`template_gen.py` 的 `sample_slides()` 扩成 6 张：封面、目录、章节页、`flow`、`icon_cards`、`table`。

### 8.2 接口、工具、界面
- **接口** `POST /api/templates/import`：可以直接上传文件（multipart），也可以传 `{ "file_id": ... }` 用对话里已上传的文件。返回 SSE，进度事件依次是"读取文件""识别页面类型""提取部件""生成预览"，最后是 `done { template, samples, report }`。写法照 `/api/templates/generate`。
  - `report`：`{ pages, font_map, kept, dropped, renderer: "com" | "structural" }`，界面用它显示"来自第 N 页"和取不出来的东西。
- **Agent 工具** `import_template(file_id, name?)`，放在 `tools_template.py`：调同一个服务，设置 `conv.template_id`，发 `template_created` 事件。
- **识别模板文件**：`services/files.py` 解析 PPTX 后，如果 40% 以上的文本框是占位文字，把 `role` 设成 `template_ref`，摘要写成"这是一个 PPT 模板文件，共 N 页，文字大多是占位符"。`context.py` 的 `file_lines` 给文档也输出判断出的用途。
- **提示词**第 7 步改成两种情况：
  - 用户上传 PPTX 并说用它当模板，或者文件的用途是 `template_ref`：调用 `import_template`，导入后直接进入规划。
  - 用户上传的是模板截图：调用 `create_template`，和现在一样。
- **前端**：
  - `Templates.tsx` 加"导入 PPTX"按钮和"导入的"筛选项，`SOURCE` 映射加 `imported: '导入的'`。说明文字改成 Figma `6:220` 上的那句。
  - 新页面 `web/src/pages/TemplateImport.tsx`，路由 `/templates/import`，样子见 Figma `19:258`：选文件或拖入、进度、结果（5 类页面的缩略图和"来自第 N 页"、正文区域用蓝色虚线框标出、配色、字体替换说明、样例页）、改名、保存。取消时删除刚导入的模板。

### 8.3 写进界面和 README 的限制
- 只取风格，不复刻模板里每一页的图示。
- 模板里的字体会换成开源字体。
- 没有 Office 的机器上（Linux），装饰可能取不全。
- 导入的模板只存在本机，不进仓库。

## 9. 配置

`.env.example` 新增：

```
# 规划大纲和生成整份 PPT 时的推理强度（low | medium | high）
OPENAI_REASONING_EFFORT_PLAN=medium
```

## 10. 任务列表

每个阶段的任务都通过后，在本地提交一次，再进入下一个阶段。

### Phase 1 界面和大纲

| 任务 | 内容 | 验收 |
|---|---|---|
| U1 全黑主题 | 3.1 | 3.1 末尾的搜索命令没有结果；首页、提问卡、大纲卡、编辑、标注、导出弹层、版本历史、模板库、模板工坊各一张截图；正文对背景不低于 4.5:1，提示文字不低于 3:1；`npx tsc -b` 和 `npm run build` 通过 |
| U2 侧边栏 | 3.2 | 对话页显示完整侧栏；收起、展开、拖宽（200–480）、双击复位都能用；刷新后保持；窗口宽 1280 时三栏都能用，没有横向滚动条。写成 `e2e/ui_steps.py` 里的一个步骤 |
| U3 对话标题 | 3.3 | 单元测试：自动标题在确认大纲后变成大纲标题；手动改过名的不变 |
| O1 大纲数据和提示词 | 4.1、4.2 | 单元测试：schema 接受新字段，`layout` 不合法时被删掉。真实调用一次（RSA 主题）：有搜索步骤，`sources` 不少于 2 条，内容页每页 3–5 条要点，没有问句标题，10 页里内容版式不少于 4 种 |
| O2 大纲卡片 | 4.4 | 浏览器里能看到并修改听众、目标、主线、每页要点和版式；改完确认后，后端收到的大纲带着这些修改；旧对话里的旧大纲照常显示 |
| O3 推理强度 | 4.3 | 单元测试：按阶段选对强度。实测用时和 token 写进 PROGRESS.md |

### Phase 2 版式和密度

| 任务 | 内容 | 验收 |
|---|---|---|
| L1 元素模型 | 第 5 节 | 类型定义和 schema 更新；`locked` 的元素在画布上点不中、删不掉；增删移动页面后页码正确（前后端各一个测试） |
| L2 页面骨架 | 6.4、6.6 | 原有的 bullets、cards、image_text 改用 `page_frame`；有无 lead / takeaway / source 的各种组合都不重叠、不出界 |
| L3 七种新版式 | 6.2、6.5 | 每种版式在最少、最多两种内容量下都不溢出，元素都在画布内，字号在 6.6 的范围里。`scripts/seed_sample_deck.py` 扩成 16 种版式，四套内置模板各出一份截图 |
| L4 校验 | 6.3 | 单元测试：硬性问题退回；软性超长靠排版判断；内容太少的页面被列出来且只提醒一次 |
| L5 图标 | 6.7 | 图标文件和协议进仓库；网页和导出的 PPTX 里图标一致；不认识的图标名不报错 |
| L6 渲染和导出 | 6.8 | 16 种版式的样例 deck 导出后：所有 XML 合法、WPS 能打开、每个文本框能改字；`experiments/03-layout/v3.py` 复测，网页和 WPS 的文字位置最大偏差不超过 6 px；PDF 和图片导出正常 |
| L7 提示词 | 6.9 | 真实生成一份 10 页（RSA 主题，内置模板）：内容页平均字数不少于 200，内容版式不少于 5 种，没有溢出，没有编造的来源 |

### Phase 3 模板

| 任务 | 内容 | 验收 |
|---|---|---|
| T1 模板 v2 和引擎 | 7.1、7.2 | v1 模板照常工作（现有测试全过）；v2 模板的部件、标题框（含 hug）、页码、组件颜色生效；部件元素带 `locked` |
| T2 内置模板补齐 | 7.3 | 四套内置模板各截 6 张样例页，目视检查；深色模板上色带和卡片的对比度达标 |
| T3 提取 | 8.1 第 1–2 步 | 测试用程序生成的 PPTX（带图片背景、外框、标题框、组合、占位文字）：背景、形状、组合内坐标、标签都对；超限文件被拒绝 |
| T4 识别和组装 | 8.1 第 3–5 步 | 离线测试（模型关掉，走规则）：生成的 `template.json` 有封面背景、外框部件、标题插槽、合理的配色和字体映射。真实调用一次：导入 `kimi/绿色小清新通用PPT模板.pptx`，封面、目录、章节页、内容页都识别对，外框、标题框、植物图取到 |
| T5 接口、工具、界面 | 8.2 | 模板库里导入成功并能用它生成；对话里上传这个 PPTX 并说"用我给的模板"，agent 调用了 `import_template`；取消导入会删除模板；导入的模板不在 `assets/` 下 |

### Phase 4 收尾

| 任务 | 内容 | 验收 |
|---|---|---|
| C1 对照 Kimi | 第 11 节 | 全部达标，对比图存到 `e2e/out/v02/` |
| C2 回归 | | 后端测试全部通过；`e2e/ui_flow.py` 的三种配图模式各跑一遍；旧对话能打开、编辑、导出；`scripts/relayout_deck.py` 能把旧 deck 重排成新版本 |
| C3 文档 | | README（新功能、限制）、AGENTS.md（主题变量、模板 v2、图标的约定）、PROGRESS.md 的 v0.2 一节如实填完；AGENTS.md 和 README 指向 `docs/` 下的 v0.2 文档 |

## 11. 对照 Kimi 的验收

1. 在模板库导入 `kimi/绿色小清新通用PPT模板.pptx`。
2. 新建对话，上传同一个文件，输入：`用我给的ppt模板做一份10页左右的ppt，主题为：如果rsa被ai攻破以后有什么影响`。配图方式选"不配图"（Kimi 那份也没有配图）。
3. 导出 PPTX，和 `kimi/如果RSA被AI攻破以后有什么影响.pptx` 用同一个脚本统计和渲染。脚本放在 `e2e/compare_kimi.py`：读两个 PPTX，输出每页的字数、形状数、字号范围，并各渲染一张总览图。

达标线：

| 项 | 标准 |
|---|---|
| 内容页平均字数 | 不少于 200（Kimi 287，v0.1 是 79） |
| 内容版式种类 | 不少于 5 种 |
| 来源 | 至少 2 页标了来源，且都能在搜索记录里找到 |
| 字号 | 正文 12–16 pt，标题 26–30 pt |
| 溢出 | 没有 `overflow` 的页面，渲染图上没有文字压线或出框 |
| 模板还原 | 内容页有外框、标题框和植物图；封面用模板的封面背景；配色是模板的橄榄绿系 |
| 可编辑 | PPTX 在 WPS 里能打开，每段文字都能改；表格的每一格是文本框 |
| 备注 | 每页都有演讲备注 |

PowerPoint 里的打开和改字，本机验证不了（只有 WPS），在 PROGRESS.md 里写"没验证"，留给用户。

## 12. 测试清单

- `tests/test_layout.py`：每种新版式的最少和最多内容；骨架的各种组合；字号范围；页码。
- `tests/test_export.py`：16 种版式导出后 XML 合法；箭头有 `tailEnd`；图标是图片；`locked` 元素的命名。
- `tests/test_templates.py`：v1 兼容；v2 的部件、插槽、组件。
- `tests/test_template_import.py`（新）：提取、规则识别、组装、大小限制。夹具用 python-pptx 现场生成。
- `tests/test_agent.py`：大纲 schema；提示词里的关键规则；标题改名；推理强度的选择；`write_slides` 的软硬校验。
- `tests/test_files.py`：模板 PPTX 被标成 `template_ref`。
- `tests/test_live.py`（真实调用，手动跑）：带搜索的大纲；模板导入的识别。
- 前端：`npx tsc -b`、`npm run build`。
- 端到端：`e2e/ui_steps.py` 加侧栏、大纲卡片、模板导入三个步骤。

## 13. 备注

- **输出变长**：每页 150–300 字加备注，10 页的 `write_slides` 参数大约 5000–7000 字。检查 OpenAI 客户端的输出上限和流式超时够不够。
- **旧 deck**：不会自动变成新排版；`scripts/relayout_deck.py` 可以重排成一个新版本，要确认它对新骨架也能用。
- **表格**：v0.2 用文本框和线条拼，不做 PPT 原生表格。
- **图标**：导出后是图片。
- **浅色主题**：不做。变量已经集中，以后要加可以用 `[data-theme]` 覆盖。
- **Linux**：模板导入在没有 Office 的机器上走"结构预览"，装饰可能取不全。
- **设计稿和文档不一致时**：以这份文档为准，并在 PROGRESS.md 里记一笔。

## 14. 验收后追加的改动

v0.2 评审通过后追加的四项，对应需求清单的第 7–10 条。实测记录在 `PROGRESS.md` 末尾的三节"v0.2 之后"。这里只记后来的人需要知道的事实。

### 14.1 搜索调用记录（提交 `2f17263`）
- `backend/app/services/deepseek.py` 的 `_record()` 在每次搜索、读网页后往 `data/search_calls.jsonl` 写一行，同时打一行日志。写失败不影响调用。
- `scripts/search_usage.py` 按对话、按天或按工具汇总。
- 测试一律写临时目录（`tests/conftest.py`），不能往真实的 `data/` 写记录。

### 14.2 看图片和 PDF，PDF 当模板参考（提交 `0269f5e`）
- 新文件 `backend/app/services/file_parts.py`：把图片和 PDF 页面交给模型看。一次最多 100 页、30 MB。
- `read_file` 对图片返回图片本身；对 PDF 默认返回文字，带 `pages` 时返回页面原样。看过的页面只在当前这一轮保留，之后的轮次里只留一句"之前看过第几页"。
- `create_template` 接受 PDF，`pages` 最多取 4 页，用 `pypdfium2` 渲染成图片当参考。
- 没有文字层的 PDF 在 `services/files.py` 里不再判为解析失败。
- 新依赖 `pypdfium2>=5.15,<6`（Apache-2.0 / BSD-3-Clause）。仍然不用 PyMuPDF（AGPL）。

### 14.3 新闻找图（提交 `5fda5c5`）
这一节取代 v0.1 任务文档 9.4 里不一致的地方。
- `backend/app/services/news_images.py`：`TIME_BUDGET = 60` 秒，`WORKERS = 8`，单个网页超时 5 秒；到时间就用已经拿到的候选图。
- 默认只搜国内站点（新闻站和设计类站点的域名表都在这个文件里），用户明确要国外来源才放开。
- 搜索词由工具改写成两三个简短的中文词，不用 agent 传进来的长串。
- `tools_images.py`：一份 PPT 只找一次，第二次调用直接返回上一次的结果。
- 设计类主题允许选总平面、剖面、效果图。
- `OutlineCard.tsx`：选"从相关新闻里找图"时显示用时提示。

### 14.4 保存提示（提交 `5fda5c5`）
- `web/src/deck/DeckPanel.tsx` 和 `web/src/store/deck.ts`：顶栏的保存状态、失败时的原因和"重试"、离开页面前的确认。
