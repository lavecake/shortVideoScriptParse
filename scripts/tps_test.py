#!/usr/bin/env python3
"""TPS (Tokens Per Second) 测试脚本

用法:
    python scripts/tps_test.py --provider anyaigc --model gpt-4o
    python scripts/tps_test.py --provider vertex
"""

import argparse
import os
import sys
import time

# 添加 src 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from inspoflow_v1.config import Config, LLMConfig
from inspoflow_v1.llm_client import create_client, call_llm_with_metadata


def run_tps_test(
    provider: str,
    model: str | None = None,
    api_key: str | None = None,
    rounds: int = 3,
) -> None:
    """运行 TPS 测试"""

    # 配置
    cfg = Config()
    cfg.llm.provider = provider

    # 设置模型
    if model:
        if provider == "anyaigc":
            cfg.llm.anyaigc_model = model
        elif provider == "vertex":
            cfg.llm.vertex_model = model
        elif provider == "openrouter":
            cfg.llm.openrouter_model = model
        elif provider == "volcengine":
            cfg.llm.volcengine_model = model

    # 设置 API Key
    if api_key:
        if provider == "vertex":
            cfg.llm.vertex_api_key = api_key
        elif provider == "openrouter":
            cfg.llm.openrouter_api_key = api_key
        elif provider == "volcengine":
            cfg.llm.volcengine_api_key = api_key
        elif provider == "anyaigc":
            cfg.llm.anyaigc_api_key = api_key

    print(f"\n{'=' * 60}")
    print(f"TPS 测试 - {provider.upper()}")
    print(f"{'=' * 60}")
    print(f"Base URL: {cfg.llm.base_url}")
    print(f"Model: {cfg.llm.model}")
    print(f"测试轮数: {rounds}")
    print(f"{'=' * 60}\n")

    # 创建客户端
    client = create_client(cfg)

    # 测试用例 - 使用简单无害的 prompt 避免内容过滤
    test_cases = [
        {
            "name": "短文本生成",
            "system": "You are a helpful assistant.",
            "user": "Describe the color of the sky in one sentence.",
        },
        {
            "name": "中等文本生成",
            "system": "You are a creative writing assistant.",
            "user": "Write a short paragraph (about 100 words) describing a cozy library scene, including the environment, lighting, and some books on the shelves.",
        },
        {
            "name": "长文本生成 (JSON)",
            "system": "You are a structured data generator. Output valid JSON only.",
            "user": """Generate a character description in JSON format with these fields:
{
  "name": "character name",
  "occupation": "job or role",
  "age": "age description",
  "appearance": "physical appearance (50 words)",
  "clothing": "outfit description (50 words)"
}
Character setting: A young librarian who loves reading classic literature.""",
        },
    ]

    results = []

    for case in test_cases:
        print(f"\n--- 测试: {case['name']} ---")

        case_results = []
        for i in range(rounds):
            try:
                start = time.time()
                content, metadata = call_llm_with_metadata(
                    client, cfg, case["system"], case["user"]
                )
                duration = time.time() - start

                tps = metadata.output_tokens / duration if duration > 0 else 0
                case_results.append({
                    "round": i + 1,
                    "input_tokens": metadata.input_tokens,
                    "output_tokens": metadata.output_tokens,
                    "duration": duration,
                    "tps": tps,
                })

                print(f"  轮次 {i + 1}: {metadata.output_tokens} tokens / {duration:.2f}s = {tps:.1f} TPS")

            except Exception as e:
                print(f"  轮次 {i + 1}: 错误 - {e}")
                case_results.append({"round": i + 1, "error": str(e)})

        # 计算平均值
        valid_results = [r for r in case_results if "tps" in r]
        if valid_results:
            avg_tps = sum(r["tps"] for r in valid_results) / len(valid_results)
            avg_duration = sum(r["duration"] for r in valid_results) / len(valid_results)
            avg_output = sum(r["output_tokens"] for r in valid_results) / len(valid_results)
            print(f"  平均: {avg_output:.0f} tokens / {avg_duration:.2f}s = {avg_tps:.1f} TPS")
            results.append({
                "case": case["name"],
                "avg_tps": avg_tps,
                "avg_duration": avg_duration,
                "avg_output_tokens": avg_output,
            })

    # 总结
    print(f"\n{'=' * 60}")
    print("测试总结")
    print(f"{'=' * 60}")

    if results:
        overall_avg_tps = sum(r["avg_tps"] for r in results) / len(results)
        print(f"\n| 测试用例 | 平均 TPS | 平均耗时 | 平均输出 |")
        print(f"|----------|----------|----------|----------|")
        for r in results:
            print(f"| {r['case'][:10]:10} | {r['avg_tps']:8.1f} | {r['avg_duration']:7.2f}s | {r['avg_output_tokens']:8.0f} |")
        print(f"\n总体平均 TPS: {overall_avg_tps:.1f}")
    else:
        print("所有测试均失败")


def main():
    parser = argparse.ArgumentParser(description="TPS 测试脚本")
    parser.add_argument("--provider", type=str, default="anyaigc",
                        choices=["vertex", "openrouter", "volcengine", "anyaigc"],
                        help="LLM 提供商")
    parser.add_argument("--model", type=str, default=None,
                        help="模型名称 (默认使用提供商默认模型)")
    parser.add_argument("--api-key", type=str, default=None,
                        help="API Key (也可通过环境变量设置)")
    parser.add_argument("--rounds", type=int, default=3,
                        help="每个测试用例的测试轮数")

    args = parser.parse_args()

    run_tps_test(
        provider=args.provider,
        model=args.model,
        api_key=args.api_key,
        rounds=args.rounds,
    )


if __name__ == "__main__":
    main()
