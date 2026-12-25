# -*- coding: utf-8 -*-
"""Project CRUD, page import and export endpoints."""
from __future__ import annotations

import io
import os
import re
import zipfile

from flask import Blueprint, jsonify, request, send_file

from ..core.project_service import now_iso
from ._utils import json_error, present_page, present_project, services

bp = Blueprint("projects", __name__, url_prefix="/api")


def _safe_name(name: str) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", name or "project", flags=re.UNICODE).strip("._")
    return s[:40] or "project"


@bp.get("/projects")
def list_projects():
    svc = services()
    return jsonify({"projects": svc.service.list_projects()})


@bp.post("/projects")
def create_project():
    svc = services()
    uploaded = None
    name = None
    local_dir = None
    if request.files:
        uploaded = request.files.getlist("files")
        name = request.form.get("name")
        local_dir = request.form.get("local_dir")
    else:
        data = request.get_json(silent=True) or {}
        name = data.get("name")
        local_dir = data.get("local_dir")
    try:
        project = svc.service.create_project(name, uploaded=uploaded, local_dir=local_dir)
    except ValueError as exc:
        return json_error(str(exc), 400)
    return jsonify(present_project(project)), 201


@bp.get("/projects/<pid>")
def get_project(pid: str):
    svc = services()
    try:
        project = svc.service.get_project(pid)
    except KeyError:
        return json_error("项目不存在", 404)
    return jsonify(present_project(project))


@bp.patch("/projects/<pid>")
def patch_project(pid: str):
    svc = services()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return json_error("请求体必须是 JSON 对象")
    try:
        project = svc.service.update_project(pid, data)
    except KeyError:
        return json_error("项目不存在", 404)
    return jsonify(present_project(project))


@bp.delete("/projects/<pid>")
def delete_project(pid: str):
    svc = services()
    try:
        svc.service.delete_project(pid)
    except KeyError:
        return json_error("项目不存在", 404)
    return jsonify({"ok": True})


@bp.post("/projects/<pid>/pages")
def add_pages(pid: str):
    svc = services()
    uploaded = None
    local_dir = None
    if request.files:
        uploaded = request.files.getlist("files")
        local_dir = request.form.get("local_dir")
    else:
        data = request.get_json(silent=True) or {}
        local_dir = data.get("local_dir")
    try:
        project = svc.service.add_pages(pid, uploaded=uploaded, local_dir=local_dir)
    except KeyError:
        return json_error("项目不存在", 404)
    except ValueError as exc:
        return json_error(str(exc), 400)
    return jsonify(present_project(project))


@bp.post("/projects/<pid>/export")
def export_project(pid: str):
    svc = services()
    renderer = svc.renderer
    data = request.get_json(silent=True) or {}
    fmt = str(data.get("format") or "zip_png")
    try:
        project = svc.service.get_project(pid)
    except KeyError:
        return json_error("项目不存在", 404)
    pages = project.get("pages") or []
    if not pages:
        return json_error("项目还没有页面")
    wanted = data.get("page_ids") or [p["id"] for p in pages]
    pages = [p for p in pages if p["id"] in set(wanted)]
    if not pages:
        return json_error("page_ids 无有效页面")

    if fmt == "single_png":
        page = pages[0]
        try:
            path = renderer.rendered_path(project, page, generate=True)
        except Exception as exc:
            return json_error(f"渲染失败: {exc}", 500)
        return send_file(str(path), mimetype="image/png", as_attachment=True, download_name=f"{_safe_name(project.get('name'))}_{page['index']:04d}.png")

    if fmt == "zip_png":
        buf = io.BytesIO()
        try:
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for page in pages:
                    path = renderer.rendered_path(project, page, generate=True)
                    zf.write(path, arcname=f"{int(page.get('index', 0)):04d}.png")
        except Exception as exc:
            return json_error(f"渲染失败: {exc}", 500)
        buf.seek(0)
        return send_file(buf, mimetype="application/zip", as_attachment=True, download_name=f"{_safe_name(project.get('name'))}_translated.zip")

    if fmt == "project_zip":
        buf = io.BytesIO()
        proj_dir = svc.service.project_dir(pid)
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            pj = proj_dir / "project.json"
            if pj.is_file():
                zf.write(pj, arcname="project.json")
            orig_dir = proj_dir / "originals"
            if orig_dir.is_dir():
                for fn in sorted(os.listdir(orig_dir)):
                    fp = orig_dir / fn
                    if fp.is_file():
                        zf.write(fp, arcname=f"originals/{fn}")
            zf.writestr(
                "README.txt",
                "这是 manga-workbench 工程包：project.json 保存页面/文本框/样式/术语表，originals/ 保存原图。\n"
                "解压后放到 workspace/projects/<任意id>/ 下即可被工作台读取（project.json 内的 id 需与目录名一致）。\n",
            )
        buf.seek(0)
        return send_file(buf, mimetype="application/zip", as_attachment=True, download_name=f"{_safe_name(project.get('name'))}_project.zip")

    return json_error("不支持的导出格式，可用: single_png, zip_png, project_zip")