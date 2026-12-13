"""Minimal EOT (Embedded OpenType) header reader/writer. Spec: W3C EOT submission (2008)."""
import struct


def parse_header(b: bytes) -> dict:
    eot_size, data_size, version, flags = struct.unpack_from("<IIII", b, 0)
    panose = b[16:26]
    charset, italic = b[26], b[27]
    weight, fstype, magic = struct.unpack_from("<IHH", b, 28)
    off = 36 + 16 + 4 + 8 + 4 + 16  # unicode ranges, codepage ranges, checksum adj, reserved
    off = 36 + 24 + 4 + 16  # UnicodeRange1-4 (16), CodePageRange1-2 (8) -> 24, CheckSumAdjustment 4, Reserved1-4 16
    off += 2  # Padding1
    names = []
    for _ in range(4):
        (size,) = struct.unpack_from("<H", b, off)
        off += 2
        names.append(b[off:off + size].decode("utf-16-le", "replace"))
        off += size + 2  # padding
    return dict(eot_size=eot_size, data_size=data_size, version=hex(version), flags=flags, charset=charset,
                italic=italic, weight=weight, fstype=fstype, magic=hex(magic), family=names[0], style=names[1],
                version_name=names[2], full=names[3])


def build(ttf: bytes, family: str, style: str, full: str, weight: int = 400, italic: int = 0) -> bytes:
    """Uncompressed, unobfuscated EOT version 0x00020001 wrapping raw TrueType data."""
    from fontTools.ttLib import TTFont
    import io
    f = TTFont(io.BytesIO(ttf))
    os2, head = f["OS/2"], f["head"]
    panose = bytes([os2.panose.bFamilyType, os2.panose.bSerifStyle, os2.panose.bWeight, os2.panose.bProportion,
                    os2.panose.bContrast, os2.panose.bStrokeVariation, os2.panose.bArmStyle, os2.panose.bLetterForm,
                    os2.panose.bMidline, os2.panose.bXHeight])

    def name(s: str) -> bytes:
        e = s.encode("utf-16-le")
        return struct.pack("<H", len(e)) + e

    body = struct.pack("<II", 0x00020001, 0)  # version, flags
    body += panose + bytes([1, italic])  # charset DEFAULT_CHARSET=1
    body += struct.pack("<IHH", weight, os2.fsType, 0x504C)
    body += struct.pack("<IIII", os2.ulUnicodeRange1, os2.ulUnicodeRange2, os2.ulUnicodeRange3, os2.ulUnicodeRange4)
    body += struct.pack("<II", os2.ulCodePageRange1, os2.ulCodePageRange2)
    body += struct.pack("<I", head.checkSumAdjustment) + b"\0" * 16
    body += b"\0\0" + name(family) + b"\0\0" + name(style) + b"\0\0" + name("Version 1.0") + b"\0\0" + name(full)
    body += b"\0\0" + struct.pack("<H", 0)  # Padding5 + RootStringSize (v2.1)
    header_len = 8 + len(body)
    return struct.pack("<II", header_len + len(ttf), len(ttf)) + body + ttf
