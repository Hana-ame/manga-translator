# -*- coding: utf-8 -*-
"""Engine registry: exposes available engines and picks one by id (with safe fallbacks)."""
from __future__ import annotations

from typing import Any, Dict, List

from .detector_manual import ManualDetector
from .inpainter_pillow import PillowEdgeFillInpainter
from .ocr_manual import ManualOCR
from .translator_mock import MockTranslator
from .translator_openai import OpenAICompatibleTranslator

_DETECTORS = {e.id: e for e in [ManualDetector()]}
_OCRS = {e.id: e for e in [ManualOCR()]}
_TRANSLATORS = {e.id: e for e in [MockTranslator(), OpenAICompatibleTranslator()]}
_INPAINTERS = {e.id: e for e in [PillowEdgeFillInpainter()]}


def _describe(engines: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        {"id": e.id, "name": e.name, "description": getattr(e, "description", ""), "available": True}
        for e in engines.values()
    ]


def engine_info(settings: Dict[str, Any]) -> Dict[str, Any]:
    out = {
        "detector": _describe(_DETECTORS),
        "ocr": _describe(_OCRS),
        "translator": _describe(_TRANSLATORS),
        "inpainter": _describe(_INPAINTERS),
    }
    for t in out["translator"]:
        if t["id"] == "openai":
            t["available"] = bool(str(settings.get("api_base") or "").strip() and str(settings.get("model") or "").strip())
    return out


def get_detector(name: str):
    return _DETECTORS.get(name) or _DETECTORS["manual"]


def get_ocr(name: str):
    return _OCRS.get(name) or _OCRS["manual"]


def get_translator(name: str):
    return _TRANSLATORS.get(name) or _TRANSLATORS["mock"]


def get_inpainter(name: str):
    return _INPAINTERS.get(name) or _INPAINTERS["pillow_edge_fill"]