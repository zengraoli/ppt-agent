"""R6 (task doc 12, Phase 1): open the mixed-style PPTX in the app behind PowerPoint.Application (WPS on this machine),
change one paragraph in every text box, save, then re-read with python-pptx: the edits are there and the other paragraphs
still have their runs with the same bold / colour.

    python wps_rich.py                  # uses ../03-layout/out/rich_visual.pptx (made by v3.py), writes out/rich-wps.pptx
"""
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "03-layout" / "out" / "rich_visual.pptx"
DST = HERE / "out" / "rich-wps.pptx"


def runs_of(pptx: Path) -> dict:
    from pptx import Presentation
    out = {}
    for si, sl in enumerate(Presentation(str(pptx)).slides, 1):
        for sh in sl.shapes:
            if not sh.has_text_frame or not sh.name.startswith("free:"):
                continue
            out[f"{si}:{sh.name}"] = [[(r.text, bool(r.font.bold), str(r.font.color.rgb) if r.font.color and r.font.color.type else None)
                                       for r in p.runs] for p in sh.text_frame.paragraphs]
    return out


def main():
    import pythoncom
    import win32com.client
    shutil.copy(SRC, DST)
    before = runs_of(DST)
    edits = {}
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("PowerPoint.Application")
    try:
        pres = app.Presentations.Open(str(DST.resolve()), False, False, False)
        for si in range(1, pres.Slides.Count + 1):
            sl = pres.Slides(si)
            for j in range(1, sl.Shapes.Count + 1):
                sh = sl.Shapes(j)
                if not (sh.Name.startswith("free:") and sh.HasTextFrame and sh.TextFrame.HasText):
                    continue
                n = sh.TextFrame.TextRange.Paragraphs().Count
                k = n  # edit the last paragraph: plain text replaced, earlier paragraphs must keep their runs
                rng = sh.TextFrame.TextRange.Paragraphs(k)
                new = "【WPS改】" + rng.Text.strip()
                rng.Text = new + ("\r" if k < n else "")
                edits[f"{si}:{sh.Name}"] = (k, new)
        pres.Save()
        pres.Close()
    finally:
        try:
            app.Quit()
        except Exception:  # noqa: BLE001
            pass
        pythoncom.CoUninitialize()
    after = runs_of(DST)
    res = {"app": "PowerPoint.Application (WPS)", "boxes": len(edits), "edited_ok": 0, "kept_ok": 0, "problems": []}
    for key, (k, new) in edits.items():
        a, b = after.get(key), before[key]
        if a is None:
            res["problems"].append(f"{key}: missing after save")
            continue
        if "".join(t for t, _, _ in a[k - 1]).strip() == new:
            res["edited_ok"] += 1
        else:
            res["problems"].append(f"{key}: edited paragraph is {a[k - 1]}")
        if a[:k - 1] == b[:k - 1]:
            res["kept_ok"] += 1
        else:
            res["problems"].append(f"{key}: earlier paragraphs changed: {b[:k - 1]} -> {a[:k - 1]}")
    rich = sum(1 for v in before.values() for p in v if len(p) > 1)
    res["paragraphs_with_several_runs_before"] = rich
    res["paragraphs_with_several_runs_after"] = sum(1 for v in after.values() for p in v if len(p) > 1)
    (HERE / "out" / "wps_rich.json").write_text(json.dumps({"result": res, "before": before, "after": after}, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
