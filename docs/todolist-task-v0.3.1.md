# ppt-agent v0.3.1 实现任务文档

这份文档给负责实现的模型看。需求清单在 `todolist-v0.3.1.md`，两份冲突时以需求清单为准。v0.1、v0.2 的方案在 `todolist-task-v0.1.md`、`todolist-task-v0.2.md`，这里只写改动；没提到的地方保持原来的做法。文档都在 `docs/` 下。

- 进度写进 `PROGRESS.md`，在文件末尾新开"v0.3.1 进度"一节，格式和 v0.2 一样（状态只有通过 / 不通过 / 没验证）。
- 标【已验证】的内容是评审时读代码或实测过的；标【待验证】的以你的实测为准。实测和文档不一致时先改这份文档，再往下做，并记进 PROGRESS.md。
- 做完后由评审方复查，所以每个任务都要留下能复查的东西：测试、脚本、截图或数据。

用词（全文统一）：

| 词 | 意思 |
|---|---|
| 生成方式 | 一份 PPT 怎么生成，二选一。代码里叫 `gen_mode` |
| 模板方式 | 现在的方式：选一套模板，`layout_slide()` 按 16 种版式排出元素。`gen_mode = "template"`，缺省值 |
| HTML 方式 | 这一版新增的方式：不用模板，模型定风格并逐页写 HTML，系统转成元素。`gen_mode = "html"`。界面上叫"HTML 自由设计" |
| 风格 | HTML 方式下整份 PPT 的配色、字体和卡片样式 |
| 风格调用 | 生成风格的那一次模型调用 |
| 设计调用 | 让模型为一页写 HTML 的那一次模型调用。两种调用都不经过 agent 循环 |
| 整页设计的页面 | 封面、目录、章节页、结束页、一句结论页：整个画布交给模型 |
| 系统元素 | 内容页上仍由系统放的元素：标题左侧的色条、标题、页码、导语、结论条、来源 |
| 正文区域 | 交给模型设计的矩形。内容页是 `page_frame()` 返回的 body，整页设计的页面是整个画布 |
| 兜底页 | 排版引擎用这份 PPT 的风格排出来的页面，设计失败时用它 |
| 混排 | 一个文本框里各段样式不同，或一段里有局部加粗、换色 |

## 1. 目标、范围和规则

**目标**：首页可以在"模板"和"HTML 自由设计"之间二选一，并有首次访问的引导和帮助说明。选 HTML 自由设计时不用模板：模型定一套风格，再逐页设计，成品仍然是原生的文本框、形状、图标、图片，网页和 PPTX 里都能改；设计失败的页面自动用兜底页。模板方式仍是默认，行为不变。**HTML 方式导出的 PPTX 必须能编辑，这是硬性要求（6.5）**。验收标准在第 13 节。

**六个阶段**（按这个顺序做，前一个阶段的验收通过后再做下一个）：
0. 试验：把 2.2 的小试验做完整，决定这条路能不能走。
1. 混排文字：数据、量字、网页、PPTX、编辑器。
2. HTML 的转换、修正和检查（纯函数，离线可测）。
3. 风格调用、设计调用、生成和修改工具、提示词。
4. 界面：首页的选择、引导和帮助、大纲卡片、进度。
5. 收尾：验收、回归、文档。

**规则**（v0.1、v0.2 的规则全部有效，另加几条）：
1. Apache 2.0，不引入 GPL / AGPL 的代码或依赖。这一版预计不需要新的依赖：解析 HTML 用已有的 `lxml`。产品代码不能依赖浏览器或 Playwright（它们只用在 `experiments/` 和 `e2e/`）。确实要加依赖时先停下来说明。
2. 密钥只从 `.env` 读，不写进代码、日志、文档、回复。OpenAI 走 `OPENAI_PROXY_URL`，其余请求 `trust_env=False` 直连。
3. 这一版只用 GPT（`openai_client`）。不要为 DeepSeek 做适配，那是 v0.5 的事。
4. 图像模型：这一版不需要画图。开发和测试最多调用 5 次，只用 low / medium，记进 `data/image_calls.jsonl` 和 PROGRESS.md。需要图片的测试用上传的图片或 `seed_sample_deck.py` 的占位图。
5. 在本地 `main` 分支上开发，每个阶段做完提交一次。不要 push，不要改 git 配置。
6. Deck JSON 仍是权威数据。HTML 只是模型交稿的格式，不存进 Deck JSON，也不存进数据库的其他地方（日志里可以存，见 9.7）。
7. 网页渲染和 PPTX 导出的文字规则必须同步修改，并用 `experiments/03-layout/v3.py` 复测。
8. 旧数据不迁移：数据库里已有的 Deck、大纲、模板必须还能打开、编辑、导出。新增字段一律可选。数据库只加一列（`conversations.gen_mode`，可空），做法见 10.1；除此之外不改表。
9. 模板方式的结果不能变：没有混排字段的文本，网页和 PPTX 的输出和改动前一样；`layout_slide()` 对同样的输入给出同样的元素；`gen_mode` 缺省或是 `template` 时，生成和修改的流程和改动前一样。
10. 两种方式互斥：一份 Deck 要么是模板方式，要么是 HTML 方式。模板方式的 Deck 里不能有模型设计的页面。
11. `kimi/` 只读、不进仓库；`e2e/` 只在本机用、不进仓库；`data/` 不进仓库。测试夹具不能来自 `data/app.db`，用 `backend/app/layout/samples.py` 的 `sample_contents()`。引导里的示例图不能用 `kimi/` 的文件和导入的第三方模板。
12. 不要停掉不是你启动的进程。8000 端口被占用时，先问用户能不能停；不能停就用别的端口另起一套（`DATA_DIR` 指到单独的目录，vite 代理的端口相应改，这些临时改动不提交）。
13. 没跑过的不要写通过。遇到阻塞（密钥失效、余额不足、第 0 阶段不达标、某项验证走不通且没有替代方案）就停下来说明。
14. 工作区里这些未跟踪的文件不是这次任务的内容，不要改、不要提交：`run-b.cmd`、`run-continue-b.cmd`、`docs/todolist-v0.5.md`。
15. HTML 方式导出的 PPTX 必须能编辑（6.5）。任何时候都不允许把整页、正文区域或一组元素渲染成图片放进 PPTX，也不允许为了保住某种效果这样做。做不到时宁可丢掉这个效果，或者用兜底页。

开工前先提交评审方的文件（单独一个提交）：`docs/todolist-v0.3.1.md`、`docs/todolist-task-v0.3.1.md`、`experiments/07-free-layout/probe.py`。

## 2. 已验证的事实

### 2.1 现状【已验证】

仓库和环境：
- 本地 `main` 最新提交 `8be7c5c`，没有 push 过 v0.3 预研的提交。
- 写这份文档时 8000 端口有一个后端在运行，不是评审方启动的（见规则 12）。
- 在本机用 agent 的命令行工具执行时，单条命令超过约 8000 个字符会被截断（这次写 `probe.py` 时又碰到了）。长文件用写文件的工具。
- `lxml`（≥5）已经是后端依赖。本机装了 Playwright（`e2e/` 和 `experiments/` 在用），不是产品依赖。
- 前端没有单元测试框架，验证靠 `npx tsc -b`、`npm run build` 和 `e2e/` 的浏览器脚本。
- 数据库没有迁移机制：`db.init_db()` 只调用 `create_all`，给已有的表加列不会自动生效。

入口和对话：
- `web/src/pages/Home.tsx`：输入框下面一行是"上传文件"、"模板：自动选择"的下拉框、"开始"按钮。点开始时把 `template_id` 放进跳转的 `state.initial`；`Conversation.tsx` 把 `initial` 原样当作第一条消息的请求体发出去。
- 下方"从模板开始"点模板会设置 `templateId`；`Templates.tsx` 的"用这个模板做 PPT"带着 `state.templateId` 跳回首页。
- 后端 `loop._save_user()`：请求体里有 `template_id` 就存进 `conv.template_id`；用户确认大纲时，把整个大纲 JSON 存进 `conv.outline_json`，并从里面取 `template_id`、`image_mode`。
- `store.conv_dict()` 把对话的字段返回给前端。
- 弹出层有现成的 `Dialog`、`Popover`、`DropdownMenu`（`web/src/components/ui/overlay.tsx`），新的弹出层必须用它们。
- 存在浏览器里的界面状态用 zustand 的 `persist`：`store/ui.ts`（键 `ppt-agent.ui`）、`store/sidebar.ts`。

生成流程：
- `backend/app/agent/tools_deck.py` 的 `write_slides`：先 `validate()`，再逐页 `layout_slide()` 并发出 `slide_ready` 事件，最后 `create_deck()` 或 `commit()`，结果里带 `overflow`、`too_little`。
- 工具在工作线程里执行（`loop._run_tool`）。`ctx.emit(event, data)` 会把任何事件名原样转成 SSE；`ctx.cancelled()` 表示用户点了停止。工作线程以外的线程不能用 `ctx.db`。
- `backend/app/layout/engine.py` 的 `layout_slide()`：`make_ctx()` 算出颜色和字体，版式模块调用 `page_frame()` 放标题、页码、导语、结论条、来源，并返回正文区域；之后还有一段避开模板角落装饰的重排逻辑。
- `make_ctx()` 在模板没有 `components` 时，会从配色里推出卡片色、色带色、强调色；底色暗时自动换成浅色文字。
- 内置的"纯色简约"模板（`services/templates.py` 的 `PLAIN`，id 是 `plain`）没有背景图：白底，内容页标题左侧有一条 6 像素的色条，有页码插槽，`components` 里的颜色是写死的蓝色系。
- 用 Deck 的 `template_id` 取模板的地方有三处：`tools_deck.template_of()`、`routers/decks.py` 的手动加页、`scripts/relayout_deck.py`。
- 文本模型默认 `gpt-6.2-sol`。`services/openai_client.py` 的 `get_client()` 是带缓存的客户端（超时 300 秒、重试 5 次），已有一次性调用的 `structured()`（结构化输出）和 `plain()`。
- `backend/app/layout/samples.py` 的 `sample_contents()` 有 16 种版式的样例内容。

文字和元素：
- 元素有 `text`、`image`、`shape`（rect / ellipse / line，line 可以带 `arrow: 'end'`）、`icon` 四种。
- `Paragraph` 只有 `{text, bullet?}`，样式都在文本框级的 `TextStyle` 上。
- 文字规则有三处实现，必须一起改：`web/src/deck/SlideView.tsx`（加 `index.css` 的 `.slide-text`）、`backend/app/services/pptx_export.py` 的 `_add_text()`、`experiments/03-layout/v3.py` 里自带的一份 HTML 渲染。
- 量字在 `backend/app/layout/measure.py`：`wrap()` 按 96% 的宽度折行，一次只能量一种字体和粗细。
- 画布上改字在 `web/src/deck/Canvas.tsx` 的 `TextEditor`：读回的是字符串数组，写回时所有段落用同一个 `bullet`。
- `patch_elements` 的 `set_text` 同样把段落重建成统一的样式；`set_style` 改的是文本框级的字段。
- `pptx_export.deck_fonts()` 只按文本框级的字体和粗细收集要嵌入的字体。
- 页码是 `role = page_number` 的文本元素，增删移页后靠这个 `role` 重新编号。
- 字体库有 7 种字体（9 个字体文件），只有思源黑体（`Noto Sans SC`）和思源宋体（`Noto Serif SC`）有粗体文件。
- 图标 73 个，没有箭头图标，所以箭头要用 line 元素。

前端的其他事实：
- `web/src/store/chat.ts` 处理 `tool_start`、`tool_end`、`slide_ready`、`deck_updated`，不认识的事件会被忽略。
- `pushSlide()` 把页面放到 `slides[index]`，再用 `filter(Boolean)` 压紧。页面不按顺序到达时，前面的空位会被后面的页面顶上，所以 `slide_ready` 必须按页码顺序发。
- 生成过程中画布是锁定的（`DeckPanel.tsx`：`locked = readonly || streaming || !!preview`）。
- `web/src/chat/OutlineCard.tsx` 里"页数""模板""配图"各占一行，大纲确认后不可改。

### 2.2 小试验【已验证】

脚本是 `experiments/07-free-layout/probe.py`（评审方写的草稿），做了这些事：
1. 从本机 `data/app.db`（只读）取两份已有 PPT 里的 4 个内容页：卡片、流程、表格、时间线。
2. 用这两份 PPT 各自的模板，`make_ctx()` + `page_frame()` 算出正文区域和颜色，连同这一页的内容拼成一份 JSON。
3. 用脚本里的 `PROMPT` 调用 `gpt-6.2-sol`（推理强度 low，4 页同时调用），让它只输出正文区域的 HTML。
4. 用脚本里的简化转换器转成元素，用 `measure.wrap()` 估算每个文本框需要的高度。

结果（1 遍）：

| 页 | 用时 | HTML | 输出 token | 元素 | 写法问题 | 文本框（放得下 / 总数） | 最低元素的底边 ÷ 正文高度 | 带局部样式的段落 |
|---|---|---|---|---|---|---|---|---|
| 卡片 | 16.1 秒 | 2851 字符 | 1034 | 16 | 0 | 6 / 6 | 0.97 | 3 |
| 流程 | 18.4 秒 | 3520 字符 | 1256 | 20 | 0 | 8 / 8 | 1.00 | 0 |
| 表格 | 23.3 秒 | 4867 字符 | 1699 | 24 | 0 | 16 / 16 | 1.00 | 3 |
| 时间线 | 17.8 秒 | 3279 字符 | 1193 | 15 | 0 | 5 / 5 | 0.98 | 6 |

- 4 页同时调用，总共 23.9 秒。每页输入约 1700 token，推理 token 是 0。
- 4 页的文字都原样放上去了（按去掉空白后的字数比较）。
- 卡片页用了一宽一窄的卡片（448 和 652 像素宽）；时间线页的 5 个文本框里各有两种字号。
- 时间线页给得意黑（`Smiley Sans Oblique`）的段落写了加粗，而得意黑没有粗体文件。

没有验证的：
- 没有渲染出来看（脚本的 `shot` 命令没跑过），没有导出 PPTX。
- "放得下"是程序估算，不是在浏览器或 WPS 里量的。
- 只有 4 页、1 遍、一种推理强度。
- 试验用的是现成模板的颜色和系统元素。**这一版真正要做的三样都没试过**：风格调用、整页设计的页面、用"纯色简约"加模型定的风格当底。

草稿和这份文档不一致的地方（以这份文档为准，不要照抄草稿的转换器）：
- 没有第 7 节的自动修正，只做了估算。
- 没有处理图片、`<br>`、不在 `<p>` 里的文字。
- 没有去掉无粗体文件的字体上的加粗。
- 正文区域没有取整（时间线页的宽度是 998.4）；系统元素没有走避开角落装饰的逻辑。
- 页面来自本机的 `data/app.db`，第 0 阶段要换成 `sample_contents()`。

### 2.3 参考的做法【已验证】

Genspark AI 幻灯片的公开技能包里带一份 HTML 的参考 PPT：每页一个文件，1920×1080，页面里是一层平铺的绝对定位块，用属性标出类型，只有"文本框"和"形状"两种，22 页共 271 个块，没有嵌套，没有脚本。我们用同样的思路（平铺、绝对定位、标出类型），画布和属性名用自己的。不要照搬它的提示词和内容。导入技能包是 v0.3.2 的事。

### 2.4 第 0 阶段的结果和决定【已验证】

报告在 `experiments/07-free-layout/REPORT.md`（提交 `3ee294b`）。评审方复核过：逐页数据重新数了一遍，和报告一致；看了浅色、深色两张总览图和 7 页大图；用 python-pptx 重新核对了导出的两份 PPTX。五条继续的标准都满足，可以进入 Phase 1。

结果：
- 两套风格各设计 17 页，推理强度 low：第 1 版没有硬性问题的 16 页，重做后都通过，没有用到兜底页。每份 75–80 秒，输入约 3.7 万、输出约 2.2 万 token。
- 导出的两份 PPTX 各 18 页：文本框 160 个、自选图形 181–183 个、连接线 1–4 条、图片 53–54 张（图标和占位图），没有整页的图片。WPS 改过的两份里，17 个设计的页面都能读到改动。
- 自动修正几乎没用上（加高 0、缩小 0、对比度 3 次）。在浏览器里量了 398 个文本框，没有放不下的。
- 没有看到重叠、出框、装饰压住文字。

发现的问题和决定（Phase 3 写提示词时照这里做，9.1、9.3、9.4 已经相应改了）：
1. **没有风格说明时模型选了深色**，和要求深色的那套很像（近黑底加暖黄）。决定：没有风格说明时默认用浅色底，见 9.1。
2. **流程页的内容被模型改写**（第 1 版把 4 个步骤换成了自己写的说明，检查报"缺少内容"，重做后通过）。决定：设计提示词写明内容是已经定稿的展示文字，见 9.3。"内容不全"的检查必须保留，它是这类问题的最后一道防线。
3. **low 做的流程页看不出先后顺序**（没有箭头和序号），medium 做的有箭头。决定：提示词要求有顺序的页面必须表现出顺序，见 9.3。
4. **内容少的页面，卡片下半部分空着**。样例里这几页的内容本来就少（卡片页约 100 字），内容多的两页是满的。决定：只在提示词里加一句（见 9.3），不加新的检查，因为加了会多触发重做。G8 和验收时统计这种页面有多少，再决定要不要处理。
5. **推理强度**：medium 每页慢 3–4 秒、输出多约两成，流程页明显更好，但只比了 5 页 1 遍。决定：开发时默认 low，G8 做一次整份的对比后再定，见 12 节的 G8。**G8 后定为 medium**：流程页第 1 版被改写内容（检查报"缺少内容"），low 的 4 遍里有 3 遍（Phase 0 浅色、深色两遍和 G8 深色 low），medium 的 3 遍（Phase 0 的 5 页对比、G8 浅色和深色 medium）都没有。

没有验证的：截图用的是试验里的简化渲染，不是产品的网页渲染；没有在 WPS 里移动和替换图片；每种情况只跑了 1 遍。

## 3. 总体设计

### 3.1 两种生成方式

| | 模板方式（`template`） | HTML 方式（`html`） |
|---|---|---|
| 入口 | 首页选"模板"（默认） | 首页选"HTML 自由设计" |
| 风格 | 模板的背景、装饰、配色、字体 | 风格调用生成配色、字体、卡片样式；没有背景图 |
| 版面 | 排版引擎，16 种版式 | 设计调用逐页写 HTML，系统转成元素 |
| Deck 的 `template_id` | 选中的模板 | 固定是 `plain` |
| 流程 | 和改动前完全一样 | 见 3.2 |

### 3.2 HTML 方式的流程

```
write_slides(contents)
 ├─ 风格调用：大纲 + 一句风格说明 → 配色、字体、卡片样式       services/free_design.py，联网
 ├─ 每一页先用排版引擎排好（"纯色简约" + 这套风格）。设计失败时，这一份就是兜底页
 └─ 对每个要设计的页面（几页同时做）：
      free_frame()    系统元素 + 正文区域 + 给模型的颜色字体      layout/engine.py，纯函数
      design_page()   模型写出正文区域的 HTML                     services/free_design.py，联网
      parse()         HTML → 元素，记下丢掉和改掉的东西           layout/free.py，纯函数
      fit()           加高文本框、整页缩小字号、修正对比度        layout/free.py，纯函数
      check()         硬性问题 / 轻微问题                         layout/free.py，纯函数
      有问题 → 带着问题重做一次 → 仍有硬性问题 → 用兜底页
      compose_free()  系统元素 + 正文元素 → 一页                  layout/engine.py，纯函数
```

要点：
- **内容和设计分开**。agent 照现在的规则写 `SlideContent`，不写 HTML，也看不到 HTML。设计调用只负责摆放，不能改内容。这样 `slide.content` 始终可以交给排版引擎，兜底才成立。
- **两种正文区域**。内容页（`CONTENT_LAYOUTS` 里的 10 种）由系统放标题和页码等，模型设计中间的正文区域；`cover`、`toc`、`section`、`end`、`statement` 把整个画布交给模型；`big_image` 永远用排版引擎。
- **纯函数和联网分开**。`layout/free.py` 不联网、不碰数据库，可以离线测试；联网的只有 `services/free_design.py`。

## 4. 数据格式的增量

全部是可选字段。没有这些字段的旧数据，行为和现在完全一样。

### 4.1 段落和片段

```ts
export interface Run { text: string; bold?: boolean; color?: string }
export interface Paragraph {
  text: string; bullet?: boolean
  runs?: Run[]            // 段内的局部样式
  size?: number; color?: string; bold?: boolean; font?: string; line_height?: number   // 覆盖 TextStyle 的同名字段
  space_before?: number   // 这一段上方的间距（px）
}
```

规则：
- `text` 始终是整段的纯文字。有 `runs` 时，`text` 等于各片段文字的拼接。所有只读 `text` 的代码都不用改。
- 段内只有一种样式时不写 `runs`。
- 段落级字段缺省时取 `TextStyle` 的值。`TextStyle` 的 `font`、`size`、`color`、`bold`、`line_height` 仍然必填，取第一段的值，这样只认 `TextStyle` 的旧代码拿到的也是合理的值。
- 片段的 `bold`、`color` 缺省时取所在段落的值。片段不能改字号和字体。
- 第一段不写 `space_before`。有 `space_before` 的段落用它当段前距；没有的沿用现在的规则（要点且不是第一段时 0.5em，em 按这一段的字号算）。

### 4.2 页面和整份

```ts
export interface Slide { ...; free?: { body: Box } }     // 有这个字段 = 这一页是模型设计的
export interface Deck {
  ...
  gen_mode?: 'template' | 'html'                           // 缺省 = template
  style?: { brief: string; card?: { fill: string; stroke?: string | null; radius: number } }   // 只有 HTML 方式有
}
```

- HTML 方式的 Deck：`gen_mode` 是 `html`，`template_id` 是 `plain`，`theme`（配色和字体，现有的结构）来自风格调用，`style` 存风格说明和卡片样式。
- 模型设计的正文元素 `role` 一律是 `"free"`。系统元素的 `role` 不变（`decor`、`title`、`page_number`、`lead`、`takeaway`、`takeaway_box`、`source`）。
- `free.body` 是设计时的正文区域（画布坐标，整数），用来把正文元素换算回 HTML 坐标（6.4）。
- 模型设计的页面 `layout` 仍是内容的版式名（如 `cards`、`cover`），`content` 仍是完整的 `SlideContent`，`overflow` 是 `false`。
- 兜底页没有 `free` 字段。
- 模板方式的 Deck 里任何页面都没有 `free`（规则 10）。

### 4.3 对话、内容和大纲

- 对话加一列 `gen_mode`（可空，空 = `template`），见 10.1。`conv_dict()` 返回它。
- `SlideContent` 加可选的 `design`（字符串）：给设计调用的一句排版提示。模板方式下忽略。超过 80 字的部分截掉，不算问题。
- 大纲加两个可选字段：`gen_mode`（`template` | `html`）和 `style_brief`（一句话的风格说明）。`clean_outline()` 遇到别的 `gen_mode` 就删掉。

## 5. 混排文字

### 5.1 规则

| | 网页（`SlideView.tsx`） | PPTX（`_add_text`） | 量字（`measure.py`） |
|---|---|---|---|
| 段落字号 | `<p>` 的 `font-size` | 这一段每个 run 的字号 | 这一段的字号 |
| 行距 | `<p>` 的 `line-height`（无单位） | 固定行距 `line_height × 这一段的字号` | 同左 |
| 段前距 | `<p>` 的 `margin-top` | `spcBef`，单位换成磅 | 加到高度里 |
| 要点缩进 | 1.1em，em 是这一段的字号 | `marL` / `indent` 按这一段的字号 | 宽度减去 1.1 × 字号 |
| 段落的字体、粗细、颜色 | `<p>` 的样式 | 这一段每个 run 的属性 | 字体和粗细参与量字 |
| 片段的粗细、颜色 | `<span>` 的样式 | 每个片段一个 run | 见下 |

- 量字的简化：一段里只要有加粗的片段，整段按粗体量。这样只会多估，不会少估。
- 要点圆点的颜色用段落的颜色，不跟第一个片段走。段落里有带颜色的片段时，PPTX 里要显式写 `a:buClr`（在 `a:buFont` 之前）；没有时不写，保持现在的 XML。
- 没有粗体文件的字体不加粗。转换时就把 `bold` 去掉（6.3），渲染时不用再判断。
- 每个段落的 `a:pPr` 都写 `hangingPunct="0"`（两种方式都写）。WPS 和 PowerPoint 默认把行末的标点挂在文本框外，浏览器不会，文本框贴着文字宽度时两边换行不同；关掉以后和浏览器一致。（Phase 5 验收实测后加，见 PROGRESS.md。）

### 5.2 要改的地方

- `measure.py`：新增一个量整个文本框高度的函数（参数是 `TextStyle` 和宽度），逐段按 5.1 的规则算。现有的 `wrap`、`paragraphs_height`、`fit_text` 不动。
- `SlideView.tsx` 的 `TextBody`：按段落输出样式，有 `runs` 时输出 `<span>`。没有新字段的段落输出的 HTML 和现在一样。
- `pptx_export.py`：`_add_text()` 按 5.1；`deck_fonts()` 要算上段落级的字体，以及段落或片段里的加粗。
- `experiments/03-layout/v3.py`：它自带的 HTML 渲染也要支持混排，否则复测没有意义。
- `web/src/api/types.ts`：4.1、4.2 的类型。

### 5.3 画布上改字（`Canvas.tsx` 的 `TextEditor`）

- 渲染时给每个 `<p>` 带上原段落的下标，给每个 `<span>` 带上原片段的下标。
- 读回时：
  - 每个 `<p>` 的段落级样式取自它带的下标对应的原段落。浏览器新建的、没有下标的段落，沿用上一段的样式。
  - 片段从 `<p>` 的子节点还原：文字节点是没有局部样式的片段，带下标的 `<span>` 取原片段的样式。相邻且样式相同的片段合并。只剩一个没有样式的片段时不写 `runs`。
  - `bullet` 取自原段落，不再整框统一。
- 粘贴只插入纯文字。
- 没有混排字段的文本框，读回的结果必须和现在一样（包括空文本框得到一个空段落）。

### 5.4 工具条（`FloatingToolbar.tsx`）

对整个文本框生效：
- 字号：显示 `TextStyle.size`。改成新值时，算出差值，`TextStyle.size` 和每个带 `size` 的段落都加上这个差值，下限 8。
- 颜色：设置 `TextStyle.color`，删掉所有段落和片段的 `color`。
- 加粗：设置 `TextStyle.bold`，删掉所有段落和片段的 `bold`。
- 字体：设置 `TextStyle.font`，删掉所有段落的 `font`。
- 删完样式后，没有样式的 `runs` 要去掉。

这几条规则写成一个纯函数模块（建议 `web/src/lib/richtext.ts`），工具条调用它。

### 5.5 `patch_elements`

- `set_text`：第 i 个新段落的样式取自第 i 个原段落；原段落不够时取最后一个原段落。文字没变的段落整段保留；文字变了的保留段落级样式，去掉 `runs`。没有混排字段的文本框，结果和现在一样。
- `set_style`：和 5.4 的规则一样。后端也写成一个小模块，和前端的规则保持一致。后端有单元测试；前端没有测试框架，由 R4 的浏览器脚本覆盖。
- 模型设计的页面上 `set_text` 成功后，同步 `slide.content`：把 `content` 里和旧文字完全相同的字符串换成新文字（只换完全相同的）。这样以后重新设计这一页时，改过的字不会变回去。其他页面保持现状，不做同步。

### 5.6 回归

- 没有混排字段的文本：`_add_text()` 生成的段落 XML 除每个段落多出的 `hangingPunct="0"` 外，和改动前逐字节相同（测试夹具 `plain_text_txbody.xml` 是现在的结果，`plain_text_txbody_v02.xml` 是改动前的）。
- 改动前后各导出一次 `sample_contents()` 的 16 页样例，逐页比较 slide XML：去掉 `hangingPunct="0"` 后完全相同，并且每个段落都带这个属性（`experiments/08-richtext/baseline.py compare`）。结果记进 PROGRESS.md。

## 6. 页面 HTML 的写法

### 6.1 规范

根元素：`<div class='page' style='width:Wpx;height:Hpx'>`，W、H 是正文区域的宽高。里面是一层平铺的元素，不嵌套。坐标是相对正文区域左上角的像素。后写的在上层。

| 元素 | 写法 | 认的属性和样式 |
|---|---|---|
| 形状 | `<div data-el='shape'>` | `left` `top` `width` `height`；`background`；`border`（`Npx solid 颜色`）；`border-radius`（px，或 `50%` 表示椭圆）；`opacity` |
| 文本框 | `<div data-el='text'>`，里面是若干 `<p>` | `left` `top` `width` `height`；`text-align`；`data-valign`（top / middle / bottom）；也可以写 `font-size` `color` `font-weight` `font-family` `line-height`，作为里面各段的默认值 |
| 段落 | `<p>`，要点加 `data-bullet` | `font-size` `color` `font-weight` `font-family` `line-height` `margin-top` |
| 片段 | `<b>`、`<strong>`、`<span>` | `<span>` 认 `color`、`font-weight` |
| 图标 | `<div data-el='icon' data-name='图标名'>` | `left` `top` `width` `height`；`color` |
| 图片 | `<img data-el='image' data-asset='asset_id'>` | `left` `top` `width` `height`；`object-fit`（cover / contain）；`border-radius` |
| 直线、箭头 | `<div data-el='line' data-x1 data-y1 data-x2 data-y2>`，箭头加 `data-arrow='end'` | `color`；`border-width` |

属性值一律用单引号。例子（节选自 2.2 的卡片页）：

```html
<div class='page' style='width:1152px;height:537px'>
<div data-el='shape' style='left:16px;top:16px;width:448px;height:230px;background:#FFFFFF;border:1px solid #AAB2BD;border-radius:16px'></div>
<div data-el='icon' data-name='key-round' style='left:40px;top:46px;width:32px;height:32px;color:#335693'></div>
<div data-el='text' data-valign='middle' style='left:88px;top:42px;width:352px;height:40px;text-align:left'><p style='font-size:24px;color:#3A3A3A;font-weight:700;font-family:Noto Sans SC;line-height:1.3'>情景前提</p></div>
<div data-el='text' data-valign='top' style='left:40px;top:122px;width:400px;height:100px;text-align:left'><p style='font-size:19px;color:#3A3A3A;font-family:Noto Sans SC;line-height:1.5'>以常见的 <b>RSA-2048</b> 为例：假设 AI 能以现实可承担的成本……</p></div>
</div>
```

### 6.2 元素的对应关系

- 形状 → `shape`：`rect` 或 `ellipse`，`fill`、`stroke`、`stroke_width`、`radius`、`opacity`。
- 文本框 → `text`：段落按 4.1；`align`、`valign` 在 `TextStyle` 上。
- 图标 → `icon`：`name`、`color`。图标框取正方形（边长是宽高里较小的那个，居中）。
- 图片 → `image`：和 `Ctx.image_el()` 生成的结构一样，带 `asset_id`、`fit`、`radius`，新闻图带 `source`。
- 直线 → `shape`，`kind: 'line'`：`x`、`y` 是起点，`w`、`h` 是终点减起点（可以是负数），`stroke`、`stroke_width`，可选 `arrow: 'end'`。
- 每个元素 `id` 用 `base.eid()`，`role` 是 `"free"`，坐标加上正文区域的左上角并取整。

### 6.3 解析规则（`layout/free.py` 的 `parse()`）

`parse(html, spec) -> (elements, notes, problems)`。`notes` 是"丢掉或改掉了什么"，不算问题；`problems` 在第 7 节定义。

宽容地读：
- 去掉首尾的代码块标记，以及根元素前后的文字。用 `lxml.html.fragment_fromstring` 解析。
- 段落里连续的空白（包括换行、`&nbsp;`）合并成一个空格，段首段尾去掉空白。
- 颜色认 `#RGB`、`#RRGGBB`、`rgb(r,g,b)`、`white`、`black`、`transparent`、`none`，统一成大写的 `#RRGGBB`。认不出的颜色丢掉并记一条：文字用风格里的文字色，形状当作没有填充。
- 数值认 `12px` 和 `12`。`line-height` 只认无单位的数；写成 px 的除以字号；范围限制在 1.15–2.0，缺省 1.5（下限原为 1.0，Phase 1 R6 实测改为 1.15：96 px 的文字行距 1.0 时 WPS 比浏览器高 9 像素，1.1 时 6 像素，1.15 时 4 像素，见 PROGRESS.md）。`margin-top` 限制在 0–60，`margin` 简写取第一个值。
- 不认识的样式属性忽略并记一条。
- 文本框里不是 `<p>` 的块（`div`、`h1`–`h6`、`li`）当作段落并记一条；不在任何块里的文字当作一段；`<br>` 把一段拆成两段；`<i>`、`<em>` 只保留文字。
- 字体不在字体库里：换成风格里的正文字体并记一条。
- 字体没有粗体文件：去掉 `bold` 并记一条。
- 图标名不在列表里：丢掉这个图标并记一条。
- 没有填充也没有边框的形状、长度为 0 的直线：丢掉。
- `border-radius` 写成别的百分比时按短边换算，并且不超过短边的一半。直线宽度限制在 1–8。
- 元素超出正文区域不超过 6 像素：收回到区域内并记一条。
- 图片写 `object-fit: cover` 但按框的比例会裁掉图片宽或高的一成以上时，改成 `contain` 并记一条（Phase 5 验收：上传的示意图被裁掉了图例）。

不能宽容的在第 7 节里算问题：没有根元素、解析失败、不认识的元素类型（里面的文字会丢）、缺少位置、超出区域太多、图片不在这一页给出的列表里。

### 6.4 元素转回 HTML（`to_html()`）

`to_html(elements, body) -> str`：把一页里 `role == "free"` 的元素按 6.1 的写法输出，每个元素一行，每段都写全样式。用在三处：修改页面时把现在的版面交给设计调用（10.3）；把封面交给其他整页设计的页面作参考（9.2）；调试。

要求：`parse(to_html(x))` 得到的元素和 `x` 相同（`id` 除外）。用户手动改过的页面（拖动、改字）也要能转。

### 6.5 导出后必须能编辑（硬性要求）

HTML 方式的页面导出时走现有的 `export_deck()`，不另写导出路径。每种元素在 PPTX 里是什么：

| 元素 | PPTX 里的对象 | 用户能做什么 |
|---|---|---|
| `text` | 文本框；段落和片段是原生的段落和 run | 改字、改字号、颜色和粗细、拖动、缩放 |
| `shape`（rect / ellipse） | 自选图形 | 拖动、缩放、改填充和边框、删除 |
| `shape`（line） | 连接线，箭头是线端样式 | 拖动、改粗细和颜色 |
| `image` | 图片 | 替换、拖动、缩放 |
| `icon` | 图片 | 拖动、缩放。不能改线条，这是唯一的例外，模板方式也是这样 |
| 页面底色 | 幻灯片背景的纯色填充 | 改颜色 |

- 不允许把整页、正文区域或一组元素渲染成图片（规则 15）。HTML 里做不成原生对象的写法按 6.3 丢掉，不用图片代替。
- 不用组合，不用 OLE 对象。
- 写一个检查脚本 `scripts/check_pptx_editable.py`（进仓库，测试和验收都用它）。输入 Deck JSON 和导出的 PPTX，用 python-pptx 逐页核对，返回问题清单：
  1. 每个 `text` 元素对应一个文本框，文本框里各段的文字和元素的各段一致。
  2. 混排段落的 run 数和片段数一致，粗细和颜色对得上。
  3. 每个 rect / ellipse 对应一个自选图形，每条 line 对应一个连接线。
  4. 图片对象的数量等于这一页 `image` 元素加 `icon` 元素的数量。HTML 方式没有背景图，所以应当正好相等。
  5. 没有组合、没有 OLE 对象、没有占满整页的图片。
- 这个脚本对模板方式的 Deck 也应当通过（背景图按幻灯片背景算，不算图片对象）。

## 7. 自动修正和检查

都在 `layout/free.py`，纯函数。

### 7.1 文字放不下（`fit()`）

对每个文本框，用 5.2 的函数算出需要的高度 `need`：
1. `need` 不超过框高：不动。
2. 否则算出可用的高度 `room`，从框的顶边到下面最近的障碍：
   - 包住这个文本框的最小的形状的底边，再往上 12 像素。"包住"指文本框的矩形在形状的矩形之内（允许 2 像素的误差），只看宽不小于 120、高不小于 60 的矩形和椭圆；
   - 下方和它左右有重叠的文字、图标、图片的顶边，再往上 4 像素；
   - 正文区域的底边。
3. `need` 不超过 `room`：把框高改成 `need`（向上取整）。
4. 否则整页缩小字号再试：系数依次取 0.95、0.9、0.85，这一页所有正文元素的段落字号都乘以系数并取整，同时不低于 13。每个系数下重新做第 1–3 步。
5. 0.85 仍放不下：记一个硬性问题，写明是哪个文本框（前 12 个字）、需要多高、可用多高。

### 7.2 对比度

对每个文本框，找它中心点下面最上层的、不透明度不低于 0.5 的有填充形状；没有就用页面底色。段落和片段的颜色与这个底色的对比度低于 4.5（字号不小于 24 时是 3.0）时，用 `color.ensure_contrast()` 调整并记一条。

### 7.3 问题的分类（`check()`）

硬性问题（重做一次；重做后还有，就用兜底页）：
- 解析失败、没有根元素、没有任何元素。
- 有不认识的元素类型，或元素缺少位置。
- 元素超出正文区域 6 像素以上。
- 图片的 `data-asset` 不在这一页给出的图片里。
- 文字放不下（7.1 第 5 步）。
- 修正后，两个文本框互相重叠，或文本框和图标、图片重叠（两个方向都超过 4 像素才算）。
- 文本框横跨卡片的边界：和某个卡片（宽不小于 120、高不小于 60 的有填充矩形，不含椭圆）重叠的面积占文本框面积的 20%–98%。
- 内容不全：给模型的 `content`（9.2）里的某个字符串，或某张图片的 `caption`，在页面的文字里找不到。比较时去掉所有空白；`layout`、`icon` 这些不是要显示的文字，不参与比较。
- 有文字小于 13 像素。
- 元素超过 60 个。

轻微问题（重做一次；重做后还有，接受）：
- 内容页：最低的元素底边不到正文区域高度的 75%（下面空着）。
- 整页设计的页面：有文本框离画布边缘不到 40 像素。
- 页面上多出了内容里没有的文字，超过 20 个字（序号、"步骤 1"这类少量的不算）。

### 7.4 采用哪一版

```
第 1 版没有任何问题           → 用第 1 版
否则带着问题重做，得到第 2 版：
  第 2 版没有硬性问题         → 用第 2 版
  第 1 版没有硬性问题         → 用第 1 版
  否则                        → 用兜底页
```

每页最多 2 次设计调用。调用超时或报错按"有硬性问题"处理。

## 8. 风格、页面种类和正文区域

### 8.1 风格和这份 PPT 的模板

HTML 方式的 Deck 不用模板库里的模板，但排版引擎需要一个模板对象。在 `services/templates.py` 里加一个函数：

- `deck_template(deck) -> dict`
  - 模板方式的 Deck：就是 `load_template(deck["template_id"])`。
  - HTML 方式的 Deck：在 `PLAIN` 的副本上套用这份 Deck 的风格：
    - `palette` 换成 `deck["theme"]["palette"]`；
    - 每种背景的 `color` 换成配色里的 `bg`，`is_dark` 按底色的亮度定；
    - 内容页标题左侧那条色条的颜色换成配色里的 `primary`；
    - 去掉 `components`，让 `make_ctx()` 从配色里推出色带、结论条和强调色；`deck["style"]["card"]` 有值时，只保留 `components.card`。
  - 不改 `PLAIN` 本身。

2.1 里列的三处取模板的地方都改成调用它。模板方式下它们的行为不变。

### 8.2 页面种类

| 种类 | 版式 | 系统元素 | 正文区域 |
|---|---|---|---|
| 内容页 | `CONTENT_LAYOUTS` 的 10 种 | 色条、标题、页码、导语、结论条、来源（和排版引擎放的一样） | `page_frame()` 返回的 body |
| 整页设计 | `cover`、`toc`、`section`、`end`、`statement` | 没有 | 整个画布 `{0, 0, 1280, 720}` |
| 不设计 | `big_image` | — | — |

### 8.3 两个函数

在 `layout/engine.py` 里加两个纯函数（名字可以调整，签名的意思不能变）：

- `free_frame(content, template, theme, images, section_index, page_index) -> dict | None`
  - 返回 `kind`（`content` 或 `full`）、`background`、`frame`（系统元素的列表）、`body`（整数的 `{x, y, w, h}`，向内取整）、`spec`（给设计调用的颜色、是否深色、字体、卡片样式，来自 `Ctx`）。
  - 内容页必须和排版引擎走同一套逻辑。建议做法：加一个内部用的版式，它只调用 `page_frame()`，再放一个占满正文区域的占位元素；用 `layout_slide()` 里现有的流程跑完后，读出占位元素的矩形当作正文区域，再把占位元素去掉。为此可以把 `layout_slide()` 的主体提成一个内部函数，但它对现有版式的输出不能变。
  - `big_image` 返回 `None`；内容页的正文区域宽度小于 480、高度小于 220 时也返回 `None`。`None` 表示这一页不设计，用兜底页。
- `compose_free(frame, body_elements, content, slide_id) -> dict`
  - 返回和 `layout_slide()` 同样结构的一页，另带 `free: {body}`，`overflow: False`。元素顺序是系统元素在前、正文元素在后。

内容页的系统元素必须和兜底页一致：同一份内容、同一套风格，两者的标题、页码、导语、结论条、来源的位置和样式相同（写测试）。

## 9. 风格调用和设计调用

放在 `backend/app/services/free_design.py`。

### 9.1 风格调用

- 时机：`write_slides` 开始时一次；之后只有换风格时才再调用（10.3）。
- 输入：大纲的标题、听众、目标、主线，大纲里的 `style_brief`（可能是空的），字体库的列表（字体名、中文名、类别、有没有粗体）。
- 输出（用 `openai_client.structured()`）：

```json
{"brief": "深蓝底配青色点缀，线条感，科技报告的气质",
 "palette": {"bg": "#0E1B2E", "primary": "#35C2D6", "secondary": "#7FA3C7", "accent": "#F2B544", "text": "#F2F5F9", "text_muted": "#B7C3D3"},
 "fonts": {"title": "Noto Sans SC", "body": "Noto Sans SC"},
 "card": {"fill": "#16283F", "stroke": "", "radius": 14}}
```

- 提示词要说明：`style_brief` 有内容时按它来，没有时按主题和听众定，并且默认用浅色底，只有主题明显适合时才用深色；不要每次都用同一组颜色（比如近黑底配暖黄）；配色要协调，正文和底色的对比要足；标题字体可以用有特点的，正文字体只用黑体、宋体、楷体这几类。
- 风格说明只写配色、字体和气质，不写版面和具体页面：主提示词（大纲里的 `style_brief`）和风格提示词各有一句。风格调用返回的 `brief` 整理时限制在 60 字以内（在 60 字以内最后一个标点处截断）。（Phase 5 验收：agent 把"第 4 页用上下分叉"写进了风格说明。）
- 结果必须经过一个纯函数整理后才能用（可以离线测试）：
  - 颜色不是合法的十六进制时，这一项用 `PLAIN` 的值。
  - 字体不在字体库里时用 `Noto Sans SC`；正文字体是展示类或毛笔类时也换成 `Noto Sans SC`。
  - 得意黑（`Smiley Sans Oblique`）先不用：给模型的字体列表里去掉它（`free.style_fonts()`），模型仍然选了它时换成 `Noto Sans SC`。原因：它带嵌入导出后在 WPS 里不生效，显示成别的黑体（Phase 4 开工前的实测，见 `PROGRESS.md`）。模板方式不受影响。
  - `text` 和 `bg` 的对比度不到 7、`text_muted` 和 `bg` 不到 4.5 时，用 `ensure_contrast()` 调整。
  - `radius` 限制在 0–24；`stroke` 是空串时当作没有边框。
- 调用失败或超时：用 `PLAIN` 的配色和字体，`brief` 写"默认风格"，并在工具结果里说明。
- 结果存进 Deck：`theme`（配色和字体）、`style`（`brief`、`card`）。

### 9.2 设计调用的输入

一份 JSON（草稿见 `probe.py` 的 `brief()`）：

```json
{
  "kind": "content",
  "canvas": {"width": 1152, "height": 436},
  "dark": false,
  "style": "深蓝底配青色点缀，线条感，科技报告的气质",
  "colors": {"background": "#F5F5F5", "text": "#3A3A3A", "muted": "#6A6A73", "accents": ["#42556C", "#528CC0", "#335693"],
             "card_fill": "#FFFFFF", "card_stroke": "#AAB2BD", "band_fill": "#42556C", "band_text": "#FFFFFF",
             "callout_fill": "#E5E7EA", "rule": "#CCCCCC"},
  "card_radius": 16,
  "fonts": {"title": "Noto Sans SC", "body": "Noto Sans SC", "can_bold": ["Noto Sans SC"]},
  "icons": ["key", "lock", "..."],
  "images": [{"asset_id": "…", "width": 1600, "height": 900, "caption": "…"}],
  "content": {"layout": "cards", "items": [{"title": "…", "text": "…"}]},
  "design": "左边一张大卡片放结论，右边三张小卡片"
}
```

- `kind`：`content`（内容页）或 `full`（整页设计）。
- `content`：
  - 内容页：这一页的 `SlideContent` 去掉 `title`、`lead`、`takeaway`、`source`、`notes`、`design`、`image`、`caption`。前四个由系统放，`design` 单独给，图片放进 `images`。
  - 整页设计的页面：只去掉 `notes`、`design`、`image`、`caption`，标题和副标题都交给模型。
- `images[].caption` 用 `base.image_caption()` 算（新闻图会带"图源：站点名"）。有 `caption` 时，它也是必须放上去的文字。
- `fonts.can_bold` 是有粗体文件的字体。
- 整页设计的页面里，除封面以外的那几种，再附上封面的 HTML（`to_html()` 的结果）和一句话："这是封面。参考它的装饰手法和用色，保持同一种视觉风格；不要照抄它的版面。"封面设计失败或没有封面时不附。

### 9.3 提示词

内容页的草稿是 `probe.py` 的 `PROMPT`，2.2 的 4 页用它一次通过。整页设计的提示词没有草稿，在第 0 阶段写。定稿放进 `backend/app/agent/prompts.py`。必须包含这些内容：

两种都要有：
- 6.1 的写法，以及不能用的东西（渐变、阴影、旋转、滤镜、SVG、table、ul、ol、class、CSS 变量、style 和 script 标签）。
- 怎么估算行数和文本框高度；文字放在卡片上时四周缩进 20–24。
- 内容全部放上去，不增加、不改写、不删减；可以加粗或给关键词换强调色。要写明：`content` 是已经定稿、要展示给听众的文字，你只负责排版；不管主题是什么，都不要换成自己写的内容。
- 颜色只用给出的颜色；只对 `fonts.can_bold` 里的字体加粗；小标题和大标题用标题字体。
- 有 `images` 时：图片框的宽高比尽量接近图片本身，`caption` 放在图片旁边，用标注字号。
- 有 `design` 时按它的意思排。
- 只输出 HTML。

内容页：
- 只设计正文区域；标题、页码、导语、结论条由系统放，不要写。
- 字号：正文 16–20，小标题 20–26，标注 13–15，大数字 40–96，不小于 13。
- 用大小不同的卡片区分主次；撑满正文区域；对齐；间距 16–24。
- 版式是 `flow`、`timeline`、`phases` 这类有先后顺序的内容时，必须看得出顺序：按顺序从左到右或从上到下排，并且用箭头或序号。
- 内容少的时候，把字号用到范围的上限，不要让卡片的下半部分空着。

整页设计的页面：
- 整个画布都由你设计，包括标题。文字离画布边缘不少于 56；形状可以贴边。
- 可以用大色块、线条、圆这类形状做装饰，装饰不要压住文字。
- 各种页面的字号：封面标题 52–72、副标题 22–28；章节页标题 44–60；结束页 44–64；一句结论 40–56；目录的条目 20–26。
- 目录要把每一章列出来；章节页要有章节的序号。

第 0 阶段可以改提示词，每次改动和原因记进 PROGRESS.md。

### 9.4 调用方式

- 模型 `text_model()`，Responses 接口，`store=False`。设计调用的输出是纯文本（不用 JSON、不用工具），取 `output_text`。
- 推理强度用新配置 `openai_reasoning_effort_design`，风格调用和设计调用共用。默认 `medium`（开发时用 low，G8 对比后定为 medium，理由见 2.4 第 5 条）。
- 单次调用超时用配置 `free_design_timeout`（默认 90 秒），重试 3 次：`get_client().with_options(timeout=…, max_retries=3)`。（原为重试 1 次。G8 实测改为 3 次：经代理的连接错误是成串出现的，一两秒内连续失败，重试 1 次时 4 次生成里有 4 页因为两次尝试都连接失败而用了兜底页，风格调用也失败过 3 次。总时限仍是 300 秒，不会因为重试拖长整份的用时。）
- 重做时，在同一份 JSON 后面附上上一版的 HTML 和问题清单。问题要写得具体，例如：

```
上一版有这些问题。请修改后重新输出完整的 HTML，没有问题的部分保持不动：
1. 文本框"局部事故与算法失效……"放不下：需要约 143 像素高，到卡片底部只有 96 像素。加高卡片、加宽文本框，或者减少它周围的留白。
2. 最下面的元素只到高度的 62%，下方空着。把卡片加高或重新分配位置，让版面撑满。
3. 缺少内容："保护密钥时，RSA 像锁住数据钥匙的外层锁……"
```

- 两种重做分开处理（Phase 4 开工前评审要求）：
  - 第 1 次是调用失败（超时、连接错误等异常）：第 2 次直接重发原来的输入，不附问题清单和上一版（没有上一版，"调用失败"也不是排版问题）。
  - 第 1 次是检查出了问题：在问题清单后面加一句"原来的排版要求仍然有效：撑满正文区域、字号在规定范围内。"，避免模型只顾修清单里的问题，把版面缩小或字号改出范围（G8 深色 low 的流程页第 2 版就带着"下方空着 44%"被采用）。
- 修改已有的模型设计的页面时（10.3），在 JSON 后面附上这一页现在的 HTML（`to_html()` 的结果）和一句话："这一页的内容有变化。在这一版的基础上修改，没变的部分位置和样式不要动。"

### 9.5 同时做几页

入口函数接收若干页的任务，返回每页的结果（成功的元素，或失败的原因）：
- 用线程池同时做，线程数用配置 `free_design_workers`（默认 4）。线程里只做设计调用和纯函数，不碰 `ctx.db`。
- 顺序：封面和所有内容页先提交；封面完成（成功或失败）后，再提交其他整页设计的页面，因为它们要参考封面。
- 每页走完 7.4 的流程才算完成。
- 总时限用配置 `free_design_budget`（默认 300 秒，对一次工具调用里的所有页面）。到时还没完成的页面按失败处理。
- 调用方按页码顺序取结果、发事件（10.2）。
- `ctx.cancelled()` 为真时不再等待，丢弃没完成的结果。

### 9.6 配置（`config.py` 和 `.env.example`）

```
# 风格调用和设计调用的推理强度（low | medium | high）
OPENAI_REASONING_EFFORT_DESIGN=medium
# 同时设计几页
FREE_DESIGN_WORKERS=4
# 单次调用的超时（秒）；一次工具调用里所有页面的总时限（秒）
FREE_DESIGN_TIMEOUT=90
FREE_DESIGN_BUDGET=300
```

### 9.7 记录

每次风格调用和设计调用写一行到 `data/design_calls.jsonl`（和 `image_calls.jsonl` 一样加锁追加）：时间、对话 id、是哪种调用、第几页、版式、第几次尝试、用时、输入和输出 token、结果（采用 / 重做 / 兜底）、问题清单、自动修正的统计（加高了几个框、缩小系数、调了几处颜色、丢掉了什么）。失败的那一次把 HTML 也记下来，方便排查；成功的不记 HTML。

## 10. 生成方式的存取、工具和提示词

### 10.1 生成方式怎么传

- 数据库：`Conversation` 加 `gen_mode`（可空的字符串）。`db.init_db()` 在 `create_all` 之后检查 `conversations` 表有没有这一列，没有就 `ALTER TABLE … ADD COLUMN`。要有测试：用旧结构建一个库，`init_db()` 之后这一列存在，原有的数据没变。
- 首页 → 第一条消息：请求体里带 `gen_mode`。`_save_user()`：是 `html` 或 `template` 时存进 `conv.gen_mode`；是 `html` 时不存 `template_id`。请求体里没有这个字段时和现在一样。
- agent 出大纲：`propose_outline` 里 `gen_mode` 缺省时取 `conv.gen_mode`，再没有就是 `template`。
- 用户确认大纲：请求体里的大纲带着 `gen_mode`（用户可能在卡片上改过）。`_save_user()` 把它存进 `conv.gen_mode`；是 `html` 时把 `conv.template_id` 清空。
- 之后的权威值在 Deck 上（`deck.gen_mode`）。用工具切换方式时（10.3）同步改 `conv.gen_mode` 和 `conv.template_id`。

### 10.2 `write_slides`

- 生成方式取 `conv.gen_mode`，缺省 `template`。
- `template`：和现在完全一样，不发起任何风格调用和设计调用。
- `html`：
  1. 校验和现在一样。
  2. 风格调用（9.1），发一个 `tool_progress` 事件：`{"name": "write_slides", "label": "正在确定风格"}`。
  3. 每一页用 `layout_slide()` 和 `deck_template()` 排出兜底页。
  4. 对 `free_frame()` 不返回 `None` 的页面发起设计（9.5）。
  5. 按页码顺序发 `slide_ready`：不设计的页面直接发；要设计的页面等它完成，成功发模型设计的版本，失败发兜底页。
  6. 每完成一页设计，发一个 `tool_progress` 事件：`{"name": "write_slides", "label": "正在设计 3 / 12 页"}`。
  7. Deck 里写入 `gen_mode: "html"`、`template_id: "plain"`、`theme`、`style`。
  8. 结果里加上 `gen_mode`、`style`（那句风格说明）、`free_pages`（模型设计成功的页数）、`fallback`（用了兜底页的页面：页码、`slide_id`、一句原因）。`overflow`、`too_little` 的规则不变。
- 一轮只生成一个版本的规则不变。

### 10.3 修改工具

- `update_slide`：加可选参数 `mode`（`engine` | `free`）。
  - 模板方式的 Deck：传 `mode: "free"` 时报错，提示要先把整份改成 HTML 方式。其余和现在一样。
  - HTML 方式的 Deck：
    - 目标：传了 `mode` 就用它；没传时，这一页现在是模型设计的就用 `free`，否则用 `engine`。`free_frame()` 返回 `None` 的页面永远是 `engine`。
    - `free` 时发起一次设计。这一页现在是模型设计的、而且新旧 `content` 的 `design` 相同：把现在的 HTML 附上，在原版面上改（9.4）。否则重新设计。
    - `engine` 时用兜底页。设计失败时也用兜底页，并在返回里说明。
  - 返回里加 `free`（布尔）和可选的 `fallback_reason`。
- `add_slide`：HTML 方式的 Deck 里，新页面做一次设计；失败用兜底页。
- `set_deck_style`：加可选参数 `gen_mode` 和 `style_brief`。

| 现在的方式 | 参数 | 结果 |
|---|---|---|
| 模板 | `template_id`、字体 | 和现在一样 |
| 模板 | `gen_mode: "html"`，可带 `style_brief` | 风格调用，所有页面重新设计，变成 HTML 方式 |
| HTML | `style_brief`，或字体 | 重新确定风格（只换字体时不调用模型，只改 `theme.fonts`），所有页面重新设计 |
| HTML | `template_id`，或 `gen_mode: "template"` | 所有页面用排版引擎按这套模板重排，去掉 `free` 和 `style`，变成模板方式。没给 `template_id` 时用 `plain` |
| 任意 | `template_id` 和 `gen_mode: "html"` 同时给 | 报错 |

  - 整份重新设计时，并发、进度、时限和 `write_slides` 一样；返回里同样带 `free_pages` 和 `fallback`。
  - 原来是兜底页的页面，整份重新设计时也重新设计。
- `patch_elements`：见 5.5。
- `get_deck` 返回里加 `gen_mode`、`style`，每页加 `free`（布尔）。`get_slide` 返回里加 `free`。
- `routers/decks.py` 的手动加页不变，仍用排版引擎（模板用 `deck_template()`）。
- `scripts/relayout_deck.py` 遇到模型设计的页面时原样保留，不重排。

### 10.4 大纲和状态

- `OUTLINE` 的 schema 加 `gen_mode`、`style_brief`（都可选）。
- `context.state_block()`：
  - 加一行"生成方式"：`模板` 或 `HTML 自由设计（不使用模板）`。有 Deck 时取 `deck.gen_mode`，否则取 `conv.gen_mode`。
  - HTML 方式下不显示"模板：……"那一行；有 Deck 时显示风格说明。
  - 页面列表里模型设计的页面标出来，例如 `版式=cards（模型设计）`。

### 10.5 主提示词（`prompts.SYSTEM`）

加这些意思，措辞可以调整：
- 有两种生成方式，由用户在首页选，状态块里有。大纲的 `gen_mode` 照状态块填。
- 不管是哪种方式，大纲里都填 `template_id`（用 `list_templates` 选一个最合适的）和 `style_brief`（一句话的风格建议，写底色深浅、主色和气质，例如"深蓝底配青色点缀，线条感，科技报告的气质"）。这样用户在大纲卡片上切换方式时两样都有。
- HTML 方式：
  - `content` 的写法和规则完全不变。风格和版面由系统另外调用模型来做。
  - 不调用 `create_template`。提问时不问选哪个模板，可以问风格偏好。
  - 用户上传了 PPTX 模板并明确要求套用它：这是要用模板方式。调用 `import_template`，大纲的 `gen_mode` 填 `template`，回复里用一句话说明。
  - 用户上传参考图说"照这个风格"：看图，把风格写进 `style_brief`。
  - 可以在页面的 `design` 里写一句排版提示，不写也可以；相邻两页的提示不要一样。
  - 工具结果里 `fallback` 列出的页面已经用了固定版式，不用重试；回复用户时说明有几页是这样处理的。
- 修改 HTML 方式的 PPT：
  - 改文字、颜色、字号、位置、删除元素，用 `patch_elements`（先 `get_slide` 看元素）。
  - 内容结构变了（增减卡片、换图），用 `update_slide`，系统会在原版面上调整。
  - 用户要求"重新排""换个排法"，用 `update_slide`，`content` 不变，写一个新的 `design`。
  - 用户要求这一页用固定版式，`update_slide` 加 `mode: "engine"`。
  - 换风格、换字体，用 `set_deck_style` 的 `style_brief` 或字体参数。
  - 用户要求套用某个模板，用 `set_deck_style` 的 `template_id`，整份变成模板方式。
- 模板方式的 PPT，用户要求改成 HTML 自由设计：`set_deck_style` 的 `gen_mode: "html"`。

## 11. 界面

颜色都用 `index.css` 的主题变量，不写死。界面字号 100% 和 125% 下都要正常。

### 11.1 首页（`Home.tsx`）

- 输入框下面那一行改成：`上传文件`、一组单选（`模板：自动选择 ▾`、`HTML 自由设计`）、一个"？"按钮、`开始`。
- 两个单选项的外观要像同一组：选中的有底色和边框，没选中的是灰色文字。不要一个像下拉框、一个像按钮。
- 默认选中模板。不记上次的选择。
- 点"模板"项：切到模板方式，并照常打开模板下拉框。点"HTML 自由设计"：切到 HTML 方式，模板项变灰（文字保留）。
- 点下方"从模板开始"的模板，或从模板库带着 `templateId` 进来：设置模板并切到模板方式。HTML 方式下，下方模板的选中框不显示。
- 点开始：`initial` 里带 `gen_mode`；HTML 方式下 `template_id` 传 `null`。
- `data-testid`：`gen-mode-template`、`gen-mode-html`、`gen-mode-help`。

### 11.2 引导和帮助

- 一个说明弹层（用 `overlay.tsx` 的 `Dialog`，带遮罩），内容：
  - 标题"两种生成方式"。
  - 左右两栏，各有：一张示例图（16:9）、名称、三四句说明。
    - 模板：选一套模板或让系统自动选，也可以导入自己的 PPT 模板；版面按固定版式排，稳定、快、风格统一；版面是固定的十几种。
    - HTML 自由设计：不用模板，模型按主题定一套配色和字体；每一页由模型设计，版面更灵活；大约多等 1–2 分钟，个别页面排不好时会自动改用固定版式。
  - 底部一句"两种方式生成的 PPT，都可以在网页和 PowerPoint 里改字。"和"知道了"按钮。
  - 说明文字里的用时等数字，以验收时实测的为准。
- 第一次打开首页时自动弹出，只弹一次。做法：`store/ui.ts` 里加一个持久化的 `guideSeen`（数字），代码里有常量 `GUIDE_VERSION = 1`；`guideSeen < GUIDE_VERSION` 时弹出，关闭时把 `guideSeen` 设成 `GUIDE_VERSION`。以后加 SVG 方式时把常量加 1，就会对所有人再弹一次。
- 首页的"？"按钮和大纲卡片"生成方式"旁边的"？"都打开同一个弹层。
- 示例图放在 `web/public/guide/`（两张，各不超过 200 KB）。用 `sample_contents()` 里同一页内容，模板方式（内置模板）和 HTML 方式各出一张。Phase 4 先用 G8 的结果，Phase 5 验收后换成最终的。

### 11.3 大纲卡片（`OutlineCard.tsx`）

- 在"页数"那一行下面加一行"生成方式"：两个选项"模板""HTML 自由设计"，样式和"配图"的选项一致，旁边一个"？"。`data-testid="gen-mode"`。
- 选模板时显示现在的"模板"行；选 HTML 自由设计时，这一行换成"风格"：一个可以编辑的单行文本，内容是 `style_brief`，空着时提示"留空由模型决定"；下面一行小字"由模型逐页设计，大约多等 1–2 分钟；排不好的页面会自动改用固定版式。"
- 写进 `outline.gen_mode`、`outline.style_brief`；`template_id` 保持 agent 给的或用户选的，切换方式时不清掉。
- 缺省按 `template` 显示。确认后不可改。旧对话里没有这些字段的大纲照常显示。

### 11.4 进度和其他

- `chat.ts`：处理 `tool_progress`，把最后一个同名且未结束的步骤的文字换成事件里的 `label`。
- `types.ts`：4.1、4.2 的类型，`Conversation.gen_mode`，`Outline.gen_mode`、`Outline.style_brief`。
- 5.2–5.4 的渲染、编辑、工具条。
- 界面设计稿（Figma）这一版没有更新，以这份文档为准。

## 12. 任务列表

每个阶段的任务都通过后，在本地提交一次，再进入下一个阶段。

### Phase 0 试验

不改产品代码，只动 `experiments/07-free-layout/`。

| 任务 | 内容 | 验收 |
|---|---|---|
| V1 风格 | 写风格调用的提示词和整理函数。用 3 个主题各调用一次，其中一个在风格说明里要求深色 | 3 套风格都合法（颜色、字体、对比度）；互不相同；深色那套确实是深色。配色和用时记进 REPORT.md |
| V2 扩大试验 | 把 `probe.py` 的页面来源换成 `sample_contents()`，底换成"纯色简约"加 V1 的风格（一套浅色、一套深色）。每套风格跑：10 种内容版式各一页（其中 `image_text` 那页带图片，用占位图）、2 页内容多的（字数接近版式上限）、5 种整页设计的页面（先封面，其余参考封面）。推理强度 low。再挑 4 页用 medium 跑一遍作对比。在脚本里补上第 7 节的修正和检查（可以先写在试验目录里，Phase 2 再搬进产品） | 每页记下：用时、token、写法问题、修正了什么、硬性和轻微问题。汇总成表写进 `experiments/07-free-layout/REPORT.md` |
| V3 渲染出来看 | 跑 `probe.py shot`。每页得到兜底页和模型设计的两张图；每套风格再拼一张总览图，看整份的风格是否统一。逐页把看得见的毛病列出来（重叠、出框、大片空白、对比度不够、风格和别的页差得远、装饰压住文字）。再把转换后的页面用现有的 `export_deck()` 导出成 PPTX（这时混排样式会丢，只看对象是不是原生的、位置对不对），在 WPS 里打开，改一段字、拖一张卡片 | 截图和导出的 PPTX 在 `experiments/07-free-layout/out/`，毛病清单和 WPS 里的结果在 REPORT.md |
| V4 结论 | 按下面的标准判断 | REPORT.md 里写明结论和依据 |

继续的标准（五条都满足）：
- 第 1 版没有硬性问题的页面不少于 70%。
- 重做一次后仍有硬性问题的页面不超过 20%。
- 截图里有明显毛病的页面不超过三分之一。
- 每套风格的 5 种整页设计的页面里，至少 4 种没有硬性问题，而且看起来是同一份 PPT。
- 导出的 PPTX 里，每段文字都在文本框里，卡片和线条都是形状，WPS 里能改字、能拖动。

不满足时可以改提示词或修正规则，最多 3 轮，每轮记下改了什么、数字怎么变。3 轮后仍不满足，就停下来报告，不进入 Phase 1。

另外要回答的问题，写进 REPORT.md：
- low 和 medium 的差别（质量、用时、token），默认该用哪个。
- 每页最常见的问题是什么，自动修正解决了多少。
- 深色风格有没有特别的问题。
- 参考封面有没有让其他整页设计的页面更统一（可以挑一套风格，不给封面再跑一遍对比）。
- 内容页只靠配色、字体、卡片样式，风格够不够统一。

把 V2 里 8 份以上有代表性的 HTML（内容页和整页设计的都要有，包括至少 2 份有问题的）存成测试夹具：`backend/tests/fixtures/free/*.html`，Phase 2 用。

### Phase 1 混排文字

开始前先留基准，后面的回归要用：`sample_contents()` 的 16 页样例导出一份 PPTX，并在网页里逐页截图。

| 任务 | 内容 | 验收 |
|---|---|---|
| R1 数据和量字 | 4.1、5.1、5.2 的 `measure.py` | 单元测试：各段字号不同、有段前距、有要点、有加粗片段时的高度；没有新字段时和 `paragraphs_height()` 的结果一致 |
| R2 网页渲染 | 5.2 的 `SlideView.tsx`、`types.ts` | `tsc`、`build` 通过；用 `e2e/` 脚本截一页混排的页面；旧页面的截图和基准一致 |
| R3 PPTX 导出 | 5.2 的 `pptx_export.py` | 单元测试：混排段落的 XML（字号、行距、段前距、片段的粗细和颜色、圆点颜色）；`deck_fonts()` 算上了段落字体和加粗；5.6 的两项回归 |
| R4 编辑器和工具条 | 5.3、5.4 | `e2e/` 脚本：在混排文本框里改一个字，局部加粗还在；新增一段，样式和上一段相同；粘贴带格式的内容只进文字；工具条改字号、颜色、加粗、字体的结果符合 5.4；普通文本框的行为不变 |
| R5 `patch_elements` | 5.5 | 单元测试：`set_text` 段落数不变、变多、变少三种情况；`set_style` 四种属性；模型设计的页面的 `content` 同步；普通文本框的结果不变 |
| R6 一致性复测 | 改 `v3.py` 的渲染，做一份含混排文本的测试 Deck | 网页和 WPS 里文字位置的最大偏差不超过 6 像素；WPS 里每段文字能改，局部加粗和颜色还在 |

### Phase 2 转换和检查

| 任务 | 内容 | 验收 |
|---|---|---|
| F1 解析 | 6.1–6.3 | 单元测试：每种元素；每条宽容规则；Phase 0 的夹具都能解析，结果和试验时一致 |
| F2 转回 HTML | 6.4 | 单元测试：所有夹具 `parse → to_html → parse` 结果相同；手动改过位置和文字的页面也能转 |
| F3 修正和检查 | 第 7 节 | 单元测试：加高、缩小、放不下三种情况；对比度；每一种硬性问题和轻微问题各有一个会触发的例子和一个不会触发的例子。放不下、重叠、横跨卡片、超出区域这几种在第 0 阶段的真实输出里没出现过，例子要手写 |
| F4 风格和正文区域 | 第 8 节、9.1 的整理函数 | 单元测试：`deck_template()` 对两种方式的结果，`PLAIN` 没被改动；风格整理函数的每条规则；内容页的系统元素和兜底页一致（10 种内容版式 × 浅色和深色两套风格）；整页设计的页面正文区域是整个画布；`big_image` 和正文区域太小时返回 `None`；现有的排版测试全过 |
| F5 导出能编辑 | 6.5 | 单元测试：用夹具拼出的页面（内容页和整页设计的各至少 2 页）导出后，检查脚本没有问题；往 PPTX 里故意放一张整页图片、把一个文本框换成图片时，检查脚本能报出来；模板方式的 16 页样例也通过 |

### Phase 3 生成和修改

| 任务 | 内容 | 验收 |
|---|---|---|
| G1 风格调用 | 9.1、9.6、9.7 | 单元测试（模型调用换成假的）：输入的字段；结果经过整理；失败时用默认风格。真实调用 1 次，记下用时和 token |
| G2 设计调用 | 9.2–9.4、9.7 | 单元测试（假的）：两种页面的输入 JSON；重做时带上了问题和上一版；封面作参考；日志的字段。真实调用内容页和封面各 1 页 |
| G3 同时做几页 | 9.5、7.4 | 单元测试（假的设计函数）：全部成功；第 1 版有问题、第 2 版通过；两版都不行时用兜底页；超时；总时限；取消；封面先于其他整页设计的页面；结果按页码顺序 |
| G4 生成方式的存取 | 4.3、10.1、10.4 | 单元测试：旧库补列；第一条消息带 `gen_mode`；确认大纲后的 `conv.gen_mode` 和 `conv.template_id`；大纲的 schema 和 `clean_outline()`；状态块 |
| G5 `write_slides` | 10.2 | 单元测试（假的）：`template` 时不发起任何新调用，结果和改动前一致；`html` 时事件的顺序、`tool_progress`、`fallback` 的内容、Deck 里的 `gen_mode`、`template_id`、`theme`、`style`、`free` |
| G6 修改工具 | 10.3 | 单元测试：`update_slide` 的各种情况（原版面上改、重新设计、改成固定版式、模板方式下传 `free` 报错）；`add_slide`；`set_deck_style` 表里的五行；`get_deck`、`get_slide` 的新字段；切换后 `conv` 的字段 |
| G7 提示词 | 10.5 | 单元测试：提示词里的关键规则。真实调用：`conv.gen_mode` 是 `html` 时大纲的 `gen_mode` 是 `html` 而且有 `style_brief` 和 `template_id`；是 `template` 时也都有 |
| G8 真实生成 | 用 `sample_contents()` 的内容直接调用 `write_slides`（不经过 agent），`html` 方式，浅色和深色各一次 | 每次：需要设计的页面里模型设计成功的不少于 80%；总用时不超过 150 秒；没有重叠和出框（截图）；整份的风格统一（总览图）；导出的 PPTX 通过 6.5 的检查脚本。另外做三件事：(1) 同一份样例用 low 和 medium 各跑一遍，逐页看图比较，记下用时和 token；(2) 统计"卡片里空了四成以上"的页面有几页；(3) 用一个没有风格说明的主题跑一次风格调用，确认是浅色。两张总览图和这些数字交给评审方，默认的推理强度由评审方和用户定。参考的判断：medium 比 low 少 2 页以上有明显毛病，或者有先后顺序的页面明显更好，而且总用时仍满足第 13 节的标准，就用 medium |

### Phase 4 界面

| 任务 | 内容 | 验收 |
|---|---|---|
| U1 首页的选择 | 11.1 | `e2e/` 脚本：默认是模板；两个选项只能选中一个；选 HTML 后开始，后端收到 `gen_mode: "html"` 且没有 `template_id`；点下方模板会切回模板方式；从模板库进来是模板方式 |
| U2 引导和帮助 | 11.2 | `e2e/` 脚本：清空浏览器存储后打开首页会弹出；关闭后刷新不再弹；点"？"能再打开；把 `GUIDE_VERSION` 临时加 1 会再弹一次。截图：界面字号 100% 和 125% |
| U3 大纲卡片 | 11.3 | `e2e/` 脚本：显示首页选的方式；能切换，模板行和风格行跟着变；改了风格说明后确认，后端收到的大纲带着修改；确认后不可改；旧大纲照常显示 |
| U4 进度 | 11.4 | 生成时步骤文字随进度变化；页面按顺序出现；点停止能停 |

### Phase 5 收尾

| 任务 | 内容 | 验收 |
|---|---|---|
| C1 验收 | 第 13 节 | 全部达标，或者如实写明哪项没达标、差多少 |
| C2 回归 | | 后端测试全部通过；`npx tsc -b`、`npm run build` 通过；旧对话能打开、编辑、导出；`e2e/ui_flow.py` 用模板方式跑一遍；用户现有的 `data/app.db` 的副本能正常启动（补列生效，旧对话都在） |
| C3 文档 | | README（新功能和限制）、AGENTS.md（当前版本、两种生成方式、混排文字规则、新的日志文件、新的 `e2e/` 脚本）、`.env.example`、PROGRESS.md 的 v0.3.1 一节如实填完；引导里的示例图换成最终的 |

## 13. 验收

三个场景。前两个选"不配图"，第三个用上传的图片当配图（不调用图像模型）：
1. 同一个主题两种方式各一份：`做一份10页左右的ppt，主题为：如果rsa被ai攻破以后有什么影响`。一份在首页选模板（自动选择），一份选 HTML 自由设计。
2. HTML 自由设计：`做一份12页左右的ppt，介绍国产大飞机C919的研制历程和现状`。
3. HTML 自由设计，上传资料：自己准备一份 2–3 页的文字资料和 2 张图片（自己生成的占位图或自己拍的图，不用别人的素材），让 agent 按资料做 8 页左右，配图方式选"用我上传的图片"；在风格说明里要求深色。这一份用来检查导出后图片能不能移动和替换。

每份导出 PPTX，统计脚本和截图脚本放在 `e2e/`（本机用）。

| 项 | 标准 | 怎么量 |
|---|---|---|
| 能不能生成完 | HTML 方式的 3 份都生成完，中途不需要重发 | 对话记录 |
| 设计的成功率 | 3 份合计，需要设计的页面里不少于 80% 带 `free` | 读 Deck JSON |
| 版面 | 没有文字出框、文字重叠、装饰压住文字 | 逐页截图目视，问题页列出来 |
| 风格 | 每份内部各页的配色和字体一致；3 份的配色各不相同；场景 3 是深色 | 总览图目视；脚本列出每份用到的颜色和字体 |
| 内容 | 模型设计的页面上的文字包含 `content` 里的全部文字 | 用 7.3 的检查重跑一遍 |
| 可编辑（硬性） | 3 份 PPTX 的每一页都通过 6.5 的检查脚本。在 WPS 里每份抽 3 页：改一段字、改字号、拖动一张卡片、改一个形状的颜色、删一个元素，保存后重新打开都还在；局部加粗和颜色还在。场景 3 另外移动一张图片、替换一张图片。用户最看重的是改文字和调整图片的位置，这两项必须实际做 | 检查脚本跑全部页面；人工每份 3 页，截图 |
| 网页和 PPTX 一致 | 换行一致（每个文本框的行数相同），文字起点（顶边，加上按对齐方式的左边 / 中线 / 右边）的偏差：垂直居中的文本框不超过 8 像素，其余不超过 6 像素（第 8 轮改：评审方按对齐方式分开看了 Phase 5 复核后的报告，顶对齐的大字只差 0–1 像素，垂直居中的差 3–7 像素，WPS 垂直居中时的算法和浏览器不同，记为已知差异）；单行文字右端因字宽多出的部分只记录，不算偏差（Phase 5 复核后改，原标准是"文字位置的最大偏差不超过 6 像素"） | `v3.py`（`lines_same`、`start_dev`、`width_diff`），至少量一份 |
| 用时 | HTML 方式的 `write_slides` 比场景 1 的模板方式多不超过 120 秒 | 工具的起止时间 |
| 和模板方式的区别 | 模型设计的内容页里，至少一半有大小不等的卡片或带局部样式的段落 | 脚本统计：`role=free`、宽不小于 120、高不小于 60 的矩形里，最大和最小的面积相差 15% 以上；或有带 `runs` 的段落 |
| 用量 | 记下每份的调用次数、输入和输出 token、重做和兜底的页数 | `design_calls.jsonl` |
| 留白（只记录，不算达标线） | 记下每份里"卡片里空了四成以上"的页面有几页 | 脚本统计加看图 |

入口和引导（各做一次并截图）：
- 第一次打开首页弹出引导；关闭后不再弹；"？"能再打开。
- 首页两个选项只能选一个；大纲卡片显示所选的方式，并且能切换。
- 在大纲卡片上从 HTML 切到模板再确认：生成的是模板方式的 PPT，用的是卡片上显示的模板。

修改（在场景 1 的 HTML 那份上做，每项做一次并截图）：
- 用对话改一页里的一句话：只有那个元素变了，其他元素的位置没变。
- 让一页"换个排法"：版面变了，文字没变。
- 把一页改成固定版式：这一页没有 `free` 了，其他页不变。
- "整体换成暖色调"：风格说明和配色变了，所有页面重新设计。
- "套用某个内置模板"：整份变成模板方式，内容不变；再说"改成 HTML 自由设计"能变回来。
- 手动改一个混排文本框里的字，再导出：局部样式还在。

对照图（场景 1 的两份逐页并排）和三份 HTML 方式的总览图存到 `e2e/out/v031/`，供评审和用户看。

PowerPoint 里的显示和编辑本机验证不了，在 PROGRESS.md 里写"没验证"，留给用户。"可编辑"这一项不达标时，整版不算通过。

## 14. 测试清单

- `tests/test_richtext.py`（新）：量字、`patch_elements` 的混排规则。
- `tests/test_export.py`：混排段落的 XML；普通段落的 XML 不变；`deck_fonts()`；6.5 的检查脚本（通过和不通过的例子）。
- `tests/test_free_layout.py`（新）：解析、转回 HTML、修正、检查、`deck_template()`、风格整理、系统元素和正文区域。夹具在 `tests/fixtures/free/`。
- `tests/test_free_design.py`（新）：风格调用和设计调用的输入、重做；同时做几页的各种结果。模型调用一律换成假的。
- `tests/test_agent.py`：大纲 schema、状态块、提示词；`write_slides`、`update_slide`、`add_slide`、`set_deck_style` 在两种方式下的行为。
- `tests/test_conversations.py`：旧库补列；第一条消息和确认大纲时 `gen_mode` 的存取。
- `tests/test_layout.py`：现有测试全过（证明模板方式没变）。
- `tests/test_live.py`（真实调用，手动跑）：风格调用；内容页和封面的设计；两种方式下的大纲。
- 前端：`npx tsc -b`、`npm run build`。
- 端到端（`e2e/`，本机）：首页的选择、引导、大纲卡片、进度、混排文本的编辑和工具条、验收的统计和截图。

## 15. 备注

- **为什么不让 agent 直接写 HTML**：一份 12 页的 HTML 大约 4–6 万字符，放在一次工具调用的参数里太长；逐页调用又要每次重发整个对话。分开做可以几页同时进行，失败也只影响一页。
- **为什么内容页的标题和页码由系统放**：页码要靠 `role = page_number` 在增删页面后重新编号；标题位置由系统放，各页才一致。封面这类页面没有页码，所以整页交给模型。
- **为什么换风格要重新设计**：模型选的颜色是按当时的底色定的，换到深浅相反的配色后会对不上。
- **各页的一致性**：靠同一套配色字体和卡片样式、封面作参考、系统放的标题来保证。Phase 0 的总览图如果显示各页风格差得太远，在 REPORT.md 里提出来，不要自己加大改动。
- **没有背景图**：HTML 方式这一版不生成背景图，也不调用图像模型做装饰。
- **图片**：HTML 方式支持在页面里放配图。验收的场景 3 带图片，用来检查导出后图片能不能移动和替换；其余场景不配图。带图片的页面在 Phase 0 和单元测试里也要覆盖。
- **表格**：仍然用文本框和线条拼，不做 PPT 原生表格。每一格都能改字。
- **图标**：导出后是图片，这是"能编辑"的唯一例外，模板方式一直是这样。用户已确认可以接受。
- **v0.3.2、v0.3.3 会用到的东西**：`gen_mode`（以后多一个 `svg`）、引导弹层的版本号、`to_html()`、`design` 字段。这一版不要为它们预先写代码。
- **文档和实测不一致时**：先改这份文档，再往下做，并在 PROGRESS.md 里记一笔。

## 16. 验收之后追加的改动（用户试用后，评审方查过原因）

给人看的写法见 `docs/todolist-v0.3.1.md` 的"验收之后追加的改动"第 9–12 条。分两个提交：A（16.1–16.3）、B（16.4）。

### 16.1 输入框粘贴图片

- 现状：`Home.tsx` 和 `Composer.tsx` 的输入框只支持拖入和"上传文件"。
- 做法：`web/src/lib/paste.ts` 的 `pastedFiles(clipboardData)`：剪贴板里有 `text/plain` 的非空文字时返回 `null`（按文字粘贴，Excel 复制时剪贴板里也会带一张单元格的图）；否则取 `files`（没有时从 `items` 里取 `kind == file` 的），交给 `renamePasted()`：没有文件名或叫 `image.png` 等的改名为 `粘贴的图片-HHMMSS.png`（同一秒多张加 `-2`、`-3`）。两处输入框 `onPaste` 里拿到文件就 `preventDefault()` 并走各自的上传；`Composer` 的上传也加上首页那条老格式检查。
- 验收：`e2e/r7_paste_wrap.py BASE paste`。

### 16.2 大纲卡片上的选项被截断

- 现状：上一轮把"生成方式""配图"两组按钮改成 `inline-flex shrink-0` 加 `whitespace-nowrap`，配图 4 个选项时最后一个被卡片裁掉。
- 做法：按钮组是 `inline-flex min-w-0 max-w-full flex-wrap`，按钮保留 `whitespace-nowrap`：放不下时整个按钮换行。
- 验收：`e2e/r7_paste_wrap.py BASE wrap CONV`：对话栏 400 像素（界面字号 125%）、有上传图片时，每个选项都在卡片内、高度一致（文字不折行）、在按钮中心真实点击能选中。截图。
- 顺带修的：试用中模型给的大纲把一页直接放进了 `sections`（没有 `slides`），大纲卡片渲染时报错、整页空白。`clean_outline()` 把这种项并进前一节；前端对旧数据同样处理。

### 16.3 读取网页失败时自己抓

- 现状：`web_fetch` 只走 `deepseek.fetch()`；`https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214` 它 0.16 秒返回 `http_404`，评审方实测页面存在，直连 16 秒连接超时，经 `OPENAI_PROXY_URL` 2.9 秒 200。
- 做法：`services/webfetch.py` 的 `fetch_page(url)`：
  - 先直连（`trust_env=False`，连接超时 4 秒），`httpx.TransportError`（连不上、超时）再走代理。代理来自新配置 `WEB_FETCH_PROXY`：空 = `OPENAI_PROXY_URL`，`off` = 不走代理。
  - 安全：只允许 http / https；主机解析到私有、回环、链路本地、保留、组播地址的拒绝（`localhost`、`*.local` 直接拒绝；本机解析不了的交给代理）；重定向手动跟随，最多 5 跳，每一跳都检查；响应体上限 5 MB；只处理 `text/html`、`application/xhtml+xml`、`text/plain`，别的返回说明。
  - 正文：lxml 去掉 `script / style / noscript / nav / footer / header / aside / form / svg / iframe` 等，标题转成 `#`，段落、列表（`- `）、表格（每行 `a | b`）、代码块（```）转成文字；正文不到 200 字时报"页面可能要靠脚本才能显示内容"。字符集按响应头、再按 `<meta charset>`，默认 UTF-8。
  - 记录：每次尝试写 `data/search_calls.jsonl`，`endpoint` 是 `fetch_direct` / `fetch_proxy`。`scripts/search_usage.py` 把它们单列为 `own_fetch`，不算进 DeepSeek 的 `search / fetch / failed / billable`。
- `web_fetch`：DeepSeek 失败（或返回空正文）时调用 `fetch_page`；两边都失败时把两边的原因一起报。截断规则不变（8000 字）。返回加 `via`（`deepseek` / `direct` / `proxy`）。
- 验收：`tests/test_webfetch.py`（`httpx.MockTransport`）；真实调用上面两个网址。

### 16.4 配图来源多选、图要够用

查到的原因（同一句需求、同一张上传图，对话 `fefff01f` / `f735e669` / `bbd9cc15`）：大纲在用户选配图方式之前就定了（有上传图时 agent 填 `image_mode=user`，只给 1 页写了 `visual`，用户改成 news / ai 后每页的版式和 `visual` 不变）；news 时 `find_news_images` 的 `count` 只有 3、用了 120 秒、返回 0 张（30 条结果里 16 条被 `is_domestic()` 丢掉，搜索词被改写成泛词，下载 14 张候选，`choose()` 排除图表和带字的图，选中 0 张）；ai 时只调用了 1 次 `generate_image`（封面背景）。

做法：
- **来源**：大纲和确认请求用 `image_sources`（数组，`user` / `web` / `ai`，空数组 = 不配图），`OUTLINE` 的必填项用它替换 `image_mode`。`tools_flow.outline_sources()` 兼容旧数据（`user→[user]`、`news→[web]`、`ai→[ai]`、`none→[]`），`clean_outline()` 换算后去掉 `image_mode`。不加数据库列：确认时 `conversations.image_mode` 存逗号分隔的来源（`""` = 不配图），`conv_sources()` 读回（旧值同样换算）。状态块写"配图来源：……（image_sources=[...]）"。`propose_outline`：agent 没给时，有可用的上传图片就是 `[user]`，否则 `[]`；没有上传图片时去掉 `user`。
- **工具按来源提供**：生成阶段（还没有 Deck）`find_news_images` 只在来源含 `web` 时提供，`generate_image` 只在含 `ai` 时提供；Deck 生成以后用户在修改里要图，两个都提供。`generate_image` 每份（上一次确认大纲以来）最多 4 张，对话总上限 8 张不变。
- **大纲卡片**：`配图` 一行是多选按钮（`data-testid="image-sources"`，按钮 `data-value`、`aria-pressed`）：我上传的图片（有上传时才显示）、网上找图、AI 生成；都不选时旁边显示"不配图"；选中网上找图、AI 生成时各显示一句提示。按钮组和"生成方式"一样可以整个换行（16.2）。旧大纲按 `image_mode` 换算后显示。确认时发 `image_sources`，不再发 `image_mode`。
- **大纲里的配图安排**（`prompts.SYSTEM` 第 4 步）：`OUTLINE_SLIDE` 加 `visual_kind`（`photo` / `figure` / `illustration`）。凡是配一张图有助于理解的内容页都写 `visual` 和 `visual_kind`，不看来源；内容页约三分之一到一半有图，纯数据对比的页面不硬配；这些页面用 `image_text` 或 `big_image`。`image_sources` 的默认值按需求文档的规则写进提示词。
- **确认后取图**（`SYSTEM` 第 5 步）：先放上传的图；选了 web 时 `find_news_images` 调一次，`count` = 还缺图的 photo / figure 页数（最多 10），有 figure 时 `allow_figures=true`；选了 ai 时给还缺图的 illustration 页调用 `generate_image`，最多 4 张，先内容页再封面背景（实测后补充：大纲里 illustration 页不到 2 页时，从还缺图的概念、场景类内容页里再挑，凑够 2–4 张；AI 图只画示意，不冒充官方截图、图表和真实照片。原因：第一次实测同一句需求时 agent 把 3 页都标成 figure，选了 AI 生成却一张没画；第 4 步也补了一句"讲原理、场景、影响的内容页适合 illustration"）；没选的来源不用；还是没有图的页面换成不带图的版式；最后的回复说明用了几张图、各来自哪里，比计划少时说明原因。
- **`find_news_images`**（工具名不变）：
  - 参数：`topic`、`count`、`allow_figures`。`foreign` 去掉了：现在所有网站都找（旧对话里带 `foreign` 的调用记录不受影响，参数多了会被忽略）。
  - 改写搜索词（`plan_queries`，推理强度 low）：至少 2 个搜索词原样保留主题里的专名（产品名、版本号、项目名、地名、人名），不改写成泛词。
  - 不再按域名丢结果：每个结果页先过 `webfetch.check_url()`（不访问内网）；国内站直连；其他站先直连（连接超时 3 秒），连不上时用 `webfetch.proxy_url()` 的代理（16.3），没配代理就跳过；这一页的图片走同一条路。
  - 候选最多 12 张，缩略图长边 384 像素，挑图调用推理强度 low；下载阶段的时限 45 秒，整个工具的目标是 90 秒内。`tool_progress`：正在搜索 / 正在下载 / 正在挑图。
  - 挑图规则 `pick_rules(count, allow_figures)`：`allow_figures` 为真时，与主题直接相关的官方图表、评测对比表、折线图、产品界面截图可以选（图里有文字也可以）；否则只选照片，排除带大字的图、数据图表、信息图、海报、网页截图。两种都排除广告、logo、二维码、头像、带水印或台标的图、来自无关文章的图、PPT 页面或文档截图。
  - 返回里带 `stats`：`pages_found`（搜到的网页）、`candidates`（下载到的候选）、`picked`（选中）、`queries`、`seconds`；0 张时 `note` 说明是没有候选还是都被排除了。
- **HTML 方式的检查**（`free.check()`）：这一页给了图片，设计结果里没有用到它（没有同一 `asset_id` 的图片元素），算硬性问题，按 7.4 重做。

验收：见第 13 节之外的这一轮验收（`PROGRESS.md`）：
- 真实调用（同一句需求和同一张上传图，图从 `data/` 只读复制；图像模型这一轮最多 4 次、low 质量）：我上传的图片 + 网上找图（HTML 方式）；我上传的图片 + AI 生成；都不选；卡片上改来源后确认；只有 `image_mode` 的旧大纲。
- 离线：来源换算、大纲 schema、提示词的关键规则、`allow_figures` 的两种规则、统计字段、按来源提供工具、每份 4 张、给了图没用上的检查。

### 16.5 第 8 轮小修

- **短字段超长不整份退回**：`schemas/content.py` 的 `_len()` 对短字段超长返回 `TooLong`（仍是字符串）：顶层的 `title`、`subtitle`、`caption`、`source`，以及上限不超过 16 字的嵌套字段（条目、步骤、栏的标题、label、表头、表格首列、stats 的 value / label）。`split_problems()` 把它们和硬性问题分开。`write_slides`：硬性问题（缺字段、版式不认识、条数不对、图片不存在、正文类字段超长）仍然整份退回；只有短字段超长时照常保存，结果里加 `too_long: {note, pages: [{page, slide_id, problems}]}`，让 agent 用 `update_slide` 只改这几页。HTML 方式下这些页先用兜底页（`pending_design: true`）、不做设计调用；`update_slide` 不带 `mode` 时，`free` 或 `pending_design` 的页面都由模型设计。`update_slide` 本身仍按全部规则检查。依据：第 7 轮的 9 次 `write_slides` 有 4 次因为一个字段超长被整份退回（caption、表头、两次条目标题）。
- **图要够大**：设计提示词（内容页和整页）加"每张图不小于画布面积的 30%；图表、对比表、截图这类带文字的图优先上下排、占满宽度"；检查加轻微问题"图片面积小于正文区域的 25%"（`free.IMAGE_MIN_AREA`）；主提示词加"figure 类的图文字多时用 big_image"。依据：第 7 轮"上传 + 网上找图"第 9 页的官方对比表只有 488×210（页面宽度的 38%，正文区域的 18%）。Phase 0 夹具的轻微问题清单比较时忽略这条新检查。
- **读网页的安全检查**：`webfetch._public()` 改用 `ip_address(...).is_global`（原来 100.64.0.0/10 等共享地址会放行）；`news_images` 下载网页和图片都用 `safe_get()`：客户端不自动跟随跳转，网页地址、每张图片地址、每一跳跳转都过 `check_url`。
- **起点偏差**：见第 13 节，垂直居中的文本框放宽到 8 像素；`v3.py` 分开打印两类的最大值。

### 16.6 第 9 轮：HTML 方式整份一种底色

用户试用反馈：封面和结束页整页深蓝，中间的页面浅色，看起来像两种风格。评审方查到的原因：agent 在大纲的 `style_brief` 里写"深蓝封面、浅灰白正文"这类话（用户数据里 10 份 HTML 方式的 deck 有 7 份）；风格调用照它定了浅色的 `bg`，`brief` 里保留"封面以深海军蓝铺底"；整页设计照 `brief` 画了一个盖满画布的深色矩形，结束页参考封面也这样画。当时的代码上同一句需求跑 3 次大纲，有 1 次写的是"午夜蓝与冷白底"，两种底色并列。

- **提示词**：`SYSTEM`：`style_brief` 描述整份共用的一套配色，只写一种底色；不写"封面深色、正文浅色""两种底色交替"，也不把两种底色并列；只有用户明确要求封面用不同底色时才写，写成"封面单独用××底"。`STYLE_PROMPT`：整份只有一种底色，`brief` 只描述这一套共用的配色；`cover_bg` 的规则。`DESIGN_FULL`：底色已经由系统铺好，不要用形状盖住画布的一半以上，也不要用大色块把页面换成另一种底色。
- **检查**（`free.check()`，新参数 `page_bg`，`process()` 传入页面底色）：整页设计的页面里，有矩形或椭圆（不透明度不低于 0.5，淡色罩层不算）盖住画布 50% 以上（`FULL_COVER_MAX`），而且深浅（亮度 < 0.18 算深）和页面底色不同，算硬性问题，按 7.4 重做一次，还不行用兜底页。问题写明"底色已经由系统铺好，不要用大色块盖住整页"。内容页不做这条检查。
- **封面单独用一种底色**：风格调用的输出加 `cover_bg`（`#RRGGBB` 或空串，schema 里必填、可以是空串）。`sanitize_style()` 不合法时置空；`call_style()` 在 `style_brief` 里没有"封面"二字时也置空。有值时 `deck_template()` 把封面的背景色设成它（结束页按 `BG_FALLBACK` 沿用封面，目录、章节页和内容页仍用 `bg`），`make_ctx()` 按这个底色算文字和强调色，整页设计的规格和兜底页都一样。存在 `deck.style.cover_bg`；旧 deck 没有这个字段，按空处理（所有页面同一个底色）。只换字体（`restyle_html()` 不发风格调用的分支）时保留原来的 `cover_bg`。
- 验收：离线测试 `tests/test_round9.py`；真实调用见 PROGRESS.md。
