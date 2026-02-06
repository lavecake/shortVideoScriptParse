"""EntityAgent - 实体详情生成 Agent

为发现的实体生成详细的视觉描述（增强版 v2）。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..models import (
    EntityAgentOutput,
    EntityMention,
    RawEntity,
    parse_entity_type,
)
from ..prompts import EntityPrompts

if TYPE_CHECKING:
    from openai import OpenAI
    from ..config import Config

logger = logging.getLogger(__name__)


@dataclass
class EntityAgent:
    """实体详情生成 Agent"""

    client: "OpenAI | None"
    cfg: "Config"

    def generate(
        self,
        entities_found: list[EntityMention],
        episode_text: str,
        episode_title: str = "第一集",
    ) -> EntityAgentOutput:
        """为实体生成详细描述

        Args:
            entities_found: ShotAgent 发现的实体列表
            episode_text: 剧本/小说文本（用于查找描述）
            episode_title: 集数标题

        Returns:
            EntityAgentOutput 包含完整的实体详情
        """
        from ..llm_client import call_llm_json

        # 过滤掉无名实体（is_named=False）
        named_entities = [e for e in entities_found if e.is_named]

        if not named_entities:
            logger.info("EntityAgent: 没有需要生成详情的实体")
            return EntityAgentOutput(entities=[])

        # 构建实体名称列表
        entity_names = [
            {
                "name": e.name,
                "type": e.type.value,
                "aliases": e.aliases,
            }
            for e in named_entities
        ]

        system_prompt = EntityPrompts.SYSTEM
        user_prompt = EntityPrompts.user_prompt(
            entity_names=entity_names,
            episode_text=episode_text,
            episode_title=episode_title,
        )

        logger.info(f"EntityAgent: 开始生成 {len(named_entities)} 个实体的详情")

        # 调用 LLM
        result = call_llm_json(
            client=self.client,
            cfg=self.cfg,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            phase="entity_generation",
            agent="EntityAgent",
        )

        # 解析输出
        output = self._parse_output(result)

        logger.info(f"EntityAgent: 生成完成 - {len(output.entities)} 个实体")

        return output

    def _parse_output(self, data: dict) -> EntityAgentOutput:
        """解析 LLM 输出为结构化对象（v3 精简版）"""
        entities = []

        for entity_data in data.get("entities", []):
            entity_type = parse_entity_type(entity_data.get("type", "character"))

            # 解析 evidence_excerpts
            evidence_excerpts = entity_data.get("evidence_excerpts", [])

            entity = RawEntity(
                name=entity_data.get("name", ""),
                type=entity_type,
                aliases=entity_data.get("aliases", []),
                brief=entity_data.get("brief", ""),
                evidence_excerpts=evidence_excerpts,
                # === 角色专用字段 ===
                identity=entity_data.get("identity", ""),
                gender=entity_data.get("gender", ""),
                age=entity_data.get("age", ""),
                appearance=entity_data.get("appearance", ""),
                attire=entity_data.get("attire", ""),
                demeanor=entity_data.get("demeanor", ""),
                # === 场景专用字段 ===
                setting=entity_data.get("setting", ""),
                atmosphere=entity_data.get("atmosphere", ""),
                key_elements=entity_data.get("key_elements", []),
                # === 物品专用字段 ===
                description=entity_data.get("description", ""),
                function=entity_data.get("function", ""),
            )
            entities.append(entity)

        return EntityAgentOutput(entities=entities)
