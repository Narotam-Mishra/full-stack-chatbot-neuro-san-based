"""
Coded tool: keyword-style retrieval over data/faq.json for the FAQ chatbot.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Union

from neuro_san.interfaces.coded_tool import CodedTool

# Project root = parent of coded_tools/
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_FAQ_PATH = _PROJECT_ROOT / "data" / "faq.json"


def _tokenize(text: str) -> List[str]:
    return [t for t in re.split(r"[^\w]+", text.lower()) if len(t) > 1]


def _score_entry(query_tokens: set[str], question: str, answer: str, category: str) -> int:
    blob = f"{question} {answer} {category}".lower()
    score = 0
    for tok in query_tokens:
        if tok in blob:
            score += 2
        if tok in question.lower():
            score += 1
    return score


class FaqRetrieverTool(CodedTool):
    """Loads FAQ JSON and returns top matching entries as structured text."""

    def __init__(self) -> None:
        self._entries: List[Dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        path = _DEFAULT_FAQ_PATH
        if not path.is_file():
            return
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            self._entries = data

    async def async_invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> Union[Dict[str, Any], str]:
        query = str(args.get("query", "")).strip()
        if not query:
            return {"matches": "", "note": "empty_query"}

        query_tokens = set(_tokenize(query))
        if not query_tokens:
            return {"matches": "", "note": "no_tokens"}

        scored: List[tuple] = []
        for entry in self._entries:
            q = str(entry.get("question", ""))
            a = str(entry.get("answer", ""))
            cat = str(entry.get("category", ""))
            s = _score_entry(query_tokens, q, a, cat)
            if s > 0:
                scored.append((s, entry))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = [e for _, e in scored[:5]]

        if not top:
            # fall back: include first 3 entries as weak context
            top = self._entries[:3]
            header = "No strong keyword match. Related baseline entries:\n"
        else:
            header = "Retrieved FAQ entries (best match first):\n"

        lines: List[str] = [header]
        for e in top:
            lines.append(f"[{e.get('id', '')}] ({e.get('category', '')}) Q: {e.get('question', '')}")
            lines.append(f"A: {e.get('answer', '')}")
            lines.append("")

        text = "\n".join(lines).strip()
        return {"matches": text, "entry_ids": [e.get("id") for e in top]}
