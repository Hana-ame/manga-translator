# -*- coding: utf-8 -*-
"""Pillow + NumPy inpainting fallback: fill the rectangle with the median colour of its border ring."""
from __future__ import annotations

from typing import Any, Dict, Tuple

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFilter

from .base import Inpainter


def _clamp_bbox(bbox: Dict[str, Any], width: int, height: int) -> Tuple[int, int, int, int]:
    x = int(round(float(bbox.get("x", 0))))
    y = int(round(float(bbox.get("y", 0))))
    w = int(round(float(bbox.get("w", 0))))
    h = int(round(float(bbox.get("h", 0))))
    x0 = max(0, min(width, x))
    y0 = max(0, min(height, y))
    x1 = max(0, min(width, x + w))
    y1 = max(0, min(height, y + h))
    if x1 <= x0 or y1 <= y0:
        return 0, 0, 0, 0
    return x0, y0, x1, y1


class PillowEdgeFillInpainter(Inpainter):
    id = "pillow_edge_fill"
    name = "边缘取色擦除（CPU）"
    description = "NumPy 采样框边 4px 像素的中位数颜色填充矩形 + 轻度羽化，纯 CPU 毫秒级"

    def inpaint(self, image: Image.Image, bbox: Dict[str, Any], mode: str, color: str) -> Image.Image:
        if mode == "none":
            return image
        base = image.convert("RGB")
        w_img, h_img = base.size
        x0, y0, x1, y1 = _clamp_bbox(bbox, w_img, h_img)
        if x1 <= x0 or y1 <= y0:
            return base

        fill_color = None
        if mode == "fixed":
            try:
                fill_color = ImageColor.getrgb(str(color or "#ffffff"))[:3]
            except Exception:
                fill_color = (255, 255, 255)
        else:
            # Sample the 4px ring OUTSIDE the bbox; median is robust to a stray outline pixel.
            arr = np.asarray(base)
            ring = 4
            rx0, ry0 = max(0, x0 - ring), max(0, y0 - ring)
            rx1, ry1 = min(w_img, x1 + ring), min(h_img, y1 + ring)
            region = arr[ry0:ry1, rx0:rx1].reshape(-1, 3)
            if region.size == 0:
                fill_color = (255, 255, 255)
            else:
                fill_color = tuple(int(v) for v in np.median(region, axis=0))

        bw, bh = x1 - x0, y1 - y0
        mask = Image.new("L", (bw, bh), 0)
        mdraw = ImageDraw.Draw(mask)
        radius = max(0, min(10, min(bw, bh) // 4))
        if radius > 0:
            mdraw.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=radius, fill=255)
        else:
            mdraw.rectangle([0, 0, bw - 1, bh - 1], fill=255)
        try:
            mask = mask.filter(ImageFilter.GaussianBlur(radius=1.5))
        except Exception:
            pass
        patch = Image.new("RGB", (bw, bh), fill_color)
        out = base.copy()
        out.paste(patch, (x0, y0), mask)
        return out