# -*- coding: utf-8 -*-
"""Project / page CRUD, image import (files, ZIP/CBZ, local folder), block persistence."""
from __future__ import annotations

import io
import os
import re
import shutil
import threading
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

from .fonts import default_font_id, discover_fonts
from .storage import Store, atomic_write_json, read_json

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
ARCHIVE_EXTS = {".zip", ".cbz"}
FORMAT_EXT = {
    "JPEG": "jpg",
    "JPG": "jpg",
    "PNG": "png",
    "WEBP": "webp",
    "GIF": "gif",
    "BMP": "bmp",
    "TIFF": "tif",
    "MPO": "jpg",
}
BLOCK_STATUS = {"draft", "translated", "reviewed", "locked"}
ERASE_MODES = {"auto_bg", "fixed", "none"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def natural_key(text: str) -> List[Any]:
    parts = re.split(r"(\d+)", text or "")
    out: List[Any] = []
    for p in parts:
        if p.isdigit():
            out.append((0, int(p)))
        else:
            out.append((1, p.lower()))
    return out


def default_style(fonts: List[Dict[str, str]]) -> Dict[str, Any]:
    return {
        "writing_mode": "vertical",
        "font_family": default_font_id(fonts),
        "font_size": 24,
        "auto_fit": True,
        "color": "#111111",
        "stroke_color": "#FFFFFF",
        "stroke_width": 2,
        "line_spacing": 1.25,
        "letter_spacing": 0,
        "align": "center",
        "padding": 6,
    }


def decode_zip_name(info: zipfile.ZipInfo) -> str:
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    try:
        raw = name.encode("cp437")
    except Exception:
        return name
    for enc in ("utf-8", "gbk", "gb18030", "shift_jis", "cp932", "big5"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return name


def _is_hidden_rel(rel: str) -> bool:
    parts = Path(rel).parts
    if any(p.startswith(".") for p in parts):
        return True
    if "__MACOSX" in parts:
        return True
    if parts and parts[-1].startswith("._"):
        return True
    return False


class ProjectService:
    def __init__(self, store: Store):
        self.store = store
        self.projects_dir = store.projects_dir
        self.lock = threading.RLock()
        self.fonts = discover_fonts()

    # ------------------------------------------------------------------ paths
    def project_dir(self, pid: str) -> Path:
        return self.projects_dir / pid

    def project_json(self, pid: str) -> Path:
        return self.project_dir(pid) / "project.json"

    # ------------------------------------------------------------------ CRUD
    def list_projects(self) -> List[Dict[str, Any]]:
        with self.lock:
            out: List[Dict[str, Any]] = []
            if not self.projects_dir.exists():
                return out
            for d in sorted(self.projects_dir.iterdir(), key=lambda p: p.name):
                if not d.is_dir() or d.name.startswith("."):
                    continue
                pj = read_json(d / "project.json")
                if not isinstance(pj, dict) or "id" not in pj:
                    continue
                pages = pj.get("pages") or []
                blocks = [b for pg in pages for b in (pg.get("blocks") or [])]
                translated = sum(1 for b in blocks if str(b.get("translated_text") or "").strip())
                cover = None
                if pages:
                    cover = f"/api/projects/{pj['id']}/pages/{pages[0]['id']}/image?view=original"
                out.append(
                    {
                        "id": pj["id"],
                        "name": pj.get("name") or pj["id"],
                        "page_count": len(pages),
                        "block_count": len(blocks),
                        "translated_count": translated,
                        "created_at": pj.get("created_at"),
                        "updated_at": pj.get("updated_at"),
                        "cover_url": cover,
                    }
                )
            out.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
            return out

    def get_project(self, pid: str) -> Dict[str, Any]:
        path = self.project_json(pid)
        data = read_json(path)
        if not isinstance(data, dict) or "id" not in data:
            raise KeyError(pid)
        return data

    def save_project(self, project: Dict[str, Any]) -> None:
        project["updated_at"] = now_iso()
        atomic_write_json(self.project_json(project["id"]), project)

    def update_project(self, pid: str, patch: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            project = self.get_project(pid)
            for key in ("name", "source_lang", "target_lang", "reading_direction"):
                if key in patch and patch[key] is not None:
                    project[key] = str(patch[key])
            if "glossary" in patch and isinstance(patch["glossary"], dict):
                project["glossary"] = {str(k): str(v) for k, v in patch["glossary"].items() if str(k).strip()}
            if "default_style" in patch and isinstance(patch["default_style"], dict):
                merged = dict(project.get("default_style") or {})
                merged.update(patch["default_style"])
                project["default_style"] = merged
            if "engine_config" in patch and isinstance(patch["engine_config"], dict):
                merged = dict(project.get("engine_config") or {})
                merged.update(patch["engine_config"])
                project["engine_config"] = merged
            self.save_project(project)
            return project

    def delete_project(self, pid: str) -> None:
        with self.lock:
            d = self.project_dir(pid)
            if not (d / "project.json").is_file():
                raise KeyError(pid)
            # Windows keeps a file handle open for a few ms while a streamed image
            # response is being finalised; retry before giving up.
            last_exc: Optional[BaseException] = None
            for _ in range(25):
                try:
                    shutil.rmtree(d)
                    return
                except FileNotFoundError:
                    return
                except OSError as exc:
                    last_exc = exc
                    time.sleep(0.06)
            # Last resort: make the project disappear from the API immediately
            # (project.json gone), then move residue into a hidden trash folder.
            try:
                (d / "project.json").unlink()
            except OSError:
                pass
            trash = d.parent / f".trash_{d.name}_{uuid.uuid4().hex[:4]}"
            try:
                os.replace(d, trash)
                shutil.rmtree(trash, ignore_errors=True)
            except OSError:
                shutil.rmtree(d, ignore_errors=True)
            if (d / "project.json").exists():
                raise RuntimeError(f"删除项目失败：{last_exc}")

    # --------------------------------------------------------------- importing
    def _read_zip(self, data: bytes) -> List[Tuple[str, bytes]]:
        out: List[Tuple[str, bytes]] = []
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            entries = []
            for info in zf.infolist():
                if info.is_dir():
                    continue
                name = decode_zip_name(info)
                if _is_hidden_rel(name):
                    continue
                ext = os.path.splitext(name)[1].lower()
                if ext not in IMAGE_EXTS:
                    continue
                entries.append((natural_key(name), name, info))
            entries.sort(key=lambda x: x[0])
            for _, name, info in entries:
                out.append((os.path.basename(name), zf.read(info)))
        return out

    def _read_local_dir(self, local_dir: str) -> List[Tuple[str, bytes]]:
        root = Path(local_dir).expanduser()
        if not root.is_dir():
            raise ValueError(f"本地文件夹不存在: {local_dir}")
        entries: List[Tuple[str, str]] = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for fn in filenames:
                full = Path(dirpath) / fn
                rel = os.path.relpath(str(full), str(root))
                if _is_hidden_rel(rel):
                    continue
                if full.suffix.lower() not in IMAGE_EXTS:
                    continue
                entries.append((natural_key(rel), str(full)))
        entries.sort(key=lambda x: x[0])
        out = []
        for _, full in entries:
            try:
                out.append((os.path.basename(full), Path(full).read_bytes()))
            except OSError:
                continue
        return out

    def _collect_sources(
        self,
        uploaded: Optional[List[Any]] = None,
        local_dir: Optional[str] = None,
    ) -> List[Tuple[str, bytes]]:
        sources: List[Tuple[str, bytes]] = []
        direct_files: List[Tuple[str, bytes]] = []
        if uploaded:
            for fs in uploaded:
                name = os.path.basename(getattr(fs, "filename", "") or "")
                ext = os.path.splitext(name)[1].lower()
                if not name:
                    continue
                raw = fs.read()
                if not raw:
                    continue
                if ext in ARCHIVE_EXTS:
                    try:
                        sources.extend(self._read_zip(raw))
                    except zipfile.BadZipFile as exc:
                        raise ValueError(f"压缩包损坏: {name}") from exc
                elif ext in IMAGE_EXTS:
                    direct_files.append((name, raw))
        direct_files.sort(key=lambda x: natural_key(x[0]))
        sources.extend(direct_files)
        if local_dir and str(local_dir).strip():
            sources.extend(self._read_local_dir(str(local_dir).strip()))
        return sources

    def _append_pages(self, project: Dict[str, Any], sources: List[Tuple[str, bytes]]) -> int:
        originals_dir = self.project_dir(project["id"]) / "originals"
        originals_dir.mkdir(parents=True, exist_ok=True)
        pages = project.setdefault("pages", [])
        added = 0
        seq = len(pages)
        for orig_name, data in sources:
            try:
                img = Image.open(io.BytesIO(data))
                width, height = img.size
                fmt = (img.format or "").upper()
            except Exception:
                continue
            if width <= 0 or height <= 0:
                continue
            ext = FORMAT_EXT.get(fmt) or os.path.splitext(orig_name)[1].lstrip(".").lower() or "png"
            if ext == "jpeg":
                ext = "jpg"
            seq += 1
            stored = f"{seq:04d}.{ext}"
            (originals_dir / stored).write_bytes(data)
            pages.append(
                {
                    "id": f"p_{seq:04d}",
                    "index": seq,
                    "orig_filename": orig_name,
                    "stored_filename": stored,
                    "width": int(width),
                    "height": int(height),
                    "status": "new",
                    "blocks": [],
                    "created_at": now_iso(),
                }
            )
            added += 1
        return added

    def create_project(self, name: Optional[str], uploaded=None, local_dir: Optional[str] = None) -> Dict[str, Any]:
        with self.lock:
            sources = self._collect_sources(uploaded, local_dir)
            if not sources:
                raise ValueError("没有找到可导入的图片（支持 png/jpg/webp/bmp/gif/tif、zip/cbz 或本地文件夹）")
            stamp = datetime.now().strftime("%Y%m%d")
            while True:
                pid = f"proj_{stamp}_{uuid.uuid4().hex[:4]}"
                if not self.project_dir(pid).exists():
                    break
            project: Dict[str, Any] = {
                "id": pid,
                "name": (name or "").strip() or "未命名项目",
                "created_at": now_iso(),
                "updated_at": now_iso(),
                "source_lang": "ja",
                "target_lang": "zh-CN",
                "reading_direction": "rtl",
                "glossary": {},
                "engine_config": {
                    "detector": "manual",
                    "ocr": "manual",
                    "translator": "auto",
                    "inpainter": "pillow_edge_fill",
                },
                "default_style": default_style(self.fonts),
                "pages": [],
            }
            self.project_dir(pid).mkdir(parents=True, exist_ok=True)
            added = self._append_pages(project, sources)
            if added == 0:
                shutil.rmtree(self.project_dir(pid), ignore_errors=True)
                raise ValueError("没有找到可导入的图片（压缩包/文件夹里没有可用图片）")
            self.save_project(project)
            return project

    def add_pages(self, pid: str, uploaded=None, local_dir: Optional[str] = None) -> Dict[str, Any]:
        with self.lock:
            project = self.get_project(pid)
            sources = self._collect_sources(uploaded, local_dir)
            if not sources:
                raise ValueError("没有找到可追加的图片")
            added = self._append_pages(project, sources)
            if added == 0:
                raise ValueError("没有找到可追加的图片（格式不支持）")
            self.save_project(project)
            return project

    # ------------------------------------------------------------------- pages
    def get_page(self, project: Dict[str, Any], page_id: str) -> Dict[str, Any]:
        for pg in project.get("pages") or []:
            if pg.get("id") == page_id:
                return pg
        raise KeyError(page_id)

    def normalize_blocks(self, blocks: List[Dict[str, Any]], width: int, height: int) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        seen_ids = set()
        for idx, raw in enumerate(blocks or []):
            if not isinstance(raw, dict):
                continue
            bid = str(raw.get("id") or "").strip()
            if not bid or bid in seen_ids:
                bid = "b_" + uuid.uuid4().hex[:8]
            seen_ids.add(bid)
            bbox = raw.get("bbox") or {}
            try:
                x = float(bbox.get("x", 0))
                y = float(bbox.get("y", 0))
                w = float(bbox.get("w", 0))
                h = float(bbox.get("h", 0))
            except Exception:
                x = y = w = h = 0.0
            x = max(0.0, min(float(width), x))
            y = max(0.0, min(float(height), y))
            w = max(1.0, min(float(width) - x, w)) if width > x else 1.0
            h = max(1.0, min(float(height) - y, h)) if height > y else 1.0
            status = str(raw.get("status") or "draft")
            if status not in BLOCK_STATUS:
                status = "draft"
            erase_mode = str(raw.get("erase_mode") or "auto_bg")
            if erase_mode not in ERASE_MODES:
                erase_mode = "auto_bg"
            style = raw.get("style") if isinstance(raw.get("style"), dict) else {}
            out.append(
                {
                    "id": bid,
                    "order": idx + 1,
                    "bbox": {"x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1)},
                    "source_text": str(raw.get("source_text") or ""),
                    "translated_text": str(raw.get("translated_text") or ""),
                    "status": status,
                    "erase_mode": erase_mode,
                    "erase_color": str(raw.get("erase_color") or "#ffffff"),
                    "style": style,
                }
            )
        return out

    def save_blocks(self, pid: str, page_id: str, blocks: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        with self.lock:
            project = self.get_project(pid)
            page = self.get_page(project, page_id)
            page["blocks"] = self.normalize_blocks(blocks, int(page.get("width") or 0), int(page.get("height") or 0))
            has_translated = any(str(b.get("translated_text") or "").strip() for b in page["blocks"])
            page["status"] = "translated" if has_translated else ("draft" if page["blocks"] else "new")
            self.save_project(project)
            return project, page