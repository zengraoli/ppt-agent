"""Embed fonts into a .pptx package by writing ppt/fonts/*.fntdata directly.

Format (verified in Phase 0 / V2): each .fntdata is an Embedded OpenType (EOT) file. We write an
uncompressed, unobfuscated EOT v0x00020001 header followed by raw TrueType data (optionally subset with
fontTools). Subsetting must keep OS/2 unicode/codepage ranges, otherwise WPS ignores the CJK font.
"""
import io
import re
import struct
import zipfile
from pathlib import Path

from fontTools import subset as ftsubset
from fontTools.ttLib import TTFont

REL_FONT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/font"
ASCII = "".join(chr(c) for c in range(0x20, 0x7F))
PUNCT = "，。、；：？！“”‘’（）《》【】—…·%￥「」『』〈〉～·•"


def common_hanzi() -> str:
    """GB2312 level-1 hanzi (3755 most common characters)."""
    out = []
    for hi in range(0xB0, 0xD8):
        for lo in range(0xA1, 0xFF):
            if hi == 0xD7 and lo > 0xF9:
                break
            out.append(bytes([hi, lo]).decode("gb2312"))
    return "".join(out)


def subset_ttf(ttf: bytes, text: str) -> bytes:
    font = TTFont(io.BytesIO(ttf))
    opts = ftsubset.Options()
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    opts.layout_features = ["*"]
    opts.prune_unicode_ranges = False
    opts.prune_codepage_ranges = False
    sub = ftsubset.Subsetter(opts)
    sub.populate(text=text)
    sub.subset(font)
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def build_eot(ttf: bytes, family: str, style: str, weight: int = 400, italic: bool = False) -> bytes:
    font = TTFont(io.BytesIO(ttf))
    os2, head, p = font["OS/2"], font["head"], font["OS/2"].panose
    panose = bytes([p.bFamilyType, p.bSerifStyle, p.bWeight, p.bProportion, p.bContrast, p.bStrokeVariation,
                    p.bArmStyle, p.bLetterForm, p.bMidline, p.bXHeight])

    def name(s: str) -> bytes:
        e = s.encode("utf-16-le")
        return struct.pack("<H", len(e)) + e

    full = family if style == "Regular" else f"{family} {style}"
    body = struct.pack("<II", 0x00020001, 0)
    body += panose + bytes([1, 1 if italic else 0])
    body += struct.pack("<IHH", weight, os2.fsType, 0x504C)
    body += struct.pack("<IIII", os2.ulUnicodeRange1, os2.ulUnicodeRange2, os2.ulUnicodeRange3, os2.ulUnicodeRange4)
    body += struct.pack("<II", os2.ulCodePageRange1, os2.ulCodePageRange2)
    body += struct.pack("<I", head.checkSumAdjustment) + b"\0" * 16
    body += b"\0\0" + name(family) + b"\0\0" + name(style) + b"\0\0" + name("Version 1.0") + b"\0\0" + name(full)
    body += b"\0\0" + struct.pack("<H", 0)
    return struct.pack("<II", 8 + len(body) + len(ttf), len(ttf)) + body + ttf


def embed_fonts(pptx: Path, fonts: list[dict], used_text: str = "", subset: bool = True) -> None:
    """fonts: [{"typeface": family, "regular": Path|None, "bold": Path|None}]. Rewrites pptx in place."""
    charset = used_text + common_hanzi() + ASCII + PUNCT if subset else ""
    with zipfile.ZipFile(pptx) as zin:
        files = {i.filename: zin.read(i.filename) for i in zin.infolist()}
    rels = files["ppt/_rels/presentation.xml.rels"].decode()
    next_id = max(int(x) for x in re.findall(r'Id="rId(\d+)"', rels)) + 1
    ct = files["[Content_Types].xml"].decode()
    entries, n = [], 1
    for f in fonts:
        parts = []
        for style, weight in (("regular", 400), ("bold", 700)):
            path = f.get(style)
            if not path:
                continue
            data = Path(path).read_bytes()
            if subset:
                data = subset_ttf(data, charset)
            files[f"ppt/fonts/font{n}.fntdata"] = build_eot(data, f["typeface"], "Bold" if style == "bold" else "Regular", weight)
            rid = f"rId{next_id}"
            rels = rels.replace("</Relationships>",
                                f'<Relationship Id="{rid}" Type="{REL_FONT}" Target="fonts/font{n}.fntdata"/></Relationships>')
            parts.append(f'<p:{style} r:id="{rid}"/>')
            next_id += 1
            n += 1
        if parts:
            entries.append(f'<p:embeddedFont><p:font typeface="{f["typeface"]}"/>{"".join(parts)}</p:embeddedFont>')
    if not entries:
        return
    if 'Extension="fntdata"' not in ct:
        ct = ct.replace("<Default ", '<Default Extension="fntdata" ContentType="application/x-fontdata"/><Default ', 1)
    pres = files["ppt/presentation.xml"].decode()
    pres = re.sub(r"<p:embeddedFontLst>.*?</p:embeddedFontLst>", "", pres)
    pres = re.sub(r"(<p:notesSz[^>]*/>)", r"\1<p:embeddedFontLst>" + "".join(entries) + "</p:embeddedFontLst>", pres, count=1)
    for attr in ("embedTrueTypeFonts", "saveSubsetFonts"):
        head = pres[:pres.index(">", pres.index("<p:presentation"))]
        if f"{attr}=" not in head:
            pres = pres.replace("<p:presentation ", f'<p:presentation {attr}="1" ', 1)
    files["ppt/presentation.xml"] = pres.encode()
    files["ppt/_rels/presentation.xml.rels"] = rels.encode()
    files["[Content_Types].xml"] = ct.encode()
    tmp = pptx.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
    tmp.replace(pptx)
