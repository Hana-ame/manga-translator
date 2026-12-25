# -*- coding: utf-8 -*-
"""Pure Pillow Chinese/Japanese typesetter: vertical (right-to-left) and horizontal text
with punctuation mapping, auto-fit, stroke and per-block clipping inside the bbox."""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageColor, ImageDraw, ImageFont


# Horizontal punctuation -> Unicode vertical presentation forms.
VERT_MAP = {
    "「": "﹁",
    "」": "﹂",
    "『": "﹃",
    "』": "﹄",
    "（": "︵",
    "）": "︶",
    "【": "︻",
    "】": "︼",
    "《": "︽",
    "》": "︾",
    "〈": "︿",
    "〉": "﹀",
    "—": "︱",
    "…": "⋮",
    "‥": "∶",
}

# For characters that stay horizontal-shaped in vertical text, shift them to the
# top-right corner of the cell (top-right is where 。，、 sit in vertical typography).
PUNCT_OFFSET = {
    "。": (0.32, -0.30),
    "，": (0.32, -0.30),
    "、": (0.32, -0.30),
    "．": (0.32, -0.30),
}

_ASCII_RUN = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_/%+#")


@lru_cache(maxsize=256)
def _load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size=size, index=0)


def _rgba(color: Any, fallback=(17, 17, 17)) -> Tuple[int, int, int, int]:
    try:
        rgb = ImageColor.getrgb(str(color))
        if len(rgb) == 3:
            return (rgb[0], rgb[1], rgb[2], 255)
        return (rgb[0], rgb[1], rgb[2], rgb[3])
    except Exception:
        return (fallback[0], fallback[1], fallback[2], 255)


def _num(style: Dict[str, Any], key: str, default: float, lo: Optional[float] = None, hi: Optional[float] = None) -> float:
    try:
        v = float(style.get(key, default))
    except Exception:
        v = float(default)
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def _tokenize_vertical(text: str, font: ImageFont.FreeTypeFont, size: int, letter_spacing: float, stroke_w: int) -> List[Dict[str, Any]]:
    tokens: List[Dict[str, Any]] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in _ASCII_RUN:
            j = i
            while j < n and text[j] in _ASCII_RUN:
                j += 1
            run = text[i:j]
            if len(run) >= 2:
                width = math.ceil(font.getlength(run)) + 2 * stroke_w + 2
                tokens.append({"kind": "rot", "text": run, "adv": float(width) + letter_spacing, "w": size})
                i = j
                continue
        if ch == " ":
            tokens.append({"kind": "space", "adv": size * 0.5 + letter_spacing, "w": size})
        else:
            tokens.append(
                {
                    "kind": "char",
                    "ch": VERT_MAP.get(ch, ch),
                    "raw": ch,
                    "adv": float(size) + letter_spacing,
                    "w": size,
                    "offset": PUNCT_OFFSET.get(ch),
                }
            )
        i += 1
    return tokens


def _layout_vertical(
    text: str,
    font: ImageFont.FreeTypeFont,
    size: int,
    inner_w: float,
    inner_h: float,
    line_spacing: float,
    letter_spacing: float,
    stroke_w: int,
) -> Dict[str, Any]:
    line_spacing = max(0.8, line_spacing)
    col_step = size * line_spacing
    paragraphs = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cols: List[Dict[str, Any]] = []
    for para in paragraphs:
        toks = _tokenize_vertical(para, font, size, letter_spacing, stroke_w)
        if not toks:
            continue
        cur: List[Dict[str, Any]] = []
        cur_h = 0.0
        for t in toks:
            if cur and cur_h + t["adv"] > inner_h + 0.01:
                cols.append({"tokens": cur, "h": cur_h})
                cur = []
                cur_h = 0.0
            cur.append(t)
            cur_h += t["adv"]
        if cur:
            cols.append({"tokens": cur, "h": cur_h})
    ncols = len(cols)
    if ncols == 0:
        return {"mode": "vertical", "cols": [], "total_w": 0.0, "total_h": 0.0, "fits": text.strip() == "", "size": size, "step": col_step}
    total_w = size + (ncols - 1) * col_step
    total_h = max(c["h"] for c in cols)
    fits = total_w <= inner_w + 0.01 and total_h <= inner_h + 0.01
    return {"mode": "vertical", "cols": cols, "total_w": total_w, "total_h": total_h, "fits": fits, "size": size, "step": col_step}


def _line_width(line: str, font: ImageFont.FreeTypeFont, letter_spacing: float) -> float:
    if not line:
        return 0.0
    return font.getlength(line) + max(0.0, letter_spacing) * max(0, len(line) - 1)


def _layout_horizontal(
    text: str,
    font: ImageFont.FreeTypeFont,
    size: int,
    inner_w: float,
    inner_h: float,
    line_spacing: float,
    letter_spacing: float,
    stroke_w: int,
) -> Dict[str, Any]:
    line_spacing = max(0.8, line_spacing)
    paragraphs = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines: List[str] = []
    for para in paragraphs:
        if para == "":
            lines.append("")
            continue
        cur = ""
        for ch in para:
            trial = cur + ch
            if cur and _line_width(trial, font, letter_spacing) > inner_w + 0.01:
                lines.append(cur)
                cur = ch
            else:
                cur = trial
        if cur:
            lines.append(cur)
    if not lines:
        lines = []
    line_step = size * line_spacing
    nlines = len(lines)
    total_h = size + max(0, nlines - 1) * line_step if nlines else 0.0
    maxw = max((_line_width(l, font, letter_spacing) for l in lines), default=0.0)
    fits = maxw <= inner_w + 0.01 and total_h <= inner_h + 0.01
    return {"mode": "horizontal", "lines": lines, "total_w": maxw, "total_h": total_h, "fits": fits, "size": size, "step": line_step}


def _rotated_run(text: str, font: ImageFont.FreeTypeFont, size: int, fill, stroke_w: int, stroke_fill) -> Image.Image:
    w = max(2, int(math.ceil(font.getlength(text))) + 2 * stroke_w + 2)
    h = max(2, int(math.ceil(size * 1.18)) + 2 * stroke_w + 2)
    tmp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    d.text((w // 2, h // 2), text, font=font, fill=fill, anchor="mm", stroke_width=stroke_w, stroke_fill=stroke_fill)
    return tmp.rotate(-90, expand=True, resample=Image.BICUBIC)


def render_text_layer(text: str, style: Dict[str, Any], box_w: int, box_h: int, font_path: str) -> Image.Image:
    """Render one block's translated text into a transparent RGBA layer of exactly box_w x box_h."""
    text = (text or "").strip()
    layer = Image.new("RGBA", (max(1, box_w), max(1, box_h)), (0, 0, 0, 0))
    if not text or box_w <= 0 or box_h <= 0:
        return layer

    writing_mode = str(style.get("writing_mode") or "vertical").lower()
    if writing_mode not in ("vertical", "horizontal"):
        writing_mode = "vertical"
    padding = _num(style, "padding", 6, 0, 200)
    letter_spacing = _num(style, "letter_spacing", 0, -20, 100)
    line_spacing = _num(style, "line_spacing", 1.25, 0.8, 4.0)
    stroke_w = int(round(_num(style, "stroke_width", 2, 0, 30)))
    fill = _rgba(style.get("color"), (17, 17, 17))
    stroke_fill = _rgba(style.get("stroke_color"), (255, 255, 255))
    base_size = int(round(_num(style, "font_size", 24, 6, 200)))
    auto_fit = bool(style.get("auto_fit", True))
    align = str(style.get("align") or "center").lower()

    inner_w = max(1.0, box_w - 2 * padding)
    inner_h = max(1.0, box_h - 2 * padding)
    layout_fn = _layout_vertical if writing_mode == "vertical" else _layout_horizontal

    if auto_fit:
        cap = max(base_size, 48)
        # Never start bigger than a size that could plausibly fit the box height/width.
        cap = min(cap, max(8, int(max(box_w, box_h))))
        sizes = list(range(max(6, cap), 5, -1))
    else:
        sizes = [max(6, base_size)]

    chosen_layout: Optional[Dict[str, Any]] = None
    chosen_font: Optional[ImageFont.FreeTypeFont] = None
    for sz in sizes:
        font = _load_font(font_path, sz)
        layout = layout_fn(text, font, sz, inner_w, inner_h, line_spacing, letter_spacing, stroke_w)
        chosen_layout, chosen_font = layout, font
        if layout["fits"] or sz == sizes[-1]:
            break
    if chosen_layout is None or chosen_font is None:
        return layer
    size = int(chosen_layout["size"])
    draw = ImageDraw.Draw(layer)

    if writing_mode == "vertical":
        cols = chosen_layout["cols"]
        ncols = len(cols)
        if ncols == 0:
            return layer
        total_w = chosen_layout["total_w"]
        col_step = chosen_layout["step"]
        left = padding + (inner_w - total_w) / 2.0
        for ci, col in enumerate(cols):
            x_center = left + (ncols - 1 - ci) * col_step + size / 2.0
            y = padding + (inner_h - col["h"]) / 2.0
            for t in col["tokens"]:
                kind = t["kind"]
                if kind == "char":
                    off = t.get("offset")
                    dx = off[0] * size if off else 0.0
                    dy = off[1] * size if off else 0.0
                    draw.text(
                        (x_center + dx, y + t["adv"] / 2.0 + dy),
                        t["ch"],
                        font=chosen_font,
                        fill=fill,
                        anchor="mm",
                        stroke_width=stroke_w,
                        stroke_fill=stroke_fill if stroke_w > 0 else None,
                    )
                    y += t["adv"]
                elif kind == "rot":
                    rot = _rotated_run(t["text"], chosen_font, size, fill, stroke_w, stroke_fill)
                    layer.alpha_composite(rot, (int(round(x_center - rot.width / 2.0)), int(round(y))))
                    y += t["adv"]
                else:
                    y += t["adv"]
        return layer

    # Horizontal
    lines = chosen_layout["lines"]
    if not lines:
        return layer
    total_h = chosen_layout["total_h"]
    line_step = chosen_layout["step"]
    top = padding + (inner_h - total_h) / 2.0
    for li, line in enumerate(lines):
        y_center = top + li * line_step + size / 2.0
        lw = _line_width(line, chosen_font, letter_spacing)
        if align == "left":
            x = padding
        elif align == "right":
            x = padding + inner_w - lw
        else:
            x = padding + (inner_w - lw) / 2.0
        if abs(letter_spacing) < 0.01:
            if line.strip():
                draw.text(
                    (x + lw / 2.0, y_center),
                    line,
                    font=chosen_font,
                    fill=fill,
                    anchor="mm",
                    stroke_width=stroke_w,
                    stroke_fill=stroke_fill if stroke_w > 0 else None,
                )
            continue
        for ch in line:
            cw = chosen_font.getlength(ch)
            if ch != " ":
                draw.text(
                    (x + cw / 2.0, y_center),
                    ch,
                    font=chosen_font,
                    fill=fill,
                    anchor="mm",
                    stroke_width=stroke_w,
                    stroke_fill=stroke_fill if stroke_w > 0 else None,
                )
            x += cw + letter_spacing
    return layer


def _clamp_bbox_int(bbox: Dict[str, Any], width: int, height: int) -> Tuple[int, int, int, int]:
    x = int(round(float(bbox.get("x", 0))))
    y = int(round(float(bbox.get("y", 0))))
    w = int(round(float(bbox.get("w", 0))))
    h = int(round(float(bbox.get("h", 0))))
    x0 = max(0, min(width, x))
    y0 = max(0, min(height, y))
    x1 = max(0, min(width, x + w))
    y1 = max(0, min(height, y + h))
    return x0, y0, x1, y1


def render_blocks_on_image(
    image: Image.Image,
    blocks: List[Dict[str, Any]],
    default_style: Dict[str, Any],
    font_path_resolver: Callable[[Optional[str]], str],
) -> Image.Image:
    """Composite every translated block onto a copy of `image`."""
    canvas = image.convert("RGBA").copy()
    w_img, h_img = canvas.size
    for block in sorted(blocks or [], key=lambda b: b.get("order", 0)):
        text = str(block.get("translated_text") or "").strip()
        if not text:
            continue
        bbox = block.get("bbox") or {}
        x0, y0, x1, y1 = _clamp_bbox_int(bbox, w_img, h_img)
        bw, bh = x1 - x0, y1 - y0
        if bw <= 0 or bh <= 0:
            continue
        style = dict(default_style or {})
        override = block.get("style") or {}
        if isinstance(override, dict):
            for k, v in override.items():
                if v is not None:
                    style[k] = v
        try:
            font_path = font_path_resolver(style.get("font_family"))
        except Exception:
            continue
        layer = render_text_layer(text, style, bw, bh, font_path)
        canvas.alpha_composite(layer, (x0, y0))
    return canvas.convert("RGB")