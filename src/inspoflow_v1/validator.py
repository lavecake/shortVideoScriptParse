"""Validator - 最小验证

代码层验证：
- 响应是否正常
- JSON 是否完整有效
- 结构是否符合 schema
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from .models import Episode, PipelineResult, ValidationResult

logger = logging.getLogger(__name__)


@dataclass
class ValidatorResult:
    """验证结果"""
    passed: bool = True
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def add_warning(self, message: str) -> None:
        """添加警告"""
        self.warnings.append(message)

    def to_validation_result(self) -> ValidationResult:
        """转换为输出格式"""
        return ValidationResult(
            passed=self.passed,
            warnings=self.warnings + self.errors,
        )


class Validator:
    """最小验证器"""

    def validate_episode(self, episode: Episode) -> ValidatorResult:
        """验证单个 Episode"""
        result = ValidatorResult()
        episode_prefix = f"Episode {episode.episode_index}"

        # 基本结构检查
        if not episode.shots:
            result.add_warning(f"{episode_prefix}: 没有分镜")
        if not episode.entities:
            result.add_warning(f"{episode_prefix}: 没有实体")

        # 分镜完整性检查
        for shot in episode.shots:
            if not shot.visual_description:
                result.add_warning(f"Shot {shot.id}: 缺少视觉描述")
            if not shot.scene_heading:
                result.add_warning(f"Shot {shot.id}: 缺少场景标题")

        # 实体引用有效性检查
        entity_ids = set(episode.entities.keys())
        for shot in episode.shots:
            for ref in shot.entity_refs:
                if ref not in entity_ids:
                    result.add_warning(f"Shot {shot.id}: 引用了不存在的实体 {ref}")

        # 实体完整性检查
        for entity_id, entity in episode.entities.items():
            if not entity.name:
                result.add_warning(f"Entity {entity_id}: 缺少名称")
            if not entity.brief:
                result.add_warning(f"Entity {entity_id}: 缺少 brief 描述")
            if not entity.evidence_excerpts:
                result.add_warning(f"Entity {entity_id}: 缺少原文依据 evidence_excerpts")

        # 记录结果
        if result.warnings:
            preview = ", ".join(result.warnings[:3])
            logger.warning(f"验证发现 {len(result.warnings)} 个警告: {preview}...")
        else:
            logger.info("验证通过，无警告")

        return result

    def validate_pipeline_result(self, result: PipelineResult) -> ValidatorResult:
        """验证完整的 Pipeline 结果"""
        combined = ValidatorResult()

        for episode in result.episodes.values():
            episode_result = self.validate_episode(episode)
            combined.warnings.extend(episode_result.warnings)
            combined.errors.extend(episode_result.errors)

        if combined.errors:
            combined.passed = False

        return combined
