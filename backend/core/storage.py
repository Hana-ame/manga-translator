# -*- coding: utf-8 -*-
"""File-system storage helpers: global config + atomic JSON writes."""
from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict


DEFAULT_SETTINGS: Dict[str, Any] = {
    "provider": "mock",          # mock | openai
    "api_base": "https://api.openai.com/v1",
    "api_key": "",
    "model": "gpt-4o-mini",
    "temperature": 0.3,
    "timeout": 120,
}


def atomic_write_json(path: Path, data: Any) -> None:
    """Write JSON atomically (tmp file + os.replace) so a crash never corrupts a project."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def read_json(path: Path, default: Any = None) -> Any:
    path = Path(path)
    if not path.exists():
        return copy.deepcopy(default)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return copy.deepcopy(default)


class Store:
    def __init__(self, workspace: Path | str):
        self.workspace = Path(workspace).expanduser().resolve()
        self.projects_dir = self.workspace / "projects"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.workspace / "config.json"

    def load_settings(self) -> Dict[str, Any]:
        data = read_json(self.config_path, {})
        out = copy.deepcopy(DEFAULT_SETTINGS)
        if isinstance(data, dict):
            for k in DEFAULT_SETTINGS:
                if k in data:
                    out[k] = data[k]
        return out

    def save_settings(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        out = self.load_settings()
        for k in DEFAULT_SETTINGS:
            if k in patch and patch[k] is not None:
                out[k] = patch[k]
        atomic_write_json(self.config_path, out)
        return out