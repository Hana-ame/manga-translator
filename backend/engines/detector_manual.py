# -*- coding: utf-8 -*-
"""Manual detector: the user draws rectangles on the canvas, nothing is automatic."""
from __future__ import annotations

from typing import Any, Dict, List

from .base import Detector


class ManualDetector(Detector):
    id = "manual"
    name = "手动框选"
    description = "缺检测模型时的降级方案：在画布上用拉框工具手动创建文本框"

    def detect(self, image_path: str, page: Dict[str, Any]) -> List[Dict[str, Any]]:
        return []