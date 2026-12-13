"""Download the open-source (SIL OFL 1.1) font library into assets/fonts/.

Font binaries are not committed (too large); run this once after cloning:
    python scripts/fetch_fonts.py [--proxy http://127.0.0.1:7890]
Produces per font: <file>.ttf (measurement + PPTX embedding), <file>.woff2 (web), and the OFL license text.
"""
import io
import json
import sys
import zipfile
from pathlib import Path

import httpx
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "fonts"
GF = "https://raw.githubusercontent.com/google/fonts/main/ofl"

# family = the name used in Deck JSON, CSS @font-face and PPTX typeface.
FONTS = [
    dict(file="NotoSansSC-Regular", family="Noto Sans SC", display_name="思源黑体", category="sans", weight=400,
         src=f"{GF}/notosanssc/NotoSansSC%5Bwght%5D.ttf", license_url=f"{GF}/notosanssc/OFL.txt", wght=400),
    dict(file="NotoSansSC-Bold", family="Noto Sans SC", display_name="思源黑体", category="sans", weight=700,
         src=f"{GF}/notosanssc/NotoSansSC%5Bwght%5D.ttf", license_url=f"{GF}/notosanssc/OFL.txt", wght=700),
    dict(file="NotoSerifSC-Regular", family="Noto Serif SC", display_name="思源宋体", category="serif", weight=400,
         src=f"{GF}/notoserifsc/NotoSerifSC%5Bwght%5D.ttf", license_url=f"{GF}/notoserifsc/OFL.txt", wght=400),
    dict(file="NotoSerifSC-Bold", family="Noto Serif SC", display_name="思源宋体", category="serif", weight=700,
         src=f"{GF}/notoserifsc/NotoSerifSC%5Bwght%5D.ttf", license_url=f"{GF}/notoserifsc/OFL.txt", wght=700),
    dict(file="LXGWWenKai-Regular", family="LXGW WenKai", display_name="霞鹜文楷", category="kai", weight=400,
         src="https://github.com/lxgw/LxgwWenKai/releases/download/v1.530/LXGWWenKai-Regular.ttf",
         license_url="https://raw.githubusercontent.com/lxgw/LxgwWenKai/main/OFL.txt"),
    dict(file="SmileySans-Oblique", family="Smiley Sans Oblique", display_name="得意黑", category="display", weight=400,
         src="https://github.com/atelier-anchor/smiley-sans/releases/download/v2.0.1/smiley-sans-v2.0.1.zip",
         zip_member="SmileySans-Oblique.ttf",
         license_url="https://raw.githubusercontent.com/atelier-anchor/smiley-sans/main/LICENSE"),
    dict(file="ZCOOLXiaoWei-Regular", family="ZCOOL XiaoWei", display_name="站酷小薇体", category="serif", weight=400,
         src=f"{GF}/zcoolxiaowei/ZCOOLXiaoWei-Regular.ttf", license_url=f"{GF}/zcoolxiaowei/OFL.txt"),
    dict(file="ZCOOLQingKeHuangYou-Regular", family="ZCOOL QingKe HuangYou", display_name="站酷庆科黄油体",
         category="display", weight=400,
         src=f"{GF}/zcoolqingkehuangyou/ZCOOLQingKeHuangYou-Regular.ttf",
         license_url=f"{GF}/zcoolqingkehuangyou/OFL.txt"),
    dict(file="MaShanZheng-Regular", family="Ma Shan Zheng", display_name="马善政毛笔楷书", category="brush", weight=400,
         src=f"{GF}/mashanzheng/MaShanZheng-Regular.ttf", license_url=f"{GF}/mashanzheng/OFL.txt"),
]


PROXY: str | None = None


def get(url: str, attempts: int = 4) -> bytes:
    for i in range(attempts):
        try:
            with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60, read=60), trust_env=False,
                              proxy=PROXY) as c:
                with c.stream("GET", url) as r:
                    r.raise_for_status()
                    return b"".join(r.iter_bytes())
        except httpx.HTTPError as e:
            print(f"  retry {i + 1}: {type(e).__name__}", flush=True)
    raise SystemExit(f"download failed: {url}")


def main() -> None:
    global PROXY
    if "--proxy" in sys.argv:
        PROXY = sys.argv[sys.argv.index("--proxy") + 1]
    OUT.mkdir(parents=True, exist_ok=True)
    cache: dict[str, bytes] = {}
    manifest = []
    for f in FONTS:
        ttf, woff2 = OUT / f"{f['file']}.ttf", OUT / f"{f['file']}.woff2"
        lic = OUT / f"{f['file'].split('-')[0]}.LICENSE.txt"
        if not ttf.exists():
            print("downloading", f["file"], flush=True)
            data = cache.get(f["src"]) or get(f["src"])
            cache[f["src"]] = data
            if f.get("zip_member"):
                z = zipfile.ZipFile(io.BytesIO(data))
                name = next(n for n in z.namelist() if n.endswith("/" + f["zip_member"]) or n == f["zip_member"])
                data = z.read(name)
            font = TTFont(io.BytesIO(data))
            if "fvar" in font:
                font = instancer.instantiateVariableFont(font, {"wght": f["wght"]}, updateFontNames=True)
            font.save(ttf)
        if not woff2.exists():
            font = TTFont(ttf)
            font.flavor = "woff2"
            font.save(woff2)
        if not lic.exists():
            lic.write_bytes(get(f["license_url"]))
        text = lic.read_text(encoding="utf-8", errors="ignore")
        if "SIL OPEN FONT LICENSE" not in text.upper():
            sys.exit(f"license check failed for {f['file']}")
        names = TTFont(ttf)["name"]
        manifest.append(dict(id=f["file"], family=f["family"], display_name=f["display_name"],
                             category=f["category"], weight=f["weight"], ttf=ttf.name, woff2=woff2.name,
                             license="OFL-1.1", license_file=lic.name, source_url=f["src"],
                             name_family=names.getDebugName(1), name_sub=names.getDebugName(2)))
    (OUT / "fonts.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ok", len(manifest), "fonts")


if __name__ == "__main__":
    main()
