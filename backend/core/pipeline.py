# -*- coding: utf-8 -*-
"""Page-level pipeline steps: detect -> ocr -> translate (engine-pluggable, safe fallbacks)."""
from __future__ import annotations

import threading
from typing import Any, Dict, List

from ..engines.registry import get_detector, get_ocr, get_translator
from .project_service import ProjectService, now_iso


class Pipeline:
    def __init__(self, service: ProjectService):
        self.service = service
        self.store = service.store
        self._translate_lock = threading.Lock()

    def _image_path(self, project: Dict[str, Any], page: Dict[str, Any]) -> str:
        return str(self.service.project_dir(project["id"]) / "originals" / page["stored_filename"])

    def _engine_config(self, project: Dict[str, Any]) -> Dict[str, Any]:
        return project.get("engine_config") or {}

    def _refresh_page_status(self, page: Dict[str, Any]) -> None:
        blocks = page.get("blocks") or []
        has_translated = any(str(b.get("translated_text") or "").strip() for b in blocks)
        if has_translated:
            page["status"] = "translated"
        elif blocks:
            page["status"] = "draft"
        else:
            page["status"] = "new"

    def _save_page(self, project: Dict[str, Any], page: Dict[str, Any]) -> None:
        self._refresh_page_status(page)
        page["updated_at"] = now_iso()
        # normalize through service so bbox/style invariants hold after engine mutations
        page["blocks"] = self.service.normalize_blocks(
            page.get("blocks") or [], int(page.get("width") or 0), int(page.get("height") or 0)
        )
        self.service.save_project(project)

    # ------------------------------------------------------------------ steps
    def run_detect(self, project: Dict[str, Any], page: Dict[str, Any]) -> Dict[str, Any]:
        engine = get_detector(str(self._engine_config(project).get("detector") or "manual"))
        found = engine.detect(self._image_path(project, page), page) or []
        blocks = list(page.get("blocks") or [])
        existing = {tuple(int(round(float(v))) for v in (b["bbox"]["x"], b["bbox"]["y"], b["bbox"]["w"], b["bbox"]["h"])) for b in blocks}
        added = 0
        for det in found:
            bbox = det.get("bbox") if isinstance(det, dict) else None
            if not isinstance(bbox, dict):
                continue
            key = tuple(int(round(float(bbox.get(k, 0)))) for k in ("x", "y", "w", "h"))
            if key in existing or key[2] <= 0 or key[3] <= 0:
                continue
            existing.add(key)
            blocks.append(
                {
                    "id": "b_new",
                    "bbox": bbox,
                    "source_text": "",
                    "translated_text": "",
                    "status": "draft",
                    "erase_mode": "auto_bg",
                    "erase_color": "#ffffff",
                    "style": {},
                }
            )
            added += 1
        if added:
            page["blocks"] = blocks
            self._save_page(project, page)
        return page

    def run_ocr(self, project: Dict[str, Any], page: Dict[str, Any]) -> Dict[str, Any]:
        engine = get_ocr(str(self._engine_config(project).get("ocr") or "manual"))
        image_path = self._image_path(project, page)
        changed = False
        for block in page.get("blocks") or []:
            try:
                text = engine.recognize(image_path, block)
            except Exception as exc:  # keep going: per-block OCR failure is non-fatal
                raise RuntimeError(f"OCR 失败（{block.get('id')}）: {exc}") from exc
            text = str(text or "").strip()
            if text and text != str(block.get("source_text") or "").strip():
                block["source_text"] = text
                changed = True
        if changed:
            self._save_page(project, page)
        return page

    def _context_text(self, project: Dict[str, Any], page: Dict[str, Any]) -> str:
        parts = [
            f"目标语言={project.get('target_lang') or 'zh-CN'}",
            f"阅读顺序={project.get('reading_direction') or 'rtl'}",
            f"本项目名={project.get('name') or ''}",
        ]
        pages = project.get("pages") or []
        try:
            idx = next(i for i, p in enumerate(pages) if p.get("id") == page.get("id"))
        except StopIteration:
            idx = 0
        if idx > 0:
            prev = pages[idx - 1]
            lines: List[str] = []
            for b in sorted(prev.get("blocks") or [], key=lambda x: x.get("order", 0)):
                t = str(b.get("translated_text") or "").strip()
                if t:
                    lines.append(t)
            if lines:
                parts.append("上一页最后译文：" + " / ".join(lines[-2:]))
        return "；".join(parts)

    @staticmethod
    def _pick_translator(project: Dict[str, Any], settings: Dict[str, Any]) -> str:
        name = str((project.get("engine_config") or {}).get("translator") or "auto").strip()
        if name == "auto":
            api_ready = bool(str(settings.get("api_base") or "").strip() and str(settings.get("model") or "").strip())
            if str(settings.get("provider") or "mock") == "openai" and api_ready:
                return "openai"
            return "mock"
        return name

    def run_translate(self, project: Dict[str, Any], page: Dict[str, Any], settings: Dict[str, Any]) -> Dict[str, Any]:
        blocks = sorted(page.get("blocks") or [], key=lambda b: b.get("order", 0))
        items: List[Dict[str, str]] = []
        for b in blocks:
            if str(b.get("status") or "") == "locked":
                continue
            src = str(b.get("source_text") or "").strip()
            if src:
                items.append({"id": b["id"], "text": src})
        if not items:
            return page

        name = self._pick_translator(project, settings)
        translator = get_translator(name)
        glossary = project.get("glossary") or {}
        context = self._context_text(project, page)
        with self._translate_lock:
            try:
                result = translator.translate_batch(items, glossary, context, settings) or {}
            except Exception as exc:
                raise RuntimeError(f"翻译失败（引擎 {name}）: {exc}") from exc
        if not isinstance(result, dict):
            raise RuntimeError(f"翻译引擎 {name} 返回结果格式异常")

        by_id = {b["id"]: b for b in blocks}
        changed = 0
        missing: List[str] = []
        for it in items:
            val = str(result.get(it["id"]) or "").strip()
            if not val:
                missing.append(it["id"])
                continue
            b = by_id[it["id"]]
            if b.get("translated_text") != val:
                b["translated_text"] = val
                changed += 1
            if b.get("status") == "draft":
                b["status"] = "translated"
        if missing and len(missing) == len(items):
            raise RuntimeError(f"翻译引擎 {name} 没有返回任何译文")
        if changed:
            page["blocks"] = blocks
            self._save_page(project, page)
        return page

    def run_translate_block(self, project: Dict[str, Any], page: Dict[str, Any], block_id: str, settings: Dict[str, Any]) -> Dict[str, Any]:
        """Translate exactly one block (used by the per-block '翻译此条' button)."""
        blocks = sorted(page.get("blocks") or [], key=lambda b: b.get("order", 0))
        target = next((b for b in blocks if b.get("id") == block_id), None)
        if target is None:
            raise KeyError(block_id)
        if str(target.get("status") or "") == "locked":
            raise RuntimeError("该文本框已锁定，先解锁再翻译")
        src = str(target.get("source_text") or "").strip()
        if not src:
            raise RuntimeError("该文本框没有原文，请先填写原文")
        name = self._pick_translator(project, settings)
        translator = get_translator(name)
        context = self._context_text(project, page)
        with self._translate_lock:
            try:
                result = translator.translate_batch([{"id": block_id, "text": src}], project.get("glossary") or {}, context, settings) or {}
            except Exception as exc:
                raise RuntimeError(f"翻译失败（引擎 {name}）: {exc}") from exc
        val = str((result or {}).get(block_id) or "").strip()
        if not val:
            raise RuntimeError(f"翻译引擎 {name} 没有返回译文")
        target["translated_text"] = val
        if target.get("status") == "draft":
            target["status"] = "translated"
        page["blocks"] = blocks
        self._save_page(project, page)
        return page