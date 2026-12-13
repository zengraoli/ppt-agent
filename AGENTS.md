# AGENTS.md

给在这个仓库里工作的 coding agent 看的说明。需求见 `docs/todolist-v0.1.md`，技术方案见 `docs/todolist-task-v0.1.md`，进度见 `PROGRESS.md`。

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
python scripts/seed_sample_deck.py                              # 生成一个含 9 种版式的样例对话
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
