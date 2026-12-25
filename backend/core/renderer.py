# -*- coding: utf-8 -*-
"""Page rendering: two-level cache (clean plate + rendered page)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image

from ..engines.registry import get_inpainter
from ..engines.typesetter_pillow import render_blocks_on_image
from .fonts import discover_fonts, resolve_font_path

RENDERER_VERSION = "v1"


class Renderer:
    def __init__(self, projects_dir: Path):
        self.projects_dir = Path(projects_dir)
        self.fonts = discover_fonts()

    def refresh_fonts(self) -> None:
        self.fonts = discover_fonts()

    def project_dir(self, project_id: str) -> Path:
        return self.projects_dir / project_id

    def original_path(self, project: Dict[str, Any], page: Dict[str, Any]) -> Path:
        return self.project_dir(project["id"]) / "originals" / page["stored_filename"]

    def _cache_dir(self, project_id: str) -> Path:
        d = self.project_dir(project_id) / "cache"
        d.mkdir(parents=True, exist_ok=True)
        return d

    @staticmethod
    def _original_fingerprint(orig_path: Path) -> str:
        try:
            st = orig_path.stat()
            return f"{orig_path.name}:{st.st_size}:{int(st.st_mtime)}"
        except OSError:
            return orig_path.name

    def clean_key(self, project: Dict[str, Any], page: Dict[str, Any]) -> str:
        items = []
        for b in page.get("blocks") or []:
            bbox = b.get("bbox") or {}
            items.append(
                {
                    "id": b.get("id"),
                    "order": b.get("order"),
                    "bbox": [bbox.get("x"), bbox.get("y"), bbox.get("w"), bbox.get("h")],
                    "erase_mode": b.get("erase_mode") or "auto_bg",
                    "erase_color": b.get("erase_color") or "#ffffff",
                    "has_text": bool(str(b.get("translated_text") or "").strip()),
                }
            )
        payload = json.dumps({"v": RENDERER_VERSION, "items": items}, ensure_ascii=False, sort_keys=True)
        orig_path = self.original_path(project, page)
        fp = self._original_fingerprint(orig_path)
        return hashlib.sha1((payload + "|" + fp).encode("utf-8")).hexdigest()[:16]

    def render_key(self, project: Dict[str, Any], page: Dict[str, Any]) -> str:
        ck = self.clean_key(project, page)
        blocks = []
        for b in page.get("blocks") or []:
            blocks.append(
                {
                    "id": b.get("id"),
                    "order": b.get("order"),
                    "translated_text": b.get("translated_text") or "",
                    "style": b.get("style") or {},
                }
            )
        payload = json.dumps(
            {
                "clean": ck,
                "blocks": blocks,
                "default_style": project.get("default_style") or {},
                "fonts": [f["id"] + ":" + f["filename"] for f in self.fonts],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]

    def render_version(self, project: Dict[str, Any], page: Dict[str, Any]) -> str:
        """Short opaque version for frontend cache-busting (changes whenever blocks/style change)."""
        payload = json.dumps(
            {"blocks": page.get("blocks") or [], "default_style": project.get("default_style") or {}},
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:10]

    def clean_path(self, project: Dict[str, Any], page: Dict[str, Any], generate: bool = True) -> Path:
        key = self.clean_key(project, page)
        out = self._cache_dir(project["id"]) / f"{page['id']}_clean_{key}.png"
        if out.exists() or not generate:
            return out
        orig = self.original_path(project, page)
        img = Image.open(orig).convert("RGB")
        inpainter = get_inpainter("pillow_edge_fill")
        w_img, h_img = img.size
        for b in sorted(page.get("blocks") or [], key=lambda x: x.get("order", 0)):
            if not str(b.get("translated_text") or "").strip():
                continue
            mode = str(b.get("erase_mode") or "auto_bg")
            if mode == "none":
                continue
            img = inpainter.inpaint(img, b.get("bbox") or {}, mode, str(b.get("erase_color") or "#ffffff"))
        img.save(out, "PNG", optimize=True)
        return out

    def rendered_path(self, project: Dict[str, Any], page: Dict[str, Any], generate: bool = True) -> Path:
        key = self.render_key(project, page)
        out = self._cache_dir(project["id"]) / f"{page['id']}_render_{key}.png"
        if out.exists() or not generate:
            return out
        clean = self.clean_path(project, page, generate=True)
        base = Image.open(clean).convert("RGB")
        clean_blocks: List[Dict[str, Any]] = []
        for b in page.get("blocks") or []:
            # Erase-only blocks may still draw text; blocks with erase_mode none are also drawn.
            clean_blocks.append(b)
        rendered = render_blocks_on_image(
            base,
            clean_blocks,
            project.get("default_style") or {},
            lambda fid: resolve_font_path(fid, self.fonts),
        )
        rendered.save(out, "PNG", optimize=True)
        return out

    def image_path(self, project: Dict[str, Any], page: Dict[str, Any], view: str) -> Path:
        if view == "clean":
            return self.clean_path(project, page, generate=True)
        if view == "rendered":
            return self.rendered_path(project, page, generate=True)
        return self.original_path(project, page)