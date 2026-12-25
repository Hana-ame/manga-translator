# -*- coding: utf-8 -*-
"""manga-workbench Flask entry point.

Usage:
    python app.py                 # http://127.0.0.1:8766
    MANGA_PORT=9000 python app.py
    MANGA_WORKSPACE=/path/to/ws python app.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend import __version__  # noqa: E402
from backend.api import jobs as jobs_api, pages as pages_api, projects as projects_api, settings as settings_api  # noqa: E402
from backend.core.jobs import JobManager  # noqa: E402
from backend.core.pipeline import Pipeline  # noqa: E402
from backend.core.project_service import ProjectService  # noqa: E402
from backend.core.renderer import Renderer  # noqa: E402
from backend.core.storage import Store  # noqa: E402

STATIC_DIR = BASE_DIR / "backend" / "static"
DEFAULT_WORKSPACE = BASE_DIR / "workspace"


def create_app(workspace: str | Path | None = None) -> Flask:
    ws = workspace or os.environ.get("MANGA_WORKSPACE") or DEFAULT_WORKSPACE
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024  # 1 GiB per upload
    app.config["JSON_AS_ASCII"] = False
    try:
        app.json.ensure_ascii = False
    except Exception:
        pass

    store = Store(ws)
    service = ProjectService(store)
    renderer = Renderer(store.projects_dir)
    pipeline = Pipeline(service)
    jobs = JobManager(pipeline)
    app.extensions["manga"] = SimpleNamespace(
        store=store, service=service, renderer=renderer, pipeline=pipeline, jobs=jobs
    )

    app.register_blueprint(settings_api.bp)
    app.register_blueprint(projects_api.bp)
    app.register_blueprint(pages_api.bp)
    app.register_blueprint(jobs_api.bp)

    @app.errorhandler(413)
    def too_large(_err):
        return jsonify({"error": "上传内容过大（上限 1GB）"}), 413

    @app.errorhandler(404)
    def not_found(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "接口不存在"}), 404
        return err

    @app.errorhandler(405)
    def method_not_allowed(_err):
        return jsonify({"error": "请求方法不允许"}), 405

    @app.route("/", defaults={"filename": "index.html"})
    @app.route("/<path:filename>")
    def frontend(filename: str):
        if filename.startswith("api/") or filename == "api":
            return jsonify({"error": "接口不存在"}), 404
        target = (STATIC_DIR / filename).resolve()
        try:
            target.relative_to(STATIC_DIR.resolve())
        except ValueError:
            return jsonify({"error": "forbidden"}), 403
        if target.is_file():
            return send_from_directory(str(STATIC_DIR), filename)
        index = STATIC_DIR / "index.html"
        if index.is_file():
            return send_from_directory(str(STATIC_DIR), "index.html")
        return (
            "manga-workbench 后端已启动，但前端还没有构建。\n"
            "请先在 frontend/ 执行 npm install && npm run build，然后重启 python app.py。\n",
            200,
            {"Content-Type": "text/plain; charset=utf-8"},
        )

    return app


def main() -> None:
    host = os.environ.get("MANGA_HOST", "127.0.0.1")
    port = int(os.environ.get("MANGA_PORT", "8766"))
    app = create_app()
    svc = app.extensions["manga"]
    print(f"manga-workbench v{__version__}")
    print(f"  workspace : {svc.store.workspace}")
    print(f"  fonts     : {len(svc.renderer.fonts)}")
    print(f"  url       : http://{host}:{port}")
    app.run(host=host, port=port, threaded=True, use_reloader=False, debug=False)


if __name__ == "__main__":
    main()