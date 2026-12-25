# -*- coding: utf-8 -*-
"""Manual OCR: the user types the source text (or skips it and types the translation)."""
from __future__ import annotations

from typing import Any, Dict

from .base import OCREngine


class ManualOCR(OCREngine):
    id = "manual"
    name = "手动录入"
    description = "缺 OCR 模型/API 时的降级方案：在右侧面板手动填原文"

    def recognize(self, image_path: str, block: Dict[str, Any]) -> str:
        return str(block.get("source_text", "") or "")