# -*- coding: utf-8 -*-
"""Mock translator: no API key needed, keeps the whole pipeline testable offline."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .base import Translator


# A tiny built-in dictionary for the generated sample manga; everything else gets a
# deterministic placeholder so layout / export can still be exercised end to end.
_BUILTIN = {
    "おはようございます": "早上好",
    "本当ですか！？": "真的吗！？",
    "今日はいい天気ですね。": "今天天气真好啊。",
    "ありがとう": "谢谢",
    "何をしているの？": "你在做什么？",
    "これは私の秘密です。": "这是我的秘密。",
    "すごい！": "好厉害！",
    "先輩、待ってください！": "前辈，请等一下！",
    "大丈夫ですか？": "你没事吧？",
    "一緒に帰りましょう。": "一起回家吧。",
}


class MockTranslator(Translator):
    id = "mock"
    name = "Mock 占位翻译"
    description = "不调用任何 API：内置样例词典，其余返回「【译】原文」占位"

    def translate_batch(
        self,
        items: List[Dict[str, str]],
        glossary: Optional[Dict[str, str]] = None,
        context: str = "",
        settings: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for item in items:
            text = (item.get("text") or "").strip()
            out[item["id"]] = _BUILTIN.get(text, "【译】" + text)
        return out