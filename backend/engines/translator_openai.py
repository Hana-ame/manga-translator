# -*- coding: utf-8 -*-
"""OpenAI-compatible chat-completions translator (works with OpenAI / DeepSeek / Gemini-compatible gateways / local servers)."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import requests

from .base import Translator


SYSTEM_PROMPT = (
    "你是专业的漫画翻译。请把用户给出的 JSON 数组里的每一条文本翻译成简体中文"
    "（如果项目目标语言不同则按目标语言），保持语气自然、贴合漫画对白，"
    "遵守术语表。只返回严格 JSON，格式为 "
    '{"translations":[{"id":"...","text":"..."}]}，不要 markdown 代码块、不要额外解释。'
)


def _extract_json(text: str) -> Any:
    s = (text or "").strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s)
    try:
        return json.loads(s)
    except Exception:
        pass
    start = s.find("{")
    end = s.rfind("}")
    if start >= 0 and end > start:
        return json.loads(s[start : end + 1])
    start = s.find("[")
    end = s.rfind("]")
    if start >= 0 and end > start:
        return json.loads(s[start : end + 1])
    raise ValueError("模型返回不是合法 JSON: " + s[:200])


class OpenAICompatibleTranslator(Translator):
    id = "openai"
    name = "OpenAI 兼容 LLM"
    description = "通过 requests 调用 OpenAI 兼容的 /chat/completions 接口，支持整页上下文与术语表"

    def translate_batch(
        self,
        items: List[Dict[str, str]],
        glossary: Optional[Dict[str, str]] = None,
        context: str = "",
        settings: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, str]:
        if not items:
            return {}
        settings = settings or {}
        api_base = str(settings.get("api_base") or "").strip().rstrip("/")
        model = str(settings.get("model") or "").strip()
        api_key = str(settings.get("api_key") or "").strip()
        if not api_base:
            raise RuntimeError("未配置翻译 API 地址（api_base）")
        if not model:
            raise RuntimeError("未配置翻译模型（model）")

        url = api_base if api_base.endswith("/chat/completions") else api_base + "/chat/completions"
        gloss_text = json.dumps(glossary or {}, ensure_ascii=False)
        user_prompt = (
            f"术语表：{gloss_text}\n"
            f"上一页上下文（可能为空）：{context or '无'}\n"
            f"待翻译文本：{json.dumps(items, ensure_ascii=False)}"
        )
        payload = {
            "model": model,
            "temperature": float(settings.get("temperature", 0.3) or 0.3),
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        timeout = float(settings.get("timeout", 120) or 120)

        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"翻译 API HTTP {resp.status_code}: {resp.text[:300]}")
        try:
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
        except Exception as exc:
            raise RuntimeError(f"翻译 API 响应格式异常: {resp.text[:300]}") from exc

        parsed = _extract_json(content)
        if isinstance(parsed, dict):
            entries = parsed.get("translations") or parsed.get("items") or []
        elif isinstance(parsed, list):
            entries = parsed
        else:
            entries = []
        out: Dict[str, str] = {}
        for entry in entries:
            if isinstance(entry, dict) and entry.get("id") is not None and entry.get("text") is not None:
                out[str(entry["id"])] = str(entry["text"]).strip()
        missing = [it["id"] for it in items if it["id"] not in out]
        if missing:
            raise RuntimeError(f"模型漏翻 {len(missing)} 条: {', '.join(missing[:8])}")
        return out