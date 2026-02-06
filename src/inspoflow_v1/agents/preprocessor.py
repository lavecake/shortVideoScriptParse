"""EntityPreprocessor - 前置实体提取 Agent

在分镜提取前，先提取所有实体名称和别名映射。
输出用于：
1. 为 ShotAgent 提供名词表（规范实体引用）
2. 为 EntityAgent 提供完整实体列表（生成详情）
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..models import (
    PreprocessEntity,
    PreprocessOutput,
    parse_entity_type,
)
from ..prompts import PreprocessPrompts

if TYPE_CHECKING:
    from openai import OpenAI
    from ..config import Config

logger = logging.getLogger(__name__)


@dataclass
class EntityPreprocessor:
    """前置实体提取 Agent"""

    client: "OpenAI | None"
    cfg: "Config"

    def extract(
        self,
        episode_text: str,
        episode_title: str = "第一集",
    ) -> PreprocessOutput:
        """从文本提取实体名称和别名

        Args:
            episode_text: 剧本/小说文本
            episode_title: 集数标题

        Returns:
            PreprocessOutput 包含实体列表和剧情概要
        """
        from ..llm_client import call_llm_json

        system_prompt = PreprocessPrompts.SYSTEM
        user_prompt = PreprocessPrompts.user_prompt(
            episode_text=episode_text,
            episode_title=episode_title,
        )

        logger.info("EntityPreprocessor: 开始前置实体提取")

        # 调用 LLM
        result = call_llm_json(
            client=self.client,
            cfg=self.cfg,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            phase="entity_preprocess",
            agent="EntityPreprocessor",
        )

        # 解析输出
        output = self._parse_output(result)

        # 统计
        chars = sum(1 for e in output.entities if e.type.value == "character")
        scenes = sum(1 for e in output.entities if e.type.value == "scene")
        props = sum(1 for e in output.entities if e.type.value == "prop")

        logger.info(
            f"EntityPreprocessor: 提取完成 - {chars} 角色, {scenes} 场景, {props} 物品"
        )

        return output

    def _parse_output(self, data: dict) -> PreprocessOutput:
        """解析 LLM 输出为结构化对象"""
        entities = []

        for entity_data in data.get("entities", []):
            entity_type = parse_entity_type(entity_data.get("type", "character"))

            entity = PreprocessEntity(
                name=entity_data.get("name", ""),
                type=entity_type,
                aliases=entity_data.get("aliases", []),
            )
            entities.append(entity)

        return PreprocessOutput(
            entities=entities,
            summary=data.get("summary", ""),
        )


def format_glossary(entities: list[PreprocessEntity]) -> str:
    """将实体列表格式化为名词表文本

    Args:
        entities: PreprocessEntity 列表

    Returns:
        格式化的名词表文本，用于 ShotAgent 的 user_prompt
    """
    chars = [e for e in entities if e.type.value == "character"]
    scenes = [e for e in entities if e.type.value == "scene"]
    props = [e for e in entities if e.type.value == "prop"]

    lines = []

    if chars:
        lines.append("## 角色")
        for e in chars:
            aliases = f" ({', '.join(e.aliases)})" if e.aliases else ""
            lines.append(f"- {e.name}{aliases}")

    if scenes:
        lines.append("\n## 场景")
        for e in scenes:
            aliases = f" ({', '.join(e.aliases)})" if e.aliases else ""
            lines.append(f"- {e.name}{aliases}")

    if props:
        lines.append("\n## 物品")
        for e in props:
            aliases = f" ({', '.join(e.aliases)})" if e.aliases else ""
            lines.append(f"- {e.name}{aliases}")

    return "\n".join(lines)
