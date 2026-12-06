"""Temporarily install / uninstall a font for the current user (test helper, reversible)."""
import ctypes
import os
import shutil
import sys
import winreg
from pathlib import Path

KEY = r"Software\Microsoft\Windows NT\CurrentVersion\Fonts"
DIR = Path(os.environ["LOCALAPPDATA"]) / "Microsoft/Windows/Fonts"


def broadcast():
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001D, 0, 0, 0, 1000, None)


def install(ttf: Path, name: str):
    DIR.mkdir(parents=True, exist_ok=True)
    dst = DIR / ttf.name
    shutil.copy(ttf, dst)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, f"{name} (TrueType)", 0, winreg.REG_SZ, str(dst))
    ctypes.windll.gdi32.AddFontResourceW(str(dst))
    broadcast()


def uninstall(ttf: Path, name: str):
    dst = DIR / ttf.name
    ctypes.windll.gdi32.RemoveFontResourceW(str(dst))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, f"{name} (TrueType)")
    except FileNotFoundError:
        pass
    broadcast()
    try:
        dst.unlink()
    except (FileNotFoundError, PermissionError) as e:
        print("unlink:", e)


if __name__ == "__main__":
    action, ttf, name = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
    (install if action == "install" else uninstall)(ttf, name)
    print(action, "done")
