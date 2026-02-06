
import os
import sys

# 尝试导入 openai，如果不存在则提示安装
try:
    from openai import OpenAI
except ImportError:
    print("错误: 需要安装 openai 库才能运行此脚本。")
    print("请运行: pip install openai")
    sys.exit(1)

def main():
    print("=== AnyAIGC 独立测试脚本 (无项目依赖) ===")
    
    # --- 配置区域 (硬编码) ---
    # 从 config.toml 中提取的配置
    ANYAIGC_BASE_URL = "https://anyaigc.xyz/v1"
    ANYAIGC_API_KEY = "sk-CQWHSPotBjmneKsuWdObY7VjWjfdIjDiFHQExGHob1onoRti"
    ANYAIGC_MODEL = "gemini-3-flash-preview"
    # -----------------------

    print(f"\n1. 配置信息:")
    print(f"   Base URL: {ANYAIGC_BASE_URL}")
    print(f"   Model:    {ANYAIGC_MODEL}")
    masked_key = ANYAIGC_API_KEY[:8] + "..." + ANYAIGC_API_KEY[-4:]
    print(f"   API Key:  {masked_key}")

    # 2. 初始化客户端
    print("\n2. 初始化 OpenAI 客户端...")
    try:
        # 注意: 某些代理服务可能需要特定的 User-Agent
        client = OpenAI(
            base_url=ANYAIGC_BASE_URL,
            api_key=ANYAIGC_API_KEY,
            default_headers={"User-Agent": "inspoflow/1.0"}
        )
    except Exception as e:
        print(f"   [错误] 客户端初始化失败: {e}")
        return

    # 3. 发送请求
    print("\n3. 发送测试请求...")
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Hello! Please confirm you are working correctly."}
    ]
    
    print("-" * 20 + " 请求内容 " + "-" * 20)
    for msg in messages:
        print(f"[{msg['role']}]: {msg['content']}")
    print("-" * 50)
    print("   正在等待响应...\n")

    try:
        response = client.chat.completions.create(
            model=ANYAIGC_MODEL,
            messages=messages,
        )
        
        content = response.choices[0].message.content
        print("-" * 20 + " 响应成功 " + "-" * 20)
        print(content)
        print("-" * 50)
        
    except Exception as e:
        print(f"\n[失败] 请求发生异常:")
        print(f"{e}")

if __name__ == "__main__":
    main()
