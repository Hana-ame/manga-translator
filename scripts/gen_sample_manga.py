# -*- coding: utf-8 -*-
"""Generate a 3-page dummy manga (bubbles + screentone + Japanese/English text) and pack sample.cbz.

Usage: python scripts/gen_sample_manga.py [out_dir]
"""
from __future__ import annotations

import random
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "samples" / "sample_manga"


def find_font() -> str:
    candidates = [
        r"C:\Windows\Fonts\YuGothB.ttc",
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\NotoSansJP-VF.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for c in candidates:
        if Path(c).is_file():
            return c
    patterns = [
        "/usr/share/fonts/**/NotoSansCJK*.ttc",
        "/usr/share/fonts/**/*CJK*.ttc",
        "/usr/share/fonts/**/wqy*.ttc",
        "/usr/share/fonts/**/*.ttf",
    ]
    import glob

    for pat in patterns:
        hits = sorted(glob.glob(pat, recursive=True))
        if hits:
            return hits[0]
    raise RuntimeError("no CJK font found")


FONT_PATH = find_font()


def draw_vertical(draw: ImageDraw.ImageDraw, text: str, x: int, y: int, size: int, font_path: str, fill=(20, 20, 20)):
    font = ImageFont.truetype(font_path, size=size)
    yy = y
    for ch in text:
        if ch == "\n":
            x -= int(size * 1.25)
            yy = y
            continue
        draw.text((x, yy + size // 2), ch, font=font, fill=fill, anchor="mm")
        yy += int(size * 1.08)


def speech_bubble(draw: ImageDraw.ImageDraw, box, text: str, vertical: bool = True, size: int = 34, font_path: str = FONT_PATH):
    x0, y0, x1, y1 = box
    draw.ellipse(box, fill=(255, 255, 255), outline=(20, 20, 20), width=4)
    # tail
    cx = (x0 + x1) // 2
    draw.polygon([(cx - 26, y1 - 8), (cx + 18, y1 - 10), (cx - 6, y1 + 46)], fill=(255, 255, 255), outline=(20, 20, 20))
    if vertical:
        lines = text.split("\n")
        start_x = (x0 + x1) // 2 + (len(lines) - 1) * size // 2
        for i, line in enumerate(lines):
            draw_vertical(draw, line, start_x - i * int(size * 1.25), y0 + 34, size, font_path)
    else:
        font = ImageFont.truetype(font_path, size=size)
        draw.text(((x0 + x1) // 2, (y0 + y1) // 2), text, font=font, fill=(20, 20, 20), anchor="mm")


def make_page(page_no: int, bubbles, title_en: str) -> Image.Image:
    w, h = 900, 1300
    img = Image.new("RGB", (w, h), (250, 248, 240))
    draw = ImageDraw.Draw(img)
    # screentone dots in a panel background
    rng = random.Random(1000 + page_no)
    for _ in range(9000):
        x = rng.randint(26, w - 26)
        y = rng.randint(120, h - 26)
        draw.point((x, y), fill=(210, 210, 210))
    # outer frame + panel lines
    draw.rectangle([18, 18, w - 18, h - 18], outline=(15, 15, 15), width=6)
    draw.line([(18, 310), (w - 18, 310)], fill=(15, 15, 15), width=5)
    draw.line([(18, 800), (w - 18, 800)], fill=(15, 15, 15), width=5)
    # simple "mountain scene" silhouette in panel 2
    draw.polygon([(40, 790), (300, 560), (520, 790)], fill=(225, 228, 220), outline=(30, 30, 30))
    draw.polygon([(420, 790), (650, 600), (860, 790)], fill=(205, 212, 205), outline=(30, 30, 30))
    # header English title (rotated run test)
    en_font = ImageFont.truetype(FONT_PATH, size=40)
    draw.text((w // 2, 70), title_en, font=en_font, fill=(15, 15, 15), anchor="mm")
    for b in bubbles:
        speech_bubble(draw, b["box"], b["text"], vertical=b.get("vertical", True), size=b.get("size", 34))
    # page number
    small = ImageFont.truetype(FONT_PATH, size=22)
    draw.text((w - 46, h - 44), str(page_no), font=small, fill=(80, 80, 80), anchor="mm")
    return img


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pages = [
        make_page(
            1,
            [
                {"box": (470, 70, 850, 290), "text": "おはようございます"},
                {"box": (60, 370, 500, 660), "text": "今日はいい天気\nですね。"},
                {"box": (500, 860, 840, 1120), "text": "ありがとう"},
            ],
            "Page 1 - Morning",
        ),
        make_page(
            2,
            [
                {"box": (500, 80, 850, 290), "text": "本当ですか\n！？"},
                {"box": (60, 360, 510, 610), "text": "何をしているの？"},
                {"box": (480, 850, 850, 1130), "text": "一緒に帰り\nましょう。"},
            ],
            "Page 2 - Question",
        ),
        make_page(
            3,
            [
                {"box": (460, 70, 850, 300), "text": "先輩、待って\nください！"},
                {"box": (70, 340, 500, 620), "text": "大丈夫ですか？"},
                {"box": (500, 860, 840, 1100), "text": "すごい！"},
            ],
            "Page 3 - Senpai",
        ),
    ]
    pngs = []
    for i, img in enumerate(pages, start=1):
        p = OUT_DIR / f"{i:03d}.png"
        img.save(p, "PNG", optimize=True)
        pngs.append(p)
    cbz = OUT_DIR / "sample.cbz"
    with zipfile.ZipFile(cbz, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in pngs:
            zf.write(p, arcname=p.name)
    print(f"generated {len(pngs)} pages in {OUT_DIR}")
    print(f"archive: {cbz}")


if __name__ == "__main__":
    main()