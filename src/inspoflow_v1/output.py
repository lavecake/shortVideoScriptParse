"""Output - JSON 输出

输出四个文件：
- entities.json: 实体（按集组织）
- shots.json: 分镜（按集组织）
- meta.json: 项目信息 + 配置 + 验证
- prompts.json: 所有生成的 prompt（新增）
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, TYPE_CHECKING

from .models import (
    Entity,
    EntityType,
    Episode,
    MetaOutput,
    PipelineResult,
    Shot,
    Character,
    Scene,
    Prop,
)

if TYPE_CHECKING:
    from .prompt_generator import PromptsOutput

logger = logging.getLogger(__name__)


def _entity_to_dict(entity: Entity) -> dict[str, Any]:
    """将 Entity 转换为可序列化的字典（v3 精简版）"""
    result = {
        "id": entity.id,
        "type": entity.type.value,
        "name": entity.name,
        "aliases": entity.aliases,
        "brief": entity.brief,
        "evidence_excerpts": entity.evidence_excerpts,
    }

    # 类型特定字段
    if entity.type == EntityType.CHARACTER:
        char = entity  # type: Character
        result["identity"] = getattr(char, "identity", "")
        result["gender"] = getattr(char, "gender", "")
        result["age"] = getattr(char, "age", "")
        result["appearance"] = getattr(char, "appearance", "")
        result["attire"] = getattr(char, "attire", "")
        result["demeanor"] = getattr(char, "demeanor", "")
    elif entity.type == EntityType.SCENE:
        scene = entity  # type: Scene
        result["setting"] = getattr(scene, "setting", "")
        result["atmosphere"] = getattr(scene, "atmosphere", "")
        result["key_elements"] = getattr(scene, "key_elements", [])
    elif entity.type == EntityType.PROP:
        prop = entity  # type: Prop
        result["description"] = getattr(prop, "description", "")
        result["function"] = getattr(prop, "function", "")

    return result


def _shot_to_dict(shot: Shot) -> dict[str, Any]:
    """将 Shot 转换为可序列化的字典"""
    result = {
        "id": shot.id,
        "sequence": shot.sequence,
        "scene_heading": shot.scene_heading,
        "visual_description": shot.visual_description,
        "dialogue": shot.dialogue,
        "entity_refs": shot.entity_refs,
        "duration": shot.duration,
    }

    if shot.evidence:
        result["evidence"] = {"excerpt": shot.evidence.excerpt}

    return result


def _episode_entities_to_dict(episode: Episode) -> dict[str, Any]:
    """将 Episode 的实体部分转换为字典"""
    return {
        "title": episode.title,
        "entities": {
            eid: _entity_to_dict(entity)
            for eid, entity in episode.entities.items()
        },
        "glossary_index": episode.glossary_index,
    }


def _episode_shots_to_dict(episode: Episode) -> dict[str, Any]:
    """将 Episode 的分镜部分转换为字典"""
    return {
        "title": episode.title,
        "shot_count": episode.shot_count,
        "shots": [_shot_to_dict(shot) for shot in episode.shots],
    }


def _meta_to_dict(meta: MetaOutput) -> dict[str, Any]:
    """将 MetaOutput 转换为字典"""
    return {
        "project": {
            "title": meta.project.title,
            "source_file": meta.project.source_file,
            "run_id": meta.project.run_id,
            "created_at": meta.project.created_at,
        },
        "config": {
            "shot_style": meta.config.shot_style.value,
        },
        "statistics": {
            "total_episodes": meta.statistics.total_episodes,
            "total_shots": meta.statistics.total_shots,
            "total_characters": meta.statistics.total_characters,
            "total_scenes": meta.statistics.total_scenes,
            "total_props": meta.statistics.total_props,
        },
        "validation": {
            "passed": meta.validation.passed,
            "warnings": meta.validation.warnings,
        },
    }


def _prompts_output_to_dict(prompts: "PromptsOutput") -> dict[str, Any]:
    """将 PromptsOutput 转换为字典"""
    return {
        "genre": prompts.genre,
        "generated_at": prompts.generated_at,
        "negative_prompt": prompts.negative_prompt,
        "entities": {
            eid: {
                "id": ep.id,
                "name": ep.name,
                "type": ep.type,
                "asset_prompts": ep.asset_prompts,  # 多个 prompt 变体
                "identity_prompt": ep.identity_prompt,
            }
            for eid, ep in prompts.entities.items()
        },
        "shots": {
            sid: {
                "id": sp.id,
                "first_frame": sp.first_frame,
                "last_frame": sp.last_frame,
                "video_prompt": sp.video_prompt,
                "duration": sp.duration,
            }
            for sid, sp in prompts.shots.items()
        },
    }


class OutputWriter:
    """输出写入器"""

    def __init__(self, output_dir: Path | str):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def write(
        self,
        result: PipelineResult,
        prompts: "PromptsOutput | None" = None,
    ) -> dict[str, Path]:
        """写入所有输出文件

        Args:
            result: Pipeline 结果
            prompts: Prompt 生成结果（可选）

        Returns:
            写入的文件路径字典
        """
        episodes_dict = {
            str(idx): ep for idx, ep in result.episodes.items()
        }

        files = {
            "entities": self._write_json("entities.json", {
                "episodes": {
                    idx: _episode_entities_to_dict(ep)
                    for idx, ep in episodes_dict.items()
                },
            }),
            "shots": self._write_json("shots.json", {
                "episodes": {
                    idx: _episode_shots_to_dict(ep)
                    for idx, ep in episodes_dict.items()
                },
            }),
            "meta": self._write_json("meta.json", _meta_to_dict(result.meta)),
        }

        # 写入 prompts.json（如果有）
        if prompts is not None:
            files["prompts"] = self._write_json(
                "prompts.json",
                _prompts_output_to_dict(prompts),
            )

        logger.info(f"输出完成: {list(files.values())}")
        return files

    def write_prompts(self, prompts: "PromptsOutput") -> Path:
        """单独写入 prompts.json"""
        return self._write_json("prompts.json", _prompts_output_to_dict(prompts))

    def write_viewer_json(
        self,
        result: PipelineResult,
        prompts: "PromptsOutput | None" = None,
    ) -> Path:
        """生成整合版 viewer.json（单文件，前端阅读器使用）

        整合 meta + entities + shots + prompts 到一个文件
        """
        episodes_dict = {
            str(idx): ep for idx, ep in result.episodes.items()
        }

        viewer_data = {
            # Meta 信息
            "meta": _meta_to_dict(result.meta),

            # 实体（按集组织）
            "entities": {
                "episodes": {
                    idx: _episode_entities_to_dict(ep)
                    for idx, ep in episodes_dict.items()
                },
            },

            # 分镜（按集组织）
            "shots": {
                "episodes": {
                    idx: _episode_shots_to_dict(ep)
                    for idx, ep in episodes_dict.items()
                },
            },
        }

        # 添加 prompts（如果有）
        if prompts is not None:
            viewer_data["prompts"] = _prompts_output_to_dict(prompts)

        filepath = self._write_json("viewer.json", viewer_data)
        logger.info(f"生成整合版 viewer.json: {filepath}")
        return filepath

    def _write_json(self, filename: str, data: dict) -> Path:
        """写入单个 JSON 文件"""
        filepath = self.output_dir / filename
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.debug(f"写入: {filepath}")
        return filepath
