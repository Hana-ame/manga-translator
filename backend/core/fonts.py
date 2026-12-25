# -*- coding: utf-8 -*-
"""Font discovery: prefer bundled fonts, then Chinese/Japanese-capable Windows system fonts."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parents[1]
BUILTIN_FONT_DIR = BACKEND_DIR / "assets" / "fonts"

# Display names for the fonts commonly present on Windows.
DISPLAY_NAMES: Dict[str, str] = {
    "msyhbd.ttc": "微软雅黑 Bold",
    "msyh.ttc": "微软雅黑",
    "msyhl.ttc": "微软雅黑 Light",
    "simhei.ttf": "黑体",
    "simsun.ttc": "宋体",
    "simsunb.ttf": "宋体 Bold",
    "simkai.ttf": "楷体",
    "Deng.ttf": "等线",
    "Dengb.ttf": "等线 Bold",
    "Dengl.ttf": "等线 Light",
    "NotoSansSC-VF.ttf": "Noto Sans SC",
    "NotoSansJP-VF.ttf": "Noto Sans JP",
    "NotoSansCJK-Bold.ttc": "Noto Sans CJK Bold",
    "NotoSansCJK-Regular.ttc": "Noto Sans CJK",
    "NotoSansCJK-Medium.ttc": "Noto Sans CJK Medium",
    "NotoSerifCJK-Bold.ttc": "Noto Serif CJK Bold",
    "NotoSerifCJK-Regular.ttc": "Noto Serif CJK",
    "wqy-zenhei.ttc": "文泉驿正黑",
    "wqy-microhei.ttc": "文泉驿微米黑",
    "msjh.ttc": "微软正黑体",
    "msjhbd.ttc": "微软正黑体 Bold",
    "msjhl.ttc": "微软正黑体 Light",
    "YuGothB.ttc": "Yu Gothic Bold",
    "YuGothM.ttc": "Yu Gothic Medium",
    "YuGothR.ttc": "Yu Gothic Regular",
    "YuGothL.ttc": "Yu Gothic Light",
    "meiryo.ttc": "Meiryo",
    "meiryob.ttc": "Meiryo Bold",
    "SourceHanSansSC-Bold.otf": "思源黑体 Bold",
    "SourceHanSansSC-Regular.otf": "思源黑体",
    "SourceHanSansCN-Bold.otf": "思源黑体 CN Bold",
    "SourceHanSansCN-Regular.otf": "思源黑体 CN",
    "LXGWWenKai-Regular.ttf": "霞鹜文楷",
    "LXGWWenKai-Medium.ttf": "霞鹜文楷 Medium",
}

PREFERRED_ORDER = [
    "msyhbd.ttc",
    "msyh.ttc",
    "NotoSansSC-VF.ttf",
    "simhei.ttf",
    "Dengb.ttf",
    "Deng.ttf",
    "NotoSansCJK-Bold.ttc",
    "NotoSansCJK-Regular.ttc",
    "NotoSansCJK-Medium.ttc",
    "SourceHanSansSC-Bold.otf",
    "SourceHanSansCN-Bold.otf",
    "LXGWWenKai-Medium.ttf",
    "wqy-zenhei.ttc",
    "wqy-microhei.ttc",
    "simsun.ttc",
    "simkai.ttf",
    "NotoSansJP-VF.ttf",
    "msjhbd.ttc",
    "msjh.ttc",
    "YuGothB.ttc",
    "YuGothM.ttc",
    "YuGothR.ttc",
    "meiryo.ttc",
    "meiryob.ttc",
    "msyhl.ttc",
    "Dengl.ttf",
]

_FONT_EXTS = {".ttf", ".ttc", ".otf"}


def _win_fonts_dir() -> Path:
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
    return Path(windir) / "Fonts"


def _is_windows() -> bool:
    return os.name == "nt"


def _system_font_dirs() -> List[Path]:
    """Directories scanned for system CJK fonts (Windows first, then common Linux paths)."""
    dirs: List[Path] = []
    if _is_windows():
        dirs.append(_win_fonts_dir())
    else:
        dirs.extend(
            [
                Path("/usr/share/fonts/opentype/noto"),
                Path("/usr/share/fonts/truetype/noto"),
                Path("/usr/share/fonts/truetype/wqy"),
                Path("/usr/share/fonts"),
                Path.home() / ".local/share/fonts",
                Path.home() / ".fonts",
            ]
        )
    # Bundled custom fonts dropped in extra dirs are always allowed.
    return dirs


def _order_key(filename: str) -> tuple:
    low = filename.lower()
    for i, name in enumerate(PREFERRED_ORDER):
        if low == name.lower():
            return (0, i, low)
    return (1, 999, low)


def _display_name(filename: str) -> str:
    if filename in DISPLAY_NAMES:
        return DISPLAY_NAMES[filename]
    stem = Path(filename).stem
    return DISPLAY_NAMES.get(stem, stem)


def discover_fonts() -> List[Dict[str, str]]:
    """Return [{id, name, filename, source}] (stable order, preferred CJK fonts first)."""
    found: Dict[str, Dict[str, str]] = {}

    def scan(directory: Path, source: str, prefix: str, allow_all: bool) -> None:
        if not directory.is_dir():
            return
        for p in sorted(directory.iterdir(), key=lambda x: x.name.lower()):
            if not p.is_file() or p.suffix.lower() not in _FONT_EXTS:
                continue
            low = p.name.lower()
            known = low in {n.lower() for n in PREFERRED_ORDER} or low in {n.lower() for n in DISPLAY_NAMES}
            if not allow_all and not known:
                continue
            fid = f"{prefix}:{p.name}"
            if fid in found:
                continue
            found[fid] = {
                "id": fid,
                "name": _display_name(p.name),
                "filename": p.name,
                "source": source,
            }

    # Bundled open-source fonts first.
    scan(BUILTIN_FONT_DIR, "builtin", "builtin", allow_all=True)
    # System CJK fonts (whitelist keeps the picker compact; works on Windows & Linux).
    seen_dirs = set()
    for d in _system_font_dirs():
        key = str(d)
        if key in seen_dirs:
            continue
        seen_dirs.add(key)
        scan(d, "system", "sys", allow_all=False)

    items = list(found.values())
    items.sort(key=lambda f: (_order_key(f["filename"]), f["id"]))
    return items


def font_dir() -> Path:
    return _win_fonts_dir() if _is_windows() else Path("/usr/share/fonts")


def default_font_id(fonts: List[Dict[str, str]]) -> str:
    if fonts:
        return fonts[0]["id"]
    return ""


def resolve_font_path(font_id: Optional[str], fonts: List[Dict[str, str]]) -> str:
    """Resolve a font id (or raw filename) to an existing font file path."""
    by_id = {f["id"]: f for f in fonts}
    by_file = {f["filename"].lower(): f for f in fonts}
    candidate = None
    if font_id:
        if font_id in by_id:
            candidate = by_id[font_id]["filename"]
        elif font_id.lower() in by_file:
            candidate = by_file[font_id.lower()]["filename"]
        else:
            candidate = os.path.basename(font_id)
    search_dirs = [BUILTIN_FONT_DIR] + _system_font_dirs()
    if candidate:
        for d in search_dirs:
            p = d / candidate
            if p.is_file():
                return str(p)
    # Fallback: first discovered font.
    if fonts:
        f = fonts[0]
        for d in search_dirs:
            p = d / f["filename"]
            if p.is_file():
                return str(p)
    raise RuntimeError("找不到可用的中文字体：请把字体放进 backend/assets/fonts/ 或安装系统中文字体")