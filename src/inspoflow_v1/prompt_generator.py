"""InspoFlow Prompt 生成器 v3

统一的 Prompt 生成模块，使用 LLM 生成高质量英文 prompt：
1. 实体素材 Prompt（角色设计稿、场景图、物品图）
2. 分镜 Prompt（首帧图片 + 尾帧图片 + 视频）
3. 引入原文参考，提升生成准确性
4. 每个实体生成多个 prompt 变体

使用方式:
    from inspoflow_v1.prompt_generator import PromptGenerator

    generator = PromptGenerator(genre="anime", llm_client=client, cfg=cfg)
    prompts = generator.generate_all(entities, shots, episode_text)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .genre_presets import (
    DEFAULT_GENRE,
    get_style,
    get_style_tags_string,
    get_quality_tags_string,
    get_negative_prompt,
)
from .models import Entity, Character, Scene, Prop, Shot, EntityType

if TYPE_CHECKING:
    from .config import Config

logger = logging.getLogger(__name__)


# =============================================================================
# 数据结构
# =============================================================================

@dataclass
class EntityPromptResult:
    """实体 Prompt 生成结果"""
    id: str
    name: str
    type: str
    asset_prompts: list[str] = field(default_factory=list)  # 多个 prompt 变体
    identity_prompt: str = ""   # 身份锚点 prompt（角色用于分镜一致性）


@dataclass
class ShotPromptResult:
    """分镜 Prompt 生成结果"""
    id: str
    first_frame: str            # 首帧图片生成 prompt
    last_frame: str             # 尾帧图片生成 prompt
    video_prompt: str           # 视频生成 prompt
    duration: float = 3.0       # 镜头时长（秒）


@dataclass
class PromptsOutput:
    """完整的 prompts.json 输出结构"""
    genre: str = DEFAULT_GENRE
    generated_at: str = ""
    entities: dict[str, EntityPromptResult] = field(default_factory=dict)
    shots: dict[str, ShotPromptResult] = field(default_factory=dict)
    negative_prompt: str = ""


# =============================================================================
# 实体 Prompt 生成 System Prompt（优化版）
# =============================================================================

ENTITY_PROMPT_SYSTEM = """你是一位专业的 AI 绘画提示词工程师，擅长将中文实体描述转换为高质量的英文 Stable Diffusion / Midjourney prompt。

【核心原则】

## 1. 信息优先级
1. **原文描述**（最高）-> 优先使用原文依据中的具体描述
2. **身份推理**（高）-> 从职业/身份推导合理装束
3. **时代背景**（中）-> 从时代推导服饰风格
4. **通用补充**（低）-> 补充必要的画面元素

## 2. Prompt 结构优化
- **主体在前**：先写主体（人物/场景/物品），再写细节
- **风格标签在后**：风格和质量标签放最后
- **避免冗余**：不重复相同含义的词
- **具象化**：抽象描述转为具体视觉元素

## 3. 变体生成策略
4 个变体应该：
- 保持核心特征一致（身份、服装、关键外貌）
- 在措辞、细节顺序、修饰词上有差异
- 不同变体可强调不同视觉元素

【角色设计稿格式】
```
character design sheet, reference sheet, white background,
[身份+性别+年龄], [外貌特征], [服装描述],
full body three views: front view, side view, back view,
standing pose with arms slightly away from body, neutral expression,
face close-up in corner,
[风格标签], [质量标签]
```

【场景设计稿格式】
```
environment concept art,
[场景类型], [建筑/环境描述], [关键元素],
wide establishing shot, [氛围+光线],
no characters,
[风格标签], [质量标签]
```

【物品设计稿格式】
```
prop design sheet, multiple views, white background,
[物品名称], [形状+材质+颜色],
main view, detail close-up,
product photography style,
[风格标签], [质量标签]
```

【身份锚点格式】
用于分镜中保持角色一致性，格式：
"[身份] [外貌核心特征] [服装核心特征]"
例如："young nobleman Li Jinglong, handsome youthful face, white mourning robes"

【输出 JSON 格式】
{
  "实体ID": {
    "asset_prompts": ["prompt变体1", "prompt变体2", "prompt变体3", "prompt变体4"],
    "identity_prompt": "简洁身份锚点（仅角色需要，场景和物品留空）"
  }
}
"""


# =============================================================================
# 分镜 Prompt 生成 System Prompt（优化版 v2）
# =============================================================================

SHOT_PROMPT_SYSTEM = """你是一位专业的分镜提示词工程师，擅长将分镜描述转换为 AI 图像/视频生成的英文 prompt。

【核心任务】
根据分镜描述、原文参考、角色身份锚点，生成：
1. **first_frame**：动作开始时的静态画面（图片生成）
2. **last_frame**：动作结束时的静态画面（图片生成）
3. **video_prompt**：视频生成模型使用的动态描述（基于首尾帧）

【首尾帧生成原则】

## 1. 首帧（first_frame）
- 描述动作/场景的**起始状态**
- 包含：场景、角色（使用身份锚点）、构图、表情/姿态、光线
- 风格标签放在开头

## 2. 尾帧（last_frame）
- 描述动作/场景的**结束状态**
- 与首帧保持场景、角色一致
- 突出变化：姿态变化、表情变化、位置变化
- 风格标签放在开头

## 3. 首尾帧差异设计
根据分镜内容设计合理的变化：
- **对话场景**：首帧开口前 -> 尾帧说完后
- **动作场景**：首帧动作起始 -> 尾帧动作完成
- **情绪场景**：首帧情绪开始 -> 尾帧情绪达到
- **静态场景**：首帧和尾帧可以相似，加入微小变化（光线、氛围）

【视频 Prompt 生成原则 - 重要】

[注意] 视频是基于首尾帧生成的，主体/场景/风格已由首尾帧确定！
[注意] video_prompt 只需描述「运动」+「运镜」，不要重复描述角色外貌/场景！

## 公式
video_prompt = 运动描述 + 运镜描述

## 1. 运动描述（必须）
描述动态过程，包含：
- **动作内容**：做什么（举手、转身、开口说话）
- **动作幅度**：轻微/明显/剧烈（slightly, noticeably, dramatically）
- **动作速度**：缓慢/匀速/快速（slowly, steadily, rapidly, gradually）
- **动作效果**：产生什么效果（衣袂飘动、发丝飞扬、眼神变化）

示例：
- [错误] \"Li Jinglong stares into the mirror with confused expression\"（重复了首帧内容）
- [正确] \"slowly lifts hand to touch mirror, expression gradually shifts from confusion to realization\"

## 2. 运镜描述（必须）
描述镜头运动，使用专业术语：
- **推进**：camera slowly pushes in / zoom in gradually
- **拉远**：camera pulls back / zoom out slowly
- **左右摇**：camera pans left/right smoothly
- **上下摇**：camera tilts up/down gently
- **跟拍**：tracking shot following [subject]
- **固定**：static shot / fixed camera with subtle motion
- **环绕**：camera orbits around [subject]
- **手持感**：handheld camera with slight shake

## 3. 时长适配（关键）
- **1-3秒**：单一动作 + 固定或微推镜头
  例：\"blinks slowly, static shot\"
- **4-6秒**：动作序列 + 镜头运动
  例：\"raises hand to forehead then lowers it, expression shifts from worry to relief, camera slowly pushes in\"
- **7-10秒**：完整动态变化 + 复杂运镜
  例：\"walks forward through the hall, robes swaying, stops and turns to look back, camera tracks alongside then orbits to front view\"

## 4. 特殊场景处理
- **蒙太奇/快切**：描述切换节奏，如 \"rapid cuts between scenes, each lasting 0.5s\"
- **对话场景**：描述嘴部动作和情绪变化，如 \"lips move as speaking, expression becomes stern\"
- **静态场景**：描述环境微动，如 \"banners sway gently in breeze, candle flames flicker, static wide shot\"

【输出 JSON 格式】
{
  "分镜ID": {
    "first_frame": "首帧图片 prompt（完整描述）",
    "last_frame": "尾帧图片 prompt（完整描述）",
    "video_prompt": "运动描述 + 运镜描述（简洁精准，不重复首尾帧内容）"
  }
}
"""


# =============================================================================
# PromptGenerator 核心类
# =============================================================================

class PromptGenerator:
    """
    Prompt 生成器 v3

    特点：
    1. 引入原文参考，提升生成准确性
    2. 优化的 prompt 工程设计
    3. 每个实体生成多个 prompt 变体（默认 4 个）
    """

    def __init__(
        self,
        genre: str = DEFAULT_GENRE,
        era: str | None = None,
        llm_client: Any = None,
        cfg: "Config | None" = None,
        prompt_count: int = 4,
    ):
        """
        初始化 Prompt 生成器

        Args:
            genre: 题材风格（anime, realistic, 3d 等）
            era: 时代设定（可选，如 "ming_dynasty"）
            llm_client: LLM 客户端（必需）
            cfg: 配置对象
            prompt_count: 每个实体生成的 prompt 变体数量
        """
        self.genre = genre
        self.style = get_style(genre)
        self.era = era
        self.client = llm_client
        self.cfg = cfg
        self.prompt_count = prompt_count

    # =========================================================================
    # 主入口：批量生成
    # =========================================================================

    def generate_all(
        self,
        entities: dict[str, Entity],
        shots: list[Shot],
        episode_text: str = "",
    ) -> PromptsOutput:
        """
        批量生成所有 prompts

        Args:
            entities: 实体字典 {id: Entity}
            shots: 分镜列表
            episode_text: 原文文本（用于提供上下文）

        Returns:
            PromptsOutput 完整输出
        """
        from datetime import datetime

        if self.client is None and self.cfg is None:
            raise ValueError("PromptGenerator requires LLM client or config")

        output = PromptsOutput(
            genre=self.genre,
            generated_at=datetime.now().isoformat(),
            negative_prompt=get_negative_prompt(self.genre),
        )

        # 按类型分组实体
        characters: dict[str, Entity] = {}
        scenes: dict[str, Entity] = {}
        props: dict[str, Entity] = {}

        for entity_id, entity in entities.items():
            if entity.type == EntityType.CHARACTER:
                characters[entity_id] = entity
            elif entity.type == EntityType.SCENE:
                scenes[entity_id] = entity
            else:
                props[entity_id] = entity

        # 批量生成角色 prompts（1 次 LLM 调用）
        if characters:
            logger.info(f"批量生成角色 prompt: {len(characters)} 个")
            char_results = self._generate_batch_entity_prompts(
                characters, "character", episode_text
            )
            output.entities.update(char_results)

        # 批量生成场景 prompts（1 次 LLM 调用）
        if scenes:
            logger.info(f"批量生成场景 prompt: {len(scenes)} 个")
            scene_results = self._generate_batch_entity_prompts(
                scenes, "scene", episode_text
            )
            output.entities.update(scene_results)

        # 批量生成道具 prompts（1 次 LLM 调用）
        if props:
            logger.info(f"批量生成道具 prompt: {len(props)} 个")
            prop_results = self._generate_batch_entity_prompts(
                props, "prop", episode_text
            )
            output.entities.update(prop_results)

        logger.info(f"实体 prompt 生成完成: {len(output.entities)} 个（3 次 LLM 调用）")

        # 批量生成分镜 prompts（1 次 LLM 调用）
        if shots:
            logger.info(f"批量生成分镜 prompt: {len(shots)} 个")
            shot_results = self._generate_batch_shot_prompts(
                shots, entities, output.entities, episode_text
            )
            output.shots.update(shot_results)

        logger.info(f"分镜 prompt 生成完成: {len(output.shots)} 个")

        return output

    # =========================================================================
    # 实体 Prompt 批量生成
    # =========================================================================

    def _generate_batch_entity_prompts(
        self,
        entities: dict[str, Entity],
        entity_type: str,
        episode_text: str,
    ) -> dict[str, EntityPromptResult]:
        """
        批量生成同类型实体的 prompts（单次 LLM 调用）
        """
        from .llm_client import call_llm_json

        # 构建批量实体信息
        entities_info = []
        for entity_id, entity in entities.items():
            info = self._build_entity_info(entity)
            entities_info.append(f"【{entity_id}: {entity.name}】\n{info}")

        style_tags = get_style_tags_string(self.genre)
        quality_tags = get_quality_tags_string(self.genre)

        # 构建模板说明
        template_desc = self._get_template_description(entity_type)

        # 准备原文参考（截取前 2000 字符）
        text_excerpt = episode_text[:2000] if episode_text else ""

        user_prompt = f"""请为以下 {len(entities)} 个{entity_type}实体批量生成 prompt：

{chr(10).join(entities_info)}

【原文参考】
{text_excerpt}{"..." if len(episode_text) > 2000 else ""}

【风格要求】
- 题材风格: {self.genre}
- 风格标签: {style_tags}
- 质量标签: {quality_tags}
{f"- 时代背景: {self.era}" if self.era else ""}

【模板】
{template_desc}

【生成要求】
1. 每个实体生成 {self.prompt_count} 个略有差异的 prompt 变体
2. 优先使用原文依据中的具体描述
3. 从身份/职业推导合理的服装装束
4. 全部使用英文，移除中文标注
5. 角色需要额外生成 identity_prompt（身份锚点）
6. 场景和物品的 identity_prompt 留空"""

        try:
            result = call_llm_json(
                client=self.client,
                cfg=self.cfg,
                system_prompt=ENTITY_PROMPT_SYSTEM,
                user_prompt=user_prompt,
                phase=f"batch_{entity_type}_prompt_generation",
                agent="PromptGenerator",
            )

            # 解析结果
            prompt_results: dict[str, EntityPromptResult] = {}
            for entity_id, entity in entities.items():
                entity_data = result.get(entity_id, {})
                prompt_results[entity_id] = EntityPromptResult(
                    id=entity_id,
                    name=entity.name,
                    type=entity.type.value,
                    asset_prompts=entity_data.get("asset_prompts", []),
                    identity_prompt=entity_data.get("identity_prompt", ""),
                )

            return prompt_results

        except Exception as e:
            logger.error(f"批量 {entity_type} prompt 生成失败: {e}")
            raise

    def _get_template_description(self, entity_type: str) -> str:
        """获取实体类型对应的模板说明"""
        if entity_type == "character":
            return """角色设计稿格式：
character design sheet, reference sheet, white background,
[身份+性别+年龄], [外貌特征], [服装描述],
full body three views: front view, side view, back view,
standing pose with arms slightly away from body, neutral expression,
face close-up in corner,
[风格标签], [质量标签]

注意：
- 优先使用原文依据中的外貌描述
- 服装可从身份推理（如"保安"->保安制服）
- identity_prompt 格式："[身份] [核心外貌] [核心服装]"
"""
        elif entity_type == "scene":
            return """场景设计稿格式：
environment concept art,
[场景类型], [建筑/环境描述], [关键元素],
wide establishing shot, [氛围+光线],
no characters,
[风格标签], [质量标签]

注意：
- 使用原文依据中的环境描述
- 注意时代背景对建筑风格的影响
"""
        else:
            return """物品设计稿格式：
prop design sheet, multiple views, white background,
[物品名称], [形状+材质+颜色],
main view, detail close-up,
product photography style,
[风格标签], [质量标签]

注意：
- 使用原文依据中的物品描述
- 注意时代背景对物品风格的影响
"""

    # =========================================================================
    # 分镜 Prompt 批量生成
    # =========================================================================

    def _generate_batch_shot_prompts(
        self,
        shots: list[Shot],
        entities: dict[str, Entity],
        entity_prompts: dict[str, EntityPromptResult],
        episode_text: str,
    ) -> dict[str, ShotPromptResult]:
        """
        批量生成分镜 prompts（单次 LLM 调用）
        """
        from .llm_client import call_llm_json

        # 构建批量分镜信息
        shots_info = []
        for shot in shots:
            # 收集相关角色的身份锚点
            character_identities = []
            for ref_id in shot.entity_refs:
                if ref_id in entity_prompts:
                    ep = entity_prompts[ref_id]
                    if ep.identity_prompt:
                        character_identities.append(f"{ep.name}: {ep.identity_prompt}")

            # 获取原文依据
            evidence = ""
            if shot.evidence:
                evidence = shot.evidence.excerpt

            shots_info.append(f"""【{shot.id}】
场景: {shot.scene_heading}
视觉描述: {shot.visual_description}
对白: {shot.dialogue or '无'}
时长: {shot.duration}秒
原文依据: {evidence or '无'}
角色身份锚点: {', '.join(character_identities) if character_identities else '无'}""")

        style_tags = get_style_tags_string(self.genre)
        quality_tags = get_quality_tags_string(self.genre)

        user_prompt = f"""请为以下 {len(shots)} 个分镜批量生成 prompt：

{chr(10).join(shots_info)}

【风格要求】
- 风格标签: {style_tags}
- 质量标签: {quality_tags}

【首尾帧生成要求】
1. **first_frame**: 动作/场景的起始状态
   - 风格标签放开头
   - 使用角色身份锚点保持一致性
   - 描述构图、光线、表情/姿态

2. **last_frame**: 动作/场景的结束状态
   - 与首帧保持场景、角色一致
   - 突出变化：姿态/表情/位置变化
   - 对话场景：首帧开口前 -> 尾帧说完后
   - 动作场景：首帧动作起始 -> 尾帧动作完成

3. **video_prompt**: 视频生成描述（重要：基于首尾帧生成）
   - [注意] 不要重复描述角色/场景/风格（已由首尾帧确定）
   - 只描述「运动」+「运镜」
   - 格式："[动作+幅度+速度], [运镜指令]"

   运动描述示例：
   - "slowly lifts hand, expression shifts from confusion to clarity"
   - "lips move as speaking, slight nod at the end"
   - "walks forward steadily, robes swaying gently"

   运镜指令选择：
   - 推进: camera slowly pushes in / zoom in gradually
   - 拉远: camera pulls back / zoom out slowly
   - 摇移: camera pans left/right smoothly
   - 跟拍: tracking shot following subject
   - 固定: static shot / fixed camera
   - 环绕: camera orbits around subject

   时长适配：
   - 1-3秒：单一动作 + 固定镜头，如 "blinks slowly, static shot"
   - 4-6秒：动作序列 + 镜头运动，如 "raises hand then lowers, camera pushes in"
   - 7-10秒：完整变化 + 复杂运镜，如 "walks through hall, stops and turns, camera tracks then orbits"

【注意】
- 全部使用英文
- 参考原文依据保持准确性
- video_prompt 必须简洁，只写运动和运镜，不要写 "Li Jinglong stares..." 这样的完整句子"""

        try:
            result = call_llm_json(
                client=self.client,
                cfg=self.cfg,
                system_prompt=SHOT_PROMPT_SYSTEM,
                user_prompt=user_prompt,
                phase="batch_shot_prompt_generation",
                agent="PromptGenerator",
            )

            # 解析结果
            shot_results: dict[str, ShotPromptResult] = {}
            for shot in shots:
                shot_data = result.get(shot.id, {})
                shot_results[shot.id] = ShotPromptResult(
                    id=shot.id,
                    first_frame=shot_data.get("first_frame", ""),
                    last_frame=shot_data.get("last_frame", ""),
                    video_prompt=shot_data.get("video_prompt", ""),
                    duration=shot.duration,
                )

            return shot_results

        except Exception as e:
            logger.error(f"批量分镜 prompt 生成失败: {e}")
            raise

    # =========================================================================
    # 辅助方法
    # =========================================================================

    def _build_entity_info(self, entity: Entity) -> str:
        """构建实体信息描述"""
        lines = [
            f"名称: {entity.name}",
            f"类型: {entity.type.value}",
            f"简介: {entity.brief}",
        ]

        if entity.type == EntityType.CHARACTER:
            char: Character = entity  # type: ignore
            if char.identity:
                lines.append(f"身份: {char.identity}")
            if char.gender:
                lines.append(f"性别: {char.gender}")
            if char.age:
                lines.append(f"年龄: {char.age}")
            if char.appearance:
                lines.append(f"外貌: {char.appearance}")
            if char.attire:
                lines.append(f"服装: {char.attire}")
            if char.demeanor:
                lines.append(f"气质: {char.demeanor}")

        elif entity.type == EntityType.SCENE:
            scene: Scene = entity  # type: ignore
            if scene.setting:
                lines.append(f"环境: {scene.setting}")
            if scene.atmosphere:
                lines.append(f"氛围: {scene.atmosphere}")
            if scene.key_elements:
                lines.append(f"元素: {', '.join(scene.key_elements)}")

        else:  # PROP
            prop: Prop = entity  # type: ignore
            if prop.description:
                lines.append(f"描述: {prop.description}")
            if prop.function:
                lines.append(f"用途: {prop.function}")

        if entity.evidence_excerpts:
            lines.append(f"原文依据: {'; '.join(entity.evidence_excerpts[:3])}")

        return "\n".join(lines)

    # =========================================================================
    # 用户反馈重生成
    # =========================================================================

    def regenerate_with_feedback(
        self,
        current_prompt: str,
        feedback: str,
    ) -> str:
        """
        根据用户反馈重新生成 prompt

        Args:
            current_prompt: 当前的 prompt
            feedback: 用户自然语言描述的偏好

        Returns:
            调整后的 prompt
        """
        if self.client is None:
            raise ValueError("regenerate_with_feedback requires LLM client")

        from .llm_client import call_llm_json

        user_prompt = f"""请根据用户反馈修改 prompt：

【当前 Prompt】
{current_prompt}

【用户反馈】
{feedback}

【要求】
1. 保持原 prompt 的基本结构和风格标签
2. 根据反馈调整具体描述
3. 输出完整的修改后 prompt

请输出 JSON 格式：
{{"new_prompt": "修改后的完整 prompt"}}"""

        result = call_llm_json(
            client=self.client,
            cfg=self.cfg,
            system_prompt="你是一位 AI 绘画提示词优化专家，根据用户反馈精准调整 prompt，保持专业性和一致性。",
            user_prompt=user_prompt,
            phase="prompt_regeneration",
            agent="PromptGenerator",
        )

        return result.get("new_prompt", current_prompt)
