# -*- coding: utf-8 -*-
"""Background batch jobs: a single worker thread executes detect/ocr/translate page by page."""
from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List

from .pipeline import Pipeline
from .project_service import now_iso

VALID_STEPS = ("detect", "ocr", "translate")


class JobManager:
    def __init__(self, pipeline: Pipeline):
        self.pipeline = pipeline
        self.service = pipeline.service
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="manga-job")

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False)

    def _snapshot(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            return dict(self._jobs[job_id])

    def get_job(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            return dict(job)

    def list_jobs(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(j) for j in sorted(self._jobs.values(), key=lambda x: x.get("created_at") or "", reverse=True)]

    def submit_batch(self, project_id: str, page_ids: List[str], steps: List[str], settings: Dict[str, Any]) -> Dict[str, Any]:
        project = self.service.get_project(project_id)
        valid_pages = {p.get("id") for p in project.get("pages") or []}
        clean_steps = [s for s in VALID_STEPS if s in set(steps or [])]
        if not clean_steps:
            raise ValueError("steps 不能为空，可用值: detect, ocr, translate")
        if page_ids:
            clean_pages = [pid for pid in page_ids if pid in valid_pages]
        else:
            clean_pages = [p.get("id") for p in project.get("pages") or []]
        if not clean_pages:
            raise ValueError("没有可处理的页面")
        job_id = "job_" + uuid.uuid4().hex[:10]
        job = {
            "id": job_id,
            "project_id": project_id,
            "type": "batch",
            "steps": clean_steps,
            "page_ids": clean_pages,
            "total_pages": len(clean_pages),
            "done_pages": 0,
            "current_page": None,
            "status": "queued",
            "errors": [],
            "created_at": now_iso(),
            "updated_at": now_iso(),
        }
        with self._lock:
            self._jobs[job_id] = job
        self._executor.submit(self._run_batch, job_id, dict(settings or {}))
        return self._snapshot(job_id)

    def _update(self, job_id: str, **fields: Any) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.update(fields)
            job["updated_at"] = now_iso()

    def _run_batch(self, job_id: str, settings: Dict[str, Any]) -> None:
        snapshot = self._snapshot(job_id)
        project_id = snapshot["project_id"]
        steps = list(snapshot["steps"])
        page_ids = list(snapshot["page_ids"])
        self._update(job_id, status="running")
        for page_id in page_ids:
            self._update(job_id, current_page=page_id)
            try:
                for step in steps:
                    project = self.service.get_project(project_id)
                    page = self.service.get_page(project, page_id)
                    if step == "detect":
                        self.pipeline.run_detect(project, page)
                    elif step == "ocr":
                        self.pipeline.run_ocr(project, page)
                    elif step == "translate":
                        self.pipeline.run_translate(project, page, settings)
            except Exception as exc:
                with self._lock:
                    job = self._jobs[job_id]
                    job["errors"].append({"page_id": page_id, "message": str(exc)})
                    job["done_pages"] = job.get("done_pages", 0) + 1
                    job["updated_at"] = now_iso()
                continue
            with self._lock:
                job = self._jobs[job_id]
                job["done_pages"] = job.get("done_pages", 0) + 1
                job["updated_at"] = now_iso()
        final = self._snapshot(job_id)
        errors = final.get("errors") or []
        total = int(final.get("total_pages") or 0)
        if not errors:
            status = "done"
        elif len(errors) >= total:
            status = "failed"
        else:
            status = "partial"
        self._update(job_id, status=status, current_page=None)