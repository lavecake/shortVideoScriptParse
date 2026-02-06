"""Aggregator - 实体聚合和 ID 分配

代码层处理：
- 同名实体自动合并
- 分配前缀 ID (CHAR_xxx, SCENE_xxx, PROP_xxx)
- 构建 glossary_index
- 更新 shots 的 entity_refs 为 ID
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from .models import (
    Entity,
    EntityAgentOutput,
    EntityType,
    Episode,
    RawEntity,
    RawShot,
    Shot,
    ShotAgentOutput,
    create_entity_from_raw,
    generate_entity_id,
    generate_shot_id,
)

logger = logging.getLogger(__name__)


@dataclass
class AggregationResult:
    """聚合结果"""
    episode: Episode
    stats: dict = field(default_factory=dict)


class Aggregator:
    """实体聚合器"""

    def __init__(self):
        self._reset_counters()

    def _reset_counters(self) -> None:
        """重置所有计数器"""
        self._entity_counters = {
            EntityType.CHARACTER: 0,
            EntityType.SCENE: 0,
            EntityType.PROP: 0,
        }
        self._shot_counter = 0

    def aggregate(
        self,
        shot_output: ShotAgentOutput,
        entity_output: EntityAgentOutput,
        episode_index: int = 1,
        episode_title: str = "第一集",
    ) -> AggregationResult:
        """聚合分镜和实体输出"""
        logger.info("Aggregator: 开始聚合")

        episode = Episode(episode_index=episode_index, title=episode_title)

        # 处理实体：分配 ID，构建 glossary_index
        self._process_entities(entity_output.entities, episode)

        # 处理分镜：分配 ID，转换 entity_names 为 entity_refs
        for raw_shot in shot_output.shots:
            shot = self._convert_shot(raw_shot, episode.glossary_index)
            episode.shots.append(shot)

        stats = {
            "total_entities": len(episode.entities),
            "characters": episode.character_count,
            "scenes": episode.scene_count,
            "props": episode.prop_count,
            "shots": len(episode.shots),
        }

        logger.info(
            f"Aggregator: 聚合完成 - "
            f"{stats['characters']} 角色, "
            f"{stats['scenes']} 场景, "
            f"{stats['props']} 物品, "
            f"{stats['shots']} 分镜"
        )

        return AggregationResult(episode=episode, stats=stats)

    def _process_entities(self, entities: list[RawEntity], episode: Episode) -> None:
        """处理实体列表，分配 ID 并更新 episode"""
        processed_names: set[str] = set()

        for raw in entities:
            if raw.name in processed_names:
                continue
            processed_names.add(raw.name)

            entity_id = self._next_entity_id(raw.type)
            entity = create_entity_from_raw(raw, entity_id)
            episode.entities[entity_id] = entity

            # 更新 glossary_index
            episode.glossary_index[raw.name] = entity_id
            for alias in raw.aliases:
                episode.glossary_index[alias] = entity_id

    def _next_entity_id(self, entity_type: EntityType) -> str:
        """生成下一个实体 ID"""
        self._entity_counters[entity_type] += 1
        return generate_entity_id(entity_type, self._entity_counters[entity_type])

    def _next_shot_id(self) -> str:
        """生成下一个分镜 ID"""
        self._shot_counter += 1
        return generate_shot_id(self._shot_counter)

    def _convert_shot(self, raw: RawShot, glossary: dict[str, str]) -> Shot:
        """转换 RawShot 为 Shot，将实体名称转换为 ID"""
        entity_refs = []
        for name in raw.entity_names:
            if name in glossary:
                entity_refs.append(glossary[name])
            else:
                logger.debug(f"实体名称 '{name}' 未在 glossary 中找到")

        return Shot(
            id=self._next_shot_id(),
            sequence=raw.sequence,
            scene_heading=raw.scene_heading,
            visual_description=raw.visual_description,
            dialogue=raw.dialogue,
            entity_refs=entity_refs,
            evidence=raw.evidence,
            duration=raw.duration,
        )

    def reset_counters(self) -> None:
        """重置计数器（用于处理新集）"""
        self._reset_counters()
