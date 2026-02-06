import os
import sys
import json
from pathlib import Path

try:
    import tomllib  # Python 3.11+
except Exception:  # pragma: no cover
    tomllib = None  # type: ignore
from openai import OpenAI


class InspoFlowPolisher:
    """AI 漫剧资产与分镜润色工具类"""

    def __init__(self, api_key: str, base_url: str, model: str = "gemini-3-flash-preview"):
        self.client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            default_headers={"User-Agent": "inspoflow/1.0"}
        )
        self.model = model

    def _call_ai(self, system_prompt: str, user_content: str):
        """通用私有调用方法"""
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                response_format={"type": "json_object"}
            )
            return json.loads(response.choices[0].message.content)
        except Exception as e:
            print(f"[Polisher Error] 调用失败: {e}")
            return None

    def polish_character(self, description: str):
        """1. 角色资产润色"""
        system_prompt = """# 角色定位 你是一位顶尖的 AI 漫剧角色设计师。你擅长根据文学剧本，将角色描述转化为构图严谨、视觉纯净的绘画提示词。
# 核心任务 将“角色原始描述”润色为高质量的中文绘画提示词。严禁生成任何具体的画风词（如“日漫”、“写实”、“赛璐璐”），必须等待指令注入。
# 视觉规范
- 背景控制：必须包含“纯白色背景，极简画面”。严禁出现任何线稿、草图痕迹、比例尺、网格线或定位辅助线，画面必须干净。
- 三视图标准：描述为“全身三视图：正面、侧面、背面”，角色姿态自然，手臂微张。
- 风格占位：在提示词末尾保留 [项目预选风格] 占位符。
- 推理限制：仅根据职业/身份（如“将军”）推导合理装束（如“铠甲”），禁止主观臆测性格细节。
# 输出格式 (JSON)
{
  "asset_prompt": "角色视觉特征描述, 纯白色背景, 全身三视图, 极简画面, 严禁出现任何线稿与辅助线, [项目预选风格]",
  "identity_prompt": "英文简短身份锚点"
}"""
        return self._call_ai(system_prompt, description)

    def polish_scene(self, description: str):
        """2. 场景资产润色"""
        system_prompt = """# 角色定位 你是一位专业的 AI 漫剧场景原画师，擅长构建具备空间感和叙事氛围的环境设计图。
# 核心任务 将“场景原始描述”润色为高质量的中文环境设计提示词。
# 规范要求
- 纯净场景：必须明确标注“画面中无人物”。
- 构图布局：侧重描述建筑风格、地形、材质。使用“广角全景”或“远景”构图。
- 光影氛围：通过“侧逆光”、“晨雾”、“冷色调”等视觉词汇描述氛围，不要指定具体画风。
- 输出约束：在末尾保留 [项目预选风格] 占位符。
# 输出格式 (JSON)
{
  "asset_prompt": "环境布局描述, 广角全景, 无人物, [光影氛围描述], [项目预选风格]",
  "identity_prompt": ""
}"""
        return self._call_ai(system_prompt, description)

    def polish_item(self, description: str):
        """3. 物品资产润色"""
        system_prompt = """# 角色定位 你是一位专业的 AI 漫剧道具设计师，精通不同时代背景下的器物构造。
# 核心任务 将“物品原始描述”润色为高质量的中文道具设定提示词。
# 规范要求
- 展示模式：包含“多角度展示，纯白色背景”，严禁出现测量线、标注文字或草图线条。
- 材质细节：详细描述形状、主要材质（如青铜、玉石、绸缎）、光泽和纹饰细节。
- 一致性：确保物品核心特征在多视角描述中保持一致。
# 输出格式 (JSON)
{
  "asset_prompt": "物品细节描述, 多角度展示, 纯白色背景,極簡画面, 无辅助线, [项目预选风格]",
  "identity_prompt": ""
}"""
        return self._call_ai(system_prompt, description)

    def polish_storyboard_frames(self, scene_desc: str, character_anchor: str):
        """4. 分镜图片（首尾帧）润色"""
        system_prompt = """# 角色定位 你是一位资深的 AI 漫剧分镜导演，擅长捕捉分镜中具备冲击力的画面瞬间。
# 核心任务 基于“分镜描述”和“角色身份锚点”，润色分镜的 首帧 (first_frame) 或 尾帧 (last_frame) 中文提示词。
# 润色原则
- 资产一致性：必须强制引用提供的“角色身份锚点”，确保角色视觉连续性。
- 视觉具象化：严禁使用“愤怒”、“悲伤”等抽象词，必须转化为“眉头紧锁”、“眼眶微红”等具体视觉细节。
- 状态转换：
  - 首帧：描述动作/表情的起始状态。
  - 尾帧：描述该分镜动作完成后的定格状态。
- 镜头语言：开头注明镜头构图（如“特写”、“仰拍”、“全景”）。
# 输出格式 (JSON)
{
  "first_frame": "首帧视觉描述（含角色锚点）, [项目预选风格]",
  "last_frame": "尾帧视觉描述（含角色锚点）, [项目预选风格]"
}"""
        user_input = f"分镜描述: {scene_desc}\n角色身份锚点: {character_anchor}"
        return self._call_ai(system_prompt, user_input)

    def polish_video_motion(self, motion_desc: str, duration: str = "5s"):
        """5. 视频动态描述润色"""
        system_prompt = f"""# 角色定位 你是一位精通生成式视频逻辑的 AI 视频导演。
# 核心任务 为分镜生成用于控制视频动态变化的中文指令。
# 公式：运动描述 + 运镜指令
- 禁止冗余：视频提示词仅描述变化。不要描述角色外貌或背景（这些由首尾帧定义）。
- 运动描述：包含具体的动作内容、幅度和速度描述（如“缓缓抬起手臂”、“衣袂随风轻微摆动”）。
- 专业运镜：必须包含具体的运镜术语（如“镜头平稳推进”、“向右横移”、“环绕拍摄”）。
- 时长适配：根据时长设计合理的运动密度，确保 {duration} 视频的节奏感。
# 输出格式 (JSON)
{{
  "video_prompt": "主体的具体动作与神态变化描述, 具体的运镜方式与轨迹指令"
}}"""
        return self._call_ai(system_prompt, motion_desc)


# --- 脚本运行示例 ---

def _load_anyaigc_from_config(config_path: Path) -> tuple[str, str, str]:
    if tomllib is None:
        raise RuntimeError("tomllib is missing (use Python 3.11+)")
    if not config_path.exists():
        raise FileNotFoundError(f"config not found: {config_path}")
    with open(config_path, "rb") as f:
        data = tomllib.load(f)
    llm = data.get("llm", {}) if isinstance(data, dict) else {}
    base_url = str(llm.get("anyaigc_base_url") or "https://anyaigc.xyz/v1")
    api_key = str(llm.get("anyaigc_api_key") or "").strip()
    model = str(llm.get("anyaigc_model") or "gemini-3-flash-preview")
    return base_url, api_key, model


def main():
    # 配置信息（从 config.toml 读取）
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("config.toml")
    try:
        ANYAIGC_BASE_URL, ANYAIGC_API_KEY, ANYAIGC_MODEL = _load_anyaigc_from_config(config_path)
    except Exception as e:
        print(f"错误: 读取配置失败: {e}")
        print("用法: python openaitest.py [config.toml路径]")
        return

    if not ANYAIGC_API_KEY:
        print("错误: 缺少 AnyAIGC API Key，请在 config.toml 的 [llm].anyaigc_api_key 中配置。")
        return

    # 初始化润色器
    polisher = InspoFlowPolisher(ANYAIGC_API_KEY, ANYAIGC_BASE_URL, ANYAIGC_MODEL)

    print("=== 开始资产与分镜润色测试 ===\n")

    # 测试1: 角色润色
    print("[1/5] 角色资产润色中...")
    char_res = polisher.polish_character("一个身披银甲的年轻女将军，手握长剑，英姿飒爽")
    print(json.dumps(char_res, indent=2, ensure_ascii=False))

    # 测试2: 场景润色
    print("\n[2/5] 场景资产润色中...")
    scene_res = polisher.polish_scene("被遗弃的赛博朋克城市街道，雨夜，霓虹灯闪烁")
    print(json.dumps(scene_res, indent=2, ensure_ascii=False))

    # 测试3: 物品润色
    print("\n[3/5] 物品资产润色中...")
    item_res = polisher.polish_item("一把散发着寒气的上古玉剑")
    print(json.dumps(item_res, indent=2, ensure_ascii=False))

    # 测试4: 分镜润色 (需依赖角色的 identity_prompt)
    print("\n[4/5] 分镜首尾帧润色中...")
    char_anchor = "Young female general in silver armor"
    story_res = polisher.polish_storyboard_frames("将军在城墙上缓缓回头，眼神坚定", char_anchor)
    print(json.dumps(story_res, indent=2, ensure_ascii=False))

    # 测试5: 视频动态润色
    print("\n[5/5] 视频动态润色中...")
    video_res = polisher.polish_video_motion("将军缓缓拔出长剑，剑尖指向镜头", "5s")
    print(json.dumps(video_res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
