"""InspoFlow v3 核心处理函数

将 pipeline 核心逻辑抽取为不依赖文件 I/O 的纯函数，供 CLI 和 API 共用。
"""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from .aggregator import Aggregator
from .agents import EntityAgent, EntityPreprocessor, ShotAgent, format_glossary
from .genre_presets import DEFAULT_GENRE
from .llm_client import create_client
from .models import (
    EntityMention,
    MetaOutput,
    PipelineConfig,
    PipelineResult,
    ProjectMeta,
    Statistics,
)
from .prompt_generator import PromptGenerator, PromptsOutput
from .validator import Validator

if TYPE_CHECKING:
    from .config import Config

logger = logging.getLogger(__name__)


@dataclass
class ProcessingResult:
    """核心处理结果"""
    pipeline_result: PipelineResult
    prompts: PromptsOutput


def extract_episode_title(text: str) -> str:
    """从文本第一行提取集数标题

    支持格式:
    - # 第一集
    - # 第1集
    - 第一集
    - Episode 1

    如果第一行不是集数格式，返回空字符串
    """
    first_line = text.strip().split("\n")[0].strip()

    # 移除 Markdown 标题符号
    if first_line.startswith("#"):
        first_line = first_line.lstrip("#").strip()

    # 检查是否是集数标题
    patterns = [
        r"^第.+集$",           # 第一集, 第1集
        r"^Episode\s*\d+$",    # Episode 1
        r"^EP\s*\d+$",         # EP01
    ]
    for pattern in patterns:
        if re.match(pattern, first_line, re.IGNORECASE):
            return first_line

    # 不是集数格式，返回空字符串
    return ""


def process_text(
    text: str,
    cfg: "Config",
    source_name: str = "api_input",
    episode_title: str | None = None,
    genre: str = DEFAULT_GENRE,
) -> ProcessingResult:
    """处理剧本文本（核心函数，不涉及文件 I/O）

    Args:
        text: 剧本文本内容
        cfg: 配置对象
        source_name: 来源名称（用于标识）
        episode_title: 集数标题（如果为 None，自动从文本提取）
        genre: 题材风格

    Returns:
        ProcessingResult 包含 pipeline_result 和 prompts
    """
    logger.info(f"开始处理文本: {len(text)} 字符")

    # 自动提取集数标题
    if episode_title is None:
        episode_title = extract_episode_title(text)
    if episode_title:
        logger.info(f"集数标题: {episode_title}")

    # 创建 LLM 客户端
    client = create_client(cfg)

    # 初始化 Pipeline 结果
    result = PipelineResult()
    result.meta.project = ProjectMeta(
        title=source_name,
        source_file=source_name,
        run_id=cfg.run_id or datetime.now().strftime("%Y%m%d-%H%M%S"),
        created_at=datetime.now().isoformat(),
    )
    result.meta.config = PipelineConfig(shot_style=cfg.shot_style)

    # =========================================================================
    # Phase 1: EntityPreprocessor - 前置实体提取
    # =========================================================================
    logger.info("=== Phase 1: 前置实体提取 ===")
    preprocessor = EntityPreprocessor(
        client=client,
        cfg=cfg,
    )
    preprocess_output = preprocessor.extract(
        episode_text=text,
        episode_title=episode_title,
    )

    # 生成名词表
    glossary = format_glossary(preprocess_output.entities)
    logger.info(f"生成名词表: {len(preprocess_output.entities)} 个实体")

    # =========================================================================
    # Phase 2: ShotAgent + EntityAgent - 并行执行
    # =========================================================================
    logger.info("=== Phase 2: 分镜提取 + 实体详情生成 (并行) ===")

    # 将 PreprocessEntity 转换为 EntityMention（EntityAgent 需要的格式）
    entities_for_detail = [
        EntityMention(
            name=e.name,
            type=e.type,
            aliases=e.aliases,
            is_named=True,
        )
        for e in preprocess_output.entities
    ]

    # 使用线程池并行执行（因为是 I/O 密集型的 API 调用）
    def run_shot_agent():
        shot_agent = ShotAgent(
            client=client,
            cfg=cfg,
            style=cfg.shot_style,
        )
        return shot_agent.extract(
            episode_text=text,
            episode_title=episode_title,
            glossary=glossary,
        )

    def run_entity_agent():
        entity_agent = EntityAgent(
            client=client,
            cfg=cfg,
        )
        return entity_agent.generate(
            entities_found=entities_for_detail,
            episode_text=text,
            episode_title=episode_title,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        shot_future = executor.submit(run_shot_agent)
        entity_future = executor.submit(run_entity_agent)

        shot_output = shot_future.result()
        entity_output = entity_future.result()

    logger.info(
        f"并行执行完成: {len(shot_output.shots)} 分镜, "
        f"{len(entity_output.entities)} 实体详情"
    )

    # =========================================================================
    # Phase 3: Aggregator - 聚合
    # =========================================================================
    logger.info("=== Phase 3: 聚合 ===")
    aggregator = Aggregator()
    agg_result = aggregator.aggregate(
        shot_output=shot_output,
        entity_output=entity_output,
        episode_title=episode_title,
    )

    # 添加到结果
    result.add_episode(agg_result.episode)

    # =========================================================================
    # Phase 4: PromptGenerator - 生成 Prompt（使用 LLM）
    # =========================================================================
    logger.info("=== Phase 4: Prompt 生成 ===")
    prompt_generator = PromptGenerator(
        genre=genre,
        llm_client=client,
        cfg=cfg,
        prompt_count=4,  # 每个实体生成 4 个 prompt 变体
    )
    prompts_output = prompt_generator.generate_all(
        entities=agg_result.episode.entities,
        shots=agg_result.episode.shots,
        episode_text=text,  # 传入原文用于上下文参考
    )
    logger.info(
        f"Prompt 生成完成: {len(prompts_output.entities)} 实体, "
        f"{len(prompts_output.shots)} 分镜"
    )

    # =========================================================================
    # Phase 5: Validator - 验证
    # =========================================================================
    logger.info("=== Phase 5: 验证 ===")
    validator = Validator()
    validation_result = validator.validate_pipeline_result(result)
    result.meta.validation = validation_result.to_validation_result()

    # =========================================================================
    # 更新统计信息
    # =========================================================================
    episode = agg_result.episode
    result.meta.statistics = Statistics(
        total_episodes=1,
        total_shots=episode.shot_count,
        total_characters=episode.character_count,
        total_scenes=episode.scene_count,
        total_props=episode.prop_count,
    )

    logger.info(
        f"处理完成: {episode.shot_count} 分镜, "
        f"{episode.character_count} 角色, "
        f"{episode.scene_count} 场景, "
        f"{episode.prop_count} 物品"
    )

    return ProcessingResult(
        pipeline_result=result,
        prompts=prompts_output,
    )
