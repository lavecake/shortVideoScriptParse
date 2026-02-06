# InspoFlow v1 技术架构文档

> 本文档详细解释 InspoFlow v1 的代码架构设计，从整体到局部，涵盖设计思路、模块职责、数据流向和优化方案。

> 注意：自 2026-02-06 起，本仓库不再提供 FastAPI/uvicorn Web API 服务（相关代码已删除），仅保留 CLI + DB Worker；文档中 Web API 章节属于历史内容，后续会逐步更新。

---

## 目录

1. [项目概述](#1-项目概述)
2. [整体架构](#2-整体架构)
3. [核心数据模型](#3-核心数据模型)
4. [Pipeline 执行流程](#4-pipeline-执行流程)
5. [Agent 模块设计](#5-agent-模块设计)
6. [Prompt 工程设计](#6-prompt-工程设计)
7. [LLM 客户端封装](#7-llm-客户端封装)
8. [题材风格系统](#8-题材风格系统)
9. [配置管理](#9-配置管理)
10. [输出系统](#10-输出系统)
11. [Web API](#11-web-api)
12. [优化策略](#12-优化策略)

---

## 1. 项目概述

### 1.1 产品定位

InspoFlow 是一个 **AI 漫剧/短剧分镜生产工具**，核心功能是将剧本/小说文本自动解析为：

- **设定库**：角色、场景、物品的结构化数据
- **分镜列表**：按剧情拆分的分镜序列
- **AI 绘画 Prompt**：用于 Stable Diffusion / Midjourney 的英文提示词

### 1.2 设计目标

| 目标 | 实现方式 |
|------|----------|
| **低 LLM 调用成本** | 仅 7 次 LLM 调用完成全流程 |
| **高质量输出** | 精心设计的 Prompt 工程 |
| **多提供商支持** | Vertex AI / OpenRouter / AnyAIGC / 火山引擎 无缝切换 |
| **Web API 支持** | FastAPI RESTful 接口，支持同步/异步处理 |
| **可扩展性** | 模块化 Agent 设计 |
| **数据一致性** | 统一的数据模型和 ID 系统 |

### 1.3 技术栈

```
Python 3.12+
├── openai         # OpenAI 兼容 API 调用
├── requests       # Vertex AI REST API
├── json-repair    # LLM JSON 输出修复
├── tomllib        # TOML 配置解析
├── fastapi        # Web API 框架
├── uvicorn        # ASGI 服务器
└── httpx          # 异步 HTTP 客户端
```

---

## 2. 整体架构

### 2.1 模块结构

```
src/inspoflow_v1/
├── __init__.py             # 包入口
├── __main__.py             # 命令行入口
├── cli.py                  # 参数解析
├── config.py               # 配置管理
├── core.py                 # ★ 核心处理函数（供 CLI 和 API 共用）
├── pipeline.py             # ★ 主流程编排（文件 I/O）
├── models.py               # ★ 数据模型定义
├── llm_client.py           # ★ LLM 调用封装
├── prompts.py              # ★ Prompt 模板管理
├── prompt_generator.py     # ★ AI 绘画 Prompt 生成
├── aggregator.py           # 实体聚合 & ID 分配
├── validator.py            # 数据验证
├── output.py               # JSON 输出
├── io.py                   # 文件 I/O
├── json_utils.py           # JSON 解析工具
├── genre_presets.py        # 题材风格预设
├── agents/                 # Agent 模块
│   ├── __init__.py
│   ├── preprocessor.py     # EntityPreprocessor
│   ├── shot_agent.py       # ShotAgent
│   └── entity_agent.py     # EntityAgent
└── api/                    # ★ Web API 模块
    ├── __init__.py
    ├── app.py              # FastAPI 应用入口
    ├── routes.py           # API 路由
    ├── schemas.py          # Pydantic 请求/响应模型
    └── tasks.py            # 后台任务管理
```

### 2.2 数据流向

```
输入文本 (.txt)
       │
       ▼
┌──────────────────────────────────────────────────────────┐
│                     Pipeline (pipeline.py)                │
│                                                           │
│  ┌─────────────────┐                                      │
│  │ EntityPreprocessor │ ← LLM 调用 #1                     │
│  │   前置实体提取      │                                   │
│  └────────┬────────┘                                      │
│           │ PreprocessOutput (实体名词表)                  │
│           ▼                                               │
│  ┌────────────────────────────────────────────┐           │
│  │          并行执行 (ThreadPoolExecutor)       │          │
│  │                                             │          │
│  │  ┌───────────┐        ┌────────────┐       │          │
│  │  │ ShotAgent │        │ EntityAgent │       │          │
│  │  │ LLM #2    │        │ LLM #3      │       │          │
│  │  └─────┬─────┘        └──────┬─────┘       │          │
│  │        │                     │              │          │
│  └────────┼─────────────────────┼──────────────┘          │
│           │                     │                         │
│           ▼                     ▼                         │
│  ┌─────────────────────────────────────────┐              │
│  │           Aggregator (无 LLM)            │             │
│  │   实体合并 + ID 分配 + glossary 构建      │             │
│  └────────────────┬────────────────────────┘              │
│                   │ Episode (entities + shots)            │
│                   ▼                                       │
│  ┌─────────────────────────────────────────┐              │
│  │         PromptGenerator                  │             │
│  │   LLM #4 (角色) + #5 (场景)             │             │
│  │   LLM #6 (物品) + #7 (分镜)             │             │
│  └────────────────┬────────────────────────┘              │
│                   │ PromptsOutput                         │
│                   ▼                                       │
│  ┌─────────────────────────────────────────┐              │
│  │           Validator (无 LLM)             │             │
│  └────────────────┬────────────────────────┘              │
│                   │                                       │
│                   ▼                                       │
│  ┌─────────────────────────────────────────┐              │
│  │           OutputWriter                   │             │
│  │   entities.json, shots.json, meta.json  │             │
│  │   prompts.json, viewer.json             │             │
│  └─────────────────────────────────────────┘              │
└──────────────────────────────────────────────────────────┘
```

---

## 3. 核心数据模型

### 3.1 设计原则

`models.py` 定义了系统中所有的数据结构，遵循以下原则：

1. **以集 (Episode) 为处理单位**：每次处理一集剧本
2. **前缀式 ID 系统**：`CHAR_001`, `SCENE_001`, `PROP_001`, `SHOT_001`
3. **半结构化输出**：LLM 输出 JSON，代码层处理坐标定位
4. **Evidence 简化**：只保留 excerpt，不存储行号（避免 LLM 计算偏差）

### 3.2 实体类型继承

```python
@dataclass
class Entity:
    """实体基类"""
    id: str                   # CHAR_xxx / SCENE_xxx / PROP_xxx
    type: EntityType          # CHARACTER / SCENE / PROP
    name: str                 # 主名称
    aliases: list[str]        # 别名列表
    brief: str                # 一句话描述
    evidence_excerpts: list[str]  # 原文依据

@dataclass
class Character(Entity):
    """角色实体 (v3 精简版)"""
    identity: str    # 身份/职业 (如"保安"、"曹国公世子")
    gender: str      # 性别
    age: str         # 年龄描述
    appearance: str  # 外貌特征 (整合描述)
    attire: str      # 服装妆造 (整合描述)
    demeanor: str    # 气质姿态

@dataclass
class Scene(Entity):
    """场景实体 (v3 精简版)"""
    setting: str              # 环境描述
    atmosphere: str           # 氛围和光线
    key_elements: list[str]   # 关键元素

@dataclass
class Prop(Entity):
    """物品实体 (v3 精简版)"""
    description: str  # 物品描述
    function: str     # 功能/用途
```

### 3.3 v3 字段压缩说明

| 类型 | 原字段数 | 压缩后 | 策略 |
|------|---------|--------|------|
| Character | 12 | 6 | 外貌/服装整合为单字段；移除 personality |
| Scene | 6 | 3 | 建筑/布局/材质整合为 setting |
| Prop | 7 | 2 | 形状/材质/颜色整合为 description |

**设计意图**：减少 LLM 输出 token 数，降低 JSON 解析复杂度，同时保持足够的视觉描述信息。

### 3.4 分镜模型

```python
@dataclass
class Shot:
    """分镜"""
    id: str                    # SHOT_001
    sequence: int              # 集内顺序 (1-based)
    scene_heading: str         # 场景标题 (如: 王府 书房 内 夜)
    visual_description: str    # 视觉描述
    dialogue: str | None       # 对白 (可选)
    entity_refs: list[str]     # 实体 ID 引用
    evidence: Evidence | None  # 原文依据
    duration: float            # 镜头时长 (1-10秒)
```

### 3.5 流水线中间数据模型

系统定义了多个中间数据结构，用于 Agent 之间的数据传递：

| 模型 | 来源 | 用途 |
|------|------|------|
| `PreprocessEntity` | EntityPreprocessor | 仅名称+别名，用于生成名词表 |
| `RawShot` | ShotAgent | 分镜原始数据，entity_names 待转换 |
| `RawEntity` | EntityAgent | 实体完整数据，ID 待分配 |
| `EntityMention` | ShotAgent | 分镜中提及的实体，is_named 标记是否有名 |

---

## 4. Pipeline 执行流程

### 4.1 主函数设计 (`pipeline.py`)

```python
def run(
    input_file: Path | str,
    cfg: Config,
    episode_title: str | None = None,
    verbose_log: bool = False,
    genre: str = DEFAULT_GENRE,
) -> PipelineResult:
```

**执行阶段**：

| Phase | 模块 | LLM 调用 | 说明 |
|-------|------|----------|------|
| 1 | EntityPreprocessor | 1 次 | 前置实体提取，生成名词表 |
| 2 | ShotAgent + EntityAgent | 2 次 (并行) | 分镜提取 + 实体详情 |
| 3 | Aggregator | 0 次 | 实体合并、ID 分配 |
| 4 | PromptGenerator | 4 次 | 批量生成 AI 绘画 Prompt |
| 5 | Validator | 0 次 | 数据完整性校验 |
| 6 | OutputWriter | 0 次 | 输出 JSON 文件 |

### 4.2 集数标题提取

```python
def _extract_episode_title(text: str) -> str:
    """从文本第一行提取集数标题"""
    first_line = text.strip().split("\n")[0].strip()

    # 移除 Markdown 标题符号
    if first_line.startswith("#"):
        first_line = first_line.lstrip("#").strip()

    # 支持的格式
    patterns = [
        r"^第.+集$",          # 第一集, 第1集
        r"^Episode\s*\d+$",   # Episode 1
        r"^EP\s*\d+$",        # EP01
    ]
    for pattern in patterns:
        if re.match(pattern, first_line, re.IGNORECASE):
            return first_line

    return ""  # 不匹配则返回空字符串
```

### 4.3 并行执行优化

Phase 2 使用 `ThreadPoolExecutor` 并行执行 ShotAgent 和 EntityAgent：

```python
with ThreadPoolExecutor(max_workers=2) as executor:
    shot_future = executor.submit(run_shot_agent)
    entity_future = executor.submit(run_entity_agent)

    shot_output = shot_future.result()
    entity_output = entity_future.result()
```

**设计考量**：
- 两个 Agent 相互独立，无数据依赖
- I/O 密集型任务（API 调用），线程并行有效
- 减少总耗时约 30-40%

---

## 5. Agent 模块设计

### 5.1 EntityPreprocessor

**职责**：从原文提取所有实体的名称和别名，生成名词表。

**文件**：`agents/preprocessor.py`

```python
@dataclass
class EntityPreprocessor:
    client: Ark
    cfg: Config

    def extract(self, episode_text: str, episode_title: str) -> PreprocessOutput:
        # 调用 LLM
        result = call_llm_json(
            client=self.client,
            cfg=self.cfg,
            system_prompt=PreprocessPrompts.SYSTEM,
            user_prompt=PreprocessPrompts.user_prompt(episode_text, episode_title),
            phase="entity_preprocess",
            agent="EntityPreprocessor",
        )
        return self._parse_output(result)
```

**输出结构**：
```json
{
  "entities": [
    {"name": "张三", "type": "character", "aliases": ["张公子"]},
    {"name": "王府", "type": "scene", "aliases": []},
    {"name": "玉佩", "type": "prop", "aliases": []}
  ],
  "summary": "剧情概要..."
}
```

**名词表格式化**：
```python
def format_glossary(entities: list[PreprocessEntity]) -> str:
    """生成供 ShotAgent 使用的名词表"""
    # 输出格式:
    # ## 角色
    # - 张三 (张公子)
    # ## 场景
    # - 王府
```

### 5.2 ShotAgent

**职责**：从原文提取分镜列表，支持两种风格。

**文件**：`agents/shot_agent.py`

```python
@dataclass
class ShotAgent:
    client: Ark
    cfg: Config
    style: ShotStyle = ShotStyle.FAITHFUL

    def extract(
        self,
        episode_text: str,
        episode_title: str,
        glossary: str | None = None,
    ) -> ShotAgentOutput:
        # 根据风格选择 System Prompt
        system_prompt = ShotPrompts.get_system_prompt(self.style.value)
        user_prompt = ShotPrompts.user_prompt(
            episode_text=episode_text,
            glossary=glossary,
            episode_title=episode_title,
        )
        ...
```

**两种分镜风格**：

| 风格 | 特点 | 适用场景 |
|------|------|----------|
| `faithful` | 忠实还原原文，不添加内容 | 影视改编、完整还原 |
| `creative` | 添加爽点标注、现代 OS 旁白 | 漫剧/短剧制作 |

**时长限制**：
```python
duration=min(max(float(shot_data.get("duration", 3.0)), 1.0), 10.0)
# 限制在 1-10 秒范围内
```

### 5.3 EntityAgent

**职责**：为发现的实体生成详细的视觉描述。

**文件**：`agents/entity_agent.py`

**身份语义推理规则**：

EntityAgent 的 Prompt 设计允许从身份推理服装：

```
✅ 允许的推理（高可信度）：
- "保安" → 保安制服
- "皇帝" → 龙袍、冕冠
- "曹国公世子" → 贵族服饰

❌ 禁止的推理（主观臆测）：
- 性格推测外貌
- 无依据的具体细节（疤痕、胎记等）
```

**穿越角色拆分规则**：

当同一角色在不同状态下有明显不同的视觉设计时，必须拆分为独立实体：

```
例：现代人「郑乾」穿越成明朝「李景隆」
  → 分为两个角色：
    - 郑乾：现代青年、现代服装、外卖员/保安
    - 李景隆：明朝贵族、古装、曹国公世子
```

---

## 6. Prompt 工程设计

### 6.1 Prompt 管理策略

`prompts.py` 集中管理所有 Prompt 模板，采用类组织方式：

```python
class PreprocessPrompts:
    """前置实体提取 Prompt"""
    SYSTEM = """..."""

    @staticmethod
    def user_prompt(episode_text: str, episode_title: str) -> str:
        ...

class ShotPrompts:
    """分镜提取 Prompt"""
    SYSTEM_FAITHFUL = """..."""
    SYSTEM_CREATIVE = """..."""

    @staticmethod
    def user_prompt(episode_text: str, glossary: str, episode_title: str) -> str:
        ...

class EntityPrompts:
    """实体详情 Prompt"""
    SYSTEM = """..."""

    @staticmethod
    def user_prompt(entity_names: list, episode_text: str, episode_title: str) -> str:
        ...
```

### 6.2 JSON 输出强制

每个 System Prompt 末尾都包含 JSON 格式提醒：

```python
JSON_FORMAT_REMINDER = """
【输出格式要求】
1. 必须输出完整有效的 JSON
2. 不要使用 Markdown 代码块包裹
3. 确保所有括号正确闭合
4. 字符串内的引号需要转义
"""
```

### 6.3 分镜 Prompt 核心设计

**faithful 风格核心指令**：

```
# 核心要求【必须遵守】

## 1. 分镜数量要求
- 每1000字原文至少生成5-8个分镜
- 不要过度压缩，每个重要情节都应有独立分镜

## 2. 对白完整性【关键】
- 原文中的重要对白必须完整保留
- 禁止将多段对话合并成一个概括性描述
- 对白格式：`角色名（情绪）："完整原文对白"`
```

**creative 风格核心指令**：

```
# 第一优先级：基础分镜要求【必须遵守】

## 5. 爽点标注（每个镜头必须有）
在 visual_description 末尾标注：`（爽点类型：一句话解释）`

爽点类型库：
- 位阶爽点：全员下跪唯我能站
- 护短爽点：背靠大佬的极致安全感
- 利益爆炸：通过操作实现阶级跃迁
- 腹黑爽点：玩弄权力者于股掌之间
...
```

### 6.4 PromptGenerator 设计

**文件**：`prompt_generator.py`

PromptGenerator 负责将中文实体/分镜描述转换为英文 AI 绘画 Prompt。

**批量处理策略**：

```python
def generate_all(self, entities, shots, episode_text) -> PromptsOutput:
    # 按类型分组，每类型 1 次 LLM 调用
    if characters:
        char_results = self._generate_batch_entity_prompts(characters, "character", ...)
    if scenes:
        scene_results = self._generate_batch_entity_prompts(scenes, "scene", ...)
    if props:
        prop_results = self._generate_batch_entity_prompts(props, "prop", ...)

    # 分镜批量处理 (1 次 LLM 调用)
    shot_results = self._generate_batch_shot_prompts(shots, entities, ...)

    # 总计: 4 次 LLM 调用
```

**实体 Prompt 结构**：

```python
@dataclass
class EntityPromptResult:
    id: str
    name: str
    type: str
    asset_prompts: list[str]  # 4 个 prompt 变体
    identity_prompt: str      # 身份锚点（分镜一致性用）
```

**分镜 Prompt 结构**：

```python
@dataclass
class ShotPromptResult:
    id: str
    first_frame: str    # 首帧图片 prompt
    last_frame: str     # 尾帧图片 prompt
    video_prompt: str   # 视频生成 prompt (运动+运镜)
    duration: float     # 镜头时长
```

### 6.5 Video Prompt 优化

视频 Prompt 采用「运动描述 + 运镜描述」公式：

```
video_prompt = 运动描述 + 运镜描述

运动描述示例：
✅ "slowly lifts hand, expression shifts from confusion to clarity"
❌ "Li Jinglong stares into mirror with confused expression" (重复首帧)

运镜指令：
- 推进: camera slowly pushes in
- 拉远: camera pulls back
- 跟拍: tracking shot following subject
- 固定: static shot

时长适配：
- 1-3秒: 单一动作 + 固定镜头
- 4-6秒: 动作序列 + 镜头运动
- 7-10秒: 完整变化 + 复杂运镜
```

---

## 7. LLM 客户端封装

### 7.1 多提供商支持

**文件**：`llm_client.py`

支持四种 LLM 提供商无缝切换：

| 提供商 | 调用方式 | 特点 |
|--------|----------|------|
| Vertex AI | REST API (`requests`) | 最快 (152 TPS) |
| OpenRouter | OpenAI SDK | 兼容性好 |
| AnyAIGC | OpenAI SDK | 代理服务 (84 TPS) |
| 火山引擎 | OpenAI SDK | 国内可用 |

### 7.2 Vertex AI 集成

```python
def _call_vertex_ai(cfg: Config, messages: list[dict]) -> tuple[str, int, int]:
    """调用 Vertex AI Express API"""
    url = f"{cfg.llm.base_url}/{cfg.llm.model}:generateContent?key={cfg.api_key}"

    # Vertex AI 没有 system role，合并到第一条 user 消息
    contents = []
    system_content = next((m["content"] for m in messages if m["role"] == "system"), "")

    for msg in messages:
        if msg["role"] == "system":
            continue
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})

    # 合并 system prompt
    if system_content and contents:
        contents[0]["parts"][0]["text"] = f"{system_content}\n\n{contents[0]['parts'][0]['text']}"

    payload = {
        "contents": contents,
        "generationConfig": {
            "maxOutputTokens": 8192,
            "thinkingConfig": {"thinkingLevel": cfg.llm.vertex_thinking_level}
        }
    }

    response = requests.post(url, json=payload, ...)
    ...
```

### 7.3 重试机制

```python
def call_llm_with_metadata(client, cfg, system_prompt, user_prompt):
    for attempt in range(cfg.llm.max_attempts):
        try:
            return _execute_llm_call(client, cfg, messages)
        except Exception as e:
            if not _is_retriable_error(str(e)):
                raise
            wait_time = 2 ** attempt  # 指数退避
            time.sleep(wait_time)
    raise last_error

def _is_retriable_error(error_str: str) -> bool:
    """401/403 不重试，其他错误重试"""
    if "401" in error_str or "403" in error_str:
        return False
    if "400" in error_str and "invalid" in error_str.lower():
        return False
    return True
```

### 7.4 调用记录系统

支持 `--verbose-log` 选项输出详细的 LLM 调用报告：

```python
@dataclass
class LLMCallMetadata:
    system_prompt: str
    user_prompt: str
    response_text: str
    input_tokens: int
    output_tokens: int
    duration_s: float

    @property
    def tps(self) -> float:
        """输出 tokens per second"""
        return self.output_tokens / self.duration_s

# 全局调用记录
_call_records: list[tuple[str, str, LLMCallMetadata]] = []

def record_call(phase: str, agent: str, metadata: LLMCallMetadata):
    if _recording_enabled:
        _call_records.append((phase, agent, metadata))
```

---

## 8. 题材风格系统

### 8.1 风格预设

**文件**：`genre_presets.py`

定义 7 种画面风格，每种包含：

```python
class GenreStyle(TypedDict):
    name: str               # 风格名称（中文）
    style_tags: list[str]   # 风格标签
    quality_tags: list[str] # 质量标签
    negative_prompt: str    # 负面提示词
```

### 8.2 可用风格

| 风格 ID | 名称 | 核心标签 |
|---------|------|----------|
| `anime` | 动画 | anime style, cel shading, vibrant colors |
| `realistic` | 写实 | photorealistic, 8k, professional photography |
| `3d` | 3D渲染 | octane render, unreal engine, volumetric lighting |
| `watercolor` | 水彩 | watercolor painting, soft edges, flowing colors |
| `comic` | 漫画 | comic style, bold outlines, halftone dots |
| `chinese_painting` | 国风 | chinese ink painting, traditional art, elegant brushwork |
| `oil_painting` | 油画 | oil painting, classical art, rich textures |

### 8.3 辅助函数

```python
def get_style(genre: str) -> GenreStyle:
    """获取风格配置，不存在则返回默认动画风格"""
    return GENRE_STYLE_PRESETS.get(genre, GENRE_STYLE_PRESETS[DEFAULT_GENRE])

def get_style_tags_string(genre: str) -> str:
    """获取风格标签字符串"""
    return ", ".join(get_style(genre)["style_tags"])

def get_negative_prompt(genre: str) -> str:
    """获取负面提示词"""
    return get_style(genre)["negative_prompt"]
```

---

## 9. 配置管理

### 9.1 配置结构

**文件**：`config.py`

```python
@dataclass
class LLMConfig:
    provider: str = "vertex"  # vertex | openrouter | volcengine | anyaigc

    # Vertex AI 配置
    vertex_base_url: str = "https://aiplatform.googleapis.com/v1/publishers/google/models"
    vertex_model: str = "gemini-3-flash-preview"
    vertex_thinking_level: str = "minimal"  # minimal | low | medium | high

    # OpenRouter 配置
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "google/gemini-3-flash-preview"

    # 火山引擎配置
    volcengine_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    volcengine_model: str = "doubao-seed-1-8-251228"

    # AnyAIGC 配置
    anyaigc_base_url: str = "https://anyaigc.xyz/v1"
    anyaigc_model: str = "gemini-3-flash-preview"

    timeout_s: int = 180
    max_attempts: int = 3

@dataclass
class OutputConfig:
    dir: Path = field(default_factory=lambda: Path("./output"))
    write_split_files: bool = True
    save_partial_results: bool = False
    write_viewer_json: bool = True  # 是否生成 viewer.json

@dataclass
class Config:
    llm: LLMConfig
    output: OutputConfig
    shot_style: ShotStyle
    run_id: str

    @property
    def api_key(self) -> str:
        """根据 provider 获取对应的 API Key"""
        provider_env_keys = {
            "vertex": "VERTEX_API_KEY",
            "openrouter": "OPENROUTER_API_KEY",
            "volcengine": "ARK_API_KEY",
            "anyaigc": "ANYAIGC_API_KEY",
        }
        env_var = provider_env_keys.get(self.llm.provider, "ARK_API_KEY")
        return os.environ.get(env_var, "")
```

### 9.2 配置优先级

```
环境变量 > config.toml > 默认值
```

**环境变量覆盖**：
```python
def _apply_env_overrides(cfg: Config) -> Config:
    if provider := os.environ.get("LLM_PROVIDER"):
        cfg.llm.provider = provider
    if model := os.environ.get("VERTEX_MODEL"):
        cfg.llm.vertex_model = model
    if thinking := os.environ.get("VERTEX_THINKING_LEVEL"):
        cfg.llm.vertex_thinking_level = thinking
    return cfg
```

### 9.3 config.toml 示例

```toml
[llm]
provider = "vertex"  # vertex | openrouter | volcengine | anyaigc
vertex_model = "gemini-3-flash-preview"
vertex_thinking_level = "minimal"
anyaigc_model = "gemini-3-flash-preview"  # AnyAIGC 可选配置
timeout_s = 360
max_attempts = 3

[pipeline]
shot_style = "faithful"

[output]
dir = "./output"
write_viewer_json = true  # 设为 false 可禁用 viewer.json 生成
```

---

## 10. 输出系统

### 10.1 输出文件结构

**文件**：`output.py`

```
output/<run_id>/
├── entities.json     # 实体数据（按集组织）
├── shots.json        # 分镜数据（按集组织）
├── meta.json         # 元信息 + 统计
├── prompts.json      # AI 绘画 Prompt
├── viewer.json       # ★ 整合版（前端阅读器用，可通过 --no-viewer-json 禁用）
└── llm_calls_report.txt  # LLM 调用报告（--verbose-log）
```

### 10.2 viewer.json 整合

单文件包含所有数据，便于前端阅读器加载。可通过 `--no-viewer-json` 参数或配置 `write_viewer_json = false` 禁用：

```python
def write_viewer_json(self, result, prompts) -> Path:
    viewer_data = {
        "meta": _meta_to_dict(result.meta),
        "entities": {
            "episodes": {...}
        },
        "shots": {
            "episodes": {...}
        },
        "prompts": _prompts_output_to_dict(prompts) if prompts else None,
    }
    return self._write_json("viewer.json", viewer_data)
```

### 10.3 实体序列化

```python
def _entity_to_dict(entity: Entity) -> dict:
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
        result["identity"] = getattr(entity, "identity", "")
        result["gender"] = getattr(entity, "gender", "")
        result["age"] = getattr(entity, "age", "")
        result["appearance"] = getattr(entity, "appearance", "")
        result["attire"] = getattr(entity, "attire", "")
        result["demeanor"] = getattr(entity, "demeanor", "")
    # ...
```

---

## 11. Web API

### 11.1 架构设计

InspoFlow 提供 FastAPI RESTful 接口，采用**最小侵入**设计策略：

```
┌─────────────────────────────────────────────────────────────┐
│                      API 层 (api/)                          │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐        │
│  │ routes  │  │ schemas │  │  tasks  │  │   app   │        │
│  └────┬────┘  └─────────┘  └─────────┘  └─────────┘        │
│       │                                                     │
│       ▼                                                     │
│  ┌─────────────────────────────────────────────────────┐   │
│  │                 core.py (核心函数)                    │   │
│  │          process_text(text, cfg, ...) -> Result      │   │
│  └─────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    CLI 层 (cli.py)                          │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              pipeline.py (文件 I/O)                  │   │
│  │     读取文件 -> core.process_text() -> 写入文件      │   │
│  └─────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

**设计要点**：
1. `core.py` 抽取核心处理逻辑，不涉及文件 I/O
2. `pipeline.py` 负责文件读写，调用 core.py
3. `api/routes.py` 直接调用 core.py，绕过文件 I/O
4. CLI 和 API 共用同一套核心逻辑

### 11.2 模块结构

```
api/
├── __init__.py         # 模块入口，导出 app
├── app.py              # FastAPI 应用配置
├── routes.py           # 路由定义（6 个端点）
├── schemas.py          # Pydantic 请求/响应模型
└── tasks.py            # 异步任务管理器
```

### 11.3 API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/v1/process` | 同步处理（适合短文本 <5000 字符） |
| `POST` | `/api/v1/process/upload` | 文件上传处理（支持 .txt） |
| `POST` | `/api/v1/process/async` | 异步处理（返回 task_id） |
| `GET` | `/api/v1/tasks/{task_id}` | 获取任务状态和结果 |
| `DELETE` | `/api/v1/tasks/{task_id}` | 删除任务（清理） |
| `GET` | `/api/v1/health` | 健康检查 |

### 11.4 请求模型

```python
class ProcessRequest(BaseModel):
    text: str                           # 剧本文本（必需，最少 10 字符）
    episode_title: str | None = None    # 集数标题（可选）
    genre: str = "anime"                # 题材风格
    shot_style: str = "faithful"        # 分镜风格

    # 可选配置覆盖
    llm_provider: str | None = None     # LLM 提供商
    thinking_level: str | None = None   # Vertex AI 思考级别

    # 输出控制
    include_prompts: bool = True        # 是否包含 AI 绘画 Prompt
    include_viewer_json: bool = False   # 是否包含整合版格式
```

### 11.5 响应模型

```python
class ProcessResponse(BaseModel):
    run_id: str                         # 运行 ID
    created_at: str                     # 创建时间
    statistics: StatisticsResponse      # 统计信息
    entities: dict[str, EntityResponse] # 实体数据
    shots: list[ShotResponse]           # 分镜列表
    prompts: PromptsResponse | None     # AI 绘画 Prompt
    viewer_json: dict | None            # 整合版格式（可选）
```

### 11.6 异步处理流程

```
客户端                          服务端
   │                               │
   │ POST /process/async           │
   │ ─────────────────────────────>│
   │                               │ 创建任务
   │                               │ 启动后台处理
   │ {"task_id": "xxx"}            │
   │ <─────────────────────────────│
   │                               │
   │ GET /tasks/{task_id}          │
   │ ─────────────────────────────>│
   │                               │
   │ {"status": "processing"}      │
   │ <─────────────────────────────│
   │                               │
   │ (轮询...)                     │
   │                               │
   │ GET /tasks/{task_id}          │
   │ ─────────────────────────────>│
   │                               │
   │ {"status": "completed",       │
   │  "result": {...}}             │
   │ <─────────────────────────────│
```

### 11.7 任务状态

| 状态 | 说明 |
|------|------|
| `pending` | 任务已创建，等待处理 |
| `processing` | 正在处理中 |
| `completed` | 处理完成，结果可用 |
| `failed` | 处理失败，包含错误信息 |

### 11.8 使用示例

**启动服务器**：

```bash
cd inspoflow-v1-demo
source .venv/bin/activate
export VERTEX_API_KEY="your-key"

# 开发模式
uvicorn inspoflow_v1.api.app:app --reload --port 8000

# 生产模式
uvicorn inspoflow_v1.api.app:app --host 0.0.0.0 --port 8000 --workers 4
```

**同步处理**：

```bash
curl -X POST http://localhost:8000/api/v1/process \
  -H "Content-Type: application/json" \
  -d '{
    "text": "# 第一集\n\n场景一：客厅 日\n\n李明走进客厅...",
    "genre": "anime",
    "shot_style": "faithful"
  }'
```

**异步处理**：

```bash
# 创建任务
curl -X POST http://localhost:8000/api/v1/process/async \
  -H "Content-Type: application/json" \
  -d '{"text": "...", "genre": "anime"}'

# 轮询状态
curl http://localhost:8000/api/v1/tasks/{task_id}
```

**文件上传**：

```bash
curl -X POST http://localhost:8000/api/v1/process/upload \
  -F "file=@script.txt" \
  -F "genre=anime" \
  -F "shot_style=faithful"
```

### 11.9 API 文档

FastAPI 自动生成交互式 API 文档：

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **OpenAPI JSON**: http://localhost:8000/openapi.json

### 11.10 生产环境建议

| 项目 | 建议 |
|------|------|
| 任务持久化 | 使用 Redis + Celery 替代内存任务管理器 |
| 认证授权 | 添加 API Key 或 OAuth2 认证 |
| 限流 | 使用 slowapi 添加请求限流 |
| 日志 | 集成结构化日志（structlog） |
| 监控 | 添加 Prometheus 指标 |
| 负载均衡 | 使用 nginx 或云负载均衡器 |

---

## 12. 优化策略

### 11.1 LLM 调用优化

| 优化项 | 策略 | 效果 |
|--------|------|------|
| 批量处理 | 同类型实体一次 LLM 调用 | 4 次替代 N 次 |
| 并行执行 | ShotAgent + EntityAgent 并行 | 耗时减少 30-40% |
| Thinking Level | Vertex AI minimal 模式 | 速度提升，成本降低 |

### 11.2 数据模型优化

| 优化项 | v2 → v3 变化 | 效果 |
|--------|-------------|------|
| 字段压缩 | Character 12→6 字段 | 输出 token 减少 |
| 身份推理 | 从 identity 推导 attire | 避免幻觉 |
| Evidence 简化 | 移除行号坐标 | 避免 LLM 计算偏差 |

### 11.3 Prompt 工程优化

| 优化项 | 策略 |
|--------|------|
| 分层优先级 | 原文描述 > 身份推理 > 通用补充 |
| 完整性强制 | User Prompt 中强调"必须全部生成" |
| 反幻觉设计 | 明确禁止主观臆测 |

### 11.4 性能参考

使用 Vertex AI + Gemini 3 Flash 测试：

| 配置 | 分镜数 | 耗时 | TPS | 成本 |
|------|--------|------|-----|------|
| faithful + minimal | 14 | 95s | 152 | $0.009 |
| creative + minimal | 9 | 91s | 142 | $0.008 |
| faithful + high | 17 | 156s | 103 | $0.010 |

---

## 附录

### A. ID 生成规则

```python
def generate_entity_id(entity_type: EntityType, index: int) -> str:
    prefix_map = {
        EntityType.CHARACTER: "CHAR",
        EntityType.SCENE: "SCENE",
        EntityType.PROP: "PROP",
    }
    return f"{prefix_map[entity_type]}_{index:03d}"
    # 输出: CHAR_001, SCENE_002, PROP_003

def generate_shot_id(index: int) -> str:
    return f"SHOT_{index:03d}"
    # 输出: SHOT_001, SHOT_002
```

### B. 错误处理策略

1. **JSON 解析失败**：使用 `json-repair` 库自动修复
2. **LLM 调用失败**：指数退避重试（2^n 秒）
3. **实体缺失**：Aggregator 记录 debug 日志，不中断流程

### C. 扩展点

1. **新增题材风格**：在 `genre_presets.py` 添加预设
2. **新增 LLM 提供商**：在 `llm_client.py` 添加调用函数，`config.py` 添加配置
3. **新增分镜风格**：在 `prompts.py` 添加 System Prompt
4. **自定义实体字段**：修改 `models.py` 中的数据类

---

*文档版本：v1.1 | 更新日期：2026-01-30*
