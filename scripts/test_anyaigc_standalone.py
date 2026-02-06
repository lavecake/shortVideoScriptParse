#!/usr/bin/env python3
"""AnyAIGC 独立测试脚本（仅依赖 openai + config.toml）

用法:
  python scripts/test_anyaigc_standalone.py --config config.toml

读取 config.toml 中的：
  [llm].anyaigc_base_url
  [llm].anyaigc_model
  [llm].anyaigc_api_key
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import tomllib  # Python 3.11+
except Exception:  # pragma: no cover
    tomllib = None  # type: ignore

# 尝试导入 openai，如果不存在则提示安装
try:
    from openai import OpenAI
except ImportError:
    print("错误: 需要安装 openai 库才能运行此脚本。")
    print("请运行: pip install openai")
    raise SystemExit(1)


def _load_llm_from_toml(config_path: Path) -> dict:
    if tomllib is None:
        print("错误: 当前 Python 缺少 tomllib（建议使用 Python 3.11+）。")
        raise SystemExit(1)
    if not config_path.exists():
        print(f"错误: 配置文件不存在: {config_path}")
        raise SystemExit(1)
    with open(config_path, "rb") as f:
        data = tomllib.load(f)
    return data.get("llm", {}) if isinstance(data, dict) else {}


def main() -> int:
    parser = argparse.ArgumentParser(prog="test_anyaigc_standalone")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    args = parser.parse_args()

    print("=== AnyAIGC 独立测试脚本 ===")
    llm = _load_llm_from_toml(args.config)

    base_url = str(llm.get("anyaigc_base_url") or "https://anyaigc.xyz/v1")
    model = str(llm.get("anyaigc_model") or "gemini-3-flash-preview")
    api_key = str(llm.get("anyaigc_api_key") or "").strip()

    if not api_key:
        print("错误: 缺少 AnyAIGC API Key。请在 config.toml 的 [llm].anyaigc_api_key 中配置。")
        return 1

    masked_key = api_key[:8] + "..." + api_key[-4:] if len(api_key) > 12 else "****"

    print("\n1. 配置信息:")
    print(f"   Base URL: {base_url}")
    print(f"   Model:    {model}")
    print(f"   API Key:  {masked_key}")

    # 2. 初始化客户端
    print("\n2. 初始化 OpenAI 客户端...")
    try:
        client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            default_headers={"User-Agent": "inspoflow/1.0"},
        )
    except Exception as e:
        print(f"   [错误] 客户端初始化失败: {e}")
        return 1

    # 3. 发送请求
    print("\n3. 发送测试请求...")
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Hello! Please confirm you are working correctly."},
    ]

    print("-" * 20 + " 请求内容 " + "-" * 20)
    for msg in messages:
        print(f"[{msg['role']}]: {msg['content']}")
    print("-" * 50)
    print("   正在等待响应...\n")

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
        )
        content = response.choices[0].message.content
        print("-" * 20 + " 响应成功 " + "-" * 20)
        print(content)
        print("-" * 50)
        return 0
    except Exception as e:
        print("\n[失败] 请求发生异常:")
        print(f"{e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
