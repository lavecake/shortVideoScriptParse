"""ShotAgent - 分镜提取 Agent

从剧本/小说文本中提取分镜和实体名称。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..models import (
    EntityMention,
    Evidence,
    RawShot,
    ShotAgentOutput,
    ShotStyle,
    parse_entity_type,
)
from ..prompts import ShotPrompts

if TYPE_CHECKING:
    from openai import OpenAI
    from ..config import Config

logger = logging.getLogger(__name__)


@dataclass
class ShotAgent:
    """分镜提取 Agent"""

    client: "OpenAI | None"
    cfg: "Config"
    style: ShotStyle = ShotStyle.FAITHFUL

    def extract(
        self,
        episode_text: str,
        episode_title: str = "第一集",
        glossary: str | None = None,
    ) -> ShotAgentOutput:
        """从文本提取分镜和实体

        Args:
            episode_text: 剧本/小说文本
            episode_title: 集数标题
            glossary: 已知实体名词表（可选）

        Returns:
            ShotAgentOutput 包含 shots 和 entities_found
        """
        from ..llm_client import call_llm_json

        # 获取对应风格的 System Prompt
        system_prompt = ShotPrompts.get_system_prompt(self.style.value)
        user_prompt = ShotPrompts.user_prompt(
            episode_text=episode_text,
            glossary=glossary,
            episode_title=episode_title,
        )

        logger.info(f"ShotAgent: 开始提取分镜 (风格: {self.style.value})")

        # 调用 LLM
        result = call_llm_json(
            client=self.client,
            cfg=self.cfg,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            phase="shot_extraction",
            agent="ShotAgent",
        )

        # 解析输出
        output = self._parse_output(result)

        logger.info(
            f"ShotAgent: 提取完成 - {len(output.shots)} 个分镜"
        )

        return output

    def _parse_output(self, data: dict) -> ShotAgentOutput:
        """解析 LLM 输出为结构化对象"""
        shots = []
        entities_found = []

        # 解析分镜
        for i, shot_data in enumerate(data.get("shots", []), start=1):
            evidence = None
            if shot_data.get("evidence"):
                evidence = Evidence(
                    excerpt=shot_data["evidence"].get("excerpt", "")
                )

            shot = RawShot(
                sequence=shot_data.get("sequence", i),
                scene_heading=shot_data.get("scene_heading", ""),
                visual_description=shot_data.get("visual_description", ""),
                dialogue=shot_data.get("dialogue"),
                entity_names=shot_data.get("entity_names", []),
                evidence=evidence,
                duration=min(max(float(shot_data.get("duration", 3.0)), 1.0), 10.0),  # 限制 1-10 秒
            )
            shots.append(shot)

        # 解析实体
        for entity_data in data.get("entities_found", []):
            entity_type = parse_entity_type(entity_data.get("type", "character"))

            entity = EntityMention(
                name=entity_data.get("name", ""),
                aliases=entity_data.get("aliases", []),
                type=entity_type,
                is_named=entity_data.get("is_named", True),
            )
            entities_found.append(entity)

        return ShotAgentOutput(shots=shots, entities_found=entities_found)
