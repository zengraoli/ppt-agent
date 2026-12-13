"""Sample SlideContent for all 16 layouts (seed deck, export tests, template previews). Topic: RSA and AI."""

SOURCE = "来源：NIST IR 8547（2024）；FIPS 203 / 204 / 205"

SAMPLES: dict[str, dict] = {
    "cover": {"layout": "cover", "title": "如果 RSA 被 AI 攻破", "subtitle": "影响评估与迁移路线（版式样例）", "notes": "封面。"},
    "toc": {"layout": "toc", "title": "目录", "items": [
        {"title": "前提与边界", "text": "什么叫“攻破”，现实离它有多远"},
        {"title": "直接影响", "text": "保密、身份、签名三条线同时承压"},
        {"title": "行业冲击", "text": "金融、政务、物联网的暴露面"},
        {"title": "应对路线", "text": "清点、混合部署、全面替换"}], "notes": "目录。"},
    "section": {"layout": "section", "title": "直接影响", "subtitle": "保密、身份、签名三条线同时承压", "notes": "章节页。"},
    "bullets": {"layout": "bullets", "title": "前提：“攻破”指能在可接受成本内分解 2048 位模数",
                "lead": "目前公开记录是 829 位的 RSA-250，用了约 2700 个 CPU 核年。",
                "points": ["2020 年 RSA-250 被分解，离 2048 位仍有数量级差距，AI 尚未带来已知的算法突破",
                           "假设场景：某种 AI 辅助方法让分解 2048 位的成本降到一台服务器数周",
                           "ECC、AES 等其他算法本页假设不受影响，只讨论 RSA 失效的连锁反应",
                           "公钥是公开的：一旦能分解，所有历史和在用的 RSA 密钥同时暴露"],
                "takeaway": "RSA 失效不是单点漏洞，而是所有用 RSA 的系统同时失去信任根。", "notes": "要点版式。"},
    "cards": {"layout": "cards", "title": "三类数据面临不同程度的风险",
              "items": [{"title": "历史密文", "text": "用 RSA 交换密钥、没有前向保密的旧连接，被截获的流量可以事后解密。"},
                        {"title": "在线身份", "text": "TLS 证书、SSH 主机密钥可被伪造，中间人攻击变得容易且难以察觉。"},
                        {"title": "软件信任", "text": "代码签名和固件签名可被冒充，恶意更新可以通过验证进入设备。"}],
              "source": SOURCE, "notes": "卡片版式。"},
    "image_text": {"layout": "image_text", "title": "一张图看懂“先存后解”",
                   "points": ["攻击者现在截获加密流量并长期保存", "等到能分解 RSA 时再批量解密",
                              "医疗、外交、商业秘密等长期敏感数据最危险", "前向保密（ECDHE）的连接不受这一路径影响"],
                   "image": {"asset_id": "sample"}, "caption": "示意图", "notes": "图文版式。"},
    "big_image": {"layout": "big_image", "title": "全球 HTTPS 证书中 RSA 仍占多数", "image": {"asset_id": "sample"},
                  "caption": "示意图", "notes": "大图版式。"},
    "statement": {"layout": "statement", "statement": "迁移要在攻破之前完成", "subtitle": "“先存后解”让时间窗口提前到了今天",
                  "notes": "结论版式。"},
    "flow": {"layout": "flow", "title": "攻击链：从截获到伪造只需四步",
             "lead": "公钥本身是公开的，分解成本下降后整条链都可以自动化。",
             "steps": [{"title": "收集公钥", "text": "从证书透明日志和公开握手中批量获取 RSA 公钥", "icon": "search"},
                       {"title": "分解模数", "text": "用假设中的 AI 辅助方法求出 p、q", "icon": "cpu"},
                       {"title": "还原私钥", "text": "由 p、q 计算私钥 d，得到与原主一样的能力", "icon": "key"},
                       {"title": "解密或伪造", "text": "解密历史流量，签发伪造证书或恶意更新", "icon": "unlock"}],
             "takeaway": "公钥的公开性让攻击可以批量、离线进行。", "notes": "流程版式。"},
    "timeline": {"layout": "timeline", "title": "RSA 的半个世纪：从发明到退役计划",
                 "steps": [{"label": "1977", "title": "RSA 发表", "text": "Rivest、Shamir、Adleman 提出公钥加密算法"},
                           {"label": "1994", "title": "Shor 算法", "text": "证明量子计算机可在多项式时间分解大整数"},
                           {"label": "2020", "title": "RSA-250", "text": "829 位模数被分解，约 2700 CPU 核年"},
                           {"label": "2024", "title": "NIST 标准", "text": "FIPS 203 / 204 / 205 发布，后量子算法可用"},
                           {"label": "2035", "title": "全面淘汰", "text": "NIST IR 8547 计划停止使用 RSA 等算法"}],
                 "source": SOURCE, "notes": "时间线版式。"},
    "table": {"layout": "table", "title": "四类系统的暴露程度和替换难度",
              "table": {"columns": ["系统", "依赖 RSA 的环节", "被攻破后的后果", "替换难度"],
                        "rows": [["网站 HTTPS", "证书签名、部分密钥交换", "中间人攻击、伪造网站", "中：证书可轮换"],
                                 ["网上银行", "客户端证书、交易签名", "冒用身份转账", "高：涉及终端与监管"],
                                 ["软件更新", "代码签名", "恶意更新被设备信任", "高：根密钥写在设备里"],
                                 ["电子政务", "数字证书、电子签章", "公文与合同可被伪造", "高：法规和存量证书"]]},
              "takeaway": "替换难度取决于密钥写在哪里，而不是算法本身。", "notes": "表格版式。"},
    "compare": {"layout": "compare", "title": "有前向保密和没有前向保密：差别在历史流量",
                "columns": [{"title": "静态 RSA 密钥交换", "items": [
                    {"title": "历史流量", "text": "私钥一旦被还原，过去截获的会话都能解密"},
                    {"title": "常见于", "text": "TLS 1.2 及更早的旧配置、部分内网系统"},
                    {"title": "应对", "text": "立即停用，改为 ECDHE 或混合密钥交换"}]},
                    {"title": "ECDHE + RSA 签名", "items": [
                        {"title": "历史流量", "text": "会话密钥临时生成，事后无法解密"},
                        {"title": "常见于", "text": "TLS 1.3 和现代浏览器的默认配置"},
                        {"title": "剩余风险", "text": "RSA 证书仍可被伪造，用于实时中间人攻击"}]}],
                "notes": "对比版式。"},
    "phases": {"layout": "phases", "title": "迁移路线：三个阶段，十年完成",
               "steps": [{"label": "第一阶段", "title": "清点", "points": ["列出所有使用 RSA 的系统和证书", "标出保存超过 10 年的敏感数据", "确定替换优先级"]},
                         {"label": "第二阶段", "title": "混合部署", "points": ["TLS 先上 X25519 + ML-KEM 混合交换", "新签发证书试用 ML-DSA", "保留回退能力"]},
                         {"label": "第三阶段", "title": "全面替换", "points": ["停用 RSA 密钥交换和签名", "更新设备里的根密钥", "按 NIST 计划 2035 年前完成"]}],
               "source": SOURCE, "notes": "分阶段版式。"},
    "icon_cards": {"layout": "icon_cards", "title": "四个行业的主要风险点",
                   "items": [{"title": "金融", "text": "网银证书和交易签名被冒用，跨行清算与支付网关需要同步升级。", "icon": "landmark"},
                             {"title": "政务", "text": "电子证照与电子签章依赖 RSA 证书体系，存量证书数量巨大。", "icon": "file-check"},
                             {"title": "物联网", "text": "设备固件签名的根密钥写死在芯片里，很多设备无法远程更新。", "icon": "cpu"},
                             {"title": "医疗", "text": "病历需要保存几十年，今天被截获的数据将来仍有价值。", "icon": "heart"}],
                   "notes": "图标卡片版式。"},
    "stats": {"layout": "stats", "title": "几个数字看清迁移的规模",
              "stats": [{"value": "2035", "label": "NIST 淘汰期限", "text": "IR 8547 计划停止使用 RSA 等算法"},
                        {"value": "3", "label": "后量子标准", "text": "FIPS 203、204、205 已在 2024 年发布"},
                        {"value": "829 位", "label": "公开分解纪录", "text": "RSA-250，离 2048 位还很远"}],
              "source": SOURCE, "notes": "数字指标版式。"},
    "end": {"layout": "end", "title": "谢谢", "subtitle": "提问与讨论", "notes": "结束页。"},
}

ORDER = ["cover", "toc", "section", "bullets", "cards", "image_text", "big_image", "statement",
         "flow", "timeline", "table", "compare", "phases", "icon_cards", "stats", "end"]


def sample_contents(image_asset: str | None = "sample") -> list[dict]:
    """All 16 layouts in a sensible order. Without an image asset the two image layouts are left out."""
    out = []
    for k in ORDER:
        c = dict(SAMPLES[k])
        if "image" in c:
            if not image_asset:
                continue
            c["image"] = {"asset_id": image_asset}
        out.append(c)
    return out
