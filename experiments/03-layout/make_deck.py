"""V3: hand-written Deck JSON covering the 9 layouts (coordinates written by hand, 1280x720)."""
import json
from pathlib import Path

TPL = "../01-template-gen/out/v1b-morandi"
T, B = "Noto Serif SC", "Noto Sans SC"
C = {"text": "#343831", "muted": "#60655C", "primary": "#BD969D", "accent": "#B59A62", "card": "#F1E7E2"}
n = 0


def tid():
    global n
    n += 1
    return f"e{n}"


def text(x, y, w, h, paras, font=B, size=22, color=C["text"], bold=False, align="left", valign="top", lh=1.5,
         role="body", bullet=False):
    return {"id": tid(), "type": "text", "x": x, "y": y, "w": w, "h": h, "role": role,
            "text": {"paragraphs": [{"text": p, "bullet": bullet} for p in paras], "font": font, "size": size,
                     "color": color, "bold": bold, "align": align, "valign": valign, "line_height": lh}}


def rect(x, y, w, h, fill=C["card"], radius=12):
    return {"id": tid(), "type": "shape", "x": x, "y": y, "w": w, "h": h,
            "shape": {"kind": "rect", "fill": fill, "radius": radius}}


def image(x, y, w, h, src):
    return {"id": tid(), "type": "image", "x": x, "y": y, "w": w, "h": h, "image": {"src": src, "fit": "cover"}}


def title(t):
    return text(200, 60, 880, 64, [t], font=T, size=40, bold=True, role="title")


IMG = f"{TPL}/section.png"
slides = [
    ("cover", "cover", [text(290, 250, 700, 70, ["浮游花园：生成艺术课程汇报"], font=T, size=48, bold=True, align="center", role="title", lh=1.3),
                        text(290, 350, 700, 40, ["泰森多边形、玫瑰曲线与流场的交互实验"], size=24, color=C["muted"], align="center", role="subtitle", lh=1.4)]),
    ("toc", "content", [title("目录")] + sum([[text(200 + (i // 4) * 450, 160 + (i % 4) * 110, 60, 50, [f"0{i+1}"], font=T, size=36, bold=True, color=C["primary"], role="number", lh=1.2),
                                                text(270 + (i // 4) * 450, 166 + (i % 4) * 110, 360, 40, [t], size=24, role="item_title", lh=1.4)]
                                               for i, t in enumerate(["项目背景与灵感", "核心算法拆解", "交互设计", "配色系统", "实现难点", "总结与展望"])], [])),
    ("section", "section", [text(340, 220, 600, 100, ["01"], font=T, size=72, bold=True, color=C["primary"], align="center", role="number", lh=1.2),
                            text(340, 330, 600, 64, ["核心算法拆解"], font=T, size=44, bold=True, align="center", role="title", lh=1.3),
                            text(340, 410, 600, 36, ["从随机点到一座会呼吸的花园"], size=22, color=C["muted"], align="center", role="subtitle", lh=1.4)]),
    ("bullets", "content", [title("为什么选择生成艺术"),
                            text(200, 160, 880, 480, ["规则简单，结果却丰富多变，适合用代码探索视觉的可能性。",
                                                      "每次运行都会得到不同的画面，作品本身带有偶然性和生命感。",
                                                      "交互让观众从旁观者变成参与者，鼠标移动就能让花朵绽放。",
                                                      "课程要求把算法、交互和配色结合起来，形成完整的作品。",
                                                      "p5.js 上手快，社区资源多，适合在一个学期内完成。"], size=22, bullet=True, lh=1.6)]),
    ("cards", "content", [title("四个核心算法")] + sum([[rect(200 + i * 225, 170, 205, 400),
                                                          text(220 + i * 225, 195, 165, 40, [h], font=T, size=24, bold=True, role="item_title", lh=1.3),
                                                          text(220 + i * 225, 250, 165, 300, [b], size=18, color=C["muted"], role="item_text", lh=1.6)]
                                                         for i, (h, b) in enumerate([("泰森多边形", "把画布切成大小不一的细胞，每个细胞就是一片花田的底色。"),
                                                                                     ("玫瑰曲线", "用极坐标方程画出花瓣，参数 k 决定花瓣的数量和形状。"),
                                                                                     ("高斯分布", "让花朵在花丛中心密集、边缘稀疏，看起来更自然。"),
                                                                                     ("流场", "花粉沿着噪声生成的流场飘动，给画面带来持续的动感。")])], [])),
    ("image_text", "content", [title("交互设计"), image(200, 160, 500, 400, IMG),
                               text(200, 570, 500, 28, ["图源：示例图片"], size=14, color=C["muted"], role="caption", lh=1.4),
                               text(740, 160, 340, 420, ["鼠标移动时，附近的花朵逐渐绽放。", "点击画布会在该位置生长新的花丛。",
                                                         "数字键 1–5 切换五套配色方案。", "空格键重新生成整个花园。"], size=22, bullet=True, lh=1.6)]),
    ("big_image", "content", [title("最终效果"), image(200, 150, 880, 460, f"{TPL}/cover.png"),
                              text(200, 625, 880, 32, ["晨雾花园配色下的完整画面，共 1200 朵花和 3000 粒花粉"], size=18, color=C["muted"], align="center", role="caption", lh=1.4)]),
    ("statement", "content", [text(200, 240, 880, 150, ["代码是画笔，规则是颜料，随机是灵感。"], font=T, size=48, bold=True, align="center", valign="middle", role="title", lh=1.4),
                              text(240, 410, 800, 40, ["—— 这门课最大的收获"], size=22, color=C["muted"], align="center", role="subtitle", lh=1.4)]),
    ("end", "cover", [text(290, 290, 700, 90, ["谢谢观看"], font=T, size=64, bold=True, align="center", valign="middle", role="title", lh=1.3),
                      text(290, 390, 700, 40, ["欢迎提问与交流"], size=24, color=C["muted"], align="center", role="subtitle", lh=1.4)]),
]

deck = {"id": "v3", "title": "V3 排版一致性", "template_id": "v1b-morandi",
        "theme": {"palette": {"bg": "#FAF7F0", "primary": C["primary"], "secondary": "#94A497", "accent": C["accent"],
                              "text": C["text"], "text_muted": C["muted"]}, "fonts": {"title": T, "body": B}},
        "slides": [{"id": f"s{i+1}", "layout": lay, "content": {}, "background": {"image": f"{TPL}/{bg}.png"},
                    "elements": els, "notes": f"第 {i+1} 页备注：{lay} 版式。"} for i, (lay, bg, els) in enumerate(slides)]}
Path("out").mkdir(exist_ok=True)
Path("out/deck_v3.json").write_text(json.dumps(deck, ensure_ascii=False, indent=1), encoding="utf-8")
print("slides", len(deck["slides"]), "text elements", sum(1 for s in deck["slides"] for e in s["elements"] if e["type"] == "text"))
