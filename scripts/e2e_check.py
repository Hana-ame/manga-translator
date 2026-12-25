# -*- coding: utf-8 -*-
"""End-to-end acceptance check driven through Flask's test client (no external deps).

Usage:
    python scripts/e2e_check.py [--require-static]

Covers: health/fonts, ZIP/CBZ import, block save, mock translation, manual locked
protection, clean/rendered image views, project settings patch, local-folder page
append, batch job, three export formats, and restart persistence.
"""
from __future__ import annotations

import gc
import io
import json
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402


def check(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError("FAILED: " + msg)
    print("[PASS] " + msg)


def ensure_sample() -> Path:
    cbz = ROOT / "samples" / "sample_manga" / "sample.cbz"
    if not cbz.is_file():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "gen_sample_manga.py")], check=True)
    return cbz


def main() -> int:
    require_static = "--require-static" in sys.argv
    ws = tempfile.mkdtemp(prefix="manga_e2e_")
    app = create_app(ws)
    c = app.test_client()

    # 1. health, fonts
    r = c.get("/api/health")
    check(r.status_code == 200 and r.json["ok"] is True, "GET /api/health -> 200 ok")
    check(r.json["fonts_count"] > 0, f"discovered CJK fonts: {r.json['fonts_count']}")
    r = c.get("/api/fonts")
    check(r.status_code == 200 and len(r.json["fonts"]) > 0 and r.json["default_font"], "GET /api/fonts -> non-empty")
    r = c.get("/api/settings")
    check(r.status_code == 200 and r.json["provider"] in ("mock", "openai"), "GET /api/settings -> mock by default")
    r = c.put("/api/settings", json={"provider": "mock", "api_key": "", "api_base": "", "model": ""})
    check(r.status_code == 200 and r.json["provider"] == "mock", "PUT /api/settings -> cleared key still mock")

    static_index = ROOT / "backend" / "static" / "index.html"
    if require_static or static_index.is_file():
        r = c.get("/")
        check(r.status_code == 200 and b'<div id="root">' in r.data, "GET / serves built frontend index.html")
        check(static_index.is_file(), "backend/static/index.html exists")

    # 2. create project from CBZ
    cbz = ensure_sample()
    r = c.post(
        "/api/projects",
        data={"name": "测试样本", "files": (io.BytesIO(cbz.read_bytes()), "sample.cbz")},
        content_type="multipart/form-data",
    )
    check(r.status_code == 201, "POST /api/projects (cbz upload) -> 201")
    project = r.json
    pid = project["id"]
    pages = project["pages"]
    check(len(pages) == 3 and pages[0]["width"] == 900 and pages[0]["height"] == 1300, "CBZ unpacked into 3 pages, 900x1300")
    check(all("render_version" in p for p in pages), "project response includes render_version for pages")
    p1 = pages[0]

    # 3. save blocks + mock translate
    blocks = [
        {"bbox": {"x": 475, "y": 75, "w": 370, "h": 210}, "source_text": "おはようございます"},
        {"bbox": {"x": 65, "y": 375, "w": 430, "h": 280}, "source_text": "今日はいい天気ですね。"},
    ]
    r = c.put(f"/api/projects/{pid}/pages/{p1['id']}/blocks", json={"blocks": blocks})
    check(r.status_code == 200 and len(r.json["page"]["blocks"]) == 2, "PUT blocks -> 2 blocks persisted")
    check(r.json["page_status"] == "draft", "page status becomes draft before translation")
    check(r.json["page"]["blocks"][0]["order"] == 1, "block order assigned")

    r = c.post(f"/api/projects/{pid}/pages/{p1['id']}/translate")
    check(r.status_code == 200, "POST page translate -> 200")
    texts = [b["translated_text"] for b in r.json["page"]["blocks"]]
    check(texts == ["早上好", "今天天气真好啊。"], f"mock translation dictionary applied: {texts}")
    check(all(b["status"] == "translated" for b in r.json["page"]["blocks"]), "block status updated to translated")

    # 4. image views
    orig_bytes = c.get(f"/api/projects/{pid}/pages/{p1['id']}/image?view=original").data
    clean_bytes = c.get(f"/api/projects/{pid}/pages/{p1['id']}/image?view=clean").data
    rend = c.get(f"/api/projects/{pid}/pages/{p1['id']}/image?view=rendered")
    check(rend.status_code == 200 and rend.content_type == "image/png", "rendered view returns PNG")
    img = Image.open(io.BytesIO(rend.data))
    check(img.size == (900, 1300), "rendered image size matches original")
    check(clean_bytes != orig_bytes and rend.data != orig_bytes, "clean and rendered images differ from original")
    etag = rend.headers.get("ETag")
    r2 = c.get(f"/api/projects/{pid}/pages/{p1['id']}/image?view=rendered", headers={"If-None-Match": etag})
    check(r2.status_code == 304, "image ETag conditional request -> 304")

    # 5. locked protection + single-block translation
    fresh = c.get(f"/api/projects/{pid}").json
    bl = fresh["pages"][0]["blocks"]
    bl[1]["status"] = "locked"
    bl[1]["translated_text"] = "手动锁定译文"
    bl.append({"bbox": {"x": 505, "y": 865, "w": 330, "h": 250}, "source_text": "ありがとう"})
    r = c.put(f"/api/projects/{pid}/pages/{p1['id']}/blocks", json={"blocks": bl})
    check(r.status_code == 200, "PUT blocks with locked block + new block -> 200")
    r = c.post(f"/api/projects/{pid}/pages/{p1['id']}/translate")
    t2 = [b["translated_text"] for b in r.json["page"]["blocks"]]
    check(t2 == ["早上好", "手动锁定译文", "谢谢"], f"batch translate skips locked block, translates new one: {t2}")

    # single-block translate endpoint
    secret = {
        "bbox": {"x": 70, "y": 870, "w": 300, "h": 200},
        "source_text": "すごい！",
        "translated_text": "",
    }
    r = c.put(f"/api/projects/{pid}/pages/{p1['id']}/blocks", json={"blocks": [*r.json["page"]["blocks"], secret]})
    new_id = r.json["page"]["blocks"][-1]["id"]
    r = c.post(f"/api/projects/{pid}/pages/{p1['id']}/translate-block", json={"block_id": new_id})
    check(r.status_code == 200, "POST translate-block -> 200")
    last = [b for b in r.json["page"]["blocks"] if b["id"] == new_id][0]
    check(last["translated_text"] == "好厉害！" and last["status"] == "translated", "single block translated via translate-block")

    # 6. project patch: glossary + default_style + engine_config
    r = c.patch(
        f"/api/projects/{pid}",
        json={
            "glossary": {"先輩": "前辈"},
            "default_style": {"font_size": 20, "writing_mode": "horizontal", "auto_fit": True},
            "engine_config": {"translator": "auto"},
        },
    )
    check(r.status_code == 200, "PATCH project glossary/default_style/engine_config -> 200")
    check(r.json["glossary"].get("先輩") == "前辈", "glossary persisted")
    check(r.json["default_style"]["writing_mode"] == "horizontal" and r.json["default_style"]["font_size"] == 20, "default_style merged")
    r = c.get(f"/api/projects/{pid}/pages/{p1['id']}/image?view=rendered")
    check(r.status_code == 200 and Image.open(io.BytesIO(r.data)).size == (900, 1300), "rendered image re-renders with horizontal style")

    # 7. append pages from a server-local folder
    local_dir = Path(tempfile.mkdtemp(prefix="manga_localdir_"))
    Image.new("RGB", (600, 800), (240, 240, 240)).save(local_dir / "extra_10.png")
    r = c.post(f"/api/projects/{pid}/pages", json={"local_dir": str(local_dir)})
    check(r.status_code == 200 and len(r.json["pages"]) == 4, "POST project pages (local_dir) appends 1 page")
    pages = r.json["pages"]
    p2 = pages[1]
    extra_page = pages[3]

    # 8. batch job: locks respected, all pages, progress & errors
    r = c.put(
        f"/api/projects/{pid}/pages/{p2['id']}/blocks",
        json={"blocks": [{"bbox": {"x": 505, "y": 85, "w": 340, "h": 200}, "source_text": "本当ですか！？"}]},
    )
    check(r.status_code == 200, "save blocks on page 2")
    r = c.post(
        f"/api/projects/{pid}/jobs/batch",
        json={"page_ids": [p["id"] for p in pages], "steps": ["ocr", "translate"]},
    )
    check(r.status_code == 202 and r.json["total_pages"] == 4, "POST jobs/batch -> 202, 4 pages")
    jid = r.json["id"]
    job = r.json
    for _ in range(100):
        job = c.get(f"/api/jobs/{jid}").json
        if job["status"] not in ("queued", "running"):
            break
        time.sleep(0.05)
    check(job["status"] == "done" and job["done_pages"] == 4 and not job["errors"], f"batch job finishes done: {job['status']}")
    after = c.get(f"/api/projects/{pid}").json
    check(after["pages"][0]["blocks"][1]["translated_text"] == "手动锁定译文", "locked block untouched by batch job")
    check(after["pages"][0]["blocks"][-1]["translated_text"] == "好厉害！", "unlocked block retained")
    check(after["pages"][1]["blocks"][0]["translated_text"] == "真的吗！？", "page 2 translated by batch job")
    check(after["pages"][3]["id"] == extra_page["id"] and len(after["pages"][3]["blocks"]) == 0, "appended page present with no blocks")
    jobs = c.get("/api/jobs").json["jobs"]
    check(any(j["id"] == jid for j in jobs), "GET /api/jobs lists the job")

    # 9. exports
    r = c.post(f"/api/projects/{pid}/export", json={"format": "single_png", "page_ids": [p1["id"]]})
    check(r.status_code == 200 and r.data[:8] == b"\x89PNG\r\n\x1a\n", "export single_png -> PNG bytes")
    r = c.post(f"/api/projects/{pid}/export", json={"format": "zip_png", "page_ids": [p1["id"], p2["id"]]})
    check(r.status_code == 200, "export zip_png -> 200")
    names = zipfile.ZipFile(io.BytesIO(r.data)).namelist()
    check(names == ["0001.png", "0002.png"], f"zip_png page naming: {names}")
    r = c.post(f"/api/projects/{pid}/export", json={"format": "project_zip"})
    check(r.status_code == 200, "export project_zip -> 200")
    zf = zipfile.ZipFile(io.BytesIO(r.data))
    zn = zf.namelist()
    check("project.json" in zn and "originals/0001.png" in zn and "README.txt" in zn and not any("cache" in n for n in zn), "project_zip contains project.json, originals, README (no cache)")

    # 10. list summary
    r = c.get("/api/projects")
    summ = [p for p in r.json["projects"] if p["id"] == pid]
    check(len(summ) == 1 and summ[0]["page_count"] == 4 and summ[0]["translated_count"] >= 3 and summ[0]["cover_url"], "GET /api/projects summary counts & cover")

    # 11. restart persistence
    app2 = create_app(ws)
    c2 = app2.test_client()
    persisted = c2.get(f"/api/projects/{pid}").json
    check(persisted["name"] == "测试样本" and len(persisted["pages"]) == 4, "project persists across app restart")
    check(persisted["pages"][0]["blocks"][1]["status"] == "locked", "locked status persists across app restart")
    check(persisted["pages"][1]["blocks"][0]["translated_text"] == "真的吗！？", "translations persist across app restart")
    check(persisted["glossary"].get("先輩") == "前辈", "glossary persists across app restart")

    # 12. delete project (release streamed image responses first; Windows keeps handles briefly)
    gc.collect()
    r = c.delete(f"/api/projects/{pid}")
    check(r.status_code == 200 and c.get(f"/api/projects/{pid}").status_code == 404, "DELETE project removes it")

    print("\nALL E2E CHECKS PASSED")
    print("workspace:", ws)
    return 0


if __name__ == "__main__":
    sys.exit(main())