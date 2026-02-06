"""JSON 容错：去代码块 + json-repair 修复"""

from __future__ import annotations

import json
import re

from json_repair import repair_json

_CODE_BLOCK_START = re.compile(r"^```(?:json)?\s*", re.IGNORECASE)
_CODE_BLOCK_END = re.compile(r"```\s*$", re.MULTILINE)


def _strip_markdown_code_blocks(text: str) -> str:
    """移除 Markdown 代码块标记"""
    text = _CODE_BLOCK_START.sub("", text)
    text = _CODE_BLOCK_END.sub("", text)
    return text.strip()


def _try_parse_json(text: str) -> dict | None:
    """尝试解析 JSON，失败返回 None"""
    try:
        result = json.loads(text)
        if isinstance(result, dict):
            return result
    except json.JSONDecodeError:
        pass
    return None


def _handle_repair_result(result: object) -> dict:
    """处理 json-repair 的返回值"""
    if isinstance(result, dict):
        return result

    if isinstance(result, str):
        parsed = _try_parse_json(result)
        if parsed is not None:
            return parsed
        raise ValueError(f"repair_json returned string: {result[:100]}...")

    if isinstance(result, list) and len(result) > 0 and isinstance(result[0], dict):
        return result[0]

    raise ValueError(f"Expected dict after repair, got {type(result).__name__}")


def parse_llm_json(text: str) -> dict:
    """解析 LLM 输出为 JSON，支持容错处理"""
    text = text.strip()

    # 尝试直接解析
    parsed = _try_parse_json(text)
    if parsed is not None:
        return parsed

    # 移除 Markdown 代码块标记后重试
    cleaned = _strip_markdown_code_blocks(text)
    parsed = _try_parse_json(cleaned)
    if parsed is not None:
        return parsed

    # 使用 json-repair 修复
    repaired = repair_json(cleaned, return_objects=True)
    return _handle_repair_result(repaired)
