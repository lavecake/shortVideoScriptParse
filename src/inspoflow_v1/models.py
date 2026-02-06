"""InspoFlow v3 数据模型

设计原则:
- 以集 (episode) 为处理单位
- 半结构化输出，LLM 稳定
- Evidence 只有 excerpt，代码层定位坐标
- 前缀式 ID: CHAR_xxx, SCENE_xxx, PROP_xxx
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


# ============================================================
# 枚举类型
# ============================================================

class EntityType(str, Enum):
    """实体类型"""
    CHARACTER = "character"
    SCENE = "scene"
    PROP = "prop"


class ShotStyle(str, Enum):
    """分镜风格"""
    FAITHFUL = "faithful"    # 忠实还原
    CREATIVE = "creative"    # 创意发挥


# ============================================================
# 基础数据结构
# ============================================================

@dataclass(slots=True)
class Evidence:
    """原文依据 (v3: 只有 excerpt，无坐标)"""
    excerpt: str


# ============================================================
# 实体模型 (Entity)
# ============================================================

@dataclass
class Entity:
    """实体基类 v3"""
    id: str                              # CHAR_xxx / SCENE_xxx / PROP_xxx
    type: EntityType
    name: str                            # 主名称
    aliases: list[str] = field(default_factory=list)  # 别名列表
    brief: str = ""                      # 一句话描述（名词表用）
    evidence_excerpts: list[str] = field(default_factory=list)  # 原文依据片段


@dataclass
class Character(Entity):
    """角色实体（v3 精简版）"""
    # 基础信息
    identity: str = ""                   # 身份/职业（如"保安"、"曹国公世子"）
    gender: str = ""                     # 性别
    age: str = ""                        # 年龄描述

    # 外貌和服装（整合字段）
    appearance: str = ""                 # 外貌特征（整合体型、面部、发型等）
    attire: str = ""                     # 服装妆造（整合服装、配饰、妆容）
    demeanor: str = ""                   # 气质姿态

    def __post_init__(self):
        self.type = EntityType.CHARACTER


@dataclass
class Scene(Entity):
    """场景实体（v3 精简版）"""
    setting: str = ""                    # 环境描述（整合建筑、布局、材质）
    atmosphere: str = ""                 # 氛围和光线
    key_elements: list[str] = field(default_factory=list)  # 关键元素

    def __post_init__(self):
        self.type = EntityType.SCENE


@dataclass
class Prop(Entity):
    """物品实体（v3 精简版）"""
    description: str = ""                # 物品描述（整合形状、材质、颜色、细节）
    function: str = ""                   # 功能/用途

    def __post_init__(self):
        self.type = EntityType.PROP


# ============================================================
# 分镜模型 (Shot)
# ============================================================

@dataclass
class Shot:
    """分镜"""
    id: str                              # SHOT_xxx
    sequence: int                        # 集内顺序
    scene_heading: str                   # 场景标题 (如: 山边小村 韩立家卧室 夜)
    visual_description: str              # 视觉描述
    dialogue: str | None = None          # 对白
    entity_refs: list[str] = field(default_factory=list)  # 实体 ID 列表
    evidence: Evidence | None = None     # 原文依据
    duration: float = 3.0                # 镜头时长（秒，1-10）


# ============================================================
# Preprocessor 输出模型
# ============================================================

@dataclass
class PreprocessEntity:
    """前置提取的实体（仅名称和别名）"""
    name: str                            # 主名称
    type: EntityType                     # 类型
    aliases: list[str] = field(default_factory=list)  # 别名列表


@dataclass
class PreprocessOutput:
    """EntityPreprocessor 完整输出"""
    entities: list[PreprocessEntity] = field(default_factory=list)
    summary: str = ""                    # 剧情概要


# ============================================================
# ShotAgent 输出模型
# ============================================================

@dataclass
class EntityMention:
    """ShotAgent 输出的实体提及"""
    name: str                            # 规范名称
    aliases: list[str] = field(default_factory=list)  # 本段中的别名
    type: EntityType = EntityType.CHARACTER
    is_named: bool = True                # 是否有明确名字（false = 无名角色如"老者"）


@dataclass
class RawShot:
    """ShotAgent 输出的原始分镜（ID 待分配）"""
    sequence: int
    scene_heading: str
    visual_description: str
    dialogue: str | None = None
    entity_names: list[str] = field(default_factory=list)  # 实体名称（待转换为 ID）
    evidence: Evidence | None = None
    duration: float = 3.0                # 镜头时长（秒，1-10）


@dataclass
class ShotAgentOutput:
    """ShotAgent 完整输出"""
    shots: list[RawShot] = field(default_factory=list)
    entities_found: list[EntityMention] = field(default_factory=list)


# ============================================================
# EntityAgent 输出模型
# ============================================================

@dataclass
class RawEntity:
    """EntityAgent 输出的原始实体（v3 精简版，ID 待分配）"""
    name: str
    type: EntityType
    aliases: list[str] = field(default_factory=list)
    brief: str = ""
    evidence_excerpts: list[str] = field(default_factory=list)  # 原文依据片段

    # === 角色专用字段 ===
    identity: str = ""                   # 身份/职业
    gender: str = ""
    age: str = ""
    appearance: str = ""                 # 外貌特征（整合）
    attire: str = ""                     # 服装妆造（整合）
    demeanor: str = ""

    # === 场景专用字段 ===
    setting: str = ""                    # 环境描述（整合）
    atmosphere: str = ""
    key_elements: list[str] = field(default_factory=list)

    # === 物品专用字段 ===
    description: str = ""                # 物品描述（整合）
    function: str = ""


@dataclass
class EntityAgentOutput:
    """EntityAgent 完整输出"""
    entities: list[RawEntity] = field(default_factory=list)


# ============================================================
# Episode 模型
# ============================================================

@dataclass
class Episode:
    """集（处理单位）"""
    episode_index: int                   # 集序号（从 1 开始）
    title: str = ""                      # 集标题
    entities: dict[str, Entity] = field(default_factory=dict)  # id -> Entity
    shots: list[Shot] = field(default_factory=list)
    glossary_index: dict[str, str] = field(default_factory=dict)  # name/alias -> id

    @property
    def shot_count(self) -> int:
        return len(self.shots)

    @property
    def character_count(self) -> int:
        return sum(1 for e in self.entities.values() if e.type == EntityType.CHARACTER)

    @property
    def scene_count(self) -> int:
        return sum(1 for e in self.entities.values() if e.type == EntityType.SCENE)

    @property
    def prop_count(self) -> int:
        return sum(1 for e in self.entities.values() if e.type == EntityType.PROP)


# ============================================================
# 输出模型
# ============================================================

@dataclass
class ProjectMeta:
    """项目元信息"""
    title: str = ""
    source_file: str = ""
    run_id: str = ""
    created_at: str = ""


@dataclass
class PipelineConfig:
    """流水线配置"""
    shot_style: ShotStyle = ShotStyle.FAITHFUL


@dataclass
class Statistics:
    """统计信息"""
    total_episodes: int = 0
    total_shots: int = 0
    total_characters: int = 0
    total_scenes: int = 0
    total_props: int = 0


@dataclass
class ValidationResult:
    """验证结果（最小验证）"""
    passed: bool = True
    warnings: list[str] = field(default_factory=list)


@dataclass
class MetaOutput:
    """meta.json 输出结构"""
    schema_version: str = "v2"
    project: ProjectMeta = field(default_factory=ProjectMeta)
    config: PipelineConfig = field(default_factory=PipelineConfig)
    statistics: Statistics = field(default_factory=Statistics)
    validation: ValidationResult = field(default_factory=ValidationResult)


# ============================================================
# Pipeline 结果
# ============================================================

@dataclass
class PipelineResult:
    """Pipeline 完整输出"""
    episodes: dict[int, Episode] = field(default_factory=dict)  # episode_index -> Episode
    meta: MetaOutput = field(default_factory=MetaOutput)

    def get_episode(self, index: int) -> Episode | None:
        return self.episodes.get(index)

    def add_episode(self, episode: Episode) -> None:
        self.episodes[episode.episode_index] = episode


# ============================================================
# 辅助函数
# ============================================================

def generate_entity_id(entity_type: EntityType, index: int) -> str:
    """生成实体 ID"""
    prefix_map = {
        EntityType.CHARACTER: "CHAR",
        EntityType.SCENE: "SCENE",
        EntityType.PROP: "PROP",
    }
    prefix = prefix_map[entity_type]
    return f"{prefix}_{index:03d}"


def generate_shot_id(index: int) -> str:
    """生成分镜 ID"""
    return f"SHOT_{index:03d}"


def parse_entity_type(type_str: str) -> EntityType:
    """解析实体类型字符串"""
    type_map = {
        "character": EntityType.CHARACTER,
        "scene": EntityType.SCENE,
        "prop": EntityType.PROP,
    }
    return type_map.get(type_str.lower(), EntityType.CHARACTER)


def create_entity_from_raw(raw: RawEntity, entity_id: str) -> Entity:
    """从 RawEntity 创建 Entity（v3 精简版）"""
    if raw.type == EntityType.CHARACTER:
        return Character(
            id=entity_id,
            type=raw.type,
            name=raw.name,
            aliases=raw.aliases,
            brief=raw.brief,
            evidence_excerpts=raw.evidence_excerpts,
            identity=raw.identity,
            gender=raw.gender,
            age=raw.age,
            appearance=raw.appearance,
            attire=raw.attire,
            demeanor=raw.demeanor,
        )
    elif raw.type == EntityType.SCENE:
        return Scene(
            id=entity_id,
            type=raw.type,
            name=raw.name,
            aliases=raw.aliases,
            brief=raw.brief,
            evidence_excerpts=raw.evidence_excerpts,
            setting=raw.setting,
            atmosphere=raw.atmosphere,
            key_elements=raw.key_elements,
        )
    else:  # PROP
        return Prop(
            id=entity_id,
            type=raw.type,
            name=raw.name,
            aliases=raw.aliases,
            brief=raw.brief,
            evidence_excerpts=raw.evidence_excerpts,
            description=raw.description,
            function=raw.function,
        )
