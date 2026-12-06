"""Deterministic safe-area detection: largest axis-aligned rectangle free of decoration.

A cell is 'busy' if its colour differs from the dominant background colour or it has local texture.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

GRID_W, GRID_H = 128, 72


def busy_map(im: Image.Image, color_tol: float = 22, edge_tol: float = 14, dilate: bool = True) -> np.ndarray:
    small = im.convert("RGB").resize((GRID_W * 4, GRID_H * 4), Image.LANCZOS).filter(ImageFilter.GaussianBlur(2))
    a = np.asarray(small, dtype=np.float32)
    bg = np.median(a.reshape(-1, 3), axis=0)
    diff = np.sqrt(((a - bg) ** 2).sum(axis=2))
    edges = np.asarray(small.convert("L").filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    busy = (diff > color_tol) | (edges > edge_tol)
    cells = busy.reshape(GRID_H, 4, GRID_W, 4).mean(axis=(1, 3)) > 0.05
    # dilate by one cell to keep a small margin from decoration
    if not dilate:
        return cells
    pad = np.pad(cells, 1)
    return pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:] | cells


def largest_rect(busy: np.ndarray) -> tuple[int, int, int, int]:
    h, w = busy.shape
    heights = np.zeros(w, dtype=int)
    best = (0, 0, 0, 0, 0)
    for y in range(h):
        heights = np.where(busy[y], 0, heights + 1)
        stack: list[int] = []
        for x in range(w + 1):
            cur = heights[x] if x < w else 0
            while stack and heights[stack[-1]] >= cur:
                top = stack.pop()
                left = stack[-1] + 1 if stack else 0
                area = heights[top] * (x - left)
                if area > best[0]:
                    best = (area, left, y - heights[top] + 1, x - left, heights[top])
            stack.append(x)
    return best[1:]


def detect(im: Image.Image) -> dict:
    busy = busy_map(im)
    x, y, w, h = largest_rect(busy)
    return {"x": round(x / GRID_W, 3), "y": round(int(y) / GRID_H, 3), "w": round(w / GRID_W, 3), "h": round(int(h) / GRID_H, 3),
            "busy_ratio": round(float(busy.mean()), 3)}


if __name__ == "__main__":
    for p in sys.argv[1:]:
        r = detect(Image.open(p))
        print(Path(p).name, r, "area=%.1f%%" % (r["w"] * r["h"] * 100))
