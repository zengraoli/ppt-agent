"""V2: write embedded fonts directly into a pptx package (no Office needed)."""
import io
import re
import sys
import zipfile
from pathlib import Path

from fontTools import subset as ftsubset
from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eot import build  # noqa: E402

REL_FONT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/font"


def subset_ttf(ttf: bytes, text: str) -> bytes:
    f = TTFont(io.BytesIO(ttf))
    opts = ftsubset.Options()
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    opts.glyph_names = False
    opts.layout_features = ["*"]
    opts.prune_unicode_ranges = False
    opts.prune_codepage_ranges = False
    s = ftsubset.Subsetter(opts)
    s.populate(text=text)
    s.subset(f)
    out = io.BytesIO()
    f.save(out)
    return out.getvalue()


def embed(src: Path, dst: Path, fonts: list[dict]) -> None:
    """fonts: [{typeface, regular: bytes(ttf), bold?: bytes(ttf)}]"""
    zin = zipfile.ZipFile(src)
    files = {i.filename: zin.read(i.filename) for i in zin.infolist()}
    rels = files["ppt/_rels/presentation.xml.rels"].decode()
    ids = [int(x) for x in re.findall(r'Id="rId(\d+)"', rels)]
    next_id = max(ids) + 1
    ct = files["[Content_Types].xml"].decode()
    lst, n = [], 1
    for f in fonts:
        parts = []
        for style, weight in (("regular", 400), ("bold", 700)):
            if not f.get(style):
                continue
            name = f"ppt/fonts/font{n}.fntdata"
            files[name] = build(f[style], f["typeface"], "Bold" if style == "bold" else "Regular",
                                f["typeface"] + (" Bold" if style == "bold" else ""), weight)
            rid = f"rId{next_id}"
            rels = rels.replace("</Relationships>",
                                f'<Relationship Id="{rid}" Type="{REL_FONT}" Target="fonts/font{n}.fntdata"/></Relationships>')
            parts.append(f'<p:{style} r:id="{rid}"/>')
            next_id += 1
            n += 1
        lst.append(f'<p:embeddedFont><p:font typeface="{f["typeface"]}"/>{"".join(parts)}</p:embeddedFont>')
    if 'Extension="fntdata"' not in ct:
        ct = ct.replace("<Default ", '<Default Extension="fntdata" ContentType="application/x-fontdata"/><Default ', 1)
    pres = files["ppt/presentation.xml"].decode()
    pres = re.sub(r"<p:embeddedFontLst>.*?</p:embeddedFontLst>", "", pres)
    block = "<p:embeddedFontLst>" + "".join(lst) + "</p:embeddedFontLst>"
    # schema order: ... sldSz, notesSz, smartTags?, embeddedFontLst, custShowLst?, photoAlbum?, custDataLst?, kinsoku?, defaultTextStyle
    pres = re.sub(r"(<p:notesSz[^>]*/>)", r"\1" + block, pres, count=1)
    if 'embedTrueTypeFonts="1"' not in pres:
        pres = pres.replace("<p:presentation ", '<p:presentation embedTrueTypeFonts="1" ', 1)
    files["ppt/presentation.xml"] = pres.encode()
    files["ppt/_rels/presentation.xml.rels"] = rels.encode()
    files["[Content_Types].xml"] = ct.encode()
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    ttf = (root / "assets/fonts/LXGWWenKai-Regular.ttf").read_bytes()
    out = Path(__file__).resolve().parent / "out"
    from make_base import TEXT
    embed(out / "base.pptx", out / "direct_full.pptx", [{"typeface": "LXGW WenKai", "regular": ttf}])
    sub = subset_ttf(ttf, "".join(TEXT) + "".join(chr(c) for c in range(0x20, 0x7F)))
    embed(out / "base.pptx", out / "direct_subset.pptx", [{"typeface": "LXGW WenKai", "regular": sub}])
    for n in ("base", "direct_full", "direct_subset", "com_flag_full"):
        print(n, (out / f"{n}.pptx").stat().st_size)
