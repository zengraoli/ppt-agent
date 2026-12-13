"""Build assets/icons/: 256x256 white-on-transparent PNGs of a curated Lucide subset (ISC) + icons.json.

Only needed when the icon set changes. Reads the SVGs from web/node_modules/lucide-static (npm dev dependency)
and renders them with Playwright (Chromium) so the stroke looks exactly like Lucide in the browser.
usage: python scripts/build_icons.py
"""
import json
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "web" / "node_modules" / "lucide-static"
OUT = ROOT / "assets" / "icons"
SIZE = 256

# name -> Chinese keywords (the agent picks icons by these)
ICONS = {
    "key": "密钥 钥匙 私钥 公钥", "key-round": "密钥 钥匙 口令", "lock": "加密 锁 保密 安全", "unlock": "解密 解锁 破解",
    "shield": "安全 防护 保护", "shield-alert": "风险 安全 警告 威胁", "shield-check": "合规 安全 认证 通过",
    "alert-triangle": "警告 风险 注意 危险", "eye": "监控 窥探 可见 隐私", "fingerprint": "身份 认证 生物识别",
    "file-text": "文档 报告 文件 标准", "file-check": "审核 合规 签名 验证", "file-lock": "机密文件 加密文档",
    "book-open": "学习 知识 教材 阅读", "user": "用户 个人 角色", "users": "团队 用户 人群 社会",
    "building": "企业 公司 机构", "landmark": "政府 银行 机构 监管", "graduation-cap": "教育 学校 学生 培训",
    "cpu": "芯片 计算 处理器 算力", "server": "服务器 后台 数据中心", "database": "数据库 数据 存储",
    "cloud": "云 云计算 云服务", "network": "网络 互联 拓扑", "code": "代码 编程 软件 开发", "link": "链接 关联 连接",
    "unlink": "断开 失效 脱钩", "clock": "时间 时钟 期限", "calendar": "日期 日程 计划 年份", "timer": "倒计时 速度 时效",
    "hourglass": "时间窗口 等待 期限", "history": "历史 过去 回顾", "trending-up": "增长 上升 提升 趋势",
    "trending-down": "下降 减少 衰退", "bar-chart": "统计 数据 柱状图 对比", "pie-chart": "占比 份额 构成",
    "chart-line": "趋势 走势 曲线", "activity": "活动 指标 波动 监测", "gauge": "性能 指标 速度 水平",
    "target": "目标 定位 重点", "search": "搜索 调查 查找 分析", "settings": "设置 配置 参数 机制",
    "wrench": "工具 维修 修复 运维", "rocket": "启动 发布 加速 创新", "lightbulb": "想法 创意 启发 建议",
    "flag": "里程碑 目标 标志", "refresh-cw": "更新 迁移 替换 循环", "check-circle": "完成 正确 通过 优势",
    "x-circle": "失败 错误 禁止 劣势", "globe": "全球 国际 互联网 世界", "map-pin": "地点 位置 地区",
    "package": "产品 软件包 交付", "truck": "物流 运输 供应链", "credit-card": "支付 金融 银行卡",
    "coins": "成本 资金 金钱 经济", "banknote": "金融 货币 交易", "heart": "健康 医疗 关怀 喜爱", "leaf": "环保 绿色 自然 可持续",
    "sun": "能源 阳光 白天", "zap": "快速 能量 电力 冲击", "message-circle": "沟通 消息 聊天 反馈",
    "mail": "邮件 通信 通知", "star": "重点 亮点 优秀 评价", "layers": "层次 架构 分层 体系",
    "brain": "人工智能 AI 思考 智能", "bot": "机器人 AI 自动化 智能体", "atom": "量子 物理 科学",
    "scale": "法律 公平 权衡 监管", "factory": "工业 制造 工厂", "smartphone": "手机 移动 终端 应用",
    "wifi": "无线 网络 通信", "bug": "漏洞 缺陷 攻击", "handshake": "合作 协议 信任 握手",
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": SIZE, "height": SIZE})
        for name in ICONS:
            svg = (SRC / "icons" / f"{name}.svg").read_text(encoding="utf-8")
            svg = svg[svg.index("<svg"):].replace('width="24"', f'width="{SIZE}"').replace('height="24"', f'height="{SIZE}"')
            svg = svg.replace('stroke="currentColor"', 'stroke="#FFFFFF"')
            page.set_content(f'<html><body style="margin:0;background:transparent">{svg}</body></html>')
            page.locator("svg").screenshot(path=str(OUT / f"{name}.png"), omit_background=True)
        b.close()
    (OUT / "icons.json").write_text(json.dumps([{"name": k, "zh": v} for k, v in ICONS.items()], ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    shutil.copy(SRC / "LICENSE", OUT / "LICENSE")
    version = json.loads((SRC / "package.json").read_text(encoding="utf-8"))["version"]
    (OUT / "README.md").write_text(
        f"# Icons\n\n{len(ICONS)} icons from [Lucide](https://lucide.dev) (lucide-static {version}), ISC License (see `LICENSE`).\n"
        "Rendered to 256x256 white-on-transparent PNG by `scripts/build_icons.py`; the backend tints them "
        "(`backend/app/services/icons.py`). Keywords for the agent are in `icons.json`.\n", encoding="utf-8")
    print(len(ICONS), "icons ->", OUT)


if __name__ == "__main__":
    main()
