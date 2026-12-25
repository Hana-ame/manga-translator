# -*- coding: utf-8 -*-
"""Engine interfaces and the default zero-dependency implementations."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class BaseEngine(ABC):
    id: str = "base"
    name: str = "Base"
    description: str = ""


class Detector(BaseEngine):
    @abstractmethod
    def detect(self, image_path: str, page: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Return a list of {bbox: {x,y,w,h}} in original-image pixels."""


class OCREngine(BaseEngine):
    @abstractmethod
    def recognize(self, image_path: str, block: Dict[str, Any]) -> str:
        """Return text for one crop/block."""


class Translator(BaseEngine):
    @abstractmethod
    def translate_batch(
        self,
        items: List[Dict[str, str]],
        glossary: Optional[Dict[str, str]] = None,
        context: str = "",
        settings: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, str]:
        """items: [{id, text}]. Returns {id: translated_text}."""


class Inpainter(BaseEngine):
    @abstractmethod
    def inpaint(self, image: Any, bbox: Dict[str, int], mode: str, color: str) -> Any:
        """Return a new PIL image with the text region erased."""