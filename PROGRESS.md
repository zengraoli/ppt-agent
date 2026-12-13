# ppt-agent v0.1 进度

状态只有三种：**通过** / **不通过** / **没验证**。没跑过的不写通过。

说明：文中提到的 `e2e/` 浏览器端到端脚本只在开发机本地使用，没有随仓库发布；需求和技术方案在 `docs/` 下。

## 环境说明（影响验收方式）

- **本机没有真正的 Microsoft PowerPoint。** `PowerPoint.Application` 和 `KWPP.Application` 两个 COM 类都是 WPS（12.1.0.29690）的兼容接口。开发时"在 PowerPoint 里打开"的验收用 WPS 代替；之后由**用户在装了 PowerPoint 的电脑上确认**：`e2e/out/x2/deck_embed1.pptx`（嵌入字体版）能打开、文字能修改。
- 字体文件不进仓库，用 `python scripts/fetch_fonts.py` 下载（本机直连可用，失败时加 `--proxy http://127.0.0.1:7890`）。

## 图像模型调用记录

上限 60 次。明细在 `experiments/image_calls.jsonl`（Phase 0）和 `data/image_calls.jsonl`（应用运行时）。

| 阶段 | 次数 | 用途 | 累计 |
|---|---|---|---|
| Phase 0 V1 | 6 | 莫兰迪水彩模板两轮（第一轮安全区不达标，改提示词后重做），sunburst medium | 6 |
| Phase 0 V4 | 3 | 参考图生成模板，sunburst medium | 9 |
| Phase 3 A5 | 4 | AI 配图（二十四节气），flare low | 13 |
| Phase 5 T2 | 3 | 模板工坊生成"深蓝科技"，sunburst medium（后来转为内置模板） | 16 |
| Phase 5 T3 | 3 | 对话里按参考图生成模板，sunburst medium | 19 |
| Phase 7 C4 | 2 | 端到端验收《浮游花园》的 AI 配图，flare low | 21 |

合计 21 次（上限 60），全部成功；sunburst 只用 medium，flare 只用 low。

## Phase 0 技术验证

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| V1 模板背景生成 | 通过（封面差 0.4 个百分点，见说明） | `experiments/01-template-gen/gen_template.py` 生成 3 张背景；`safe_area.py` 程序计算最大干净矩形；肉眼检查无文字、风格一致；V3 的样例 deck 用这套背景拼成 9 页并导出 | 第二轮：封面 54.6%（含 1 格外扩余量；不含余量 57.7%），章节 54.5%，内容页 77.4%（81.3%）；3 张 has_text=false；总耗时 67 s（图像 17+17+17 s）；每张 924 output image tokens。第一轮按原文档写法只有封面 37%、内容 67%，已改文档 |
| V2 字体嵌入 | 通过（仅 WPS） | `experiments/02-font-embed/`：霞鹜文楷（本机未安装），直接写包（整字体 / 子集）和 COM 另存两种方式；字体卸载后用 COM 渲染，与装字体时的渲染比较；COM 打开、改字、保存 | 见下方 2×2 表 |
| V3 排版一致性 | 通过（浏览器 vs WPS；PowerPoint 没验证） | `experiments/03-layout/v3.py`：手写 9 种版式 Deck JSON；Chromium 渲染 + DOM 溢出检查；导出 PPTX（嵌入子集字体）用 WPS 渲染；每个文本元素用唯一颜色，比较墨迹包围盒 | 38 个文本元素，最大偏差 4 px（限 12.8 px）；溢出 0、重叠 0 |
| V4 参考图生成模板 | 通过 | 用稻壳样例第 1 页的渲染图（只读，渲染到仓库外 `D:\tmp`，未进仓库）作参考图走 edits 分支 | 3 张均无文字；原图的"莫奈花园"、英文段落、"熊猫哒哒"角标都没带出；风格（水彩刷痕 + 细金框）接近；封面 52.1%、内容页 80.4%；耗时 62 s |
| V5 新闻取图 | 通过 | `experiments/05-news-images/news_images.py`，10 个主题 | 8/10 主题 ≥ 3 张（首版只搜一次 8 页时 6/10，改为两次搜索最多 16 页）；失败分布：图片被尺寸/体积过滤导致页面无可用图 36、连接失败 5、HTTP 403/412/404/521 共 8、无 img 标签 6、图片下载失败 23 |

### V2 结果表（字体未安装时打开）

| 方式 | WPS：按嵌入字体显示 | WPS：可编辑 | PowerPoint |
|---|---|---|---|
| 直接写包，整字体 | 是（与装字体渲染差 0.28，回退字体差 3.9） | 是（非只读，改字后字体仍是 LXGW WenKai，可保存） | 没验证（本机无 PowerPoint） |
| 直接写包，子集 | 是（修正前否：子集清掉了 OS/2 码页位，WPS 回退宋体；修正后差 0.28） | 是（子集外的新字符会回退） | 没验证 |
| COM（WPS）另存 | 是（需先把字体装进系统，并在 presentation.xml 设 embedTrueTypeFonts="1"） | 是 | 没验证 |

文件体积：无嵌入 28 KB；直接写包整字体 12.9 MB；直接写包子集（仅用到的字）65 KB；COM 另存 657 KB（顺带嵌入了 Calibri 4 个字重）。常用字子集（GB2312 一级 3755 字 + ASCII + 标点）：霞鹜文楷 1.7 MB，思源黑体每字重 1.2 MB，思源宋体 Bold 1.6 MB。结论：用直接写包 + 子集，不启用 COM 备选。

### Phase 0 对 todolist-task-v0.1.md 的修改

1. 2.1：本机没有 PowerPoint，两个 COM 类都是 WPS；新增 Playwright 说明。
2. 2.2：补充图像模型实测耗时和 token 用量。
3. 2.6：`.fntdata` 是 EOT；直接写不压缩 EOT 可行；子集必须保留 OS/2 码页位；体积数据。
4. 5：排版一致性改为已验证，补充浏览器和 PPTX 共同遵守的渲染约定（固定行距、悬挂缩进、段间距等）。
5. 8.2：bg_prompts 不写构图；构图约束改成按角限定尺寸（原"边缘 12%"在几何上达不到 75% 验收线）；安全区改为程序按像素计算（模型给的偏保守），模型只判断 is_dark / has_text。
6. 9.4：改为两次搜索、最多 16 页；挑图排除图表；记录 V5 数据。
7. 11.1：思源用 Noto Sans SC / Noto Serif SC 的 TTF 静态实例；得意黑 family 名是 `Smiley Sans Oblique`；字体文件不进仓库，用脚本下载。
8. 11.2：子集字符集用 GB2312 一级 3755 字代替"常用 3500 字"；COM 备选不启用。

## Phase 1 后端骨架

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| B1 仓库初始化、配置、健康检查 | 通过 | `git init`；README、Apache-2.0 LICENSE（官方原文）；`python -m uvicorn app.main:app --port 8000` 启动后 `curl /api/health` | 返回 `{"status":"ok",...}` |
| B2 建表和对话 CRUD | 通过 | `pytest tests/test_conversations.py`：新建、列表、改名、删除、消息级联删除 | 3 个用例通过 |
| B3 OpenAI / DeepSeek 客户端 | 通过 | `pytest -m live tests/test_live.py`：OpenAI 走 `OPENAI_PROXY_URL`（只挂在 OpenAI 的 httpx 客户端上，`trust_env=False`），DeepSeek 直连 | 3 个连通性用例通过（文本、structured output、search+fetch），6.3 s |
| B4 文件上传和解析 | 通过 | 离线：`pytest tests/test_files.py` 生成 PDF/DOCX/PPTX/XLSX/CSV/MD/TXT/PNG/JPG 样例逐个上传；实测：uvicorn 运行时上传同一批样例 + 只读引用的 `大纲.docx`、`代码.txt` 和一张模板截图，用真实模型生成摘要和图片用途 | 12 个文件全部 ready；长文档摘要由模型生成（短于 1500 字直接用原文作摘要）；模板截图被判为 template_ref；`.doc` 返回 400"不支持老格式…请另存为新格式"；扫描版 PDF 返回"没有文字层"；GBK 编码 TXT/CSV 正确识别 |

## Phase 2 前端骨架

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| F1 应用外壳 | 通过 | `web/`：React 19 + TS + Vite 8 + Tailwind v4，组件按 shadcn 方式自写（Radix 原语，MIT）；配色、字号取自 Figma 变量（board #17332d、laser #e2382c、Noto Serif/Sans SC）。`e2e/f1_f2_chat.py`（Playwright）：首页输入主题→点"开始"→跳到 `/c/:id` 并发出消息 | 新建对话并收到回复；刷新后消息仍在；无控制台错误。npm 依赖用 `--before=2026-11-28` 安装（避开 7 天内的新版本）；许可证扫描：无 GPL/AGPL（jszip 为 MIT/GPL 双许可，按 MIT 使用） |
| F2 对话区和 SSE | 通过 | 同上脚本：需要搜索的问题，观察流式文字、工具步骤、来源链接；再发长文请求，4 秒后点停止 | 回复 7.2 s 完成，显示 2 个工具步骤（✓ 搜索：…），>3 步自动折叠；停止后出现"（已停止）"，可继续发送 |
| F3 SlideView、缩略图、deck 加载 | 通过 | `scripts/seed_sample_deck.py` 把 V3 的 9 版式 Deck JSON 存入数据库；`e2e/f3_deck_view.py` 打开对话，逐页点击缩略图，检查画布里每个文本框是否溢出并截图 | 9 张缩略图、9 页全部渲染；溢出 0；字体 Noto Sans SC 400 / Noto Serif SC 700 已加载；无控制台错误 |

## Phase 3 排版和生成

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| L1 排版引擎和 9 个版式 | 通过 | `pytest tests/test_layout.py`：9 版式 × 最少/最多内容 × 3 套模板（纯色简约、莫兰迪水彩、雾彩纸境），检查不溢出、不出画布、文本/图片互不重叠、卡片文字在卡片内；`experiments/03-layout/v3_engine.py` + `v3.py` 用引擎生成的 deck 重跑 V3（浏览器 vs WPS） | 57 个用例通过；V3 重跑 4 组（3 套模板最多内容 + 1 组最少内容）最大偏差 4 px、溢出 0、重叠 0。修正：章节编号改成顶部对齐的贴身文本框（底部对齐的大字在两种渲染器里差 13 px）；V3 脚本的 DOM 溢出检查改用 offsetHeight（scrollHeight 会把字形超出行框的部分算进去） |
| A1 agent 循环和工具 | 通过 | 实测：问"2026 年诺贝尔物理学奖颁给了谁"、"DeepSeek 最近发布了什么模型" | 调用 web_search 后回答并列出 Markdown 来源链接；7 s 左右完成 |
| A2 澄清 | 通过 | `e2e/a2_clarify.py` 4 个输入（2 个含糊、2 个信息充分）；`pytest tests/test_agent.py` 用假客户端验证代码层强制 | 含糊输入：各问 1 轮 2 题，回答后直接出大纲、不再提问；信息充分：不提问直接出大纲。单测：模型给 4 题被截成 3 题；问过一次后 ask_user 从工具列表移除 |
| A3 大纲 | 通过 | `e2e/ui_flow.py`（浏览器）：在大纲卡上双击改第 3 页标题、选"不配图"、确认；`e2e/api_flow.py`（接口）同样改标题；单测检查模型收到的状态块里是改过的大纲 | 改过的标题出现在生成的 PPT 里（浏览器和接口两种方式都验证）；确认前 write_slides 不在工具列表里 |
| A4 生成 | 通过 | `e2e/api_flow.py "做一份介绍大熊猫保护现状的科普PPT" none` | 10 页，6 种版式，同版式最长连续 2 页，溢出 0，每页备注 91–105 字；逐页推送 10 个 slide_ready；存为版本 1；生成耗时约 21 s |
| A5 配图 | 通过 | 同一脚本三种方式：news（C919）、ai（二十四节气）、user（上传一张图） | news：3 张新闻图（澎湃新闻 ×2、网易），图片下方带"图源：站点名"（修正后图片说明和图源并列显示）；ai：4 次 flare low 调用，4 页配图；user：只用上传的图，0 次图像调用（发现同一张图被用了 5 次，已在提示词里限制每张最多用 2 次）。浏览器截图检查图文页排版正常 |

## Phase 4 编辑和修改

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| E1 编辑模式和自动保存 | 通过 | `e2e/ui_flow.py --steps edit,edit_more`（浏览器）：双击标题改字、拖动正文、浮动条加粗和放大字号、替换图片（上传新图），等 3.5 s 后刷新页面再读后端数据；再测 Delete 删除、Ctrl+Z / Ctrl+Y、按版式新增页面、删除页面、改备注 | 刷新后：文字、样式（加粗 + 字号 +2）、位置（+99,+66 px，对应屏幕 60/40 px ÷ 0.6 缩放）、图片都保留；删除后元素 0 个，撤销后 1 个，重做后 0 个；新增页 10→11，删除后 10；备注已保存；首次手动修改生成"手动编辑"版本，之后自动保存覆盖它。修复：双击编辑文字后直接点别的元素时编辑内容丢失（编辑器在 blur 前就被卸载），改为切换选中前先提交 |
| E2 标注层和标注消息 | 通过 | `e2e/ui_flow.py --steps annotate`：第 3、5 页各在标题上落一个图钉写修改要求，一次发送（附带图钉截图） | 两页标题都按要求改了，其余 8 页完全不变，耗时约 12 s。修复：浏览器断开连接会中断 agent，留下没有结果的工具调用，导致之后每次请求都报错——agent 改成在后台线程运行，断开不影响；拼历史时丢弃不成对的工具调用；重新打开对话时如果还在运行会显示进行中并轮询 |
| E3 修改工具 | 通过 | `e2e/e3_targeted.py`：对话里说"第 3 页标题改成'栖息地在哪里'"，比较修改前后每页每个元素；`pytest tests/test_agent.py` 用假客户端测 patch_elements | 实测只有第 3 页的 title 元素变化，页数不变，版本 2→3；单测：同一轮两次修改只生成一个版本，其他元素完全不变；write_slides 内容超长时整份不保存并返回具体问题 |
| E4 版本历史 | 通过 | `e2e/ui_flow.py --steps versions`：打开版本列表、查看版本 1（只读预览）、返回、回退到版本 1；`pytest tests/test_agent.py::test_manual_save_versions_and_restore` | 回退后当前内容与版本 1 完全一致（去掉 id 后逐字段比较），版本数 2→3（回退生成新版本，历史保留） |

## Phase 5 模板

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| T1 模板库后端和页面 | 通过 | `pytest tests/test_templates.py`；`e2e/t1_library.py`：打开模板库、点卡片看预览、检查内置模板没有删除按钮、点"用这个模板做 PPT" | 内置 4 套（纯色简约、莫兰迪水彩、雾彩纸境、深蓝科技），每套预览出 3 张样例页；删除内置模板返回 403、页面上也没有删除按钮；自己生成的模板可以改名和删除；选用后首页显示"模板：莫兰迪水彩" |
| T2 模板生成和模板工坊 | 通过 | `e2e/t2_workshop.py`：在模板工坊输入"深蓝科技风"描述生成，保存到模板库；单测用假图像模型验证流程（封面走文生图、章节和内容页以封面为参考） | 58.8 s 生成完成（要求约 2 分钟内），自动入库；三张背景均判为深色，文字自动用浅色。发现并修复：安全区检测把深色渐变底整片当成装饰（封面 22%），改成和局部背景比较后封面 67%、内容页 92%，其他模板也略有提高（莫兰迪封面 55%→59%）；所有模板的安全区用 `scripts/recompute_safe_areas.py` 重新计算 |
| T3 对话内按参考图建模板 | 通过 | `e2e/api_flow.py "照这张图的风格做模板，然后用它做一份 10 页介绍城市绿道建设的PPT" --upload 模板截图` | agent 调用 create_template（约 65 s，逐步显示进度），新模板"浅彩绿道"出现在模板库（来源：按图片生成），大纲和生成的 10 页 PPT 都用了这个模板；参考图里的"添加标题"、英文占位文字和图标都没有带出 |

## Phase 6 字体和导出

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| X1 字体库 | 通过 | `scripts/fetch_fonts.py` 下载 7 个家族 9 个字重（TTF + WOFF2 + OFL 协议文本，脚本逐个核对协议含 "SIL OPEN FONT LICENSE"），启动时同步到 fonts 表；`e2e/x1_fonts.py`：在编辑器里选中标题，逐个切换字体 | 字体菜单 7 项（思源黑体、思源宋体、霞鹜文楷、得意黑、站酷小薇体、站酷庆科黄油体、马善政毛笔楷书），每一项切换后 `document.fonts` 显示已加载，截图字形各不相同 |
| X2 PPTX 导出 | 通过（WPS；PowerPoint 由用户确认能打开、文字可改） | `e2e/x2_x3_export.py`：导出 10 页带图 PPT，用 COM（本机实际是 WPS）打开逐页检查；`pytest tests/test_export.py`：背景、文本框、备注、字体名（latin + ea）、所有 XML 部件严格解析 | WPS：10/10 页背景是图片填充（不是可选中的形状）、10/10 页文本框文字一致、10/10 页备注一致，改字后能另存；测试发现并修复 presentation.xml 里 `saveSubsetFonts` 属性重复（XML 不合法，WPS 能容忍、PowerPoint 很可能打不开）。本机没有 PowerPoint；用户在 PowerPoint 里打开 `deck_embed1.pptx` 确认能打开、文字能修改 |
| X3 字体嵌入开关 | 通过（WPS，本机未安装这些字体）；PowerPoint 里嵌入字体是否生效没验证（用户只反馈了能打开、能改字） | 同上脚本：嵌入 / 不嵌入两个文件都用 WPS 渲染，和浏览器渲染（放映页 1280×720）对比；只比较文本框区域 | 文本区域灰度平均差：嵌入 4.13，不嵌入 6.85；截图对比可见嵌入版与浏览器一致，不嵌入版回退到宋体/Arial。文件体积：不嵌入 8.8 MB，嵌入 11.4 MB（两种字体子集共约 2.7 MB）|
| X4 PDF、图片导出和放映 | 通过 | `e2e/ui_flow.py --steps export,present`：在导出菜单里分别下载 PPTX / PDF / 图片；新标签页打开放映，按两次右键、一次左键 | PDF 10 页（初版 PNG 页面 62 MB，改为 JPEG 后 1.7 MB），图片 zip 内 10 张 1920×1080 PNG；放映页码 3/10 → 2/10，Esc 关闭 |

## Phase 7 收尾

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| C1 上下文压缩和工具结果瘦身 | 通过 | `pytest tests/test_context.py`：构造 20 轮、每轮带大块搜索结果的对话，触发压缩；实测：另起一个 `CONTEXT_COMPACT_TOKENS=8000` 的后端，对已有大纲和 PPT 的对话连续提问 | 单测：前 14 轮被总结、标为已压缩，只发最近 6 轮原文；固定状态块里仍有已确认的要求、大纲、每页 slide_id 和标题；旧工具结果在历史里截到 500 字。实测：第 1 次提问后就触发压缩（34 条里 11 条被压缩，最后 52 条里 34 条），之后问"确认过的大纲里第 4 页标题"答对（从约1100只到近1900只），"把第 2 页标题改成……"只改了第 2 页 |
| C2 错误处理 | 通过 | `pytest tests/test_errors.py`：模拟 402 / 429 / 401 / 503 / 连不上，以及 DeepSeek 402；浏览器实测：用一个连不上的代理地址重启后端，发消息，再恢复后端点"重试" | 每种错误都给出对应的中文提示（402"余额不足"、429 单独说明、401"密钥无效"），错误存进对话、刷新后还在；重试不重复保存用户消息。实测提示"连不上模型服务（网络或代理问题）"，恢复后点重试得到正常回复。实测中代理偶尔对 CONNECT 返回 `404 NOTOK`，OpenAI 客户端重试次数从 2 改为 5、连接超时 20 s 改为 10 s |
| C3 文档 | 通过 | README（安装、配置、开发和单进程两种启动方式、使用、测试、已知限制）、AGENTS.md（常用命令和约定）；`.env.example` 追加新配置项；`pip wheel ./backend` 构建通过；`npm run build` 后用后端单进程访问 `/`、`/templates`、静态资源、模板背景 | 单进程模式下页面、SPA 路由、`/static/*.js`、`/assets/...` 均 200，未知 `/api/*` 返回 404。修正 README 里的 `pip install -e "./backend[dev]"`（不带 `./` 会被当成 PyPI 包名） |
| C4 端到端验收（课程汇报场景） | 通过（开发时用 WPS 检查；PowerPoint 打开和改字由用户确认） | `e2e/ui_flow.py`：首页输入"根据大纲和代码，做一份《浮游花园》生成艺术课程汇报。12 页左右，清新一点的风格，课堂汇报用。"并上传 `Downloads/ppt-11-23` 里的 `大纲.docx`、`代码.txt`（只读引用，上传副本在 `data/`，不进仓库）→ 在大纲卡上改标题、选 AI 配图 → 生成 → 编辑（改字、样式、拖动、换图）→ 两页标注一次发送 → 导出 PPTX / PDF / 图片 → 放映；`e2e/x2_x3_export.py` 用 WPS 检查导出的 PPTX | 12 页，生成 64 s，2 张 AI 配图；改过的大纲标题出现在 PPT 里；编辑刷新后都在；两处标注都改对、其余 10 页不变；PDF 12 页、图片 12 张；WPS 打开 12/12 页背景、文字、备注都对，可改字另存，嵌入字体版与浏览器渲染一致。发现并修复：首页选文件后附件丢失（FileList 在输入框清空后变空） |

## 完成标准对照

| 标准 | 结果 |
|---|---|
| 后端和前端都能启动，README 里有启动步骤 | 是：开发模式（uvicorn + vite）和单进程模式都验证过，步骤在 README |
| 从一句主题走完：提问、大纲确认、生成 10 页以上、网页里预览和编辑、标注修改、导出 PPTX | 是：A2（含糊主题会提问）、A3、A4（10 页）、E1、E2、X2 分别验证；C4 用一句话主题 + 资料完整走了一遍（12 页） |
| 导出的 PPTX 在 PowerPoint 里能打开，文字可编辑 | 通过：**用户在 PowerPoint 里确认** `e2e/out/x2/deck_embed1.pptx` 能打开、文字能修改（开发机没有 PowerPoint，无法自己验证）。开发时的替代验证：WPS 打开、文字是文本框可编辑、背景和备注正确、嵌入字体生效；python-pptx 能重新读取；所有 XML 部件严格解析通过，嵌入字体列表位置符合 ECMA-376 顺序。嵌入字体在 PowerPoint 里的显示用户没有单独反馈，仍算没验证 |
| 后端测试全部通过 | 是：`python -m pytest -q` 108 个通过（截至评审第 2 轮）（另有 3 个 live 连通性测试，单独运行也通过） |
| PROGRESS.md 如实填完 | 是 |

## 评审修改（第 1 轮）

截图在 `e2e/out/review/`（`python e2e/review_shots.py ...` 生成，不进仓库）。

| 项 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| R1 版面偏空、字偏小 | 通过 | `pytest tests/test_layout.py`（新增密度用例）；同一份 PPT 用 `scripts/relayout_deck.py` 按新排版重排后截图对比（review1_density.png）；V3 浏览器 vs WPS 复测 | 正文上限 24→30 px、卡片正文 20→24、卡片标题 26→30、内容页标题 40→44、封面标题 54→60；正文块、卡片行、目录、图文在标题下方的留白里按 38% / 62% 分配上下空白；卡片高度 = 内容高度（短内容卡片从固定 60% 区域高降到约 160 px）。最多内容的用例仍全部不溢出；V3 复测 3 组最大偏差 5 px、溢出 0 |
| R2 编号对比度 | 通过 | `pytest tests/test_layout.py::test_number_and_text_contrast`（4 套模板，目录和章节页）；review2_contrast.png | 程序取背景图安全区的平均色计算 WCAG 对比度。深蓝科技：编号 #10365A 1.3:1 → 强调色 #2CE4F2 10.4:1；莫兰迪水彩 2.3:1 → 3.1:1；雾彩纸境 2.5:1 → 3.1:1（主色加深到 ≥ 3:1）；纯色简约 5.5:1 不变。正文 / 次要文字同时保证 ≥ 4.5:1 |
| R3 新闻配图太少 | 通过 | `pytest tests/test_news_images.py`（新闻站点排前、候选不足时用更宽泛的词再搜）；实测同一主题（C919，10 页）review3_news.png | 搜索词改为"主题 新闻"、"主题"、"主题 新闻 图片"，结果按新闻站点白名单排在前面；候选少于需要的 1.5 倍时让模型给 3 个更宽泛的词再搜；提示词要求 count = 适合配图的页数（最多 10）。配图页 3 → 6（7 个内容页中 6 页有图），每张都标图源 |
| R4 sldSz 的 type="screen4x3" | 通过 | `pytest tests/test_export.py::test_all_xml_parts_well_formed`；review4_sldsz.png | 导出后 `<p:sldSz cx="12192000" cy="6858000"/>`，不再带 type |
| R5 浮动工具条遮挡内容 | 通过 | review5_toolbar.png；`e2e/ui_flow.py --steps edit,edit_more` 回归 | 工具条固定在画布上方的条带里（工具条底边 y=96，页面顶边 y=189），不再压在页面上；改字、样式、拖动、换图、删除、撤销重做、增删页回归全部通过 |
| README 单进程启动地址 | 通过 | 查看 README | `--host 0.0.0.0` 改为 `--host 127.0.0.1` |

## 评审修改（第 2 轮）

| 项 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| R6 e2e 导出步骤误点缩略图 | 通过 | `e2e/ui_flow.py --steps export` 重跑 | 选择器限定为顶栏的"导出"按钮和导出弹层内的按钮（精确匹配 PPTX / PDF / 图片），PPTX / PDF / 图片三次下载都成功，PDF 10 页、图片 10 张 |
| R7 新闻配图挑图规则 | 通过 | `pytest tests/test_news_images.py`（新闻站点 → 普通站点 → 文库类站点的排序）；实测 C919 新闻模式，查看选中的图 | 挑图提示词明确排除带大字/字幕、水印/台标/网站 logo、PPT 或文档截图、图表海报的图；百度文库、道客巴巴、豆丁、原创力、360doc、PPT 模板站等降到最后。实测 4 张入选，都是现场照片，没有 PPT 页面或带大字的图（规则更严，这次入选 4 张，上一轮 6 张） |
| R8 提示词禁止占位符和不存在的示意图 | 通过 | `pytest tests/test_agent.py::test_prompt_forbids_placeholders_and_phantom_figures`；实测生成的 10 页里搜索"□、XXX、待补、此处插入、如下图、示意图、图表"等 | 0 处命中（上一轮同主题第 3 页出现过"□□□"） |

---

# v0.2 进度

需求见 `docs/todolist-v0.2.md`，技术方案见 `docs/todolist-task-v0.2.md`。状态只有 **通过** / **不通过** / **没验证**。截图和统计在 `e2e/out/v02/`（本机，不进仓库）；v0.2 新写的浏览器脚本 `e2e/v02_steps.py`、`e2e/outline_live.py` 也只在本机。

## 图像模型调用记录（v0.2）

上限 10 次，只用 low / medium。合计 **4 次**（`data/image_calls.jsonl` 第 14–17 行），全部是 `gpt-image-2.6-flare` low。

| 阶段 | 次数 | 用途 | 累计 |
|---|---|---|---|
| Phase 1 | 0 | — | 0 |
| Phase 2 | 0 | 样例页的配图用程序画的占位图；真实生成都选"不配图" | 0 |
| Phase 3 | 0 | 模板导入不调用图像模型 | 0 |
| Phase 4 C2 | 4 | `e2e/ui_flow.py --mode ai` 回归（二十四节气，8 页），flare low，4 次都成功 | 4 |

## Phase 1 界面和大纲

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| U1 全黑主题 | 通过 | `index.css` 的 `@theme` 换成 3.1 的取值并加 `primary` / `on-primary` / `select`；`AppShell.tsx` 之外的 `*-board` 全部换成 `primary`；选框、手柄、悬停描边用 `--color-select`；`color-scheme: dark`；侧栏右侧 1 px 分隔线。`e2e/v02_steps.py theme` 截首页、提问卡、大纲卡、编辑、标注、导出弹层、版本历史、模板库、模板工坊 9 张图（`u1_*.png`，总览 `u1_sheet.png`），并对页面上每个可见文字节点（幻灯片和模板封面除外）按最近的不透明背景算 WCAG 对比度 | `rg -n "17332d\|24483f\|rgba\(23, ?51, ?45" web/src` 无结果；9 个页面最低对比度 3.46:1，唯一低于 4.5 的是侧栏底部的版本说明（提示文字，标准 3:1），其余正文全部 ≥ 4.5:1；`npx tsc -b`、`npm run build` 通过。开关按钮的圆钮在打开时改成黑色（白底白钮看不见）；标注模式按钮从红色改成主按钮样式（红色只留给图钉、logo 和删除） |
| U2 侧边栏 | 通过 | `store/sidebar.ts`（zustand `persist`，键 `ppt-agent.sidebar`）；`e2e/v02_steps.py sidebar`（已从 `e2e/ui_steps.py` 导入，可用 `--steps sidebar`） | 对话页显示完整侧栏，默认 240；拖到 400 → 401，拖到 700 → 480（上限），拖到 100 → 200（下限）；拖到 360 后刷新仍是 361；双击复位 240；收起后刷新仍是图标条，展开恢复；历史 36 项都有 `title`。窗口 1280 宽：侧栏 240 时对话区 400、PPT 面板 636；侧栏 480 时对话区 376、PPT 面板 420，两种都没有横向滚动条，画布右边缘在窗口内 |
| U3 对话标题 | 通过 | `pytest tests/test_agent.py::test_title_follows_outline_unless_renamed` | 自动标题（首句前 24 字）在确认大纲后变成大纲标题（截 40 字）；手动改过名的不变 |
| O1 大纲数据和提示词 | 通过 | 单测 `test_outline_schema_new_fields_and_cleanup`、`test_prompt_research_and_outline_rules`；真实调用 `e2e/outline_live.py "做一份10页左右的ppt，主题为：如果rsa被ai攻破以后有什么影响"` 跑了 3 次（medium 两次、low 一次） | 单测：新字段被接受，非法 `layout` 被删掉，14 条来源去重后留 8 条。实测（medium，`o3_medium.json`）：查看模板库 → 搜索 3 次（NIST FIPS 203/204/205、RFC 8446、RSA 分解记录）→ 读 csrc.nist.gov 1 篇 → 规划大纲；`sources` 3 条；7 个内容页每页 3–4 条要点；没有问句或空标题；10 页里内容版式 7 种（compare、icon_cards、flow、image_text、table、cards、phases），相邻页没有重复；听众、目标、主线都有 |
| O2 大纲卡片 | 通过 | `e2e/v02_steps.py outline_card`：打开上一步的大纲，改听众、改一条要点、加一条要点、把版式改成"时间线"，选"不配图"后点确认，立刻读 `/api/conversations/{id}` 的 `outline`，再点停止；再打开 v0.1 的旧对话 | 卡片上听众 / 目标 / 主线、22 条要点、10 个版式标签、3 条可在新标签页打开的来源都显示；后端收到的大纲带着 4 处修改，目标、主线、来源保留；旧对话的旧大纲 10 页照常显示；无控制台错误。截图 `o2_*.png` |
| O3 推理强度 | 通过 | 单测 `test_reasoning_effort_by_stage`；`done` 事件新增本轮 `usage`（输入 / 输出 / 推理 token、请求数、强度）；同一主题分别在 8000（medium）和临时起的 8001（`OPENAI_REASONING_EFFORT_PLAN=low`）上出大纲 | 单测：intake / clarify / outline / generating 用 medium，ready 用 low。出大纲：low 19.6 s、输入 14332 / 输出 1128 token；medium 23.9 s、输入 19479 / 输出 1452 token（另一次 medium 22.0 s），慢约 20%。网关返回的 `reasoning_tokens` 始终是 0，推理 token 拿不到。生成 10 页的用时在 Phase 2 的 L7 里测（Phase 1 还没有新版式） |

### Phase 1 对 todolist-task-v0.2.md 的核对

- 3.2【待验证】`Canvas` 容器变窄时的表现：`Canvas` 本来就按容器宽度算"适应"尺寸（`zoom=1` 即适应宽度），不需要改。PPT 面板 420 时画布按 240 宽显示，没有横向滚动条。文档已按实测补充。

## Phase 2 版式和密度

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| L1 元素模型 | 通过 | 类型（`web/src/api/types.ts`）加 `icon`、`locked`、`shape.arrow`；schema 加新字段。后端：`deck_ops.renumber()` 在 `commit`（每次修改工具）、`create_deck`、`add_version` 里调用，`pytest tests/test_layout.py::test_renumber_after_edits`、`tests/test_agent.py::test_write_slides_soft_rules_and_too_little`（move_slide 后页码）。前端：`lib/utils.ts` 的 `renumber` 在缩略图的增、删、复制、拖动后调用；`e2e/v02_steps.py locked_and_renumber`：往样例 deck 插一个铺满全页的 `locked` 外框 | 点在只有外框的位置：没有选中任何元素；拖动、按 Delete 后外框还在、位置不变；点标题能穿过外框选中标题。复制、删除、拖动缩略图后每页页码都等于页序，自动保存后后端里的页码也对 |
| L2 页面骨架 | 通过 | `layouts/base.py` 的 `page_frame`：标题（模板有插槽时按插槽）、导语、页码、底部的来源和结论条，返回正文区域；bullets、cards、image_text 改用它。`pytest tests/test_layout.py::test_page_frame_combinations`：5 种版式 × lead / takeaway / source 的 8 种组合 | 40 个组合都不溢出、不出界、文字互不重叠，正文元素都在结论条和来源上方；有哪几样就出现哪几样 |
| L3 七种新版式 | 通过 | `layouts/` 下新增 flow、timeline、table、compare、phases、icon_cards、stats，登记在 `engine.LAYOUT_MODULES`；共用 `fit_columns`（各栏同一套字号，一起缩小）。`pytest tests/test_layout.py::test_layout_fits`：16 种版式 × 最少 / 最多内容（最多 = 6.2 表的数量和字数上限）× 4 套内置模板；`scripts/seed_sample_deck.py` 改成按 `app/layout/samples.py` 生成 16 种版式的样例 deck，四套内置模板各一份，`e2e/deck_shots.py` 截图（`e2e/out/v02/l3/*_sheet.png`） | 128 个用例全部不溢出、元素都在 1280×720 内、文字 / 图片 / 图标互不重叠、卡片类版式的文字都在卡片里；内容页字号：标题 36–40 px（27–30 pt），正文 16–21 px（12–15.75 pt），来源和页码 13–15 px。四份样例浏览器里 DOM 溢出 0、控制台无错误。字号表和文档有出入的地方已改文档（见下） |
| L4 校验 | 通过 | `content.py` 的 `validate()` 只返回硬性问题，字数上限超出 20% 以内交给排版；新增 `too_little()`；`write_slides` 只有硬性问题才整份退回，"内容太少"保存后在返回值里列出，每页只提醒一次（slide 上记 `thin_noted`）。`pytest tests/test_layout.py::test_validate_hard_and_soft`、`::test_too_little`、`tests/test_agent.py::test_write_slides_soft_rules_and_too_little` | 标题 33 字（上限 28 的 118%）通过、34 字退回；版式名不对、数量越界、compare 不是 2 栏、表格某行格数和表头不一致都退回；只有 3 个标题的 flow 页被保存并列为"内容太少"，之后 update_slide 不再提醒 |
| L5 图标 | 通过 | `scripts/build_icons.py`（`lucide-static@1.83.0` 开发依赖，按 `--before=2026-11-29` 安装，ISC）用 Playwright 把 73 个图标渲染成 256×256 白色透明 PNG，连同 `LICENSE`、`icons.json`（中文关键词）放进 `assets/icons/`；`services/icons.py` 的 `tinted_icon` 按颜色换色并缓存到 `data/cache/icons/`；`GET /icons/{name}.png?color=`；导出用同一个文件。`pytest tests/test_icons.py`、`test_layout.py::test_unknown_icon_is_dropped` | 73 个图标、577 KB；网页和 PPTX 用的是同一张换色 PNG；不认识的图标名排版时丢掉（icon_cards 用带序号的圆代替），接口返回 404，不报错 |
| L6 渲染和导出 | 通过 | `SlideView` 支持 icon、箭头（SVG 三角形）、`data-locked`；`pptx_export.py`：icon 按图片插入，箭头 `a:tailEnd type="triangle"`，`locked` 元素命名 `decor:<id>`。`pytest tests/test_export.py::test_export_16_layouts`；`experiments/03-layout/v3.py` 用引擎生成的 16 版式 deck 跑 3 组（雾彩纸境最多、深蓝科技最多、莫兰迪水彩最少）；`e2e/x2_x3_export.py`（改成逐个文本框改字）用 WPS 打开雾彩纸境样例；`e2e/ui_flow.py --steps export` 导出 PDF 和图片 | 所有 XML 部件严格解析通过；每页的文本框和 deck 一一对应，表格 16 个单元格是 16 个文本框（不是原生表格），图标是图片，箭头数和 `tailEnd` 数一致。V3：163 / 163 / 70 个文本元素，最大偏差 4 px（要求 ≤ 6），溢出 0、重叠 0。WPS：16/16 页文字、背景、备注一致，150/150 个文本框都能改字并另存；与浏览器截图的平均像素差 1.98（嵌入字体）/ 2.79。PDF 16 页、图片 16 张，箭头和图标都在 |
| L7 提示词 | 通过 | 重写"写页面内容的规则"（16 种版式各自适合的内容、150–300 字、结论式标题、lead / takeaway / source 的用法和"来源不编造"、图标列表、新的字数上限）。真实生成：`e2e/outline_live.py "做一份10页左右的ppt，主题为：如果rsa被ai攻破以后有什么影响" --generate none`（模型选了内置的深蓝科技），`e2e/deck_stats.py` 统计 | 10 页，内容页 7 页，平均 240.4 字（要求 ≥ 200），内容版式 7 种（compare、icon_cards、flow、bullets、table、cards、phases，要求 ≥ 5），相邻页不重复，溢出 0，正文 14.2–15.8 pt，标题 30 pt，每页有备注；6 页标了来源（SOCRadar、RFC 8446、NIST 后量子迁移项目），都能在大纲 sources / 搜索结果里找到，没有编造。截图 `e2e/out/v02/l7/` |

### O3 补充：生成 10 页的用时（同一主题、同一流程，"不配图"）

| 推理强度 | 出大纲 | 输出 token | 生成 10 页 | 输入 / 输出 token | 内容页平均字数 | 内容版式 |
|---|---|---|---|---|---|---|
| low（8001 端口临时实例） | 18.8 s | 1168 | 31.0 s | 22209 / 2558 | 204.0 | 6 |
| medium（默认） | 24.9 s | 1614 | 34.3 s | 25515 / 2877 | 240.4 | 7 |

medium 下生成 10 页远低于 5 分钟的停止线。

### Phase 2 对 todolist-task-v0.2.md 的修改

1. 6.6 字号：内容页标题下限 28 → 36 px（第 11 节要求标题 26–30 pt）；要点上限 24 → 21 px、表格单元格下限 15 → 16 px（第 11 节要求正文 12–16 pt）；小标题上限 26 → 24 px。
2. 6.5 table：去掉首列 × 0.8（10 字的首列会折成 3 行）。
3. 6.8【待验证】html-to-image 和 SVG marker：直接用三角形多边形画箭头，PDF / 图片导出正常。
4. 7.2【待验证】`resolve_src` 和模板子目录：本来就支持。
5. 纯色简约模板的内容页安全区从 8% 改成 4%（页边距由 118 px 变成 72 px），和其他模板的正文宽度一致。

## Phase 3 模板

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| T1 模板 v2 和引擎 | 通过 | `engine.py`：toc / end 背景（没有时分别退回 content / cover）、`decor` 作为 `locked` 元素先画、`slots.content`（标题框含 hug、页码、正文区域）、`components` 覆盖推导色；`templates.info()` 返回 `version`、`decor`、`slots`、`components` 等，前端 `TemplateInfo` 同步；`template_gen` 新模板写 `version: 2`，样例页 3 张 → 6 张。`pytest tests/test_templates.py::test_template_v2_engine`、`::test_template_v1_unchanged`，以及原有全部测试 | v1 模板（无 `version`）行为不变、原有测试全过；v2：部件 2 个且都 `locked`、`role=decor`、排在最前，图片 `src` 指向模板子目录且能取到；短标题的框贴着文字（240 ≤ 宽 < 900），长标题框变成插槽宽度并加高、不溢出；页码在插槽位置且是两位数；卡片、色带、结论条、强调色用模板给的值（对比度不足 3:1 的第 3 个强调色被自动加深） |
| T2 内置模板补齐 | 通过 | 四套内置模板加 `components`、`slots.content.page_number`，纯色简约加标题左侧 6 px 竖条部件；`pytest tests/test_layout.py::test_component_contrast`；`scripts/seed_sample_deck.py --all --layouts cover,toc,section,flow,icon_cards,table` + `e2e/deck_shots.py`，四套各 6 张（`e2e/out/v02/t2/t2_all.png`）目视检查 | 色带文字 ≥ 4.5:1（雾彩纸境色带由 #9C7350 加深到 #87603F，4.2 → 5.6）、卡片正文和次要文字 ≥ 4.5:1、结论条文字 ≥ 4.5:1、强调色对背景和卡片都 ≥ 3:1；深蓝科技：强调色 10.4 / 7.5 / 9.8:1，色带 11.9:1，卡片正文 12.9:1。没有新增背景图，没有调用图像模型 |
| T3 提取 | 通过 | `services/template_import.py` 的 `check()`、`extract()`（python-pptx + lxml）；`pytest tests/test_template_import.py::test_check_rejects`、`::test_extract`，夹具由 python-pptx 现场生成（图片背景的封面和章节页、目录、3 张内容页：外框、圆角标题框、占位标题和 Lorem 文字、透明植物图、示例照片、坐标系缩放 2 倍并平移的组合） | `.ppt` 提示另存为 `.pptx`；坏文件、超过 50 MB、解压超过 300 MB、超过 60 页都被拒绝。背景图片 / 纯色识别正确，两张章节页共用同一张背景；外框 (12,12,1256,696)、标题框 (46,…,460) 坐标正确；组合内子形状换算到页面坐标正确（(600,300,100,50) 和 (700,350)）；`recurring`、`placeholder_text`、`photo`、`edge_art` 标签都对；字号从 pt 换算成画布像素。对 `kimi/` 模板只读运行：外框 x=12 y=12 w=1260 h=695、标题框 x=46 y=37 w=461 h=84，与文档 2.3 一致 |
| T4 识别和组装 | 通过 | 新文件 `services/template_build.py`（缩略图、识别、组装、`import_pptx`）和 `services/pptx_render.py`（COM 渲染 / Pillow 结构预览）。离线：`pytest tests/test_template_import.py::test_rules_and_build`（COM 关掉、模型关掉，走规则）。真实调用：`import_pptx` 导入 `kimi/绿色小清新通用PPT模板.pptx`（本机 WPS COM + 模型识别），再用它排 16 种版式的样例 | 离线：封面 1、目录 2、章节 3、内容 4、结束页借用 3；`template.json` 有封面背景图、外框部件、透明装饰图（PNG 保留透明）、标题插槽（框、颜色）、正文区域在外框和标题框以内；微软雅黑 / Calibri → 思源黑体；正文对背景 ≥ 4.5:1；导入的模板排 9 种内容版式都不溢出。真实导入（第 2 次，14.0 s）：封面第 1 页、目录第 2 页、章节页第 7 页、内容页第 8 页、结束页借用第 15 页（章节页），全部识别对；保留外框、标题框和左下角竹子植物图，丢掉 3 处占位文字和 2 张示例照片；配色 #49600B / #8E9B03 / #B5C18A 橄榄绿系；字体映射 4 项。第 1 次导入模型选了第 17 页（右侧芭蕉叶占页面 44.5%，正文区只剩一半），加了"装饰图单张不超过页面 12%"的规则（提示词和组装两处）后重做，截图 `e2e/out/v02/t4/` |
| T5 接口、工具、界面 | 通过 | `POST /api/templates/import`（multipart 或 `{file_id}`，SSE）；agent 工具 `import_template`；`files.py` 把 40% 以上文本框是占位文字的 PPTX 标成 `template_ref`，`context.py` 给文档也输出用途；提示词第 7 步分两种情况；前端模板库加"导入 PPTX"按钮和"导入的"筛选，新页面 `/templates/import`。`pytest tests/test_template_import.py::test_import_endpoint_and_cancel`、`::test_template_pptx_is_template_ref_and_agent_imports_it`；`e2e/v02_steps.py template_import`（选 `kimi/` 里的文件）；用导入的模板真实生成一份（`e2e/outline_live.py --template`）；对话里上传同一个文件并发送验收提示词（API） | 接口：4 个进度事件顺序正确，`done` 带模板、6 张样例和报告；`.ppt` 返回错误。浏览器：导入用时 15.5 s，5 类页面都显示"来自第 N 页 / 借用第 7 页"，内容页缩略图上有蓝色虚线正文框，字体替换说明、6 张样例都在；点"取消"后模板从库里消失；再导入、改名"绿色小清新"、保存后出现在"导入的"里，目录在 `data/templates/` 下而不在 `assets/`。用导入的模板生成 8 页：内容页平均 210.8 字、6 种内容版式、溢出 0。对话：文件被判为 `template_ref`（"这是一个 PPT 模板文件，共 18 页"），agent 先调用 `import_template`（读取 / 识别 / 提取 / 预览，约 10 s），再搜索 3 次、读 2 篇网页后出大纲，大纲的 `template_id` 就是刚导入的模板 |

### Phase 3 对 todolist-task-v0.2.md 的修改

1. 8.1 第 4 步：内容页优先选"贴边装饰图小（单张不超过页面 12%）"的页面；组装时超过 12% 的装饰图不保留并在报告里说明（实测：右侧大芭蕉叶会让正文区只剩一半宽）。
2. 8.1：第 3–5 步放在 `services/template_build.py`，第 1–2 步在 `services/template_import.py`（单文件过长），渲染在 `services/pptx_render.py`。
3. 8.1 第 5 步：用图标字体（FontAwesome 等）写的私用区字符和 `+mn-ea` 这类主题字体占位名不进 `font_map`。
4. 6.x：`big_image` 也改用 `page_frame`，导入模板的标题插槽和正文区域对它生效（不然大图压在装饰图上）。
5. 报告 `report` 增加 `thumbs`（5 类页面缩略图）、`slide_count`、`seconds`、`by`（model / rules），界面用它显示。

## Phase 4 收尾

| 任务 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| C1 对照 Kimi | 通过（PowerPoint 没验证，见下） | 1. 模板库导入 `kimi/绿色小清新通用PPT模板.pptx`（T5 的浏览器步骤）。2. `e2e/c1_kimi.py`：首页新建对话、上传同一个文件、输入验收提示词、大纲卡选"不配图"、确认并生成、从顶栏导出 PPTX。3. `e2e/compare_kimi.py` 用同一套规则统计两份 PPTX 并用 WPS 各渲染一张总览（`e2e/out/v02/c1/ours_sheet.jpg`、`kimi_sheet.jpg`、`compare.json`）；`e2e/deck_stats.py` 按元素角色统计；`e2e/deck_shots.py` 查浏览器 DOM 溢出；`e2e/x2_x3_export.py` 在 WPS 里打开并逐个改字 | 见下表 |
| C2 回归 | 通过 | `python -m pytest -q`；`python -m pytest -m live -q tests/test_live.py`；`e2e/ui_flow.py` 三种配图方式各一遍（不配图那遍带 edit、edit_more、annotate、versions、export、present）；v0.1 的旧对话（高铁，`79f439fb2f4d4a1d`）用 `--steps edit,export`；`scripts/relayout_deck.py 836b50e258ef4b68 --copy` | 后端 230 个离线测试通过，5 个 live 测试通过（新增"带搜索的大纲"和"模板导入的识别"）。不配图（高铁，10 页，生成 51.6 s）：改字、样式、拖动、换图、删除 / 撤销 / 重做、增删页、备注、两处标注（其余 8 页不变）、版本回退、导出 PPTX / PDF 10 页 / 图片 10 张、放映都通过。AI 配图（二十四节气 8 页，54.1 s，4 张图）和新闻配图（C919 10 页，217.4 s，4 张新闻图，溢出 0）生成并导出正常。旧对话：能打开、改字、改样式、换图、导出；拖动第一次跑返回位移 0，单独复现和重跑都是 (128, 85)，判断是脚本时序偶发，记在这里。重排旧 RSA deck：10 页，溢出 0，带新的页码和字号 |
| C3 文档 | 通过 | README（新功能、配置项、使用步骤、目录、已知限制）、AGENTS.md（主题变量、侧栏、版式和字号、页码、模板 v2、PPTX 导入、图标、箭头、本机 e2e 脚本）、本节；AGENTS.md 和 README 指向 `docs/` 下的 v0.2 文档；版本号改成 0.2.0 | — |

### C1 结果（达标线见 todolist-task-v0.2.md 第 11 节）

对话 `026bbedf508f4508`，deck `5fc3977d15cb4a14`，对话里导入的模板 `7665d4d3bf034aa4`。出大纲 36.4 s（含导入模板约 10 s、搜索 4 次），生成 10 页 38.3 s。

| 项 | 标准 | 我们 | Kimi | 结果 |
|---|---|---|---|---|
| 内容页平均字数 | ≥ 200 | 236.7（同一脚本，含标题）/ 218.1（按元素，去掉标题和页码） | 286.6 | 达标 |
| 内容版式种类 | ≥ 5 | 6 种：compare、icon_cards、table、cards、flow、phases（相邻页不重复） | 7 | 达标 |
| 来源 | ≥ 2 页且能在搜索记录里找到 | 2 页：RFC 8446（TLS 1.3）、NIST CSRC FIPS 203 / 204 / 205，都能在搜索 / 读取的网页结果里找到 | 3 页 | 达标 |
| 字号 | 正文 12–16 pt，标题 26–30 pt | 正文 13.5–15 pt，标题 30 pt（来源和页码 11.25 pt，与 Kimi 的来源 11 pt 同类） | 正文 13–15 pt，标题 28–30 pt | 达标 |
| 溢出 | 没有 overflow，渲染图上没有压线出框 | overflow 0 页；浏览器 DOM 溢出 0；WPS 渲染图逐页看过，没有文字压线或出框 | — | 达标 |
| 模板还原 | 内容页有外框、标题框、植物图；封面用模板封面背景；橄榄绿配色 | 7 个内容页都有外框（decor）、居中的圆角标题框和盆栽植物图；封面、目录用模板的封面背景图，结束页借用章节页背景；主色 #49600B 系 | 外框、标题框、植物图 | 达标 |
| 可编辑 | WPS 能打开、每段文字能改；表格每格是文本框 | WPS 打开 10/10 页，107/107 个文本框逐个改字成功并另存；表格页 12 个 `cell:` 文本框，没有原生表格 | 1 个原生表格 | 达标（PowerPoint 没验证） |
| 备注 | 每页都有 | 10/10 | 0/10 | 达标 |

说明：
- 这一次对话里模型选的内容页和 T4 那次不同（那次是第 8 页的竹子，这次是第 9 页的小盆栽、居中标题框），两次都符合"外框 + 标题框 + 植物图"。
- PowerPoint 里打开和改字本机验证不了（只有 WPS 的兼容 COM），**没验证**，留给用户在装了 PowerPoint 的电脑上确认 `e2e/out/v02/c1/ours.pptx`。

## v0.2 完成标准对照

| 标准 | 结果 |
|---|---|
| 第 11 节达标线全部满足 | 是（见 C1 表；PowerPoint 一项没验证） |
| 后端测试全部通过 | 是：`python -m pytest -q` 230 个通过；`-m live` 5 个通过 |
| 图像模型调用 ≤ 10 次 | 是：4 次 |
| 前端 `npx tsc -b`、`npm run build` | 通过 |
| PROGRESS.md v0.2 一节如实填完 | 是 |

## v0.2 评审修改（第 1 轮）

截图在 `e2e/out/v02/fix/`（本机）。这一轮没有调用图像模型（累计仍是 4 次）。

| 项 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| F1 装饰图挤窄正文 | 通过 | 组装：贴边装饰图按原比例缩到高度 ≤ 页面的 25%（180 px），钉到离它中心最近的角上（离边最多 24 px）；正文区域 = 外框以内、标题框以下，不再为装饰图让出一整列，装饰图的实际位置记在 `slots.content.avoid`。排版：先按整页宽度排，有元素碰到角上的装饰图才重排，依次试：正文结束在装饰图上方（整页宽）→ 只把底部的结论条 / 来源缩到装饰图旁边（正文仍整页宽、整页高）→ 最后才让出装饰图那一侧。`pytest tests/test_template_import.py::test_corner_art_and_full_width_body`；浏览器重新导入 `kimi/` 模板并在对话里生成一份（截图 `fix1_full_width.png`、`c1fix_*_sheet.png`） | 夹具：植物图 190 → 180 px 高，钉在右下角；正文 x=40、w=1200（整个外框宽）。9 种内容版式加上结论条和来源：都不溢出、都不碰装饰图，内容右边缘都到 1215 px 以上（正文右边缘 1240）；短内容的卡片从 40 排到 1240。真实导入（模型这次选了第 17 页的芭蕉叶，原来占页面 44.5%）：缩到 180 px 高放在右下角，生成的 7 个内容页正文都是整页宽、没有压到植物 |
| F2 重复导入 | 通过 | 按文件内容的 SHA-256 去重：`template.json` 记 `origin_sha256` 和 `import_version`（组装方式变了就加 1，旧版本的导入不复用）；同一个文件再导入直接返回原来的模板，不渲染、不调用模型，报告带 `reused`；界面显示"这个文件之前导入过"，按钮变成"返回"（不会删掉原模板），"重新识别"会强制重新导入（`force`）。`pytest tests/test_template_import.py::test_same_file_is_imported_once`；浏览器：导入后再上传同一个文件；对话里上传同一个文件 | 测试：换文件名的同一份文件复用同一个 id，模型没被调用，库里只有 1 个；接口也返回 `reused`；`force` 生成新模板；把 `import_version` 改成 1 后不再复用。浏览器：第二次上传 1.0 s 完成，显示复用提示，导入的模板数 5 → 5（截图 `fix2_reimport_reused.png`）。对话：agent 调用 `import_template` 后用的就是模板库里那份（`9729d1e0cb8340bf`），没有生成新模板 |
| F3 带附件对话的标题 | 通过 | 原因：`_save_user` 先 `add_message`（已提交），再在内存里改 `conv.title`，随后 `_wait_files()` 的 `db.expire_all()` 把这个没提交的修改丢掉了。改成改完标题先 `db.commit()` 再等文件。先写测试 `tests/test_agent.py::test_title_set_when_message_has_attachments`（修之前失败，标题是"新对话"），修后通过；浏览器 `e2e/c1_kimi.py` 在第一轮结束、确认大纲之前读标题 | 确认大纲前：标题"用我给的ppt模板做一份10页左右的ppt，主题"，侧栏也是这个（截图 `fix3_title_before_approval.png`）；确认后变成大纲标题"如果 AI 攻破 RSA，世界会怎样？" |
| F4 导语和结论条不要每页都加 | 通过 | 提示词：lead 和 takeaway 各自最多用在一半的内容页（10 页左右各 2–3 页），同一页一般不同时写。`tests/test_agent.py::test_prompt_limits_lead_and_takeaway`；同一个验收提示词真实生成一份 | 7 个内容页：导语 2 页、结论条 1 页、同时有的 0 页；内容页平均 217.1 字、7 种内容版式、溢出 0、正文 14.2–15.8 pt、来源 4 页 |
| F5 深蓝模板第三个强调色 | 通过 | `components.accents[2]` 由 #F4C15D 调亮到 #FFD46B；`test_component_contrast` | 对背景 9.8 → 11.5:1，对卡片 7.7 → 9.1:1（截图 `fix_blue_before_after.png`，上为修改前）。说明：Phase 2 截图里那个偏暗的灰蓝色来自模板 v1 的 `secondary`，Phase 3 补 `components` 后第三个强调色已经是黄色，这次再调亮一档 |

回归：`python -m pytest -q` 234 个通过；`-m live` 5 个通过；`npx tsc -b`、`npm run build` 通过。

### 对 todolist-task-v0.2.md 的修改

1. 8.1 第 4–5 步：去掉"装饰图单张不超过页面 12%"的限制，改为组装时把贴边装饰图缩到高度 ≤ 25% 放到角上，正文区域不为它让出一整列，用 `slots.content.avoid` 让排版只避开那一角。
2. 8.1 / 8.2：同一个文件按内容哈希去重，`force` 可以强制重新导入。

## v0.2 评审修改（第 2 轮）

截图在 `e2e/out/v02/fix2/`（本机）。没有调用图像模型（累计 4 次）。

| 项 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| G1 结论条和来源留在页面底部 | 通过 | 排版退让顺序改成：① 结论条和来源留在原位，只把靠装饰图那一端缩到装饰图旁边，正文整页宽、整页高；② 正文本身还碰到装饰图时，只让正文结束在装饰图上方，结论条和来源仍在底部；③ 最后才让出装饰图那一侧。`pytest tests/test_template_import.py::test_corner_art_and_full_width_body`；用重新导入的模板排样例页并截图（`fix1_bar_beside_art.png`） | 9 种内容版式加结论条和来源：来源的底边都在正文区域底边，结论条在装饰图上沿以下、右端到 1240、左端在装饰图右侧，内容左右都铺满，没有溢出也没碰装饰图。验收生成的 4 个带来源的页面：来源 x=38、w=1063，结束在 1101，盆栽从 1113 开始，底部没有空出一块 |
| G2 角上装饰图选完整的小图，不压外框 | 通过 | 组装时从整份模板里挑透明图：先看是不是"完整的剪影"（图片四条边都是透明的，排除被图片边缘截断的枝叶），再选宽高比在 0.55–1.8 之间、模型选过的、面积最小的那张；按图片本身的比例缩到高度 ≤ 180 px（页面的 25%），放在外框线以内（离线条 8 px）。没有完整剪影时才退回模型选的图，并在报告里说明。没用上的图片只丢弃，不再并进内容页背景（修了一个随之发现的问题：上一版有 Office 时会把原来的竹子画进内容页背景图）。导入版本号 2 → 3。测试夹具加了一张四边透明的小植物图；`test_corner_art_and_full_width_body` 检查选中的是它、比例不变、在外框线以内、只保留这一张。浏览器重新导入 `kimi/` 模板（`fix2_import_whole_plant.png`），再跑一遍验收提示词 | 重新导入 16.0 s：内容页第 9 页；角上装饰图是第 9 页的整株小盆栽（原图 658×803，四边透明），放成 147×180，在右下角外框线以内（右边缘 1260，外框线 1270）；原来的大植物图标成"换成了能完整放下的小装饰图"，内容页背景是纯白（没有图片）。同一个文件再导入 1.2 s 复用。验收 PPT（对话 `231dba4b219a4136`，模板 `406b971b96034b10`，对话里上传的文件复用了这份导入）：见下 |

### 重新生成的验收 PPT

出大纲 31.7 s，生成 33.4 s。

| 项 | 标准 | 结果 |
|---|---|---|
| 内容页平均字数 | ≥ 200 | 232.9（按元素，去掉标题和页码）；同一脚本含标题 250.9（Kimi 286.6） |
| 内容版式 | ≥ 5 | 6 种：bullets、cards、compare、icon_cards、table、phases，相邻页不重复 |
| 来源 | ≥ 2 页，能在搜索记录里找到 | 4 页（RFC 8446 / RFC 9325、NIST），都能找到 |
| 字号 | 正文 12–16 pt，标题 26–30 pt | 正文 14.2–15.8 pt，标题 30 pt |
| 溢出 | 0 | 0（浏览器 DOM 和 WPS 渲染图都看过） |
| 模板还原 | 外框、标题框、植物图、封面背景、橄榄绿 | 7 个内容页都有外框、标题框和角上的整株盆栽；封面用模板封面背景 |
| 可编辑 | WPS 打开、每段字能改 | 10/10 页，91/91 个文本框改字成功并另存（PowerPoint 没验证） |
| 备注 | 每页都有 | 10/10 |
| 导语 / 结论条 | 不每页都加 | 7 个内容页里导语 1 页、结论条 0 页 |

说明：中间跑过一次同样的流程，内容页平均只有 182.1 字（导语和结论条少了以后正文没补上）。提示词改成"内容页每页 200–300 字，不加导语和结论条的页面把省下的字数写进正文"后重跑，得到上表的 232.9。

回归：`python -m pytest -q` 234 个通过。

### 对 todolist-task-v0.2.md 的修改

1. 8.1 第 5 步：角上装饰图优先选四边透明的完整小图（可以来自任意一页），放在外框线以内；退让顺序改成"结论条和来源只缩短一端 → 正文结束在装饰图上方 → 让出一侧"。导入版本号 3。
2. 6.9：内容页字数目标改成 200–300 字。

## v0.2 之后：DeepSeek 调用记录

| 项 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| 搜索 / 抓取记录 | 通过 | `services/deepseek.py` 每次调用写一行 JSON 到 `data/search_calls.jsonl`（时间、endpoint、对话 id、工具、搜索词 / 网址、请求条数、返回条数或正文字数、是否成功、HTTP 状态、耗时、`x-ds-trace-id`），连接失败和非 200 也记；对话 id 和工具名由 `loop._run_tool` 在工具线程里通过 `contextvars` 传入（新闻配图的搜索在同一线程里，也会带上）；后端日志每次一行（`app.*` 的 INFO 日志之前没有输出，`main.setup_logging()` 补上）。`scripts/search_usage.py` 按对话 / 天 / 工具汇总。`pytest tests/test_search_log.py`（DeepSeek 用 httpx MockTransport 模拟，经 agent 循环调用）；重启后端后真实问一次 | 4 个新测试通过（成功的搜索和抓取、402 失败、agent 之外的调用、汇总）；全部 238 个离线测试通过。实测：一次 `web_search` 记成 `conversation_id=a20b7dbccf684088, tool=web_search, results=5, 1.04 s` 并带 trace id，后端日志有对应一行，汇总脚本显示 search 1、billable 1 |
| 测试不写真实数据目录 | 通过 | 发现 `test_errors.py::test_deepseek_errors` 没用临时目录，往真实的 `data/search_calls.jsonl` 写了一行（query="x"，402）；`conftest.py` 加 autouse fixture，所有测试都用临时 `DATA_DIR`，并删掉了那一行 | 跑完全部测试，真实文件行数不变 |

说明：`billable` 按"成功的调用"计（search 和 fetch 都算 1 次）。DeepSeek 具体怎么计费没有核对，需要按实际规则换算时，原始的 search / fetch / failed 次数都在。开发时为了看返回字段，另外手动调了 1 次搜索和 1 次抓取，那时还没有记录。

## v0.2 之后：PDF 当模板、图片资料读取失败

问题：① 上传 docx + PDF 并说"ppt 的模板是 pdf 的"，`create_template` 只收图片，PDF 被拒（"没有这张参考图"），agent 只能回头问要截图；② 上传 6 张资料截图，agent 对每张调用 `read_file`，图片没有文字层，6 次都失败（这一轮靠随消息附上的图出了大纲，但后面生成正文时就看不到图了）。

先实测了接口（`e2e/probe_file_inputs.py`，本机）：消息里直接附 PDF（`input_file`）、工具结果里返回图片、工具结果里返回 PDF，三种都能用；21 页、3 MB 的 Spēs PDF 一次约 23.4 万输入 token。和用户商定：由 agent 按用途自己决定看什么、看几页；PDF 当模板时加 `pypdfium2`（5.15.2，2026-11-09 发布，Apache-2.0 / BSD-3-Clause）把选中的页渲染成参考图。

| 项 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| read_file 看图片 / PDF 页面 | 通过 | 图片返回图片本身；PDF 默认读文字，`as=pages` 加 `pages`（如 1-3,7，不填为整份）返回原样页面（pypdf 切页），一次最多 100 页、30 MB；工具结果只存引用（`attach`），本轮展开成 `input_image` / `input_file`，之后的轮次换成"之前看过 PDF 第 2–3 页，需要时重新读"。没有文字层的 PDF 不再上传失败，标成可以按页面看。`pytest tests/test_file_views.py`、`tests/test_files.py::test_pdf_without_text_layer_is_viewable` | 4 个新测试通过；全部 242 个离线测试通过 |
| create_template 接受 PDF | 通过 | 参考是 PDF 时按 `pages`（最多 4 页，第一页是主要参考）用 pypdfium2 渲染成 1600 px 宽的 PNG：第一页给图像模型当参考，其余页一起给模型提炼风格。提示词第 7、8 步说明 PDF 可能是资料也可能是模板、怎么看页面 | 测试：第 1 页渲染正确、第 3 页作为补充；txt 当参考被拒 |
| 用户的两个例子重跑 | 通过 | `e2e/rerun_user_cases.py`（同样的文件和提示词，经 HTTP 接口），再在浏览器里截图（`e2e/out/v02/fix3/`） | 例 1：读 docx（1 万字）→ 用 `as=pages` 看 PDF 第 1–4 页 → `create_template`（PDF 第 1–4 页）→ 出大纲，没有失败步骤；生成的"途正｜墨绿极简商务"封面是墨绿底加立体柔弧，跟 PDF 封面一致，没有带 logo 和文字（`case1_pdf_cover_vs_template.png`）。例 2：6 次读图都成功 → agent 自己生成了"数学闯关·校园手账"模板 → 出 15 页大纲，没有失败步骤。两次各调用图像模型 3 次（`data/image_calls.jsonl` 现在 24 行） |

## v0.2 之后：新闻找图提速、编辑保存提示

| 项 | 状态 | 验证方法 | 关键数字 |
|---|---|---|---|
| 新闻找图提速 | 通过 | 默认只用国内网站（`.cn` 和名单内的域名，新增设计类站点如谷德、木藕、ArchDaily 中文站），`foreign=true` 才放开；搜索词由工具改写成 2–3 个简短中文词（不用 agent 写的长英文串）；8 个网页并发下载、单次超时 5 s、整次调用 60 s 上限，到时用已有候选挑；同一份 PPT（上次确认大纲之后）只找一次，第二次直接返回说明；挑图允许设计类主题的总平面、剖面、效果图；大纲卡选"从相关新闻里找图"时显示"约 1 分钟"。`pytest tests/test_news_images.py`（5 个）；用对话 `69eee110609f484e` 里 agent 写的原话题实测 | 实测 46.9 s、3 张（都来自木藕设计网，俯瞰、戏水广场、云桥）；原来同一话题第 1 次 2 分 48 秒，第 2 次 6 分钟以上还没结束。实测中发现并修了一个回归：改写时误删了 `PICK_SCHEMA`，已补回并加了测试 |
| 编辑保存提示 | 通过 | 顶栏显示"修改会自动保存 / 有修改，2 秒后自动保存 / 保存中… / 已自动保存 HH:MM"；保存失败显示红字原因和"重试"按钮（之前失败被吞掉，只显示"有未保存的修改"）；有未保存的修改时离开页面浏览器会提示。浏览器实测（拦截保存请求返回 500 模拟失败） | 改字号后显示"有修改，2 秒后自动保存"，3 秒后"已自动保存 16:40"；模拟失败显示"保存失败：数据库写入失败 重试"，点重试后恢复"已自动保存"。截图 `e2e/out/v02/fix4/` |

全部 246 个离线测试通过；`npx tsc -b`、`npm run build` 通过。
