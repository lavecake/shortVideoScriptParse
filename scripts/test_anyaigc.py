
import sys
import os
from pathlib import Path

# 添加项目根目录到 pythonpath 以便导入 src 模块 (优先级最高)
project_root = Path(__file__).resolve().parent.parent
if str(project_root / "src") not in sys.path:
    sys.path.insert(0, str(project_root / "src"))

try:
    import inspoflow_v1
    print(f"Loaded inspoflow_v1 from: {inspoflow_v1.__file__}")
    from inspoflow_v1.config import load_config
    from inspoflow_v1.llm_client import create_client, call_llm
except ImportError as e:
    print(f"导入模块失败: {e}")
    print("请确保在项目根目录下或 scripts 目录中运行此脚本，并且 src 目录包含 inspoflow_v1 包。")
    sys.exit(1)

def main():
    print("=== AnyAIGC 连通性测试脚本 ===")
    
    # 1. 加载配置
    print("\n1. 加载配置...")
    try:
        cfg = load_config("config.toml")
        print("   配置文件加载成功。")
    except Exception as e:
        print(f"   加载配置失败: {e}")
        return

    # 2. 强制/确认设置为 AnyAIGC
    # 虽然 config.toml 可能已经配置，但为了确保测试的是 AnyAIGC，我们可以在这里强制指定或检查
    if cfg.llm.provider != "anyaigc":
        print(f"   当前配置的提供商是: {cfg.llm.provider}")
        print("   正在临时切换为 'anyaigc' 进行测试...")
        cfg.llm.provider = "anyaigc"
    else:
        print(f"   当前配置已设置为: {cfg.llm.provider}")

    # 3. 检查关键参数
    print(f"\n2. 检查参数:")
    print(f"   Base URL: {cfg.llm.anyaigc_base_url}")
    print(f"   Model:    {cfg.llm.anyaigc_model}")
    masked_key = cfg.llm.anyaigc_api_key[:8] + "..." + cfg.llm.anyaigc_api_key[-4:] if cfg.llm.anyaigc_api_key else "None"
    print(f"   API Key:  {masked_key}")

    if not cfg.llm.anyaigc_api_key or cfg.llm.anyaigc_api_key == "your-anyaigc-key":
        print("\n[错误] 未检测到有效的 AnyAIGC API Key，请在 config.toml 中配置。")
        return

    # 4. 创建客户端
    print("\n3. 创建 LLM 客户端...")
    try:
        client = create_client(cfg)
        if not client:
            print("   [错误] 客户端创建失败 (返回 None)。")
            return
        print("   客户端创建成功。")
    except Exception as e:
        print(f"   [错误] 客户端创建异常: {e}")
        return

    # 5. 发送测试请求
    print("\n4. 发送测试请求...")
    system_prompt = "You are a helpful assistant."
    user_prompt = "Hello! Please reply with 'AnyAIGC Connection Successful!' and the current model name you are using."
    
    print(f"   System Prompt: {system_prompt}")
    print(f"   User Prompt:   {user_prompt}")
    print("   正在等待响应...\n")

    try:
        response = call_llm(client, cfg, system_prompt, user_prompt)
        print("-" * 40)
        print("响应内容:")
        print(response)
        print("-" * 40)
        print("\n[成功] 测试完成！")
    except Exception as e:
        print("-" * 40)
        print(f"\n[失败] 请求发生错误: {e}")
        print("可能的原因:")
        print("1. API Key 无效或余额不足")
        print("2. 网络连接问题 (需要代理?)")
        print("3. Base URL 配置错误")
        print("4. 模型名称不支持")

if __name__ == "__main__":
    main()
