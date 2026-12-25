# -*- coding: utf-8 -*-
"""API helpers shared by the blueprints."""
from __future__ import annotations

import copy
from typing import Any, Dict

from flask import current_app, jsonify


def services():
    return current_app.extensions["manga"]


def json_error(message: str, status: int = 400):
    return jsonify({"error": message}), status


def present_page(project: Dict[str, Any], page: Dict[str, Any]) -> Dict[str, Any]:
    svc = services()
    out = copy.deepcopy(page)
    out["render_version"] = svc.renderer.render_version(project, page)
    return out


def present_project(project: Dict[str, Any]) -> Dict[str, Any]:
    svc = services()
    out = copy.deepcopy(project)
    for pg in out.get("pages") or []:
        pg["render_version"] = svc.renderer.render_version(project, pg)
    return out