"""LLM 客户端封装（OpenAI 兼容 API）

支持多提供商：
- Vertex AI Express (推荐): Gemini 3 Flash (最快)
- OpenRouter: Gemini 3 Flash
- 火山引擎: Doubao
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

import requests
from openai import OpenAI

from .config import Config
from .json_utils import parse_llm_json

logger = logging.getLogger(__name__)


@dataclass
class LLMCallMetadata:
    """LLM 调用元数据"""
    system_prompt: str
    user_prompt: str
    response_text: str
    input_tokens: int
    output_tokens: int
    duration_s: float
    
    @property
    def tps(self) -> float:
        """输出 tokens per second"""
        return self.output_tokens / self.duration_s if self.duration_s > 0 else 0


# 全局调用记录器（可选启用）
_call_records: list[tuple[str, str, LLMCallMetadata]] = []
_recording_enabled: bool = False


def enable_call_recording():
    """启用调用记录"""
    global _recording_enabled
    _recording_enabled = True
    _call_records.clear()


def disable_call_recording():
    """禁用调用记录"""
    global _recording_enabled
    _recording_enabled = False


def get_call_records() -> list[tuple[str, str, LLMCallMetadata]]:
    """获取所有记录的调用 (phase, agent, metadata)"""
    return _call_records.copy()


def clear_call_records():
    """清空调用记录"""
    _call_records.clear()


def record_call(phase: str, agent: str, metadata: LLMCallMetadata):
    """记录一次调用"""
    if _recording_enabled:
        _call_records.append((phase, agent, metadata))


def print_call_report(output_path: str | None = None):
    """打印 LLM 调用详细报告

    Args:
        output_path: 可选，输出到文件路径
    """
    records = get_call_records()
    if not records:
        logger.info("没有记录的 LLM 调用")
        return

    lines = []
    lines.append("=" * 80)
    lines.append("LLM 调用详细报告")
    lines.append("=" * 80)

    total_input_tokens = 0
    total_output_tokens = 0
    total_duration = 0.0

    for i, (phase, agent, meta) in enumerate(records, 1):
        lines.append(f"\n{'─' * 80}")
        lines.append(f"调用 #{i}: {agent} ({phase})")
        lines.append(f"{'─' * 80}")

        # 统计信息
        lines.append(f"\n[统计信息]")
        lines.append(f"   输入 tokens: {meta.input_tokens:,}")
        lines.append(f"   输出 tokens: {meta.output_tokens:,}")
        lines.append(f"   耗时: {meta.duration_s:.2f}s")
        lines.append(f"   TPS: {meta.tps:.1f} tokens/s")

        total_input_tokens += meta.input_tokens
        total_output_tokens += meta.output_tokens
        total_duration += meta.duration_s

        # System Prompt (截断显示)
        lines.append(f"\n[System Prompt] (前500字符):")
        lines.append("```")
        lines.append(meta.system_prompt[:500] + ("..." if len(meta.system_prompt) > 500 else ""))
        lines.append("```")

        # User Prompt (截断显示)
        lines.append(f"\n[User Prompt] (前1000字符):")
        lines.append("```")
        lines.append(meta.user_prompt[:1000] + ("..." if len(meta.user_prompt) > 1000 else ""))
        lines.append("```")

        # Response (截断显示)
        lines.append(f"\n[Response] (前2000字符):")
        lines.append("```")
        lines.append(meta.response_text[:2000] + ("..." if len(meta.response_text) > 2000 else ""))
        lines.append("```")

    # 总计
    lines.append(f"\n{'=' * 80}")
    lines.append("[总计]")
    lines.append(f"{'=' * 80}")
    lines.append(f"   调用次数: {len(records)}")
    lines.append(f"   总输入 tokens: {total_input_tokens:,}")
    lines.append(f"   总输出 tokens: {total_output_tokens:,}")
    lines.append(f"   总耗时: {total_duration:.2f}s")
    lines.append(f"   平均 TPS: {total_output_tokens / total_duration:.1f} tokens/s" if total_duration > 0 else "")

    report = "\n".join(lines)

    # 输出到控制台
    print(report)

    # 输出到文件
    if output_path:
        from pathlib import Path
        Path(output_path).write_text(report, encoding="utf-8")
        logger.info(f"报告已保存到: {output_path}")


def create_client(cfg: Config) -> OpenAI | None:
    """创建 OpenAI 兼容客户端

    注意：Vertex AI 使用自定义 HTTP 调用，返回 None
    """
    if cfg.llm.provider == "vertex":
        return None  # Vertex AI 使用自定义调用

    # 某些 API 代理服务会拦截 OpenAI SDK 默认的 User-Agent
    # 使用通用的 User-Agent 来避免被拦截
    default_headers = {}
    if cfg.llm.provider == "anyaigc":
        default_headers["User-Agent"] = "inspoflow/1.0"

    return OpenAI(
        base_url=cfg.llm.base_url,
        api_key=cfg.api_key,
        default_headers=default_headers if default_headers else None,
    )


def _call_vertex_ai(
    cfg: Config,
    messages: list[dict],
) -> tuple[str, int, int]:
    """调用 Vertex AI Express API

    Returns:
        tuple[str, int, int]: (响应文本, 输入tokens, 输出tokens)
    """
    url = f"{cfg.llm.base_url}/{cfg.llm.model}:generateContent?key={cfg.api_key}"

    # 转换 messages 格式
    contents = []
    for msg in messages:
        role = "user" if msg["role"] == "user" else "model"
        if msg["role"] == "system":
            # Vertex AI 没有 system role，合并到第一条 user 消息
            continue
        contents.append({
            "role": role,
            "parts": [{"text": msg["content"]}]
        })

    # 如果有 system prompt，作为 user 消息的前缀
    system_content = next((m["content"] for m in messages if m["role"] == "system"), "")
    if system_content and contents:
        contents[0]["parts"][0]["text"] = f"{system_content}\n\n{contents[0]['parts'][0]['text']}"

    payload = {
        "contents": contents,
        "generationConfig": {
            "maxOutputTokens": 8192,
            "thinkingConfig": {"thinkingLevel": cfg.llm.vertex_thinking_level}
        }
    }

    response = requests.post(
        url,
        headers={"Content-Type": "application/json"},
        json=payload,
        timeout=cfg.llm.timeout_s
    )
    response.raise_for_status()

    data = response.json()

    # 提取响应文本
    text = ""
    if "candidates" in data and data["candidates"]:
        candidate = data["candidates"][0]
        if "content" in candidate and "parts" in candidate["content"]:
            text = candidate["content"]["parts"][0].get("text", "")

    # 提取 token 统计
    usage = data.get("usageMetadata", {})
    input_tokens = usage.get("promptTokenCount", 0)
    output_tokens = usage.get("candidatesTokenCount", 0)

    return text, input_tokens, output_tokens


def _is_retriable_error(error_str: str) -> bool:
    """判断是否为可重试的错误"""
    if "401" in error_str or "403" in error_str:
        return False
    if "400" in error_str and "invalid" in error_str.lower():
        return False
    return True


def _execute_llm_call(
    client: OpenAI | None,
    cfg: Config,
    messages: list[dict],
) -> tuple[str, LLMCallMetadata]:
    """执行单次 LLM 调用（内部函数）

    Returns:
        tuple[str, LLMCallMetadata]: 响应文本和元数据
    """
    start_time = time.time()

    # Vertex AI 使用自定义调用
    if cfg.llm.provider == "vertex":
        content, input_tokens, output_tokens = _call_vertex_ai(cfg, messages)
        duration = time.time() - start_time

        metadata = LLMCallMetadata(
            system_prompt=messages[0]["content"] if len(messages) > 0 else "",
            user_prompt=messages[1]["content"] if len(messages) > 1 else "",
            response_text=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            duration_s=duration,
        )
        return content, metadata

    # OpenAI 兼容调用
    response = client.chat.completions.create(
        model=cfg.llm.model,
        messages=messages,
        timeout=cfg.llm.timeout_s,
        max_tokens=8192,
    )
    duration = time.time() - start_time

    content = response.choices[0].message.content or ""
    usage = response.usage

    metadata = LLMCallMetadata(
        system_prompt=messages[0]["content"] if messages else "",
        user_prompt=messages[1]["content"] if len(messages) > 1 else "",
        response_text=content,
        input_tokens=usage.prompt_tokens if usage else 0,
        output_tokens=usage.completion_tokens if usage else 0,
        duration_s=duration,
    )

    return content, metadata


def call_llm_with_metadata(
    client: OpenAI | None,
    cfg: Config,
    system_prompt: str,
    user_prompt: str,
) -> tuple[str, LLMCallMetadata]:
    """调用 LLM 并返回响应和元数据"""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    last_error: Exception | None = None
    for attempt in range(cfg.llm.max_attempts):
        try:
            return _execute_llm_call(client, cfg, messages)
        except Exception as e:
            last_error = e
            if not _is_retriable_error(str(e)):
                raise
            wait_time = 2 ** attempt
            logger.warning(f"LLM 调用失败 (尝试 {attempt + 1}/{cfg.llm.max_attempts}): {e}")
            logger.info(f"等待 {wait_time}s 后重试...")
            time.sleep(wait_time)

    raise last_error or RuntimeError("LLM 调用失败")


def call_llm(
    client: OpenAI | None,
    cfg: Config,
    system_prompt: str,
    user_prompt: str,
) -> str:
    """调用 LLM 获取文本响应（简化版，不返回元数据）"""
    content, _ = call_llm_with_metadata(client, cfg, system_prompt, user_prompt)
    return content


def call_llm_json(
    client: OpenAI | None,
    cfg: Config,
    system_prompt: str,
    user_prompt: str,
    phase: str = "",
    agent: str = "",
) -> dict[str, Any]:
    """调用 LLM 并解析 JSON 响应"""
    base_prompt = user_prompt
    last_error: Exception | None = None

    for attempt in range(cfg.llm.max_attempts):
        prompt = base_prompt
        if attempt > 0:
            prompt = (
                f"{base_prompt}\n\n"
                "请仅输出有效的 JSON，不要包含任何其他文字或 Markdown 代码块。"
            )

        response_text, metadata = call_llm_with_metadata(
            client, cfg, system_prompt, prompt
        )
        
        # 记录调用
        if phase and agent:
            record_call(phase, agent, metadata)

        try:
            return parse_llm_json(response_text)
        except Exception as error:
            last_error = error
            logger.warning(
                "JSON 解析失败 (尝试 %s/%s): %s",
                attempt + 1,
                cfg.llm.max_attempts,
                error,
            )

    raise last_error or RuntimeError("JSON 解析失败")
