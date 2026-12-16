# ppt-agent v0.3 预研：让 DeepSeek 当主模型

这份文档给负责做实验的模型看。它只是一次实验，不是 v0.3 的实现任务；v0.3 的需求清单等实验结果出来再写。

## 1. 为什么做

项目的目标是做成 DeepSeek Harness 的插件，到时主模型是 DeepSeek。现在主模型是 GPT（`gpt-6.2-sol`）。这次实验要回答三个问题：把主模型换成 DeepSeek 之后，现有流程能不能跑通，成品差多少，哪些功能用不了。

实验用的还是我们自己的对话循环（`backend/app/agent/loop.py`），只换模型。它回答的是"模型行不行"，不回答"换成 Harness 的循环行不行"，后者不在这次的范围内。

## 2. 已知的事实

### 2.1 已验证【2026-12-13 实测】

用 `.env` 里的 `DEEPSEEK_API_KEY` 直连 `https://api.deepseek.com`，每项各发了一个很小的请求：

- 账号下有两个文字模型：`deepseek-flash` 和 `deepseek-v4-pro`。
- DeepSeek 提供和 OpenAI 相同格式的 Responses 接口。用 `loop.py` 里的同一组参数（`instructions`、`input`、`tools`、`stream=True`、`store=False`、`include`、`reasoning.effort`、`parallel_tool_calls`）调用 `deepseek-flash` 成功。
- 流式事件里有循环用到的 `response.output_text.delta`、`response.output_text.done`、`response.completed`。
- 函数工具调用成功。一步里只有一个调用时，把上一步输出里的 `reasoning` 和 `function_call` 项原样放回 `input` 再请求（`_merge_turn_items` 的做法）也成功。一步里有多个调用时不行，见 2.4。
- `text.format` 的 `json_schema`（`strict: true`）结构化输出成功，这是 `openai_client.structured()` 的用法。
- `deepseek-flash` 能看图（`input_image`，base64）。
- `reasoning.effort` 的 `low`、`medium`、`high` 都被接受。
- 不改代码就能切换模型：
  - OpenAI SDK（本机是 2.43.0）在没有传 `base_url` 时会读环境变量 `OPENAI_BASE_URL`。
  - `Settings` 里环境变量优先于 `.env`。`OPENAI_TEXT_MODEL`、`DATA_DIR` 和空的 `OPENAI_PROXY_URL` 都能用环境变量覆盖；代理地址为空就是直连。

### 2.2 来自 DeepSeek 文档【待验证】

文档地址：https://api-docs.deepseek.com/guides/responses_api/

- `deepseek-v4-pro` 不支持看图。
- `input_file` 只支持 `file_id`，不支持 `file_data`。`services/file_parts.py` 给模型看 PDF 原样页面时用的是 `file_data`，预计不可用。
- `developer` 角色的消息在 `deepseek-flash` 上当作 system，在 `deepseek-v4-pro` 上当作 user。我们的状态块是 `developer` 消息。
- `include`、`store`、`parallel_tool_calls` 会被忽略，不报错。推理项只保留纯文本，不支持加密的推理内容。
- 上下文 100 万 token。
- 价格（每百万 token，低峰 / 高峰，美元）：

| 模型 | 输入 | 输出 |
|---|---|---|
| `deepseek-flash` | 0.15 / 0.3 | 0.6 / 1.2 |
| `deepseek-v4-pro` | 0.66 / 1.32 | 1.98 / 3.96 |

### 2.3 其他

- 模型列表里没有画图模型。AI 配图、模板工坊、按截图或 PDF 生成模板仍然要用 OpenAI 的图像模型。
- `e2e/ui_flow.py` 里的 `BASE` 写死为 `http://localhost:5173`。
- 后端每一轮结束会打一行日志 `turn usage {...}`，里面有输入、输出、推理的 token 数和请求次数。

### 2.4 实验中发现、需要先修的问题【2026-12-13 两个模型都实测】

一步里有多个工具调用时，产品发回去的顺序是"调用 1、结果 1、调用 2、结果 2"，推理内容只放在第一个调用前。DeepSeek 在思考模式下返回 400：`The reasoning_text in the thinking mode must be passed back to the API`。`deepseek-flash` 第一步就会并行搜索，所以基本每个对话都会碰到。

实测各种顺序（`deepseek-flash` 和 `deepseek-v4-pro` 结果相同）：

| 发回去的内容 | 结果 |
|---|---|
| 推理、调用 1、结果 1、调用 2、结果 2（现在的做法） | 400 |
| 推理、调用 1、调用 2、结果 1、结果 2 | 成功 |
| 上面这种顺序连续多步，直到模型给出回答 | 成功 |
| 下一轮：历史里的工具调用不带推理内容，按步分组 | 成功 |
| 下一轮：历史里的工具调用不带推理内容，调用和结果交错（旧对话就是这样存的） | 成功 |
| 下一轮：上一轮以工具调用结束，后面没有助手文字，不带推理内容 | 成功 |

结论：
- 只有当前这一轮的顺序需要改。更早的轮次怎么排都能接受，旧对话不用迁移。
- 修法：当前这一轮按"这一步的推理、这一步的全部调用、这一步的全部结果"的顺序发回。这也是 OpenAI 接口本来的顺序。
- 分组必须按真实的步。数据库里的消息没有记录调用属于哪一步，"调用 1、结果 1、调用 2、结果 2"既可能是一步里的两个并行调用，也可能是先后两步，不能按相邻关系合并。可行的做法：在 `loop.py` 里先把这一步的全部 `tool_call` 消息存下来，再逐个执行并存结果；或者按 `extra` 里的真实顺序重排。
- 不采用"每个调用前都放一份推理"：同一段推理会重复发送，OpenAI 是否接受重复的推理项没有测过。

第二处同类问题【Opus 用探针确认，flash 5/5、v4-pro 3/3】：模型在同一步里先说一句话、再调用工具时，原始输出顺序是"推理、文字、调用、调用"。产品发回去的是"文字、推理、调用、调用、结果、结果"，推理排到了文字后面，DeepSeek 同样返回 400。已跑的 10 遍里碰上 2 遍。

- 修法：推理放在这一步的第一条输出前面。一步有文字和调用时，发回去的顺序是"推理、文字、调用、调用、结果、结果"。
- 对 GPT 的影响没有直接测到：评审方用 GPT 试了几次，模型都没有返回推理项（实际运行里 GPT 每轮只有几十个推理 token）。这个顺序是 OpenAI 接口本来的输出顺序，风险低，但修完要先跑 GPT 对照组确认。

## 3. 怎么启动实验用的后端

另开一个后端实例。不动 8000 端口上的那个，也不动 `data/app.db`。

| 环境变量 | 值 |
|---|---|
| `OPENAI_BASE_URL` | `https://api.deepseek.com` |
| `OPENAI_API_KEY` | `.env` 里 `DEEPSEEK_API_KEY` 的值 |
| `OPENAI_TEXT_MODEL` | `deepseek-flash` 或 `deepseek-v4-pro` |
| `OPENAI_PROXY_URL` | 空字符串 |
| `DATA_DIR` | `./data/exp/<模型名>`，在已经被忽略的 `data/` 下 |

- 写一个启动脚本 `experiments/06-deepseek-agent/run_backend.py`：从 `.env` 读出 key，设好上面的环境变量，再启动 uvicorn。`deepseek-flash` 用 8001 端口，`deepseek-v4-pro` 用 8002。key 不要出现在命令行、日志和输出里。
- 前端：`npm run build` 之后后端会自己提供页面，直接访问 `http://127.0.0.1:8001`。给 e2e 脚本加一个环境变量来指定地址；`e2e/` 是本地文件，可以改。
- 实验实例里图像模型不可用（key 是 DeepSeek 的）。配图方式一律选"不配图"，不要用模板工坊。
- GPT 对照组也另起一个实例：8003 端口，用 `.env` 里原有的 OpenAI 配置，数据放 `data/exp/gpt`，并挡住图像模型。不在 8000 端口的现有实例上跑，那样会写进 `data/app.db`。
- 字体和内置模板在 `assets/` 下，换数据目录不影响它们。

## 4. 要回答的问题

### Q1 流程能不能跑通

四个场景：

- **S1 套模板**：首页上传 `kimi/绿色小清新通用PPT模板.pptx`，输入 `用我给的ppt模板做一份10页左右的ppt，主题为：如果rsa被ai攻破以后有什么影响`，不配图。这就是 v0.2 的验收场景，脚本是 `e2e/c1_kimi.py`。
- **S2 只有主题**：`做一份 10 页左右介绍 C919 大飞机的科普PPT，给中学生看`，用内置模板，不配图。
- **S3 带资料**：上传 `C:\Users\Administrator\Downloads\ppt-11-23\` 下的 `大纲.docx` 和 `代码.txt`，输入 `根据大纲和代码，做一份《浮游花园》生成艺术课程汇报，12 页左右`，不配图。
- **S4 修改**：在 S2 生成的 PPT 上做三次修改。
  1. 对话：`把第 4 页改成表格`。
  2. 对话：`第 6 页的字大一点`。
  3. 标注：在两页上各标一处，一起发送（`e2e/ui_flow.py` 已有标注步骤）。

跑几遍：

| 模型 | 场景 | 遍数 |
|---|---|---|
| `deepseek-flash` | S1–S4 | 每个 2 遍 |
| `deepseek-v4-pro` | S1、S2 | 每个 1 遍 |
| GPT（8003 端口的对照实例） | S2、S3、S4 | 每个 1 遍 |

GPT 的 S1 不用重跑，用 `PROGRESS.md` 里已有的数字。

每一遍记录：有没有走完（提问、大纲、生成、导出 PPTX）；走不完的话卡在哪一步；报错的原文。

### Q2 成品质量

每份成品用 `e2e/compare_kimi.py` 的统计方法，记下面这些：

| 指标 | v0.2 的达标线 |
|---|---|
| 内容页平均字数 | 不少于 200 |
| 内容版式种类 | 不少于 5 种 |
| 溢出的页数 | 0 |
| 问句标题和空标题（概述、背景、简介、总结）的数量 | 0 |
| 标了来源的页数 | 不少于 2 页 |
| 来源里在搜索记录中找不到的数量 | 0 |
| 占位符（□□□、XXX、待补充、如下图）的数量 | 0 |
| 有演讲备注的页数 | 全部 |

大纲另外记：有没有先搜索；`sources` 有几条；内容页各有几条要点；`audience`、`goal`、`storyline` 是否都填了。

每份成品导出 PPTX，用 `experiments/01-template-gen/render_pptx.py` 渲染一张总览图，供人对比着看。

### Q3 稳不稳

从 `messages` 表和后端日志里统计：

- `write_slides` 被校验退回的次数和原因。
- 工具参数不是合法 JSON 的次数；调用了不存在的工具的次数。
- 违反流程的次数：确认大纲前调用 `write_slides`；`ask_user` 超过一轮；调用 `propose_outline` 之后同一轮还继续说话。
- S4 里有没有改到没被要求的页面：对比修改前后两个版本每一页的内容。
- 每一轮的请求次数；有没有碰到 `MAX_STEPS`（24）。

### Q4 速度和用量

- 出大纲的用时、生成的用时。`e2e/c1_kimi.py` 已经在记，其他脚本照这个做。
- 每一轮的 token 用量，从 `turn usage` 日志里取。
- 按 2.2 的价格估算每份 PPT 的费用。

### Q5 哪些功能用不了

在 `deepseek-flash` 的实例上逐项试一次，每项记"能用 / 不能用 / 能用但效果差"和现象：

| 功能 | 涉及的代码 |
|---|---|
| 上传图片后识别内容和用途 | `services/files.py` 的 `describe_image` |
| 上传文档后的摘要 | `services/files.py` 的 `summarize` |
| 标注时带的页面截图 | `loop.py` 里处理 `annotations` 的分支 |
| 导入 PPTX 模板时识别页面类型 | `services/template_build.py` |
| agent 读取图片资料 | `read_file` 和 `services/file_parts.py` |
| agent 看 PDF 的原样页面 | 同上，预计不能用 |
| 从新闻里找图时的挑图 | `services/news_images.py`，只跑 1 次 |
| 对话过长时的压缩 | `agent/compact.py`，把 `CONTEXT_COMPACT_TOKENS` 调小来触发 |
| AI 配图、模板工坊 | 预计不能用；确认报错信息用户能不能看懂 |

`deepseek-v4-pro` 只确认两件事：
- 不能看图时，上面哪些功能会报错。
- 状态块被当成 user 消息之后，模型是否还能正确读到当前阶段和已确认的大纲。

### Q6 推理强度（有余力再做）

`deepseek-flash` 在 S2 上，比较 `OPENAI_REASONING_EFFORT_PLAN` 为 `low`、`medium`、`high` 时的用时和 Q2 的指标。

## 5. 规则

1. 不改产品代码（`backend/app/`、`web/src/`）。发现不改就跑不下去的地方，停下来报告，不要顺手修。例外只有 2.4 里的两处顺序问题：在产品里修，各自单独提交，带测试；修完先确认离线测试全过，并先跑一遍 GPT 对照组的 S2，再继续实验。其他问题（比如工具参数不是合法 JSON）只记录，不修。
2. 实验脚本放 `experiments/06-deepseek-agent/`，输出放它下面的 `out/`（已被忽略）。`e2e/` 下的本地脚本可以改。
3. 实验数据只写到 `data/exp/` 下，不动现有的 `data/app.db`。
4. 密钥只从 `.env` 读，不写进代码、命令行、日志、报告。DeepSeek 直连，不走代理。
5. 图像模型调用 0 次。GPT 对照组只用文字模型。
6. 按用量估算 DeepSeek 的累计费用，超过 5 美元就停下来报告。
7. `kimi/` 和 `Downloads\ppt-11-23\` 只读，不复制进仓库。
8. 只在本地 `main` 上提交实验脚本和报告，不要 push。
9. 没跑过的不要写通过；结果不好也如实写。

## 6. 要交的东西

- `experiments/06-deepseek-agent/REPORT.md`，内容：
  - 结论：能直接换、要适配后才能换、不建议换，三选一；`deepseek-flash` 和 `deepseek-v4-pro` 分别给。
  - Q1–Q5 的数据表，GPT 对照放在同一张表里。
  - 功能降级清单。
  - 要换成 DeepSeek，产品需要改哪些地方（提示词、校验、接口用法），分成"必须改"和"建议改"。
  - 没做完的部分和遇到的问题。
- 每个场景、每个模型一张总览图和导出的 PPTX，放在 `out/` 下，只在本机。
- `PROGRESS.md` 末尾加一节"v0.3 预研：DeepSeek 当主模型"，写结论和报告的位置。

## 7. 什么时候停下来

- 实验实例启动不了，或者 DeepSeek 接口大面积报错。
- 需要改产品代码才能继续。
- 费用超过第 5 节的上限。
- S1 和 S2 在 `deepseek-flash` 上连续两遍都走不完：先报告卡在哪里，不要继续跑后面的场景。
