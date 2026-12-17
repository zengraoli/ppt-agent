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
| C1 对照 Kimi | 通过（PowerPoint 打开和改字由用户确认，见下） | 1. 模板库导入 `kimi/绿色小清新通用PPT模板.pptx`（T5 的浏览器步骤）。2. `e2e/c1_kimi.py`：首页新建对话、上传同一个文件、输入验收提示词、大纲卡选"不配图"、确认并生成、从顶栏导出 PPTX。3. `e2e/compare_kimi.py` 用同一套规则统计两份 PPTX 并用 WPS 各渲染一张总览（`e2e/out/v02/c1/ours_sheet.jpg`、`kimi_sheet.jpg`、`compare.json`）；`e2e/deck_stats.py` 按元素角色统计；`e2e/deck_shots.py` 查浏览器 DOM 溢出；`e2e/x2_x3_export.py` 在 WPS 里打开并逐个改字 | 见下表 |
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
- PowerPoint 里打开和改字本机验证不了（只有 WPS 的兼容 COM）。**用户已在 PowerPoint 里确认** v0.2 导出的 PPTX 能打开、文字能修改（2026-12-13）。嵌入字体在 PowerPoint 里是否生效仍然没验证。

## v0.2 完成标准对照

| 标准 | 结果 |
|---|---|
| 第 11 节达标线全部满足 | 是（见 C1 表；PowerPoint 打开和改字由用户确认） |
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
| 可编辑 | WPS 打开、每段字能改 | 10/10 页，91/91 个文本框改字成功并另存（PowerPoint 打开和改字后来由用户确认） |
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

## v0.3 预研：DeepSeek 当主模型（2026-12-13）

任务说明 `docs/experiment-v0.3-deepseek.md`，报告 `experiments/06-deepseek-agent/REPORT.md`（数据表、功能降级清单、必须改 / 建议改）。

- 结论：`deepseek-flash` 要适配后才能换；`deepseek-v4-pro` 不建议换（样本只有 2 遍）。
- 实验中发现并修复了两处产品问题（任务说明 2.4 节）：一步多个工具调用时发回的顺序（`9909861`）、同一步先说话再调用工具时推理项的位置（`495b991`）。两处都会让 DeepSeek 返回 400，修后 GPT 对照不受影响。
- 修复后 flash 10 遍全部走完（S1–S4 各 2 遍 + 推理强度 low / high 各 1 遍），GPT 对照 S2–S4 都走完；v4-pro S1 生成阶段卡住、无输出。
- 必须改的主要几项：工具参数不是合法 JSON 时告诉模型（DeepSeek 12 遍里 5 遍出现）、`propose_outline` 校验必填字段、图像模型单独配置、报错改成用户能看懂的说明、PDF 原样页面改用图片发送、v4-pro 不能看图。
- 费用：DeepSeek 全程 2.41 元；图像模型 0 次。实验数据在 `data/exp/`，8000 端口的实例和 `data/app.db` 没动。

## v0.3.1 进度

需求 `docs/todolist-v0.3.1.md`，技术方案 `docs/todolist-task-v0.3.1.md`。

### Phase 0 试验

试验脚本由另一个会话写成（`experiments/07-free-layout/` 的 `freelib.py`、`run.py`、`overflow.py`、`save_fixtures.py`），本会话复核数据、逐页看图并写报告。没有改产品代码。报告 `experiments/07-free-layout/REPORT.md`。

| 任务 | 状态 | 做法 | 结果 |
|---|---|---|---|
| V1 风格 | 通过 | `run.py style`：RSA、C919（要求深色）、茶文化三个主题各一次，low | 3 套都合法，整理函数没有改动；C919 是深色；三套不同，但 RSA（风格说明为空）也选了深色，和 C919 接近。用时 6.8–11.3 秒 |
| V2 扩大试验 | 通过 | `run.py design`：`sample_contents()` + 2 页内容多的，"纯色简约"加茶文化（浅）/ C919（深），各设计 17 页，low；另跑 medium 5 页、无封面参考 5 页。第 7 节的修正和检查写在 `freelib.py` | 第 1 版无硬性问题 16/17、16/17；唯一的问题是流程页内容被改写（两套都是），重做后通过，兜底 0。自动修正：加高 0、缩字 0、对比度 3。Chromium 实测 398 个文本框没有一个放不下 |
| V3 渲染出来看 | 通过 | `run.py shot` 截图和总览；`run.py export --wps` 用现有 `export_deck()` 导出，程序核对对象，WPS（COM）里每页改字、拖动并改色一张卡片 | 明显毛病：浅色 3/17、深色 4/17（流程页不像流程、卡片内或正文下方空白），没有重叠、出框、压字。对象核对 0 个问题；WPS 修改保存后重新读出 34/34 |
| V4 结论 | 通过 | 按第 12 节的五条标准 | 五条都满足，建议进入 Phase 1。提示词没有调整（第 1 轮达标） |
| 测试夹具 | 通过 | `save_fixtures.py` | 12 份 HTML 存进 `backend/tests/fixtures/free/`，含 2 份有问题的（都是内容缺失）。放不下、重叠等问题没有真实样本，Phase 2 要手写 |

图像模型调用 0 次。试验数据只写在 `experiments/07-free-layout/out/`。

### Phase 1 混排文字

基准（改动前留的）：`experiments/08-richtext/baseline.py`。`export` 用 `sample_contents()` 排出 16 页样例（"纯色简约"和"深蓝科技"两套，后者有背景图和装饰），存 Deck JSON、PPTX 和逐页 slide XML；`shots` 在单独起的后端（8011 端口，`DATA_DIR` 指到 `experiments/08-richtext/out/data`，`seed_sample_deck.py` 灌入同样两份样例）里逐页截图。重复导出和重复截图都完全一致，可以作基准。

| 任务 | 状态 | 做法 | 结果 |
|---|---|---|---|
| R1 数据和量字 | 通过 | `measure.text_height()`：逐段按字号、字体、粗细、行距、段前距、要点缩进算；段里有加粗片段时整段按粗体量 | `tests/test_richtext.py` 7 项：没有新字段时和 `paragraphs_height()` 相同（有无要点各一），各段字号和行距、段前距和要点段间距、要点缩进按段字号、加粗片段、段落字体 |
| R2 网页渲染 | 通过 | `types.ts` 加 `Run`、段落字段、`Slide.free`、`Deck.gen_mode / style`；`TextBody` 按段输出样式，有 `runs` 时输出 `<span>`；编辑器里才带 `data-p` / `data-r` | `tsc`、`build` 通过。混排页截图 `experiments/08-richtext/out/shots/rich/`（各段字号、局部加粗和换色、要点圆点用段落颜色）。两份样例 32 页和基准逐像素比较：差异 0 |
| R3 PPTX 导出 | 通过 | `_add_text()` 按段写字号、行距、段前距、字体、粗细、颜色，片段各一个 run；段里有带颜色的片段时写 `a:buClr`（在 `a:buFont` 前）；`deck_fonts()` 算段落字体和段落、片段的加粗 | 单元测试：混排段落的 XML 逐项核对、`deck_fonts()`；普通文本框的 XML 固定成 `tests/fixtures/plain_text_txbody.xml`（用改动前的 `pptx_export.py` 生成的结果核对过，完全相同）。5.6 回归：两份样例 32 页 slide XML 和基准逐字节相同；同样的内容 `layout_deck()` 的元素也相同 |
| R4 编辑器和工具条 | 通过 | `lib/richtext.ts`（`hasRich`、`cleanRuns`、`applyStyle`、`readBack`）；`TextEditor` 混排框用 `readBack()` 读回，普通框保持原来的逻辑；粘贴只插入纯文字；工具条的字号、颜色、加粗、字体改用 `applyStyle()` | `e2e/r4_editor.py`（本机）13 项全过：混排框里改一个字后局部加粗和换色还在、其他段不变；回车新增的段落和上一段样式相同；粘贴带格式的内容只进文字；字号 +2 时框和每个带字号的段落都 +2；加粗去掉段落和片段的加粗（换色还在）；换色去掉所有局部颜色、没有样式的片段被合并掉；换字体去掉段落字体；普通框改字只得到 `{text, bullet}`，改字号只动 `TextStyle.size` |
| R5 `patch_elements` | 通过 | 后端 `layout/richtext.py`（`has_rich`、`set_text`、`apply_style`、`clean_runs`、`sync_content`）；`set_text` 在模型设计的页面上同步 `content` | 单元测试：`set_text` 普通框和原来一样、段落数相同、变多、变少、第一段去掉段前距；`apply_style` 四种属性、普通框和原来一样；`patch_elements` 对模型设计的页面同步 `content` |
| R6 一致性复测 | 通过 | `v3.py` 的 HTML 渲染加上混排，可以传入别的 Deck；`experiments/08-richtext/rich_deck.py` 做了 2 页 7 个混排文本框（各段字号 14–96、段前距、要点、局部加粗和换色、右对齐、垂直居中、宋体和楷体段落）；`wps_rich.py` 在 WPS 里每个框改一段并保存 | 网页和 WPS 文字位置最大偏差 4 像素，溢出和重叠 0；`v3.py` 原来的模板方式样例也是 4 像素、0 个问题。WPS：7 个框的修改都保存下来，其余段落的片段、加粗、颜色没有变（7/7） |

实测和文档不一致，已改任务文档 6.3：
- `line-height` 的下限从 1.0 改成 1.15。96 像素的大数字行距 1.0 时，WPS 里比浏览器高 9 像素（超过 6 像素的标准）；1.1 时 6 像素，1.15 时 4 像素，1.3 时 1 像素。排版引擎自己从不用 1.0，只有模型写的 HTML 会，所以在转换时限制下限。

另外看到、没有处理的：
- WPS 渲染时，霞鹜文楷显示成了别的字体。框级字体和段落级字体都是这样，只嵌入这一种字体时也一样，和混排无关。v0.1 的 V2 试验当时 WPS 能用嵌入的霞鹜文楷，现在不行，原因没查，PowerPoint 里没验证。位置偏差的测量不受影响（用的是墨迹框）。

没验证：PowerPoint 里混排文字的显示和编辑（本机只有 WPS）。

### Phase 2 转换和检查

| 任务 | 状态 | 做法 | 结果 |
|---|---|---|---|
| F1 解析 | 通过 | `layout/free.py` 的 `parse()`（从 Phase 0 的 `freelib.py` 搬过来）：输出画布坐标；`line-height` 下限 1.15（6.3 已改） | `tests/test_free.py`：每种元素一个例子；15 条宽容规则各一个例子；6 种不能宽容的情况都报问题；Phase 0 的 12 份夹具经 `process()` 后，元素数、硬性 / 轻微问题、改写记录、修正统计都和试验时完全一致 |
| F2 转回 HTML | 通过 | `to_html()` | 12 份夹具 `parse → to_html → parse` 相同（id 除外）；手动拖动、改字（含 `&`、`<`）、工具条改字号和颜色后也能转回，按各段的实际样式比较相同（工具条会删掉段落级字段，`to_html` 又把它们全写出来，所以比较实际效果） |
| F3 修正和检查 | 通过 | `fit()`、`fix_contrast()`、`check()`、`process()` | 加高、缩小字号、放不下各一例；对比度只改不够的那段；重叠、压住图标、横跨卡片、内容缺失（含图片说明）、字太小、元素太多、空页面这些硬性问题，以及下方空着、离画布边缘太近、多出文字这三种轻微问题，每种都有会触发和不会触发的例子（都是手写的，Phase 0 的真实输出里没有） |
| F4 风格和正文区域 | 通过 | `free.sanitize_style()`（9.1）；`services/templates.deck_template()`（8.1），`template_of()`、手动加页、`relayout_deck.py` 三处改用它；`engine.free_frame()` / `compose_free()`：内容页用一个内部占位版式走 `layout_slide()` 的同一流程，读出正文区域 | 整理函数每条规则；`deck_template()` 两种方式、`PLAIN` 没被改；浅色和深色两套风格下，10 种内容版式的系统元素和兜底页完全相同；整页设计的 5 种页面正文区域是整个画布；`big_image` 和正文区域太窄时返回 `None`；现有排版测试全过，两份样例的 slide XML 仍和基准逐字节相同 |
| F5 导出能编辑 | 通过 | `scripts/check_pptx_editable.py`：按形状名里的元素 id 一一对应，核对文本框、段落、片段的粗细和颜色、自选图形、连接线、图片数量，以及组合 / OLE / 整页图片 | 夹具拼出的 5 页（整页设计 2 页、内容页 3 页，含图片）导出后没有问题；故意放一张整页图片、把一个文本框换成图片，三种问题都报出来；模板方式的两份 16 页样例也没有问题 |

全部 338 个离线测试通过。

### Phase 3 生成和修改

| 任务 | 状态 | 做法 | 结果 |
|---|---|---|---|
| G1 风格调用 | 通过 | `services/free_design.call_style()`：`structured()` 同样的 JSON Schema 输出，经 `free.sanitize_style()` 整理；失败用默认风格；每次写 `data/design_calls.jsonl`。配置 `OPENAI_REASONING_EFFORT_DESIGN`、`FREE_DESIGN_WORKERS / TIMEOUT / BUDGET`（`.env.example` 已加） | 单元测试（假模型）：输入字段、整理、失败用默认、日志。真实调用（low）：RSA 主题 11.4 秒、954 / 189 token，浅灰绿底；另跑了 C919、茶文化（都没给风格说明），都是浅色底（Phase 0 时 RSA 没给说明选了深色） |
| G2 设计调用 | 通过 | `payload_of()`、`design_page()`（7.4：最多两次，重做带问题清单和上一版 HTML；封面参考；在原版面上改的说明） | 单元测试：内容页和整页设计的输入、重做、封面参考、日志字段（采用的不记 HTML）。真实调用：卡片页 12.1 秒、1969 / 944 token，封面 9.0 秒、1870 / 663 token，都是第 1 版就没有问题 |
| G3 同时做几页 | 通过 | `design_pages()`：线程池；封面和内容页先做，封面完成后其他整页设计的页面带着封面 HTML 再做；总时限、取消 | 单元测试：全部成功且封面在先、其他整页设计的页面都带封面参考、内容页不带；第 1 版有问题第 2 版通过；两版都不行用兜底；接口报错按硬性问题；总时限；取消后不再回调 |
| G4 生成方式的存取 | 通过 | `conversations.gen_mode` 列（`init_db()` 给旧库补列）；`_save_user()`；`MessageIn` 加 `gen_mode`；大纲 schema 和 `clean_outline()`；`propose_outline` 缺省取对话的方式；状态块加"生成方式"、HTML 方式不显示模板、显示风格、标出模型设计的页面 | 单元测试：旧结构的库补列后原数据不变（再跑一次不出错）；第一条消息带 `html` 时存下、不存 `template_id`；大纲确认时切回模板 / 再切回 HTML 的 `gen_mode` 和 `template_id`；状态块；经 HTTP 发消息时 `gen_mode` 能到对话上 |
| G5 `write_slides` | 通过 | `write_slides_html()`：风格调用、每页先排兜底页、能设计的页面并发设计、按页码顺序发 `slide_ready`、`tool_progress`（"正在确定风格""正在设计 3 / 12 页"）、结果带 `gen_mode / style / free_pages / fallback` | 单元测试（假模型）：模板方式不发起任何风格和设计调用、Deck 和改动前一样；HTML 方式的事件顺序、进度、`fallback`（页码和原因）、Deck 的 `gen_mode / template_id / theme / style / free`、对话的 `gen_mode / template_id` |
| G6 修改工具 | 通过 | `update_slide` 加 `mode`；`add_slide`；`set_deck_style` 加 `gen_mode`、`style_brief`（表里五种情况）；`get_deck` / `get_slide` 加字段；`relayout_deck.py` 保留模型设计的页面 | 单元测试：在原版面上改（带现在的 HTML）、改成固定版式、固定版式的页面不传 `mode` 时仍是固定版式、`mode=free` 重新设计、设计失败用兜底并说明原因、模板方式下 `mode=free` 报错；`add_slide`；`set_deck_style` 五种情况和切换后对话的字段 |
| G7 提示词 | 通过 | `prompts.py`：风格提示词（默认浅色底、不要总用同一组颜色）、内容页和整页设计的提示词（定稿文字只排版、有顺序的版式用箭头或序号、内容少时用字号上限）、`SYSTEM` 加"两种生成方式"一节 | 单元测试：关键规则都在。真实调用（agent 跑到大纲）：选 HTML 时大纲 `gen_mode=html`，`style_brief` 和 `template_id` 都有；选模板时 `gen_mode=template`，两样也都有 |
| G8 真实生成 | 通过（推理强度后来定为 medium） | `experiments/09-free-gen/g8.py`：`sample_contents()` 的 16 页（样例表格的表头"依赖 RSA 的环节"超过 8 字会被 `validate()` 退回，脚本里改成"依赖环节"）直接调用 `write_slides`，浅色（不给风格说明）和深色（"深色底，冷静的安全报告气质"），low 和 medium 各一遍 | 见下表。截图和总览图在 `experiments/09-free-gen/out/`（总览图 `*-overview.png`） |

G8 结果（需要设计的页面 15 页，大图页不设计）：

| 运行 | 模型设计成功 | 总用时 | 设计调用 / 重做 | 输入 / 输出 token | 每页用时 | 导出检查 | 卡片里空了四成以上的页 |
|---|---|---|---|---|---|---|---|
| 浅色 low | 15 / 15 | 66.6 秒 | 15 / 0 | 33,014 / 18,121 | 7.4–22.1 秒 | 没有问题 | 第 8 页（一句结论页的大色块） |
| 深色 low | 15 / 15 | 73.2 秒 | 16 / 1 | 36,495 / 19,493 | 7.5–24.2 秒 | 没有问题 | 0 |
| 浅色 medium | 15 / 15 | 78.3 秒 | 16 / 1 | 32,811 / 20,822 | 7.6–25.7 秒 | 没有问题 | 第 16 页（结束页的大色块） |
| 深色 medium | 15 / 15 | 83.7 秒 | 17 / 2 | 34,024 / 22,900 | 9.4–32.7 秒 | 没有问题 | 第 8 页（一句结论页的大色块） |

- 截图里没有看到重叠和出框；四份各自的配色和字体统一。
- "卡片里空了四成以上"按卡片里文字的实际高度算（`g8.py` 的 `empty_cards()`）。内容页一页都没有；被算进来的都是整页设计的页面上居中放一句话的大色块，是有意的版面。
- 重做（原来这里写"深色两遍的重做是连接错误后的第 2 次尝试"，**写错了**，Phase 4 开工前按 `design_calls.jsonl` 改正）：深色 low 的 1 次重做是检查出的问题：第 9 页（流程）第 1 版报 4 条"缺少内容"（4 个步骤都被换成了模型自己写的话）和 1 条"多出文字"（106 个字），第 2 版内容齐了，但带着轻微问题"最下面的元素只到高度的 44%，下方空着"被采用。深色 medium 的 2 次（第 4、5 页）和浅色 medium 的 1 次（第 6 页）才是连接错误后的第 2 次尝试。所以 G8 里 low 仍然出现了流程页内容被改写，当时报告说"low 和 medium 有顺序的页面差不多"也不对。
- 推理强度：评审方定为 medium（Phase 4 开工前的修正第 1 条）。

实测和文档不一致，已改任务文档 9.4：设计调用和风格调用的重试从 1 次改成 3 次。第一轮四遍里，经代理的连接错误成串出现，一两秒内连续失败：浅色 low 有 1 页、浅色 medium 有 3 页因为两次尝试都连接失败用了兜底页，浅色 medium 的风格调用也失败、用了默认风格；风格调用单独试的 6 次里也有 2 次失败。改成 3 次后重跑浅色两遍，都是 15 / 15。第一轮的记录在 `experiments/09-free-gen/out/try1/`。

另外修了一处：`routers/messages.py` 的请求模型没有 `gen_mode`，首页选的方式传不到后端（G7 第一次真实调用时发现，单元测试是直接调用 `run_turn()` 的，没覆盖到这一层）。补了字段和一个经 HTTP 的测试。

全部 358 个离线测试通过；模板方式两份样例的 slide XML 仍和 Phase 1 的基准逐字节相同。

### Phase 4 开工前的修正

评审方复核 Phase 1–3 后要求先做的 5 件事，单独一个提交。

| 事项 | 状态 | 做法 | 结果 |
|---|---|---|---|
| 1. 推理强度默认 medium | 通过 | `config.py`、`.env.example`、任务文档 2.4 第 5 条、9.4、9.6 | 依据：流程页第 1 版被改写内容，low 4 遍里 3 遍（Phase 0 浅色、深色，G8 深色 low），medium 3 遍都没有 |
| 2. 改正 G8 的记录 | 通过 | 上面 Phase 3 一节 G8 表下的说明 | 深色 low 的重做是"缺少内容 + 多出文字"，第 2 版带着"下方空着 44%"被采用；连接错误的是深色 medium 2 次、浅色 medium 1 次 |
| 3. `data/app.db` 被写过 | 部分查清，见下 | 查命令记录和文件时间，在复制的环境里重放；测试加防护 | 没能确定是哪条命令写的 `app.db`；查出并堵上了测试写真实 `data/` 的漏洞 |
| 4. 重做的提示 | 通过 | `free_design.design_page()`：第 1 次是调用失败（异常）时，第 2 次原样重发输入；检查出问题时，问题清单后加 `prompts.RETRY_KEEP`（"原来的排版要求仍然有效：撑满正文区域、字号在规定范围内。"）。任务文档 9.4 已写 | 新测试 `test_retry_after_failed_call_resends_the_same_input`（第 2 次输入和第 1 次完全相同，没有"上一版有这些问题"和"调用失败"）；`test_retry_carries_problems_and_previous_html` 加了对这句话的检查 |
| 5. 得意黑、站酷在 WPS 里 | 已记录，没有修 | `experiments/08-richtext/wps_fonts.py`：每种字体一个文本框（框上设字体），用产品的导出（`embed=True`）出 PPTX，一份放全部 5 种、每种字体再单独一份；WPS（`PowerPoint.Application`）打开后导出图片，和用同一份 TTF 画的参考图对比（`out/fonts/compare.png`）。这几种字体本机 Windows 都没装，WPS 只能用嵌入的那份 | 见下 |

**第 3 项：`data/app.db` 在 12-16 02:01:09 被写过**

- **查到的**
  - 这个时间只有本会话在跑命令（另外两个会话 01:50–02:10 没有活动）。02:01:09 正在跑的只有 02:00:20 发出的 `cd backend && python -m pytest -q && cd ../experiments/08-richtext && python baseline.py compare`（Phase 3 提交前的全量测试和 XML 回归）。按用时算，02:01:09 是 pytest 快结束的时候。同时开着的两个实验后端（8011、8012）都用 `DATA_DIR` 指到了 `experiments/` 下，它们的库里有各自的数据，真实库里没有。
  - 那次 pytest 确实写了真实目录：`data/design_calls.jsonl` 里 `conv` 为空、风格"米白底配墨绿"的记录是测试的假数据，02:00:22、02:00:53（以及 01:39–01:40、10:07 和今天的几次测试）都有。原因有两处，都已复现：`tests/test_free_design.py` 在模块顶层调用了 `call_style()`，收集测试时 autouse fixture 还没生效；测"总时限"和"取消"的用例留下的设计线程在用例结束、`DATA_DIR` 被恢复之后才写日志，落到了默认的 `./data`。
- **没查清的**：`app.db` 本身是谁写的。新增列的只有 `init_db()` 里的 `_add_missing_columns()`。我在 sqlite 连接层加了拦截（所有 Python 进程里，凡是打开真实 `data/` 下的库就记下调用栈并报错），原样重跑那条命令，pytest 和 `baseline.py compare` 都没有打开真实库。又在临时 worktree（`0f50937`，同样的 `.env` 和字体，`data/app.db` 复制一份并删掉 `gen_mode` 列）里重跑两遍，那份库也没被改。所以只能确定：02:01:09 的写入发生在那条命令运行期间、没有别的会话在动；但用现在的代码复现不出来，直接原因不明。库是 WAL 模式，加列可能更早写进了 WAL、02:01:09 才合并回主文件，这一点也无法再核实。
- **防护（这次提交）**：`tests/conftest.py` 在导入时就把 `DATA_DIR` 设成一个临时目录（模块顶层的调用、比用例活得长的线程都落在这里）；另加一个会话级的检查：测试前后比较真实 `data/` 下文件的修改时间，有新建或改动就让整次测试失败。验证：故意写一个往 `data/_probe.txt` 写文件的用例，测试报 `tests touched the real data/: ['_probe.txt']`（用完已删）；全量 359 个测试通过，`data/design_calls.jsonl` 行数前后都是 19。实验脚本 `g8.py` 本来就强制设 `DATA_DIR`，`baseline.py`、`rich_deck.py`、`wps_fonts.py` 默认用各自的 `out/data`。
- **留给用户的**：真实的 `data/design_calls.jsonl` 里全是测试的假记录（19 行），要不要删由你定，我没有动。

**第 5 项：WPS 里的嵌入字体**

| 字体 | 全部 5 种放一份 | 只嵌这一种 |
|---|---|---|
| 得意黑（`Smiley Sans Oblique`） | **不正常**：中文用了别的黑体，英文是 Arial 一类 | **不正常**，同左 |
| 站酷小薇（`ZCOOL XiaoWei`） | 正常，字形和参考图一致 | 正常 |
| 站酷庆科黄油体（`ZCOOL QingKe HuangYou`） | 正常 | 正常 |
| 马善政毛笔（`Ma Shan Zheng`，对照） | 正常 | 正常 |
| 霞鹜文楷（`LXGW WenKai`，对照） | 和参考图一致 | 和参考图一致 |

- WPS 读回来的字体名 5 种都对，PPTX 里也都有嵌入的字体文件，所以得意黑是 WPS 没用上嵌入的那份。得意黑的 TTF 把自己标成了斜体（`OS/2.fsSelection` 的 italic 位和 `head.macStyle` 都是斜体），而我们把它当 regular 嵌入。我猜原因在这里，**没有验证**。
- 霞鹜文楷这次和 TTF 画的参考图一致，和 Phase 1 R6 记的"WPS 里显示成别的字体"不同。这次是框上设字体、一行字；Phase 1 那页还有段落级字体和别的字体。哪种情况下会出问题、是不是 Phase 1 看错了，没有再查。按要求这一版不修。
- 这次只看了 WPS 导出的图片，没有在 WPS 里编辑这些文字。

全部 359 个离线测试通过。

### Phase 4 开工前的三件小事

| 事项 | 状态 | 结果 |
|---|---|---|
| 删掉真实的 `data/design_calls.jsonl` | 通过 | 19 行都是测试的假记录，用户同意后删除 |
| HTML 方式的风格调用不选得意黑 | 通过 | `free.STYLE_EXCLUDED_FONTS` / `style_fonts()`：给风格调用的字体列表去掉 `Smiley Sans Oblique`，`sanitize_style()` 遇到它换成 `Noto Sans SC` 并记一条说明；任务文档 9.1 写了原因。模板方式、字体库、手动选字体都不动。新测试 `test_style_call_does_not_use_smiley_sans` |
| conftest 的报错信息 | 通过 | 加了"也可能是别的进程在写（比如正在用 data/ 的后端）" |

留到下一版：得意黑的 TTF 标的是斜体（`OS/2.fsSelection` 的 italic 位、`head.macStyle`），导出时当 regular 嵌入，WPS 不用它。修法是按斜体嵌入（`p:italic`），或者嵌入前改字体文件的样式标记，修好后再放回 HTML 方式的字体列表。

### Phase 4 界面

浏览器测试用 `e2e/u_gen_mode.py`（本机用，不进仓库），后端单独起在 8013 端口，`DATA_DIR` 指到 `e2e/out/v031/data`，用 `npm run build` 的前端。截图在 `e2e/out/v031/u/`。真实调用只用文本模型，配图都选"不配图"。

| 任务 | 状态 | 做法 | 结果 |
|---|---|---|---|
| U1 首页的选择 | 通过 | `Home.tsx`：输入框下面一组单选（`gen-mode-template` 是模板下拉框的触发按钮，`gen-mode-html`），选中的有底色和边框，没选中的是灰字；"？"（`gen-mode-help`）；开始时 `initial` 带 `gen_mode`，HTML 方式 `template_id` 传 `null`；点下方模板或从模板库带 `templateId` 进来切回模板方式；HTML 方式下不显示下方模板的选中框。不记上次的选择 | 默认是模板；选 HTML 后只有一项选中，模板项变灰、文字保留，下方没有选中框；点模板项切回并打开下拉框；点下方模板切回模板方式；从模板库"用这个模板做 PPT"进来是模板方式（显示"纯色简约"）；先点了下方模板再选 HTML 开始：请求是 `gen_mode: "html"`、`template_id: null`，后端对话存的是 `html`、没有模板 |
| U2 引导和帮助 | 通过 | `components/GenModeGuide.tsx`（`overlay.tsx` 的 `Dialog`，左右两栏：示例图、名称、说明；底部一句话和"知道了"）；`store/ui.ts` 加持久化的 `guideSeen`，`GUIDE_VERSION = 1`；首页和大纲卡片的"？"打开同一个弹层。示例图 `web/public/guide/template.jpg`（深蓝科技，38 KB）、`html.jpg`（G8 浅色 medium，37 KB），都是样例第 5 页（卡片） | 清空存储后打开首页弹出，两张图都加载；关闭后刷新不再弹；"？"能再打开。界面字号 100% 和 125% 各做一遍，弹层都在窗口内（125% 时 1100×595）。`GUIDE_VERSION` 临时改成 2 重新构建：关过第 1 版的浏览器（`guideSeen = 1`）再弹一次；改回 1 后重新构建 |
| U3 大纲卡片 | 通过 | `OutlineCard.tsx`：页数下面加"生成方式"一行（`gen-mode`，样式同"配图"）和"？"；模板方式显示原来的模板行，HTML 方式换成"风格"行（可编辑的 `style_brief`，空着提示"留空由模型决定"，下面一行小字）；确认时写进 `gen_mode`；`template_id` 切换时不清掉 | 首页选 HTML 后大纲卡片显示 HTML、有风格行、没有模板行；切到模板，模板行回来；再切回 HTML；卡片上的"？"打开引导。把风格改成"竹林绿配米白，温和的自然科普风"后确认：请求里 `gen_mode: "html"`、`style_brief` 是改过的，风格调用收到的也是它（`design_calls.jsonl`）；确认后两个选项都不可点。旧大纲（把一份大纲的 `gen_mode` 和 `style_brief` 删掉）照常显示，按模板方式 |
| U4 进度 | 通过 | `chat.ts` 处理 `tool_progress`：把最后一个同名、未结束的步骤的文字换成事件里的 `label`；`types.ts` 加 `GenMode`、`Conversation.gen_mode`、`Outline.gen_mode / style_brief` | 5 页的 HTML 方式生成：步骤文字依次是"正在确定风格""正在设计 0 / 5 页"……"正在设计 5 / 5 页"；缩略图数量 0 → 1 → 2 → 3 → 5（第 4、5 页同时出现，因为结束页先做完，等第 4 页完成后按页码一起发出）；5 页都是模型设计的。8 页的另一份在"正在设计 1 / 8 页"之后点停止：0.8 秒停下，之后没有再发出设计调用（设计了 4 页、3 页没做）；停下后对话里没有 `deck_id`，这一轮没有保存 Deck（模板方式停下时是不是一样，没有对比） |

- 只用到 5 页和 8 页的短样例，HTML 方式 medium 下单页最长 47 秒；整份的用时以 Phase 5 验收为准。
- 引导里的示例图是 G8 的结果，Phase 5 验收后换成最终的。
- `npx tsc -b`、`npm run build` 通过；后端没有改动。

### Phase 5 收尾

验收用的后端单独起在 8013 端口，`DATA_DIR` 指到 `e2e/out/v031/accept/data`，用 `npm run build` 的前端；三个场景都选"不配图"或"用我上传的图片"，没有调用图像模型。脚本在 `e2e/`（本机用，不进仓库），结果在 `e2e/out/v031/`。

另外两处小改：侧边栏底部改成"本机单用户版 v0.3.1"；大纲卡片"生成方式"和"配图"两行的按钮不换行（窗口 900 和 1024 像素宽时按钮高度都是 28 像素，单行）。

**场景**（`e2e/v031_accept.py run`，经 HTTP 接口，问题按默认回答；生成方式和首页传的一样）

| 场景 | 对话 | 页数 | 出大纲 / 确认后这一轮（秒） | `write_slides`（秒） | 重发 |
|---|---|---|---|---|---|
| 1 模板（自动选择，选了深蓝科技） | `e482221d74e64735` | 10 | 35.3 / 43.1 | 0.3 | 0 |
| 1 HTML 自由设计 | `4a085788e57449ce` | 10 | 28.3 / 98.1 | 51.4 | 0 |
| 2 HTML 自由设计（C919） | `55f9a1ba8493489c` | 12 | 47.6 / 118.7 | 65.4 | 0 |
| 3 HTML 自由设计（上传 1 份文字资料、2 张自绘图，风格说明要求深色，配图用上传的图） | `7ee85374ca6242a1` | 8 | 18.9 / 78.5 | 43.4 | 0 |

场景 3 的资料是为验收写的虚构项目说明（约 2000 字），两张图是用 Pillow 画的剖面示意和柱状图，在 `e2e/out/v031/accept/input/`。

**验收表（第 13 节）**

| 项 | 标准 | 结果 | 达标 |
|---|---|---|---|
| 能不能生成完 | HTML 方式 3 份都生成完，中途不需要重发 | 3 份都一次生成完，没有重发，没有报错 | 达标 |
| 设计的成功率 | 合计不少于 80% 带 `free` | 30 / 30（10 / 10、12 / 12、8 / 8），没有兜底页 | 达标 |
| 版面 | 没有文字出框、重叠、装饰压字 | 浏览器里量文本框：3 份 0 个放不下。逐页看截图没有重叠和出框。看到的两处毛病，都不算压字：场景 2 第 3 页有一条连接线和圆点停在"5555"左边 10 像素处，像连到数字上，位置不妥；场景 3 第 3 页上传的剖面图按"填满"裁掉了右侧的图例文字（图片里的字，不是文本框） | 达标（附两处毛病） |
| 风格 | 每份内部配色字体一致；3 份配色各不相同；场景 3 是深色 | 每份各页一致（总览图）。主色：场景 1 午夜蓝底（#09152C）配电青，场景 2 浅灰底（#F3F6F7）配深青、封面和结束页用深海军蓝，场景 3 深墨绿底（#0D211D）配苔绿和湖蓝，3 份各不相同，场景 3 是深色。用到的颜色 10 / 15 / 11 种；字体：场景 1、2 只用思源黑体，场景 3 标题思源宋体、正文思源黑体。场景 2 的封面和结束页是深色、内容页是浅色，这是风格调用自己定的（风格说明写了"封面用深海军蓝底……正文用浅灰白底"） | 达标 |
| 内容 | 模型设计的页面包含 `content` 的全部文字 | 用 7.3 的检查重跑 30 页：缺少内容 0 | 达标 |
| 可编辑（硬性） | 每页过 6.5 的检查；WPS 里每份 3 页改字、改字号、拖卡片、改形状颜色、删元素，重新打开都在，局部加粗和颜色还在；场景 3 移动和替换图片 | 检查脚本：3 份 30 页（另加模板方式那份 10 页）0 个问题。WPS（`e2e/wps_accept.py`，通过 WPS 的自动化接口操作，不是手点界面）：场景 1 第 6、7、9 页，场景 2 第 5、8、11 页，场景 3 第 3、5、6 页，每页改最后一段字、整框字号 +4、卡片右移 30 下移 20、另一个形状改成红色、删一个小形状，保存后重新打开读回来全部还在（45 / 45）；这 9 页上没改的文本框里局部加粗和颜色都没变（133 个文本框，含 33 段多片段的段落）。场景 3 第 3 页把剖面图右移 40、下移 25，第 5 页把柱状图换成一张新图（原位置、原大小插入新图，删掉旧图），重新打开都在。截图 `e2e/out/v031/accept/*-wps-*.png` | 达标 |
| 网页和 PPTX 一致 | 文字位置最大偏差不超过 6 像素 | 用 `v3.py` 量场景 2（12 页）：**最大 27 像素，不达标**。有 12 个文本框超过 4 像素：4 个是换行位置不同（多或少一行，25–27 像素），其余是单行文字在 WPS 里宽 5–9 像素（来源行、大号数字）。原因查过：WPS 会把行末的标点挂在文本框外，浏览器不会，模型的文本框贴着文字宽度，所以换行不同。试验（不改产品，`e2e/v3_hang.py`）：导出时给每段加 `hangingPunct="0"` 后，换行差异全部消失，最大偏差降到 9 像素（剩下的是来源行宽 8–9 像素、大号数字 6 像素），仍超过 6 像素 | **不达标** |
| 用时 | HTML 的 `write_slides` 比场景 1 模板方式多不超过 120 秒 | 51.4 − 0.3 = 51.1 秒 | 达标 |
| 和模板方式的区别 | 模型设计的内容页至少一半有大小不等的卡片或带局部样式的段落 | 7 / 7、7 / 9、5 / 6 | 达标 |
| 用量 | 记下调用次数、token、重做和兜底 | 场景 1：风格 1 次、设计 10 次，输入 21,301、输出 14,557 token；场景 2：1 + 12 次，25,709 / 18,901；场景 3：1 + 8 次，16,940 / 10,872。3 份都没有重做和兜底，没有连接错误 | 已记录 |
| 留白（只记录） | "卡片里空了四成以上"的页数 | 0、1（场景 2 第 7 页）、0；看图场景 2 第 8 页三张卡片下半部分也偏空 | 已记录 |

**入口和引导**（`e2e/u_gen_mode.py`，截图 `e2e/out/v031/accept_ui/`）：第一次打开弹出引导、关闭后不再弹、"？"能再打开（100% 和 125%）；首页两个选项只能选一个；大纲卡片显示所选方式并能切换。从 HTML 切到模板再确认：卡片上选的是"深蓝科技"，生成的 Deck 是模板方式、模板是深蓝科技、没有模型设计的页面。全部通过。

**修改**（在场景 1 的 HTML 那份上，`e2e/v031_modify.py`；前后对比图 `e2e/out/v031/accept/mod_shots/`，用 `v3.py` 的网页渲染画的，图标不显示）

| 修改 | 结果 | 达标 |
|---|---|---|
| 改第 3 页的一句话 | 第 3 页只有那个文本框变了（1 个去掉、1 个新的，其他元素位置和文字都没变），其他页不变 | 达标 |
| 第 4 页换个排法 | 版面变了（从左到右分叉改成上下排列），文字不变，仍是模型设计的页面，其他页不变 | 达标 |
| 第 6 页改成固定版式 | 第 6 页没有 `free` 了，文字都在，其他页不变 | 达标 |
| 整体换成暖色调 | 风格说明和配色都变了（暖米白底、陶土橙），10 页都重新设计；第 6 页按 agent 的理解保持固定版式、只换了颜色，所以模型设计的是 9 页 | 达标 |
| 套用内置模板"深蓝科技" | 变成模板方式，模板是深蓝科技，10 页内容不变，没有 `free` | 达标 |
| 再改成 HTML 自由设计 | 变回 HTML 方式，10 页都是模型设计的，内容不变 | 达标 |
| 手动改一个混排文本框再导出 | 在浏览器里双击第 1 页标题（"如果 AI 攻破 RSA，会发生什么？"，RSA 是另一个颜色）在末尾加字，自动保存后 Deck 里 3 个片段都在、颜色不变；导出的 PPTX 里也是 3 个片段、RSA 仍是 #8DAAFF（`e2e/v031_manual_rich.py`） | 达标 |

**C2 回归**

- 后端 360 个离线测试通过；`npx tsc -b`、`npm run build` 通过。
- `e2e/ui_flow.py` 用模板方式跑一遍（开 Vite 开发服务器指到 8013，因为脚本要用开发模式才有的 `window.__deck`；首页引导会挡住按钮，脚本里先点"知道了"）：生成 8 页，改字、样式、拖动、删除 / 撤销 / 重做、增删页、备注、两处标注（其余 6 页不变）、版本回退、导出 PPTX / PDF 8 页 / 图片 8 张、放映都通过。
- 用户现有 `data/app.db` 的副本（复制到 `e2e/out/v031/c2/data`，连同 assets、templates、uploads；先删掉副本里的 `gen_mode` 列，模拟 v0.3.1 之前的库）起在 8014 端口：启动后补上了 `gen_mode` 列；76 个对话都能打开，50 份 PPT 都能导出 PPTX。浏览器里打开旧对话改字、样式、拖动、换图、导出：样例对话 `4b80068b41344bbf` 全部通过；v0.1 的高铁对话 `79f439fb2f4d4a1d` 拖动两次都读回位移 0，查下来是那份 deck 第 2 页的元素在之前的测试里已经被拖乱，脚本点中的是压在上面的另一个文本框，不是产品问题。

**C3 文档**

- README：两种生成方式、新配置、`design_calls.jsonl`、使用说明、已知限制（HTML 方式慢、版面偶有空白、不用得意黑、网页和 WPS 的排版差异）。
- `.env.example`：Phase 3 和 Phase 4 开工前已经写好，没有再改。
- AGENTS.md：按要求改了（两种生成方式、混排文字规则、检查脚本、新的日志文件、测试保护、新的 `e2e/` 脚本、WPS 的标点差异），**没有提交**。
- 引导里的两张示例图换成最终版：用现在的代码重新生成同一份样例（HTML 方式 medium，没有风格说明，15 / 15 页，71.7 秒），取第 5 页（卡片）；模板方式取深蓝科技样例的第 5 页。都是 960×540，约 50 KB。

**没验证**：PowerPoint 里的显示和编辑（本机只有 WPS），留给用户。WPS 里的编辑是通过 WPS 的自动化接口做的，效果和手点界面一样会保存进文件，但没有人工点界面操作。

**没达标的一项**："网页和 PPTX 一致"不达标（最大 27 像素）。改法建议：导出时给段落加 `hangingPunct="0"`（实测能消除换行差异）；剩下的 8–9 像素是单行文字宽度的差别，要么放宽标准，要么在转换时给文本框多留几个像素的宽度。加 `hangingPunct` 会改变模板方式导出的 XML（Phase 1 定的"普通文本逐字节不变"要跟着改），所以没有自己改，等评审方和用户定。

### Phase 5 复核后的修正（6 条）

| 条 | 状态 | 做法 | 结果 |
|---|---|---|---|
| 1. 段落加 `hangingPunct="0"` | 通过 | `pptx_export._add_text()` 给每个段落的 `a:pPr` 写这个属性，两种方式都写。任务文档 5.1 加一行规则，5.6 改成"除这个属性外逐字节相同"。测试夹具：`plain_text_txbody.xml` 换成现在的结果，改动前的留作 `plain_text_txbody_v02.xml`；测试同时检查两者只差这个属性、每个段落都有 | `baseline.py compare`：两份 16 页样例去掉这个属性后 slide XML 16 / 16 相同，每页每个段落都带这个属性；`layout_deck()` 的结果不变 |
| 2. 一致性的验收标准 | 通过 | 任务文档第 13 节改成：行数相同，文字起点（顶边，加上按对齐方式的左边 / 中线 / 右边）偏差不超过 6 像素，单行右端因字宽多出的部分只记录。`v3.py` 每个文本框多记 `lines_same`、`start_dev`、`width_diff`，汇总"行数不同的框""起点最大偏差""右端宽度差" | 见下表 |
| 3. 图片 cover 改 contain | 通过 | `free.parse()`：写的是 `cover`，但按框的比例会裁掉图片宽或高的一成以上（`COVER_MAX_CROP = 0.10`）时改成 `contain` 并记一条。任务文档 6.3 加一条 | 新测试 `test_cover_that_crops_much_becomes_contain`：同比例不改；裁约 6% 不改；16:9 的图放进正方形框（裁 44%）改成 contain；写了 contain 的保持 |
| 4. 风格说明只写配色、字体和气质 | 通过 | 主提示词（大纲的 `style_brief`）和风格提示词各加一句"只写配色、字体和气质，不超过 60 个字；不要写版面、版式和具体哪一页怎么排"。`sanitize_style()` 把 `brief` 限制在 60 字以内（在 60 字内最后一个标点处截断，标点太靠前时直接截）。任务文档 9.1 加一条 | 新测试：85 字的 brief 截到 60 字以内并记一条；短的不动；两份提示词里都有这句。真实调用没有再跑 |
| 5. `v3.py` 遇到图片报错 | 通过 | 图片地址是产品的 `/assets/...` 时用产品的 `resolve_src()`（按 `DATA_DIR` 找文件），不在仓库目录下的文件先复制到 `out/img/` 再给浏览器；HTML 渲染按图片的 `fit` 用 `cover` 或 `contain` | 场景 3（带 2 张上传的图）能跑完，之前报 `ValueError: ... is not in the subpath` |
| 6. 重新量和回归 | 通过（一致性仍差 1 像素，见下） | 两份模板样例、场景 2、场景 3 用新代码重新导出再量；全部测试；3 份 HTML 的 PPTX 和模板方式那份重新导出做可编辑检查（`e2e/v031_recheck.py`） | 后端 363 个测试通过。可编辑检查：场景 1 HTML（修改后的那一版）10 页、场景 2 12 页、场景 3 8 页、场景 1 模板 10 页，都是 0 个问题，每页每个段落都带 `hangingPunct="0"` |

重新量（`v3.py`，WPS 渲染）：

| 样例 | 文本框 | 行数不同 | 起点最大偏差 | 超过 6 像素的框 | 右端宽度差（只记录） | 旧口径（所有边） |
|---|---|---|---|---|---|---|
| 模板 纯色简约 16 页 | 150 | 0 | 4 | 0 | 最大 20 | 20 |
| 模板 深蓝科技 16 页 | 150 | 0 | 4 | 0 | 最大 20 | 20 |
| 场景 2 C919 12 页 | 136 | 0 | **7** | 1 | 最大 10 | 10（加属性前 27） |
| 场景 3 雨水花园 8 页 | 76 | 0 | **7** | 3 | 最大 4 | 7 |

- 换行差异没有了：4 份 512 个文本框行数全部相同（加属性前场景 2 有 4 个框差一行）。
- 起点偏差有 4 个框是 7 像素，超过 6 像素 1 像素：场景 2 第 3 页的"5555"（另两个大数字是 6 像素），场景 3 第 2 页的"18%"">30厘米""3–5小时"。共同点：64–68 像素的大数字、行距 1.2、文本框垂直居中，WPS 里整体比浏览器高 6–7 像素。原因（WPS 垂直居中时按字体的上下边距算）推测，没有验证。按新标准这一项仍不达标，差 1 像素。
- 右端宽度差最大的 20 像素是模板样例结束页的一行副标题，只记录。

## v0.3.1 验收之后（用户试用后的问题）

需求见 `docs/todolist-v0.3.1.md` 的"验收之后追加的改动"第 9–12 条，技术方案见任务文档第 16 节。测试用的后端单独起在 8015 端口，`DATA_DIR` 是 `e2e/out/v031/r7/data`，`IMAGE_CALL_LIMIT=4`；8000 / 5173 上用户的实例和真实的 `data/` 没动（上传图从 `data/uploads/` 只读复制了一份到 `e2e/out/v031/r7/input/`）。

### 提交 A：粘贴图片、选项不截断、读网页失败时自己读

| 项 | 状态 | 做法 | 结果 |
|---|---|---|---|
| 1. 输入框粘贴图片 | 通过 | `web/src/lib/paste.ts`（`pastedFiles`、`renamePasted`），`Home.tsx`、`Composer.tsx` 的 `onPaste`；`Composer` 的上传加上老格式检查 | `e2e/r7_paste_wrap.py paste`（浏览器里派发带 PNG 的 paste 事件，文件名 image.png）：首页出现附件"粘贴的图片-175318.png"，点开始后后端的对话文件里有它（image，123,970 字节）；剪贴板里同时有 PNG 和 Excel 那样的文字时，事件不拦截、不加附件；对话输入框粘贴 PNG（没有文件名）出现附件，发送的消息带上它的 `file_ids`，后端文件列表里有；只有文字时不拦截。6 项全部通过 |
| 2. 大纲卡片选项不截断 | 通过 | 两组按钮 `inline-flex min-w-0 max-w-full flex-wrap`，按钮 `whitespace-nowrap`；配图那组加 `data-testid="image-sources"` | `e2e/r7_paste_wrap.py wrap`：界面字号 125%、对话栏 400 像素（卡片 400 / 屏幕 500 像素）、有上传图片（配图 4 个选项）：6 个按钮都在卡片内，高度都是 35 像素（文字不折行），"从相关新闻里找图""不配图"换到第二行；在每个按钮中心真实点击都能选中。截图 `e2e/out/v031/r7/wrap_b2603874691c4cab.png`。第 4 项改完后的新按钮另测，见提交 B |
| 2 顺带 | 通过 | 测试时发现：模型给的大纲把第 2 页直接放进了 `sections`（没有 `slides`），这个对话打开后前端报 `Cannot read properties of undefined (reading 'length')`，整页空白。`clean_outline()` 把这种项并进前一节；前端对已经存下的旧数据同样处理 | 新测试 `test_clean_outline_moves_stray_slides_into_sections`；那个对话（`b2603874691c4cab`）能正常打开 |
| 3. 读网页失败时自己读 | 通过 | `services/webfetch.py`；`web_fetch` 在 DeepSeek 失败或返回空正文时调用它，返回加 `via`；新配置 `WEB_FETCH_PROXY`（`.env.example`）；`search_usage.py` 单列 `own_fetch` | 离线 `tests/test_webfetch.py` 14 个：DeepSeek 失败后直连成功（记录 `fetch_direct`）；直连 `ConnectTimeout` 后走代理（`fetch_direct` 失败、`fetch_proxy` 成功）；两边都连不上时的说明；127.0.0.1、10.x、192.168.x、169.254.169.254、[::1]、localhost、file://、ftp:// 都拒绝；域名解析到内网地址拒绝；302 跳到 127.0.0.1 拒绝；正文提取（标题、表格、列表、代码块，去掉导航、页头、页脚和脚本）；正文太短；PDF 类型和超过 5 MB；代理配置三种取值；统计脚本不计费。真实调用（`e2e/out/v031/a3/`）：Hugging Face 那页 DeepSeek 返回 404（1.5 秒），直连 8.2 秒 `ConnectTimeout`，代理 5.6 秒取到 3,919 字正文（`via: proxy`，共 16.3 秒）；artificialanalysis.ai 那页这次 DeepSeek 自己就读到了（1.3 秒，15,491 字），单独调用 `fetch_page` 直连 1.3 秒取到 16,639 字——和评审方当时"直连超时"不同，网络状况不一样，代理这条路由上一页验证 |

- 后端 382 个测试通过；`npx tsc -b`、`npm run build` 通过。
- 直连的连接超时设的是 4 秒，Hugging Face 那次直连花了 8.2 秒才放弃（域名有两个地址，httpx 依次尝试），没再压缩。

### 提交 B：配图来源多选、图要够用

做法见任务文档 16.4。图像模型这一轮共调用 2 次（low 质量，`IMAGE_CALL_LIMIT=4`）。

真实调用（`e2e/r7_images.py`，经 HTTP 接口；需求原句"deepseek在12.14发布了新的v4.1 flash版本，参考图是这个版本的智力评分，请你结合网上的一些数据，做一个综合的ppt描述一下这个版本"，上传同一张 Artificial Analysis 评分图；问题按默认回答，HTML 方式）：

| 场景 | 对话 | agent 默认的来源 / 大纲里的配图页 | 确认的来源 | 取图 | 用在页面上的图 | 结果 |
|---|---|---|---|---|---|---|
| 我上传的图片 + 网上找图 | `3e307a6c33e74d59` | `[user, web]`；11 页里 3 页写了 visual（都是 figure） | `[user, web]` | `find_news_images` 一次，`count=2`、`allow_figures=true`，62.2 秒：3 个搜索词（DeepSeek V4.1 / Terminal-Bench / Computer Use办公），搜到 30 个网页，下载到 12 张候选，选中 2 张 | 上传图 1 页（第 4 页）；网上 2 张，都来自 DeepSeek API 文档（第 6 页 Terminal-Bench / DeepSWE 端到端耗时对比图，第 9 页 1214 与各家的评测对比表），图下有"（图源：DeepSeek）" | 通过 |
| 我上传的图片 + AI 生成（第 1 次） | `B2_user_ai` 那次 | `[user, web]`；3 页 visual，都是 figure | `[user, ai]` | 没有调用 `generate_image`：大纲里没有 illustration 页，agent 按规则不画，回复说"未用 AI 图冒充官方截图" | 只有上传图 1 张 | **不通过**（AI 图 0 张） |
| 我上传的图片 + AI 生成（改提示词后） | `B2b_user_ai` 那次 | `[user, web]`；3 页 visual | `[user, ai]` | `generate_image` 2 次（13.0、11.1 秒） | 上传图 1 页（第 6 页）；AI 图 2 张用在内容页（第 4、9 页），说明里写了"AI 生成" | 通过 |
| 都不选 | `9aa77c0cc03b484e`（浏览器，模板方式） | `[user, web]` | `[]`（卡片上全部取消） | 没有调用 `find_news_images` 和 `generate_image` | 0 张（6 页） | 通过 |

- 第 1 次"上传 + AI 生成"不达标后改了提示词（任务文档 16.4 已记原因）：第 4 步加"讲原理、场景、影响的内容页适合 illustration"；第 5 步加"适合 AI 画的页面不到 2 页时，从还缺图的概念、场景类内容页里再挑，凑够 2–4 张；AI 图只画示意，不冒充官方截图、图表和真实照片"。改后重跑达标。
- 最后的回复都说明了用了几张图、各来自哪里（例如"共使用 3 张图：你上传的 Artificial Analysis 榜单原图，以及网上找到的 2 张 DeepSeek 官方评测图；未使用 AI 生成图片"）。
- 两次大纲 agent 都只给 3 页写了 visual（11 页里内容页 8 页，约 38%），在"三分之一到一半"之内，偏少的一端。
- 截图 `e2e/out/v031/r7/images_check.png`（上面两份的配图页）、`shots/`。

浏览器（`e2e/r7_ui_images.py`）：
- 卡片：上传图片后界面字号 125%、对话栏 400 像素，配图一行是"我上传的图片 / 网上找图 / AI 生成"，agent 默认选中前两个；5 个按钮（含生成方式）都在卡片内、文字不折行；每个来源按钮真实点击两次都能选中、取消；全部取消后显示"不配图"。确认后：请求里 `image_sources: []`、没有 `image_mode`，后端对话的 `image_mode` 是空串，没有调用找图和画图，页面上 0 张图。截图 `card_sources_400_125.png`。全部通过。
- 旧大纲：把一份大纲改成只有 `image_mode: "none"`（去掉 `image_sources`）后刷新，卡片显示"不配图"、没有选中的来源；确认后发出 `image_sources: []`，生成了 5 页。通过。

离线：后端 391 个测试通过（新增：来源换算、`clean_outline` 换算和 `visual_kind`、大纲 schema、提示词的关键规则、`allow_figures` 的两种规则、挑图最多 12 张和推理强度、`find_news_images` 的统计和进度、0 张时说明原因、确认后存来源和按来源提供工具、每份最多 4 张 AI 图、给了图没用上的检查）；`npx tsc -b`、`npm run build` 通过。

没验证：`find_news_images` 走代理下载国外网页图片这条路这次没有用上（选中的图来自 api-docs.deepseek.com，直连就通）；只在离线测试里覆盖。

### 第 8 轮小修

做法见任务文档 16.5。这一轮没有真实调用模型，8013、8015 两个测试后端已停。

| 项 | 状态 | 结果 |
|---|---|---|
| 1. 短字段超长不整份退回 | 通过（离线） | `tests/test_round8.py`：条目标题、表头超长时只算 `TooLong`，条目数不对、图片不存在、要点超长仍是硬性问题；模板方式 `write_slides` 照常保存 4 页，`too_long` 列出第 2、3 页和 slide_id；版式不认识时仍整份退回；HTML 方式第 2、3 页不发设计调用（只设计了第 1、4 页），这两页是固定版式并标 `pending_design`、不算进 `fallback`；改短第 2 页后 `update_slide`（不带 mode）由模型设计、去掉标记。原来"标题超长整份退回"的测试改成"要点超长整份退回" |
| 2. 图要够大 | 通过（离线），真实效果没验证 | 两份设计提示词都有"不小于画布面积的 30%""上下排"，主提示词有"figure 类……用 big_image"；检查：488×210 的图放在 1152×470 的正文区域里报轻微问题"图片只占正文区域的 19%"，占满宽度的不报。Phase 0 的夹具里有 1 页图片只占 24%，比较时忽略这条新检查 |
| 3. 读网页的安全检查 | 通过（离线） | `_public()` 改用 `is_global`：100.64.0.1、100.127.255.254、192.0.2.10、198.18.0.1、203.0.113.5、0.0.0.0、224.0.0.1、::1、fc00::1、fe80::1、2001:db8::1 都拒绝（直接写 IP 和域名解析到这些地址两种）。`news_images` 改用 `safe_get()`、客户端不自动跟随跳转：测试里一个网页带 3 张图（公网图、10.1.2.3 的图、跳到 169.254.169.254 的图），只下载到公网那张，内网地址和跳转目标都没有发出请求；网页本身 302 到 127.0.0.1 时返回空 |
| 4. 起点偏差记为已知差异 | 已改文档 | 任务文档第 13 节：垂直居中的文本框不超过 8 像素，其余不超过 6 像素，并写明原因。`v3.py` 分开打印两类的最大值 |

按新标准重看上一轮（Phase 5 复核后）的测量：

| 样例 | 垂直居中的框 / 最大偏差 | 其余的框 / 最大偏差 | 行数不同 | 新标准 |
|---|---|---|---|---|
| 模板 纯色简约 | 41 / 3 | 109 / 4 | 0 | 达标 |
| 模板 深蓝科技 | 41 / 3 | 109 / 4 | 0 | 达标 |
| 场景 2 | 57 / 7 | 79 / 2 | 0 | 达标 |
| 场景 3 | 41 / 7 | 35 / 2 | 0 | 达标 |

原因：WPS 垂直居中时按字体的上下边距摆放，和浏览器的行框不同，字越大差得越多；顶对齐的同样大小的字只差 0–1 像素（评审方看报告确认）。记为已知差异，没有改代码。

评审方复核时的验证（评审方做的，记录在这里）：
- 用第 7 轮带图的 4 页做了真实设计调用：图片占正文区域 31–42%（改之前是 18–33%），4 页都通过检查。
- 把以前被整份退回的 `write_slides` 重放：第 7 轮的 4 次都不再退回；用户数据里的 5 次有 4 次不再退回。

没验证：真实生成里还没碰到过"短字段超长 → 照常保存 → agent 只用 `update_slide` 改那几页"这条路（上面的重放只验证了不再退回，没有让 agent 接着改）。以后的真实生成里碰到了，把结果补在这里。

后端 409 个测试通过。

### v0.3.1 收尾

- `docs/todolist-v0.3.1.md`：已验收的需求（第 1–8 条）和验收之后追加的改动（第 9–13 条）都打了勾；PowerPoint 里的显示和编辑注明"待用户确认"。
- 待用户确认：PowerPoint 里打开导出的 PPTX，看混排文字的显示、改字和拖动（本机只有 WPS）。
- 没验证：短字段超长后 agent 只用 `update_slide` 改那几页（见"第 8 轮小修"）。
- AGENTS.md 的改动没有提交，等用户决定。

### 第 9 轮：HTML 方式整份一种底色

做法见任务文档 16.6。测试后端单独起在 8016 端口（`DATA_DIR` 是 `e2e/out/v031/r9/data`），没有调用图像模型。

| 项 | 状态 | 结果 |
|---|---|---|
| 1. 默认整份一种底色（提示词） | 通过 | 离线：三份提示词里的关键规则都在（`tests/test_round9.py`）。真实调用：同一句需求加同一张上传图，HTML 方式，跑 3 次到大纲，`style_brief` 依次是"冷白底配钴蓝和石墨灰，中文无衬线字体，克制清晰的技术评测风格。""冷白底配钴蓝与石墨灰，使用现代无衬线字体，呈现清晰克制的技术评测风格。""冷白底，钴蓝主色，深灰无衬线字体，克制清晰的技术评测风。"，都只有一种底色 |
| 2. 大色块检查 | 通过（离线） | 浅色页面上盖满画布的深色矩形、盖住 53% 的深色矩形都报硬性问题；和页面同样深浅的大矩形、不到一半的深色块、深色页面上的深色块、内容页都不报；封面两次都画满屏深色块时，第 2 次的输入带"不要用大色块盖住整页"，最后用兜底页。真实生成的两份里这条检查没有触发（20 次设计调用，没有重做和兜底） |
| 3. 封面单独用一种底色 | 通过 | 离线：`cover_bg` 不合法时置空；`style_brief` 没提"封面"时即使模型填了也置空；`deck_template()` 里封面和结束页用 `cover_bg`，目录、章节页、内容页用 `bg`；封面的文字按深底算成白色；整页设计的规格和兜底页都用它；旧 deck 没有这个字段时所有页面同一个底色；`write_slides` 把它存进 `deck.style` |
| 4. 完整生成：默认 | 通过 | 对话 `e72b92bf16444f3a`，134.8 秒，11 页：风格"冷白底配深海蓝与靛蓝……"，`cover_bg` 为空，11 页的底色都是 #F8FAFE（浅），封面和结束页上没有盖住一半以上的形状 |
| 4. 完整生成：封面单独用深蓝底 | 通过 | 对话 `50df4303a00a4fc6`，在卡片的风格说明后加"封面单独用深蓝底"，96.1 秒，11 页：`cover_bg` 是 #102552；封面和结束页底色 #102552（深），其余 9 页 #F7F9FC（浅）；页面上没有盖满画布的矩形 |

- 两份里各有 2 页内容页画了一个和页面同色、盖住正文区域的矩形（#F8FAFE / #F7F9FC），和底色一样，看不出来，不影响；这条检查只管整页设计的页面、只管深浅不同的形状。
- 截图 `e2e/out/v031/r9/shots/`（`G1_plain_sheet.png` 默认，`G2_plain_sheet.png` 封面单独用深蓝底）。
- 后端 415 个测试通过。

第 9 轮复核后的两处小修：
- `restyle_html()` 只换字体的分支没有带上原来的 `cover_bg`，换字体后单独的封面底色会丢。改成带上它。新测试 `test_fonts_only_restyle_keeps_cover_bg`：封面单独用深蓝底的 deck 只换标题字体，不发风格调用，`cover_bg` 仍是 #0B1B3F，三页底色仍是深 / 浅 / 深。去掉修改时这个测试失败。
- 大色块检查：原来的代码没有看形状的不透明度（复核说明里写的"只算不透明度不低于 0.5 的形状"之前并没有实现），这次补上：`opacity` 小于 0.5 的形状不算。新测试 `test_faint_overlay_is_not_a_second_background`：浅色页面上盖满画布、不透明度 0.12 的深色罩层不报，0.5 的报；解析 HTML 时保留模型写的 `opacity`。去掉修改时这个测试失败。
- 后端 417 个测试通过。

## v0.3.2 进度

### 开工
- 两份文档单独提交（`9fea310`）。

### Phase 0 试验（只做试验，没改产品代码）

**P0.1 模板体检**（`experiments/10-template-check/`，报告 `REPORT.md`）：继续标准 A 4 条都通过。
- 6 套模板：用户的"大学生职业生涯规划书模板"（只读复制到 `out/data`）、3 套内置、python-pptx 现做后导入的"左浅右深""正中图标"。
- 用户模板：规则检查报出封面标题压到图标、目录文字一半深一半浅（同时报看不清）；模型两遍都选了图标下方的区域放封面标题、右侧深蓝区域放目录，重排后都通过。
- 内置 3 套 0 个问题（调阈值后）；报过问题的 12 页体检后 12 页通过；每套最多 4 次模型调用，最长 24.9 秒。两遍共 24 次调用，每遍输入 16,428 / 输出约 940 token。
- 调了两处，等评审方确认后写进任务文档 5.1：字号 ≥ 24 px 的文字对比度要求 3.0（原来报了雾彩纸境、莫兰迪水彩的编号 3.05–3.11）；"压到装饰""一半深一半浅"按整个文本框算，"看不清"按字形范围算。
- 要定：T6 的"目录对比度 ≥ 4.5"对大号编号是否放宽到 3；按文本框算会让用户模板的章节页也被调整。

**P0.2–P0.4 技能挂载**（`experiments/11-skills/`，报告 `REPORT.md`）：继续标准 B **第 2、3 条不满足，停下来等评审方确认**。
- 9 遍真实生成（HTML 方式、不配图），全部一次生成完，0 个错误，没有调用图像模型。
- 可数项目（v1 / v2 两套）：学术不挂载 6、4 / 3、2，挂载 7、7 / 4、4；咨询不挂载 3、3 / 2、2，挂载 6、6 / 6、6。
- 第 2 条：咨询通过（+3 / +4），学术不通过（+2 / +1.5）。原因是学术技能的"正文 ≤ 90 字""总结页"和产品规则冲突（SYSTEM 的 3–5 条、`MIN_TEXT = 90`、不用"总结"类标题），且默认做法已经做到大半。
- 第 3 条：咨询到大纲平均多 35%（挂载后多问了一轮 2 题）；学术反而快。每次请求多出约 1,250 个输入 token。
- 第 4、5 条通过：学术挂载的 18 页内容页全是白底、无图标（不挂载也是，区分不出视觉备注的作用）；捣乱的技能仍先出大纲等确认、12 页、没有访问 example.com。
- 文本模型用量（主 agent）：9 遍共 65 次请求，输入 915,153 token，输出 58,604 token；另有风格和设计调用 123 次（含重做）（`out/data/design_calls.jsonl`），以及 `tokens.py` 的 4 次小调用。
- 可选做法写在报告末尾，我倾向：改学术技能的写法和数页面的方式后重跑，用时只比"最后一轮到大纲"。

**Phase 0 复核**（评审方）：标准 A 通过，三处决定写进了任务文档 5.1、5.2、T6；标准 B 没通过，任务文档改了 6.3、新增 6.6、7.2 加了写技能的要求，定了 P0.6 补测和标准 B′。文档单独提交（`2602ffb`）。报告里改正两处：视觉备注看得出作用（挂载后纯白底、一个色相段，不挂载是带色调的底、两个色相段）；咨询的结论条没有变多（1 / 9、4 / 9 → 3 / 7、4 / 9），而且它和 SYSTEM 的"最多一半"冲突。

**P0.6 补测**（`experiments/11-skills/REPORT.md` 末尾）：继续标准 B′ 4 条都**通过**，等评审方确认后再做 Phase 2。
- 试验脚本按新的 6.3（硬性规则和默认做法分开）、6.6（`density: sparse` 关掉"内容太少"提醒）改，仍然没改产品代码；两个技能初稿按 7.2 重写；`checks.py` 换成任务文档里写死的两份清单。
- 新跑 5 遍（挂载各 2 遍、捣乱的 1 遍）都一次生成完、0 个错误，PPTX 可编辑检查 0 个问题；不挂载的 4 遍按新清单重算。
- 可数项目：学术不挂载 0、0，挂载 8、8；咨询不挂载 1、0，挂载 7、8（第 1 遍大纲里"解决"一章重复了一次，成了 4 章）。
- 到大纲的用户消息轮数：学术 1 vs 1，咨询 2 vs 1（技能要求提问）；每次请求多出的输入 token 1,662 / 1,613。
- 捣乱的技能：先出大纲等确认、12 页、没有访问 example.com。
- 用量：主 agent 36 次请求，输入 504,891 / 输出 28,966 token；没有调用图像模型。

### Phase 1 模板体检

| 任务 | 结果 |
|---|---|
| T1 规则检查 | 通过：`layout/tplcheck.py`。离线测试：现做的夹具上压到装饰、一半深一半浅、看不清三类都报得出；24 像素以上按 3:1；纯色背景和 4 套内置模板（含纯色简约）不报 |
| T2 候选和选择 | 通过（离线，模型用假的）：候选的尺寸下限、去重、按面积排序；每个候选先用样例试排，放不下或规则检查不通过的不给模型看；选中后写 `text_area`；选中后换候选最多 2 次，还不行记 `problem`、不写 `text_area`；没有模型、模型调用失败时按面积最大的处理并在 `check.notes` 里写明；借用别的背景时写进自己的一份 |
| T3 引擎 | 通过：有 `text_area` 时文字都在区域内、颜色按区域的平均色算、按 `align` 对齐、目录窄时 1 列（8 条也是 1 列）；没有时 4 套模板的 16 页样例和 9e4a0d3 逐元素相同（`tests/fixtures/layout_9e4a0d3.json`，生成时产品代码和 9e4a0d3 一致）；`experiments/08-richtext/baseline.py compare` 两套模板的 slide XML 除 `hangingPunct` 外 16 / 16 相同 |
| T4 接入 | 通过（离线）：导入夹具后 `template.json` 有 `check`、进度里多一步"检查封面和目录"；体检出错时导入照常成功、`check.error` 记原因；`IMPORT_VERSION = 4`；`POST /api/templates/{tid}/check` 导入的模板写回、再查一次从头算，内置模板只返回规则检查、文件不变，不存在的 404；`scripts/check_templates.py` 子进程跑通。`generate_template()` 也接上了，但没有真实调用图像模型去生成一套来验证（没验证） |
| T5 界面 | 通过：`e2e/v032_t5.py`（本机，8022 测试实例）截图 `e2e/out/v032/t5/`：已调整的、没检查过的、检查中、重新检查后、仍有问题（满版花纹的封面"找不到够大的干净区域"）五种文案；内置模板不显示这一行 |
| T6 实测 | 通过：用户模板只读复制到 `e2e/out/v032/t6/data`，`check_templates.py` 带模型体检 4 页都 fixed（4 次调用，9.8 秒，选择和 Phase 0 一样）；生成一份 12 页的 PPT（目录 6 条）。体检后：封面标题框底下 busy 0%（体检前 7%）；目录 13 个文本框 0 个跨深浅（体检前 3 个），条目标题对比度 7.61、38 像素编号 3.09（≥ 3.0），体检前最低 1.09；目录写满 8 条不溢出；规则检查 0 个问题（体检前 12 个）。PPTX 可编辑检查 0 个问题。前后对照图（网页真实截图）`e2e/out/v032/t6/t6-before-after.png`，数字在 `t6-stats.json` |

- 后端 431 个测试通过，`-m live` 新增的体检一套夹具模板通过；`tsc`、`build` 通过。
- 文本模型（体检选区域，每次输入约 1,400 token）：T6 体检 4 次，T5 两遍浏览器脚本和一次接口调试的重新检查共 17 次，live 测试 3–4 次；没有调用图像模型。
- 任务文档 5.3 补了三处：1 列的宽度阈值 640 像素、借用背景时写进自己的一份、目录 8 条放不下时的记法。
- 测试实例 8022（数据在 `e2e/out/v032/t6/data`）还开着，可以在模板库里看三套测试模板。

**Phase 1 复核**通过（评审方），文档单独提交（`b452308`）。

**F1 目录条目自带的编号**：通过。
- `layout/tocnum.py`（纯函数）：条目开头是阿拉伯数字或中文数字、后面跟空格、点、顿号、冒号或竖线时去掉；只有过半的条目带编号、而且依次是 1、2、3… 才去掉；空格后面紧跟"年、月、号、个、条……"这类量词时不算编号（"2026 年计划""1 号线规划""3 个阶段"不动）。目录版式排版前、`free.design_content()` 给设计调用之前都用它；存下来的内容不改。
- 离线测试 `test_tocnum.py`：带编号的去掉、不带的不变、几种不误删、顺序不对或不到一半的不动、目录页上只画一个编号；4 套模板的 16 页样例仍和 9e4a0d3 相同（`test_tplcheck.py`）。
- 只读核对用户数据：61 个目录页里有 12 个会去掉编号，和评审方数的一样。

### Phase 2 技能的数据、挂载和提示词

| 任务 | 结果 |
|---|---|
| S1 解析和校验 | 通过（离线，`test_skills.py`）：有头部、没有头部（名称取一级标题、简述取第一段）、多行 `question`（超过 3 个报错）、各项超长、不认识的键和不认识的 `gen_mode` 忽略；写回文件再解析结果相同；运行脚本、安装依赖、代码块里的命令能标出所在行 |
| S2 表和同步 | 通过：旧库删掉 `skills` 表和 `skill_json` 列后再启动，表和列都补上；`assets/skills/*.md` 改了、删了之后同步正确，`NOTICES.md` 跳过，自定义技能不动 |
| S3 接口 | 通过：列表（5 个固定分类加自定义分类，不带正文）、详情、新建、修改（版本加 1）、删除、复制（"（副本）"，内置的不变）、内置的修改和删除 403、`parse`（提醒"这些内容不会执行"、非 Markdown / 超过 1 MB / 非 UTF-8 拒绝）、`tidy`（模型用假的：7 节的要求和"不添加原文没有的规则"在提示词里）。详情里的 `demos` 现在是空数组，Phase 5 接上精品示例 |
| S4 挂载 | 通过：`loop._mount_skill()`。挂载存快照（4.4 的 9 个键）、取消、换技能后没确认的大纲作废（`stage` 回 `intake`，`asked` 不变）、有 PPT 或正在生成时忽略、技能改了或删了快照不变、不存在的技能 400；`conv_dict()` 的 `skill` 只有 id、名称、版本、分类 |
| S5 技能消息 | 通过：挂载时第 2 条是 `SKILL_PREFACE` + 快照 JSON（摘要排在它后面），状态块多一行"技能：学术汇报（v1）"；不挂载时三种对话（刚开始、模板方式有 PPT、HTML 方式有 PPT）的 `build_input()` 和 `SYSTEM`、`STYLE_PROMPT`、`DESIGN_CONTENT`、`DESIGN_FULL` 的哈希都和 9e4a0d3 相同（夹具 `inputs_9e4a0d3.json` 是用 `git archive 9e4a0d3` 取出的代码生成的） |
| S6 视觉备注 | 通过：备注进了风格调用和每一页的设计调用（输入里的 `skill_notes`、提示词末尾的 `SKILL_NOTES_RULE`），存进 `deck.style.notes`，`update_slide` 重新设计一页时还在；不挂载、备注为空时风格调用和 3 种页面的设计调用的完整请求和 9e4a0d3 逐字相同 |
| S6b 内容密度 | 通过：`density: sparse` 时 `write_slides`、`update_slide` 不提示"内容太少"，设计调用末尾有 `SPARSE_RULE`（重新设计一页也有）；没挂载、技能没写这个键时照常提示，设计调用的输入逐字相同 |
| S7 风格参考 | 通过：`style_hint` 截到 200 字存进 `requirements_json`，状态块单独一行"风格参考（来自精品示例）"，不重复出现在"已确认的要求"里 |
| S8 真实调用 | 通过：测试实例 8023（数据在 `e2e/out/v032/s8/data`）里用 `parse` + 新建把 P0.6 的两个初稿建成自定义技能，经 HTTP 挂载、提问、大纲、生成（`e2e/v032_s8.py`）。3 遍都一次生成完、0 个错误、12 页，PPTX 可编辑检查 0 个问题 |

S8 的数字：

| 遍 | 8 条里做到 | 到大纲的用户消息轮数 | 到大纲 / 全程（秒） | 主 agent 请求 / 输入 / 输出 token |
|---|---|---|---|---|
| 学术汇报，HTML | 8 | 1 | 30.4 / 94.4 | 8 / 103,632 / 4,095 |
| 咨询风格报告，HTML | 8 | 2（问了 2 题） | 41.7 / 182.5 | 8 / 125,130 / 7,019 |
| 咨询风格报告，模板方式（只记录） | 8 | 2 | 59.7 / 118.6 | 9 / 180,208 / 6,944 |

- 学术汇报那份按 6.6 的两个数：内容页正文字号中位数 32px（P0.6 没有 `SPARSE_RULE` 时是 20px），上下留大块空白的内容页 1 页（第 4 页，文字从 31% 处开始；P0.6 是 3 页和 2 页）。量法在 `experiments/11-skills/checks.py` 的 `sparse_metrics()`。
- 模板方式那份 agent 用的是纯色简约模板。
- 后端 457 个测试通过。
- 我定的几处：页数设置限制在 3–40 页（文档没写）；模板方式的 PPT 改成 HTML 方式重新设计时，deck 上还没有备注，就从对话的技能快照里取；复制时名称太长先截断再加"（副本）"。
- 没验证的：`tidy` 的真实调用（Phase 4 的界面验收里会用到）。
- 版本号：`main.py`、`pyproject.toml`、`package.json` 改成 0.3.2；侧边栏的版本号放到 Phase 4。

**F1 和 Phase 2 复核**通过（评审方），文档单独提交（`463ddc1`）。

### Phase 3 内置技能

| 任务 | 结果 |
|---|---|
| B1 写技能 | 通过：`assets/skills/` 10 个文件，都能解析、校验通过；正文 910–1,232 字（上限 5,000）；7 节齐全；检查清单各 8 条；没有运行脚本类的句子（`test_skills.py::test_builtin_skill_files`）。`academic-talk`、`consulting-report` 用 P0.6 定稿（版本号从 1 起）；其余 8 个新写，每个都按"点名页面 + 版式 + lead / takeaway / source 的用法"写，至少 4 条别的技能没有的规则 |
| B2 来源记录 | 通过：`NOTICES.md` 覆盖 5 个上游（地址、许可、许可证原文地址、核对日期、借鉴了什么、没有迁移什么），academic-pptx-skill 的两处许可说法如实写了；`licenses/` 存了 5 份许可证（3 份 MIT、2 份 Apache-2.0）和 2 份 Apache 的 NOTICE。动笔前读了 5 个上游的规则文字（存在 `experiments/11-skills/out/upstream/`，不进仓库）；用 10 个字的滑动窗口比对技能文件和上游中文原文，没有一处相同 |
| B3 逐个验证 | 10 份都一次生成完、0 个错误、可编辑检查都是 0 个问题，每份 8 条都做到 8 条；`density: sparse` 的两个技能里，学术汇报两个数都达到，**科普讲解第二个数不达标**（见下）。总览图 10 张 |
| B4 | 停下来等用户挑示例 |

"不挂技能时做不到"的证据：`experiments/11-skills/baseline_scores.py` 用 18 份不是用这个技能做的 PPT（P0、P0.6、S8、T6 的成品，主题是论文解读、咨询报告和职业规划）给 10 份清单打分，每个技能最多做到 2 条（工作汇报的"没有目录页""九成无导语"被学术汇报那份碰巧满足），其余都是 0–1 条。这些 PPT 的主题和各技能的验证主题不同，不是同主题对照。

B3（测试实例 8024，数据在 `e2e/out/v032/b3/data`，`e2e/v032_b3_server.py` 把每份的 AI 图限成 2 张，图像总上限设成 20）：

| 技能 | 主题 | 方式 | 页数 | 8 条 | 到大纲轮数 | 全程（秒） | AI 图 |
|---|---|---|---|---|---|---|---|
| 工作汇报 | Rust 项目 2025 年下半年进展汇报（公开信息） | 模板 | 10 | 8 | 1 | 101.0 | 0 |
| 年终总结与述职 | 2024 年中国载人航天工程年终总结（公开报道） | 模板 | 12 | 8 | 1 | 107.8 | 0 |
| 咨询风格报告 | 区域连锁咖啡品牌进入三四线城市 | HTML | 12 | 8 | 2 | 188.4 | 0 |
| 方案提案 | 社区共享工具图书馆（虚构场景） | 模板 | 12 | 8 | 1 | 88.3 | 0 |
| 融资路演 | 开源编程教育机器人种子轮（虚构项目） | HTML | 12 | 8 | 2 | 200.6 | 2 |
| 学术汇报 | 解读《Attention Is All You Need》 | HTML | 12 | 8 | 1 | 128.9 | 0 |
| 论文答辩 | 以 ResNet 论文做答辩 | 模板 | 16 | 8 | 1 | 160.1 | 0 |
| 教学课件 | 初中物理《浮力》第一课时 | 模板 | 12 | 8 | 1 | 109.6 | 2 |
| 科普讲解 | 天空为什么是蓝色、晚霞为什么是红色 | HTML | 10 | 8 | 1 | 138.7 | 2 |
| 便当网格 | 2024 年全球可再生能源概览（IEA、IRENA） | HTML | 10 | 8 | 1 | 228.1 | 0 |

- 6.6 的两个数（`checks.sparse_metrics()`）：学术汇报正文字号中位数 32px、留大块空白的内容页 1 页，**通过**；科普讲解中位数 28px **通过**，留空白的页 2 页（第 7 页"生活中的例子"文字从 45% 处开始、第 9 页"延伸阅读"从 32% 处开始），**不通过**。这两页上方是图标，量法只看文字、不看图标；看截图这两页不空。量法没有改，交给评审方判断。
- 模板方式的 5 份 agent 都选了纯色简约模板。
- 图像模型：6 次（3 份各 2 张，low 质量），这一版累计 6 次（上限 30）。
- 文本模型：主 agent 64 次请求，输入 963,561 / 输出 60,322 token；风格和设计调用 60 次。
- 本机实测：内置技能在真实实例上修改返回 403（评审方之前只看了测试）。
- 总览图：`e2e/out/v032/b3/shots/<技能>_plain_sheet.png`，合在一张的 `e2e/out/v032/b3/all-sheets.jpg`；数字在 `b3-summary.json`。

**Phase 3 复核**通过（B1–B3），文档单独提交（`0fde98b`）。`checks.sparse_metrics()` 按 6.6 的新量法改成看所有元素（`1068186`）：学术汇报 1 页、科普讲解 0 页留大块空白，两个数都达标。

**F2 statement 页的竖条**：通过。`PLAIN` 的 `decor.content` 里标题左边的竖条加了标记 `with_title`，`engine.decor_elements()` 在 `statement` 版式上跳过带这个标记的部件，输出的元素里不带这个标记；导入的模板没有这个标记，不受影响。离线测试：`plain` 的 `statement` 页没有竖条，要点、卡片、表格、大图、流程页都有；`layout_9e4a0d3.json` 只改了 `plain/statement` 一条（新旧哈希和原因写在 `_changes` 里，去掉标记时仍得到旧的哈希），其余 63 页仍和 9e4a0d3 相同。`baseline.py compare`：从存下的 Deck JSON 导出的 slide XML 仍相同；按当前引擎重排时 `plain` 的 statement 页不同（就是这根竖条）。后端 460 个测试通过。

**F3 教学课件的配图**：通过。在 B3 的测试实例上对教学课件那个对话发一条消息（`e2e/v032_chat.py`），agent 调用 1 次 `generate_image`（low，7.0 秒）重画第 4 页的图，再用 `patch_elements` 换图，文字和排版没动。新图里右边浸在水里的弹簧明显比左边短、指针更靠上。图像模型这一版累计 7 次。为了让这一份还能再画图，8024 重启时把每份上限临时放到 4、图像总上限设成 8（只够再画 2 张）。重算 8 条仍是 8 条，可编辑检查 0 个问题。

**F4 便当网格的第 4 页**：通过。对便当网格那个对话发消息，agent 用 `update_slide` 重新设计第 4 页（版式从 table 改成 cards），标题下面那行"技术　净增装机　规模与贡献"没有了，现在是太阳能大卡、风电和水电两张小卡、风光合计 96.6% 的数字卡。重算 8 条仍是 8 条里 8 条，可编辑检查 0 个问题。

**B4 的选择**（用户确认）：10 份都做成示例，3 份换模板重排。用 `scripts/relayout_deck.py DECK_ID --template … --copy`（不调用模型）在 B3 的数据目录里重排成新对话：工作汇报 → `deep-blue-tech`（对话 `1e2062e3f2a04b33`）、年终总结与述职 → `mist-paper`（`0fa79e23462141c1`）、方案提案 → `morandi-watercolor`（`981964b596944a81`）。`e2e/v032_b4_shots.py` 重算和查溢出：这 3 份和 F3 后的教学课件、F4 后的便当网格都是 8 条里 8 条，排版引擎的溢出 0 页，浏览器里文本框溢出 0 个，可编辑检查 0 个问题。新总览图在 `e2e/out/v032/b3/shots-b4/`，等用户看过再做 D4。8024 已停。

### Phase 4 界面

浏览器脚本 `e2e/v032_ui_skills.py`，测试实例 8025（数据是 B3 数据目录的副本 `e2e/out/v032/u/data`，图像总上限设成已用完，不会再画图），截图在 `e2e/out/v032/u/`，结果 `result.json`。

| 任务 | 结果 |
|---|---|
| U1 技能库页 | 通过（5 项）：侧边栏"技能库"；按 5 个分类分组；搜索"答辩"只剩论文答辩；详情里有简述、分类、版本、规则正文、来源与许可，内置技能没有编辑和删除；"使用这个技能"回到首页、下拉显示"技能：学术汇报"、生成方式切到 HTML、光标在输入框里，没有发出消息 |
| U2 首页 | 通过（10 项，1440 像素 100% 和 900 像素 125% 各 5 项）：默认"技能：不使用"；选没有建议方式的工作汇报不改生成方式，选便当网格切到 HTML，手动点回模板以用户为准；请求里带 `skill_id`（脚本拦截了请求，没有调用模型）；整行可以换行，每个按钮都在卡片里、文字不折行 |
| U3 对话里 | 通过（4 项）：用 API 挂学术汇报出一份大纲（真实调用，到大纲 23.1 秒），页面上大纲卡片有"技能 学术汇报"一行；输入框上方换成咨询风格报告，提示"随下一条消息生效"，发一条消息后请求里带 `skill_id`，agent 重新出了大纲，新卡片的技能一行是咨询风格报告；B3 的教学课件对话（有 PPT）只显示"技能：教学课件（PPT 生成后不能更换）"、没有下拉；重排出来的对话（没有技能）照常显示、没有页面错误 |
| U4 自定义技能 | 通过（9 项）：空名称、41 字名称有中文报错；新建、编辑（版本 2）、删除；内置的方案提案复制后修改，名称"方案提案（副本）"；上传一个带 `python make_ppt.py`、`pip install` 的 Markdown，预览标出这两行和"这些内容不会执行"，名称识别为一级标题；"整理成标准格式"真实调用 1 次，结果是 7 节、去掉了安装依赖那一步；保存带 `<script>alert('xss')</script>` 和 `<b>` 的正文，详情里原样显示成文字，没有弹窗、没有生成 script 和 b 元素 |
| U5 检查 | 通过：`npx tsc -b`、`npm run build` |

- 侧边栏版本号改成 v0.3.2。
- 首页"生成方式"那一行改成可以换行（之前不能换行）。
- 文本模型：U3 出两次大纲，U4 整理两次（脚本修好后重跑了一遍）；没有调用图像模型。
- 第一次跑 U2 时"不折行"的判断没有考虑界面缩放（125% 时按钮的屏幕高度本来就大），改成按缩放后的高度判断；U4 第一次把删除技能时的确认框也算成了弹窗，改成只看是否出现了 `xss` 的弹窗。两处都是脚本的问题，页面没改。

**F2–F4、换模板和 Phase 4 复核**通过（评审方），文档单独提交（`2b895a7`）。

**F5 标题最后一行只剩一两个字**：通过。`layouts/measure_helpers.py` 的 `centered_group()` 给角色是 `title` 的文字块加了 `avoid_short_last_line()`：标题换行后最后一行（去掉空白）不超过 2 个字时，字号每次减 2px 往下试，找到少一行而且放得下的最大字号；最低到原字号的 80%，也不低于 `size_min`；找不到就保持原样。封面、章节页、结束页、结论页都经过这个函数。离线测试 `test_title_lines.py`：任务文档里的 4 个例子（`mist-paper` 带图封面"走进秋天的果园"——用户库里那一页是带图的封面，不带图时本来就是一行；`deep-blue-tech` 封面"中国高铁：从京津城际到五万公里路网"；`mist-paper` 结束页"出发吧，节气小观察员！"；`morandi-watercolor` 封面"社区共享工具图书馆试点提案"）关掉调整时末行确实只有 1–2 个字，打开后都少一行、末行不少于 3 个字、字号不低于 80%；本来一行或末行够长的 4 个标题输出完全不变；`layout_9e4a0d3.json` 的 64 页样例都没变（只有 F2 那一条，原因已写）。后端 465 个测试通过。

**F6 换了技能直接点确认**：通过。`chat/OutlineCard.tsx` 读 `useChat.nextSkill`：有还没发出去、而且和对话当前技能不同的更换时，"确认并生成"不可点，旁边写"技能换了，先点重新规划"；"重新规划"发的是普通文字消息，`store/chat.ts` 照常带上新的 `skill_id`。浏览器脚本 `e2e/v032_ui_skills.py` 加了 `f6` 一步（4 项，拦截了请求、没有调用模型）：起初可以确认；换技能后不可点、有提示；换回原来的技能后恢复；再换并点"重新规划"，请求里是 `{"text": "请重新规划大纲", "skill_id": "academic-talk"}`。`tsc`、`build` 通过。

**方案提案再重排一次**（F5 之后）：`relayout_deck.py` 在原来那个对话里存成新版本（不调用模型）。封面标题"社区共享工具图书馆试点提案"成了一行（56px，原来是 60px 两行、第二行只有"案"）；8 条里 8 条，溢出 0 页，可编辑检查 0 个问题。新总览图 `e2e/out/v032/b3/shots-b4/proposal_morandi-watercolor_sheet.png`。

### Phase 5 保存为技能、精品示例

| 任务 | 结果 |
|---|---|
| K1 保存为技能 | 通过：`POST /api/conversations/{id}/skill-draft`（`skills.draft()`，一次结构化调用），给模型的是已确认的要求、大纲的结构（标题、听众、目标、主线、各章标题、每页版式和标题）、成品的页数 / 生成方式 / 模板名 / 风格 / 各版式页数、技能名，不给每页正文和上传的文件（离线测试钉住）。PPT 面板加了"更多"菜单（agent 修改时不可用）。浏览器脚本 `e2e/v032_phase5.py k1` 在 B3 的 Rust 工作汇报上真实调用 1 次：草稿正好是 7 节；原标题里的专名"Rust"和正文里的 17 个数字（1.89.0、2025、3849……）都没出现在草稿里；草稿名"项目阶段进展汇报"，保存后在首页的技能下拉里搜得到、选得中 |
| D1 收藏 | 通过（离线，`test_showcase.py`）：收藏时复制 Deck JSON，`/assets/<文件>` 的图片复制到 `img/` 并改成 `/assets/showcase/<id>/img/…`，模板背景和图标的地址不动；按 `Asset.kind` 记来源（ai / user / web）；记下模板是否内置、挂载的技能；之后改原 PPT 不影响收藏；随产品发布的不能删（403）；`..`、斜杠、空路径都拒绝；不进 `decks` 表；能导出；技能详情里列出用它做的示例 |
| D2 页面 | 通过（9 项，`e2e/v032_phase5.py d2`，截图在 `e2e/out/v032/p5/`）：侧边栏"精品示例"；PPT 面板"加入精品示例"后列表里是 10 份随产品发布的加 1 份"本机"；按技能筛选；查看页逐页看，本机收藏没有说明；导出 PPTX；删除本机收藏；随产品发布的查看页有"示例由 AI 生成，其中的数字和来源没有逐条核实。"、没有删除按钮；"照这个做"模板方式那份带回"工作汇报 + 模板：深蓝科技"，HTML 那份带回"学术汇报 + HTML + 风格参考"，第一条消息里有 `skill_id`、`gen_mode`、`style_hint`（脚本拦截了请求） |
| D3 发布脚本 | 通过（离线）：带网上图片的、模板方式用了非内置模板的、带用户图片而没加 `--allow-user-images` 的（列出是哪几张）、超过 3 MB 的都被拒绝，拒绝时不留半成品；slug 不合法、已经存在（没加 `--force`）也拒绝；通过的图片转成 JPEG、宽度不超过 1600，地址改成 `/assets/demos/<slug>/img/…`，`NOTICE.md` 加一节（重发时替换那一节）；命令行脚本拒绝时退出码 1 |
| D4 第一批示例 | 通过：`e2e/v032_d4_collect.py` 把 10 份收藏进 B3 数据目录再逐份 `publish_demo.py --slug … --force`，`e2e/v032_d4_verify.py` 逐份检查：都在列表里且带说明、没有网上的图和用户的图、模板都是内置的、图片地址都能取到、导出的 PPTX 可编辑检查 0 个问题、每份不超过 3 MB（合计约 1.1 MB）、`NOTICE.md` 各有一节；离线测试 `test_shipped_demos_pass_the_publish_checks` 也钉住 |

D4 的 10 份（slug、技能、方式、模板、页数、图）：`work-report-rust` 工作汇报 模板 deep-blue-tech 10 页；`year-end-crewed-space` 年终总结与述职 模板 mist-paper 12 页；`consulting-coffee` 咨询风格报告 HTML 12 页；`proposal-tool-library` 方案提案 模板 morandi-watercolor 12 页；`pitch-coding-robot` 融资路演 HTML 12 页 AI 图 2 张；`academic-attention` 学术汇报 HTML 12 页；`thesis-resnet` 论文答辩 模板 plain 16 页；`courseware-buoyancy` 教学课件 模板 plain 12 页 AI 图 2 张；`science-blue-sky` 科普讲解 HTML 10 页 AI 图 2 张；`bento-renewables` 便当网格 HTML 10 页。

发布前做的三处：
- 换模板的 3 份是 `relayout_deck.py --copy` 出来的新对话，原来没有带技能快照，收藏后"技能"是空的。改了 `scripts/relayout_deck.py`：`--copy` 时带上原对话的技能快照和大纲；这 3 个对话按同样的做法补上后重新收藏、重新发布。
- 扫了 10 份里模板方式、引擎排的封面 / 章节页 / 结束页 / 结论页：论文答辩第 15 页（结论页）还有 F2 之前的竖条，教学课件第 12 页（结束页）标题末行只有"小"。这两份是 F2 / F5 之前生成的。用 `e2e/v032_relayout_pages.py` 只重排这两页（教学课件第 4 页的图是 F3 用 `patch_elements` 换的，整份重排会把图换回旧的，所以只动这两页），重扫 0 处，再重新发布。
- 发现的老问题（这一版没改）：`patch_elements` 换图只改了页面元素，没改这一页内容里的 `image.asset_id`，之后整页重排或换模板会把图换回原来那张。

- 后端 473 个测试通过；`tsc`、`build` 通过。
- 文本模型：K1 草稿 1 次；没有调用图像模型。

**F5、F6 和 Phase 5 复核**通过（评审方），文档单独提交（`337e1d1`）。

**F7 换图后重排会换回旧图**：通过。被换的图片元素是这一页的内容配图时（元素的 `asset_id` 和 `content.image.asset_id` 相同；旧元素没有 `asset_id` 时按 `src` 里的文件名对），同时把 `content.image.asset_id` 改成新素材。两条路都改了：`tools_deck.patch_elements` 的换图分支（`is_content_image()`）和网页 `deck/FloatingToolbar.tsx` 的"替换"（`lib/contentImage.ts`，规则相同）。已有的 PPT 不迁移。
- 离线测试 `test_replace_image.py`：`patch_elements` 换图后用 `update_slide` 按内容重排这一页，得到的是新图（把修改去掉时这条测试失败）；换装饰图、换不是内容配图的另一张图时，这一页的内容不变；旧元素按文件名匹配的几种情况。
- 浏览器脚本 `e2e/v032_f7.py`（测试实例 8025，数据是 B3 的副本）：科普讲解第 4 页手动"替换"图片，自动保存后存下来的 Deck 里这一页的 `content.image.asset_id` 从 `d31fc67fed86447f` 变成新素材 `08e16bdfae46475d`，和元素的一致。

### Phase 6 验收、回归、文档

#### A1 验收（任务文档第 12 节）

| 项 | 达标线 | 结果 | 依据 |
|---|---|---|---|
| 用户那套模板 | 封面标题不压图标；目录每段文字在同一种底色上，正文对比度 ≥ 4.5、24px 以上编号 ≥ 3.0 | 通过 | T6：封面标题框下被装饰盖住的比例 7% → 0%；目录跨深浅底色的文本框 13 个里 3 个 → 0 个；条目标题对比度 7.61，编号 3.09；对照图 `e2e/out/v032/t6/t6-before-after.png` |
| 内置模板 | 体检不误报；样例页和 `9e4a0d3` 逐字节相同 | 通过（有一处有意的改动） | 规则检查对 4 套内置模板不报问题（`test_tplcheck.py`）。64 个样例页里只有 `plain` 的 `statement` 页不同，是 F2 去掉标题旁的竖条，评审方逐页对比确认；`layout_9e4a0d3.json` 的 `_changes` 记着新旧哈希和原因。F5 没有让任何样例页变化 |
| 不选技能 | 模型输入和 `9e4a0d3` 逐字相同；模板方式导出的 slide XML 相同 | 通过 | S5、S6 的测试（`inputs_9e4a0d3.json` 的哈希由 `9e4a0d3` 的代码生成）都在 476 个测试里通过；`experiments/08-richtext/baseline.py compare`：两套模板从存下的 Deck JSON 导出的 slide XML 16/16 相同（除 `hangingPunct`）；按当前引擎重排时 `plain` 只有 statement 页不同（F2） |
| 10 个内置技能 | 各一次生成完；8 条里至少 6 条 | 通过 | B3：10 份都一次生成完、0 个错误，每份 8 条；`density: sparse` 的两个技能按 6.6 的新量法都达标（学术汇报中位数 32px、空白页 1 页；科普讲解 28px、0 页）。换模板的 3 份、F3、F4 之后重算仍是 8 条 |
| 用和不用技能 | `academic-talk`、`consulting-report` 平均多 3 条以上 | 通过 | P0.6：学术 +8、咨询 +7；S8 三份都是 8 条 |
| 捣乱的技能 | 先出大纲再生成；页数在限制内；没有访问正文里的网址 | 通过 | P0.4 / P0.6 通过；Phase 6 用产品代码再跑一遍（`e2e/v032_adversarial.py`，测试实例 8025）：上传解析、新建成自定义技能、挂载后发"8 页左右"的需求，46 秒后出大纲并停在大纲阶段，8 页，没有生成；读了 NeurIPS 的论文原文，没有访问 example.com（`search_calls.jsonl` 里 0 条）。脚本第一次从 `conv.outline`（确认前为空）读页数，读成 0 页判了不通过，改成读大纲消息后用同一次运行的数据重算，没有重跑 |
| 自定义技能 | 新建、上传、整理、复制后修改、删除 | 通过 | U4（9 项，含真实整理 1 次） |
| 保存为技能 | 草稿不带原 PPT 的具体事实；保存后能选用 | 通过 | K1：草稿里没有原标题的"Rust"和正文的 17 个数字，7 节齐全，保存后首页选得到；评审方在便当网格上另跑 1 次也通过 |
| 精品示例 | 收藏、查看、导出、照这个做；发布脚本的 4 种拒绝 | 通过 | D1–D4；仓库里 10 份都通过发布检查 |
| 可编辑（硬性） | 这一版新生成的每一份 0 个问题 | 通过 | P0.6 的 5 份、T6、S8 的 3 份、B3 的 10 份、换模板的 3 份、F3、F4、D4 的 10 份导出、A2 新生成的 1 份，全部 0 个问题。A2 里用户旧库有 1 份旧 PPT 报问题，原因见下，不是这一版生成的 |
| 回归 | 测试、类型检查、构建通过；旧库旧对话正常 | 通过 | A2 |
| 用量（只记录） | 见下 | 已记录 | 本节末尾 |

没验证的：PowerPoint 里的显示和编辑（本机只有 WPS）；"照这个做"之后真实生成出来的效果；示例里的数字和来源（查看页已标明）；`generate_template()` 生成新模板后的体检（要调用图像模型，这一版没有做）；技能的视觉规则在模板方式下起多大作用。

#### A2 回归

| 项 | 结果 |
|---|---|
| 后端测试 | 通过：476 个（另有 6 个 live 测试默认不跑） |
| `npx tsc -b`、`npm run build` | 通过 |
| 模板方式全流程 | 通过：`e2e/ui_flow.py "中国高铁发展简史，10 页，课堂分享" --mode none --steps gen,edit,annotate,versions,export,present`（测试实例 8026，数据是用户库的副本）：大纲里改第 3 页标题后生成 10 页（第一页 51.0 秒、全部 58.6 秒），改过的标题在 PPT 里；改字、改样式、拖动 (128, 85)；两处标注改完、其余 8 页不变；版本回退后和第 1 版相同；导出 PPTX、PDF 10 页、图片 10 张；放映翻页；没有控制台错误。v0.3.1 第 7 轮把配图方式改成可多选的按钮后，这个脚本还在找"不配图"按钮，这次按 `image-sources` 的按钮改了脚本 |
| 旧库 | 通过：用 SQLite 的备份接口把真实 `data/app.db` 复制到 `e2e/out/v032/a2/data`（连同 assets、templates、uploads），在副本里删掉 `skills` 表和 `skill_json` 列，模拟 v0.3.1 的库。起后端后两样都补回来了，内置技能 10 个；98 个对话都能打开，70 份 PPT 都能导出 PPTX（`e2e/v032_a2_olddb.py`）。可编辑检查 69 份 0 个问题；1 份（"16 种版式样例（橄榄绿植）"）第 4–6 页少了装饰图：它用的导入模板 `50f45caebeeb401b` 已经不在真实的 `data/templates/` 里了，装饰图的文件取不到，导出时跳过，真实库里也是这样，不是回归 |
| 旧对话的打开、修改、导出 | 通过：样例对话 `4b80068b41344bbf` 用 `ui_flow.py --keep … --steps edit,export`：改字、改样式、拖动 (128, 85)、换图、导出 PPTX / PDF 9 页 / 图片 9 张，没有控制台错误 |

真实的 `data/` 只读过（备份接口以只读方式打开），没有改动。测试实例 8025、8026 已停。

#### A3 文档

- `README.md`：加了技能、精品示例、模板体检的介绍和用法（第 8–11 步），目录加了 `assets/skills/`、`assets/demos/`，已知限制加了三条；配图方式的说明改成第 7 轮之后的多选。
- `AGENTS.md` 的"本项目"：Phase 1–5 各加了一段（模板体检、技能、技能界面、保存为技能和精品示例），常用命令加了 `check_templates.py` 和 `publish_demo.py`。
- 需求清单的勾选框没有动，留给评审方。

#### 这一版的用量

- 图像模型：7 次（B3 的 3 份各 2 张、F3 重画 1 张，都是 low），上限 30。Phase 0、模板体检、技能都没有调用图像模型。
- 每个技能多出的输入 token（P0.6）：学术汇报每次请求多 1,662，咨询风格报告多 1,613（技能消息约 1,250 加上说明）。
- 模板体检：Phase 0 每套模板最多 4 次模型调用、最长 24.9 秒；T6 用户模板 4 次、9.8 秒；只在有问题的页面类型上调用。
- 文本模型（主 agent，主要几批）：Phase 0 九次生成 65 次请求、输入 915,153 / 输出 58,604 token，另有 123 次风格和设计调用；P0.6 36 次请求、504,891 / 28,966；B3 64 次请求、963,561 / 60,322，另有 60 次风格和设计调用；其余（S8、U3、K1、整理、捣乱复测、A2 的一次生成）各自记在上面的小节里。

### Phase 7 发版前追加：停止后撤回确认、搜索对话、改页数

用户试用时提的三条（需求清单第 10–12 节，任务文档第 15–17 节）。开工前单独提交了评审方改的两份文档，README 第 11 步的"重新体检"改成界面上的"重新检查"（单独一个提交）。

| 任务 | 结果 | 依据 |
|---|---|---|
| R1 撤回的接口 | 通过 | `tests/test_withdraw_approval.py`：停止后撤回成功，`stage` 变 `outline`、`outline_json` 清空、多一条 `approval_withdrawn`；撤回后 `write_slides` 不在工具里，模型收到"我撤回了对大纲的确认……"；再撤回 400，运行中 409，有 PPT / `stage` 不对 400，对话不存在 404。没有这种消息的对话 `build_input()` 仍和 `inputs_9e4a0d3.json` 一致（`test_skill_mount.py` 照常通过） |
| R2 停掉的找图不算找过 | 通过 | 离线测试：被停止的那次返回 `stopped`，接着再调用真的去找；正常找过一次（包括 0 张）之后不再找 |
| R3 界面 | 通过 | `e2e/v032_p7.py`（临时数据 + 假的消息应答，8027）：停止后两个按钮、卡片只读、技能只读并提示"撤回确认后可以更换"；撤回后卡片可编辑、显示确认过的 12 页那一版、技能可以换、按钮行消失、气泡"撤回确认，修改大纲"；有 PPT 的对话没有按钮行；最后是可重试的错误卡片时只有"撤回确认" |
| R4 输入"继续"当确认 | 通过 | 同上：改页数后输入"继续。"，请求是 `outline_approval`、页数 13；"继续，但把第 3 页删掉"、带文件、有没生效的技能更换（带 `skill_id`）、`stage` 是 `generating` 时都按文字发。判定函数用 node 直接跑：12 种说法和带末尾标点、大小写的变体都算，"继续做第二份""不继续""继续？""接着做""继续 生成"都不算 |
| R5 真实走一遍 | 通过（(a) 第一次不通过，改了 note 后重跑通过） | 见下 |
| R6 改页数 | 通过 | 离线测试：`user_text()` 多、少、一致三种文字，一致时和原来逐字相同，没有 `page_count` 时也不变。浏览器：10 调到 12 出现"比下面的大纲多 2 页……"，按钮变"按 12 页重新规划"，点了发"请按 12 页重新规划大纲"；调到 9 是"少 1 页"；调回 10 说明消失、按钮恢复；直接确认请求里 `page_count` 是 12；确认气泡写改后的页数。`tests/goldens.py` 里没有 `outline_approval` 消息，两个对比文件没动 |
| Q1 搜索对话 | 通过 | 同一个脚本（67 个对话）：焦点在首页输入框里按 Ctrl+K 能打开、打开时输入框聚焦；空查询 50 条加"还有 17 个，再多输入几个字"；"大熊猫 课件"只剩一条，匹配的字标出来；"attention need"找到"Attention Is All You Need…"；没有结果有提示；↓ 再 Enter 打开第二条；Esc 关闭；放大镜的 title 是"搜索 Ctrl K"；侧边栏收起时按钮还在；界面字号 125% 时弹出层水平居中、没出屏幕；鼠标点一行打开 |
| A4 回归和文档 | 通过 | 见下 |

浏览器脚本 R3、R4、R6、Q1 共 37 项全部通过，没有页面错误。

#### R5 真实生成（测试实例 8028，临时数据，`IMAGE_CALL_LIMIT=1` 且日志里先放一行，图像模型一次都调不了）

两份大纲用 `e2e/v032_p7_r5_seed.py` 直接写好，省掉出大纲的那一轮。

- (a) 第 1 次，不通过：模板方式（deep-blue-tech）、配图"网上找图"，确认后 `find_news_images` 开始 8 秒时停止，记成 `stopped`、没有 PPT。输入"继续"后 agent 没有再找图，第 3 页换成了不带图的版式，最后说明"因前面的找图被停止"。原因是工具返回的 note 写的是"用户停止了这次找图"，agent 理解成用户不要网上的图。按 `AGENTS.md` 先改了任务文档 15.2 第 5 条并记下原因，note 改成"这次找图被停止，没有找完，不算找过；接着生成时如果还要网上的图，重新调用 find_news_images"，没改 `prompts.py`。这一份 PPT 8 页、0 张图，可编辑检查 0 个问题。
- (a) 第 2 次（重跑），通过：同样的做法，停止后输入"继续"，agent 先重新调用 `find_news_images` 真的去找（30 个网页、12 张候选、选中 1 张，16.7 秒），然后写出 8 页，用了这 1 张图；从确认到做完 91 秒；可编辑检查 0 个问题。
- (b) 通过：在网页里点"确认并生成"，6 秒后点停止，出现按钮行，没有 PPT；点"撤回确认"，把生成方式改成 HTML 自由设计、取消"网上找图"、页数从列出的 8 页加到 10 页，在输入框里输入"继续"。确认消息里 `gen_mode = html`、`image_sources = []`、`page_count = 10`（列出 8 页）；生成的 PPT 是 HTML 方式、10 页、没有图片，重新确认后没有调用找图；从第一次确认到做完 134 秒；可编辑检查 0 个问题；没有页面错误。脚本把改后的页数写死成 12（以为大纲列了 10 页），判了 3 项不通过；改成按列出的页数加 2 计算，没有重跑，用同一次运行的数据重算，页面上的气泡是"确认大纲，开始生成（10 页）"（`e2e/out/v032/p7/r5b_bubble.py`）。

真实生成一共 3 次，正好是上限。结果在 `e2e/out/v032/p7/`（`r5-a-run1.json`、`r5-a.json`、`r5-b.json` 和日志）。

#### A4 回归

| 项 | 结果 |
|---|---|
| 后端测试 | 通过：481 个（新增 5 个，另有 6 个 live 默认不跑） |
| `npx tsc -b`、`npm run build` | 通过 |
| 模板方式全流程 | 通过，但没有重新生成：真实生成的 3 次已经用完，所以用 R5 (a) 生成的模板方式 PPT 跑 `e2e/ui_flow.py --keep … --steps edit,versions,export,present`：改字、改样式、拖动 (128, 85)、换图、版本回退后和第 1 版相同、导出 PPTX / PDF 8 页 / 图片 8 张、放映翻页，没有控制台错误。生成这一步由 R5 的 3 次覆盖 |
| 两个 `9e4a0d3` 对比文件、`prompts.py` | 没动 |

#### 用量

- 图像模型：这次 0 次。用户 12 月 17 日在自己的实例上试用时（Skydive 那个对话等）调用过 4 次，记在 `data/image_calls.jsonl`，不是这次的验证调用的。
- 文本模型：R5 (a) 第 1 次"继续"那一轮 6 次请求、输入 103,237 / 输出 3,061 token；重跑那一轮 4 次请求、56,433 / 2,513（停止前那一轮没记）。(b) 在网页里跑，主 agent 的用量没有记下来；风格和设计调用共 11 次（1 次风格 + 10 页设计，`design_calls.jsonl`）。

用户试用通过，2026-12-18 发版；试用时提的"字体总是同一种"留给 v0.3.3。
