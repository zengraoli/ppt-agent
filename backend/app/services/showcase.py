"""Showcase (v0.3.2 task doc 4.6, 9): read-only copies of finished decks. Shipped with the product in assets/demos/<slug>/,
collected on this machine in data/showcase/<id>/; each has demo.json (what it is, where its pictures come from) and deck.json
(the deck with its pictures copied next to it). Showcase decks are not in the decks table and cannot be edited."""
import io
import json
import re
import shutil
import time
from pathlib import Path

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Asset, Conversation, new_id
from .assets import assets_dir

ORIGIN = {"generated_image": "ai", "upload": "user", "news_image": "web"}
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
KEEP = ("/assets/templates/", "/assets/demos/", "/assets/showcase/")
MAX_BYTES, MAX_WIDTH = 3 * 1024 * 1024, 1600
NOTE = "示例由 AI 生成，其中的数字和来源没有逐条核实。"


class ShowcaseError(ValueError):
    """A Chinese message for the user / the publish script."""


def shipped_dir() -> Path:
    return get_settings().builtin_demos_path


def local_dir() -> Path:
    return get_settings().data_path / "showcase"


def _dirs() -> list[tuple[str, Path]]:
    out = []
    for source, base in (("shipped", shipped_dir()), ("local", local_dir())):
        if base.exists():
            out += [(source, d) for d in sorted(base.iterdir()) if (d / "demo.json").exists() and (d / "deck.json").exists()]
    return out


def find(sid: str) -> tuple[str, Path] | None:
    if not ID_RE.match(sid or ""):
        return None
    for source, base in (("local", local_dir()), ("shipped", shipped_dir())):
        d = base / sid
        if (d / "demo.json").exists() and (d / "deck.json").exists():
            return source, d
    return None


def _read(d: Path) -> tuple[dict, dict]:
    return json.loads((d / "demo.json").read_text(encoding="utf-8")), json.loads((d / "deck.json").read_text(encoding="utf-8"))


def entry(source: str, d: Path, with_cover: bool = True) -> dict:
    demo, deck = _read(d)
    out = {**demo, "source": source, "note": NOTE if source == "shipped" else ""}
    if with_cover:
        out["cover"] = deck["slides"][0] if deck.get("slides") else None
    return out


def list_all() -> list[dict]:
    items = [entry(s, d) for s, d in _dirs()]
    items.sort(key=lambda e: (e["source"] != "local", -(time.mktime(time.strptime(e.get("created_at", "1970-01-01T00:00:00")[:19], "%Y-%m-%dT%H:%M:%S")))))
    return items


def deck_of(sid: str) -> tuple[dict, dict] | None:
    f = find(sid)
    if not f:
        return None
    demo, deck = _read(f[1])
    return {**demo, "source": f[0], "note": NOTE if f[0] == "shipped" else ""}, deck


def made_with(skill_id: str) -> list[dict]:
    return [{"id": e["id"], "title": e["title"], "source": e["source"]} for e in (entry(s, d, False) for s, d in _dirs())
            if (e.get("skill") or {}).get("id") == skill_id]


def _images(deck: dict):
    for s in deck.get("slides", []):
        for e in s.get("elements", []):
            if e.get("type") == "image" and (e.get("image") or {}).get("src"):
                yield e["image"]


def _is_builtin_template(tid: str | None) -> bool:
    from .templates import PLAIN_ID, template_dir
    if not tid or tid == PLAIN_ID:
        return True
    d = template_dir(tid)
    return bool(d) and d.resolve().is_relative_to(get_settings().builtin_templates_path.resolve())


def collect(db: Session, deck_id: str, title: str | None = None) -> dict:
    """Copy the deck's current version into data/showcase/<id>/ (pictures copied and re-addressed). Returns demo.json."""
    from . import deck_ops
    try:
        _, _, deck = deck_ops.current(db, deck_id)
    except KeyError:
        raise ShowcaseError("PPT 不存在") from None
    deck = json.loads(json.dumps(deck))
    for k in ("version_id", "version_seq"):
        deck.pop(k, None)
    sid = new_id()
    d = local_dir() / sid
    (d / "img").mkdir(parents=True)
    images, seen = [], {}
    for img in _images(deck):
        src = img["src"].split("?")[0]
        if not src.startswith("/assets/") or src.startswith(KEEP):
            continue
        name = src[len("/assets/"):]
        p = (assets_dir() / name).resolve()
        if "/" in name or not p.is_relative_to(assets_dir().resolve()) or not p.is_file():
            continue
        if name not in seen:
            shutil.copyfile(p, d / "img" / name)
            a = db.scalar(select(Asset).where(Asset.path.like(f"%{name}")))
            seen[name] = ORIGIN.get(a.kind if a else "", "user")  # unknown pictures count as the user's own
            images.append({"file": name, "origin": seen[name]})
        img["src"] = f"/assets/showcase/{sid}/img/{name}"
    conv = db.scalar(select(Conversation).where(Conversation.deck_id == deck_id))
    skill = Conversation.loads(conv.skill_json) if conv and conv.skill_json else None
    demo = {"id": sid, "title": (title or deck.get("title") or "未命名").strip()[:60], "pages": len(deck.get("slides", [])),
            "gen_mode": deck.get("gen_mode") or "template", "template_id": deck.get("template_id"),
            "template_builtin": _is_builtin_template(deck.get("template_id")),
            "style_brief": (deck.get("style") or {}).get("brief", "") if deck.get("gen_mode") == "html" else "",
            "skill": {"id": skill["id"], "name": skill["name"]} if skill else None, "images": images,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (d / "deck.json").write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
    (d / "demo.json").write_text(json.dumps(demo, ensure_ascii=False, indent=1), encoding="utf-8")
    return demo


def delete(sid: str) -> None:
    f = find(sid)
    if not f:
        raise KeyError(sid)
    if f[0] != "local":
        raise PermissionError(sid)
    shutil.rmtree(f[1])


# ------------------------------------------------------------------------------------------------ publish (scripts/publish_demo.py)
def publish(local_id: str, slug: str, allow_user_images: bool = False, force: bool = False, out_base: Path | None = None) -> dict:
    """A local entry -> assets/demos/<slug>/ (pictures as JPEG ≤ 1600 px wide, ≤ 3 MB in all) plus its section in NOTICE.md.
    Refused: web pictures; a template-mode deck on a template that isn't built in; the user's own pictures without
    allow_user_images; more than 3 MB."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,47}", slug or ""):
        raise ShowcaseError("slug 只能用小写字母、数字和连字符（2–48 个字符）")
    src = local_dir() / local_id
    if not ID_RE.match(local_id or "") or not (src / "demo.json").exists():
        raise ShowcaseError(f"本机收藏里没有 {local_id}")
    demo, deck = _read(src)
    web = [i["file"] for i in demo["images"] if i["origin"] == "web"]
    if web:
        raise ShowcaseError(f"带了网上找来的图，不能发布：{'、'.join(web)}")
    if demo["gen_mode"] != "html" and not demo.get("template_builtin"):
        raise ShowcaseError(f"用的是导入或生成的模板（{demo.get('template_id')}），不能发布；换成内置模板后再收藏一次")
    user = [i["file"] for i in demo["images"] if i["origin"] == "user"]
    if user and not allow_user_images:
        raise ShowcaseError(f"带了用户自己的图，确认有权使用后加 --allow-user-images 再发布：{'、'.join(user)}")
    base = out_base or shipped_dir()
    out = base / slug
    if out.exists() and not force:
        raise ShowcaseError(f"assets/demos/{slug} 已经存在，要覆盖请加 --force")
    tmp = base / f".{slug}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / "img").mkdir(parents=True)
    renamed = {}
    for i in demo["images"]:
        with Image.open(src / "img" / i["file"]) as f:
            im = f.copy()
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "#FFFFFF")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        im = im.convert("RGB")
        if im.width > MAX_WIDTH:
            im = im.resize((MAX_WIDTH, round(im.height * MAX_WIDTH / im.width)), Image.LANCZOS)
        name = Path(i["file"]).stem + ".jpg"
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85, optimize=True)
        (tmp / "img" / name).write_bytes(buf.getvalue())
        renamed[i["file"]] = name
    for img in _images(deck):
        m = re.match(rf"^/assets/showcase/{re.escape(local_id)}/img/(.+)$", img["src"].split("?")[0])
        if m and m.group(1) in renamed:
            img["src"] = f"/assets/demos/{slug}/img/{renamed[m.group(1)]}"
    pub = {**demo, "id": slug, "images": [{"file": renamed[i["file"]], "origin": i["origin"]} for i in demo["images"]],
           "published_at": time.strftime("%Y-%m-%d")}
    (tmp / "deck.json").write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
    (tmp / "demo.json").write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
    size = sum(p.stat().st_size for p in tmp.rglob("*") if p.is_file())
    if size > MAX_BYTES:
        shutil.rmtree(tmp)
        raise ShowcaseError(f"整份 {size / 1024 / 1024:.1f} MB，超过 3 MB，不能发布")
    if out.exists():
        shutil.rmtree(out)
    tmp.rename(out)
    _notice(base, pub, allow_user_images)
    return {**pub, "bytes": size}


ORIGIN_CN = {"ai": "AI 生成（本产品调用图像模型生成）", "user": "用户上传（发布时确认有权使用）", "web": "网上找图"}


def _notice(base: Path, demo: dict, allow_user: bool) -> None:
    f = base / "NOTICE.md"
    text = f.read_text(encoding="utf-8") if f.exists() else (
        "# 随产品发布的示例：图片来源\n\n每份示例一节，记录里面图片的来源。示例由 AI 生成，其中的数字和来源没有逐条核实。"
        "示例里的模板都是内置模板，图标来自 Lucide（ISC，见 assets/icons/LICENSE）。\n")
    text = re.sub(rf"\n## {re.escape(demo['id'])}（.*?(?=\n## |\Z)", "", text, flags=re.S)  # re-publishing replaces the section
    counts: dict[str, int] = {}
    for i in demo["images"]:
        counts[i["origin"]] = counts.get(i["origin"], 0) + 1
    pics = "；".join(f"{ORIGIN_CN[o]} {n} 张" for o, n in counts.items()) or "没有图片"
    lines = [f"## {demo['id']}（{demo['title']}）", "", f"- 技能：{(demo.get('skill') or {}).get('name') or '不使用'}；"
             f"生成方式：{'HTML 自由设计' if demo['gen_mode'] == 'html' else '模板'}；模板：{demo.get('template_id') or 'plain'}；{demo['pages']} 页",
             f"- 图片：{pics}"]
    lines += [f"  - `img/{i['file']}`：{ORIGIN_CN[i['origin']]}" for i in demo["images"]]
    f.write_text(text.rstrip() + "\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
