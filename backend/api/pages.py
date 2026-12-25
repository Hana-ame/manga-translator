# -*- coding: utf-8 -*-
"""Page-level endpoints: blocks autosave, three-view images, single-step pipeline."""
from __future__ import annotations

import hashlib
from pathlib import Path

from flask import Blueprint, jsonify, request, send_file

from ..core.project_service import now_iso
from ._utils import json_error, present_page, present_project, services

bp = Blueprint("pages", __name__, url_prefix="/api")


def _load(pid: str, page_id: str):
    svc = services()
    project = svc.service.get_project(pid)
    page = svc.service.get_page(project, page_id)
    return svc, project, page


@bp.get("/projects/<pid>/pages/<page_id>")
def get_page(pid: str, page_id: str):
    try:
        svc, project, page = _load(pid, page_id)
    except KeyError:
        return json_error("项目或页面不存在", 404)
    return jsonify(present_page(project, page))


@bp.put("/projects/<pid>/pages/<page_id>/blocks")
def put_blocks(pid: str, page_id: str):
    svc = services()
    payload = request.get_json(silent=True)
    if isinstance(payload, list):
        blocks = payload
    elif isinstance(payload, dict) and isinstance(payload.get("blocks"), list):
        blocks = payload["blocks"]
    else:
        return json_error("请求体需为 blocks 数组或 {\"blocks\": [...]}")
    try:
        project, page = svc.service.save_blocks(pid, page_id, blocks)
    except KeyError:
        return json_error("项目或页面不存在", 404)
    return jsonify(
        {
            "project": present_project(project),
            "page": present_page(project, page),
            "saved_at": now_iso(),
            "page_status": page["status"],
            "render_version": svc.renderer.render_version(project, page),
        }
    )


@bp.get("/projects/<pid>/pages/<page_id>/image")
def page_image(pid: str, page_id: str):
    svc = services()
    view = str(request.args.get("view") or "original").lower()
    if view not in ("original", "clean", "rendered"):
        return json_error("view 只能是 original / clean / rendered")
    try:
        project = svc.service.get_project(pid)
        page = svc.service.get_page(project, page_id)
    except KeyError:
        return json_error("项目或页面不存在", 404)
    try:
        path: Path = svc.renderer.image_path(project, page, view)
    except Exception as exc:
        return json_error(f"渲染失败: {exc}", 500)
    if not path.is_file():
        return json_error("图片不存在", 404)
    st = path.stat()
    etag = hashlib.sha1(f"{path.name}:{st.st_mtime_ns}:{st.st_size}".encode("utf-8")).hexdigest()[:20]
    inm = request.headers.get("If-None-Match", "")
    if etag in inm:
        return "", 304, {"ETag": etag, "Cache-Control": "no-cache"}
    if view == "original":
        ext = path.suffix.lower()
        mimetype = {".png": "image/png", ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp", ".tif": "image/tiff", ".tiff": "image/tiff"}.get(ext, "image/jpeg")
    else:
        mimetype = "image/png"
    resp = send_file(str(path), mimetype=mimetype, conditional=True, etag=etag, max_age=0)
    resp.headers["Cache-Control"] = "no-cache"
    return resp


def _run_step(pid: str, page_id: str, step: str):
    svc = services()
    try:
        project = svc.service.get_project(pid)
        page = svc.service.get_page(project, page_id)
    except KeyError:
        return json_error("项目或页面不存在", 404)
    settings = svc.store.load_settings()
    try:
        if step == "detect":
            page = svc.pipeline.run_detect(project, page)
        elif step == "ocr":
            page = svc.pipeline.run_ocr(project, page)
        else:
            page = svc.pipeline.run_translate(project, page, settings)
    except RuntimeError as exc:
        return json_error(str(exc), 502)
    project = svc.service.get_project(pid)
    page = svc.service.get_page(project, page_id)
    return jsonify({"page": present_page(project, page), "render_version": svc.renderer.render_version(project, page), "page_status": page.get("status")})


@bp.post("/projects/<pid>/pages/<page_id>/detect")
def page_detect(pid: str, page_id: str):
    return _run_step(pid, page_id, "detect")


@bp.post("/projects/<pid>/pages/<page_id>/ocr")
def page_ocr(pid: str, page_id: str):
    return _run_step(pid, page_id, "ocr")


@bp.post("/projects/<pid>/pages/<page_id>/translate")
def page_translate(pid: str, page_id: str):
    return _run_step(pid, page_id, "translate")


@bp.post("/projects/<pid>/pages/<page_id>/translate-block")
def page_translate_block(pid: str, page_id: str):
    svc = services()
    data = request.get_json(silent=True) or {}
    block_id = str(data.get("block_id") or "").strip()
    if not block_id:
        return json_error("缺少 block_id")
    try:
        project = svc.service.get_project(pid)
        page = svc.service.get_page(project, page_id)
    except KeyError:
        return json_error("项目或页面不存在", 404)
    settings = svc.store.load_settings()
    try:
        page = svc.pipeline.run_translate_block(project, page, block_id, settings)
    except KeyError:
        return json_error("文本框不存在", 404)
    except RuntimeError as exc:
        return json_error(str(exc), 502)
    project = svc.service.get_project(pid)
    page = svc.service.get_page(project, page_id)
    return jsonify({"page": present_page(project, page), "render_version": svc.renderer.render_version(project, page), "page_status": page.get("status")})