# -*- coding: utf-8 -*-
"""Batch job endpoints."""
from __future__ import annotations

from flask import Blueprint, jsonify, request

from ._utils import json_error, services

bp = Blueprint("jobs", __name__, url_prefix="/api")


@bp.post("/projects/<pid>/jobs/batch")
def submit_batch(pid: str):
    svc = services()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return json_error("请求体必须是 JSON 对象")
    page_ids = data.get("page_ids") or []
    steps = data.get("steps") or []
    if not isinstance(page_ids, list) or not isinstance(steps, list):
        return json_error("page_ids 和 steps 必须是数组")
    settings = svc.store.load_settings()
    try:
        job = svc.jobs.submit_batch(pid, [str(x) for x in page_ids], [str(x) for x in steps], settings)
    except KeyError:
        return json_error("项目不存在", 404)
    except ValueError as exc:
        return json_error(str(exc), 400)
    return jsonify(job), 202


@bp.get("/jobs/<job_id>")
def get_job(job_id: str):
    svc = services()
    try:
        job = svc.jobs.get_job(job_id)
    except KeyError:
        return json_error("任务不存在", 404)
    return jsonify(job)


@bp.get("/jobs")
def list_jobs():
    svc = services()
    return jsonify({"jobs": svc.jobs.list_jobs()})