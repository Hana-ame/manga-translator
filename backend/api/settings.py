# -*- coding: utf-8 -*-
"""Settings, fonts and health endpoints."""
from __future__ import annotations

import flask
from flask import Blueprint, jsonify, request

from .. import __version__
from ..core.fonts import default_font_id, discover_fonts
from ..engines.registry import engine_info
from ._utils import json_error, services

bp = Blueprint("settings", __name__, url_prefix="/api")


@bp.get("/health")
def health():
    svc = services()
    settings = svc.store.load_settings()
    projects = [p for p in svc.service.projects_dir.iterdir() if (p / "project.json").is_file()] if svc.service.projects_dir.exists() else []
    return jsonify(
        {
            "ok": True,
            "version": __version__,
            "workspace": str(svc.store.workspace),
            "engines": engine_info(settings),
            "fonts_count": len(svc.renderer.fonts),
            "projects_count": len(projects),
        }
    )


@bp.get("/settings")
def get_settings():
    svc = services()
    st = svc.store.load_settings()
    st["api_key_set"] = bool(str(st.get("api_key") or "").strip())
    return jsonify(st)


@bp.put("/settings")
def put_settings():
    svc = services()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return json_error("请求体必须是 JSON 对象")
    patch = {}
    for key in ("provider", "api_base", "api_key", "model", "temperature", "timeout"):
        if key in data and data[key] is not None:
            patch[key] = data[key]
    if "provider" in patch and patch["provider"] not in ("mock", "openai"):
        return json_error("provider 只能是 mock 或 openai")
    try:
        if "temperature" in patch:
            patch["temperature"] = float(patch["temperature"])
        if "timeout" in patch:
            patch["timeout"] = float(patch["timeout"])
    except Exception:
        return json_error("temperature/timeout 必须是数字")
    st = svc.store.save_settings(patch)
    st["api_key_set"] = bool(str(st.get("api_key") or "").strip())
    return jsonify(st)


@bp.get("/fonts")
def fonts():
    svc = services()
    fonts_list = discover_fonts()
    svc.renderer.refresh_fonts()
    return jsonify({"fonts": fonts_list, "default_font": default_font_id(fonts_list)})