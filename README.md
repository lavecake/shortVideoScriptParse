# InspoFlow v1

AI 漫剧/短剧分镜生产工具，将剧本/小说文本自动解析为结构化数据 + AI 绘画 Prompt。

## 功能特性

- **智能实体提取**：自动识别角色、场景、物品，支持别名和身份推理
- **分镜自动生成**：支持忠实还原 (faithful) 和创意发挥 (creative) 两种风格
- **AI 绘画 Prompt**：为每个实体生成 4 个变体 + 身份锚点，分镜生成首尾帧 + 视频 Prompt
- **多 LLM 支持**：Vertex AI (推荐) / OpenRouter / AnyAIGC / 火山引擎
- **7 种题材风格**：anime、realistic、3d、watercolor、comic、chinese_painting、oil_painting

## 快速开始

### 安装

```bash
cd inspoflow-v1-demo
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e .
```

### 配置 config.toml（推荐）

本项目默认从 `config.toml` 读取 LLM Provider / Model / DATABASE_URL。

生产环境（Docker/K8s）推荐把 **API Key / DATABASE_URL 用环境变量注入**（Secret/CI 注入更安全），环境变量会覆盖 `config.toml`（优先级：Env > config.toml > 默认值）。

常用环境变量：`INSPOFLOW_LLM_PROVIDER`、`VERTEX_API_KEY`、`OPENROUTER_API_KEY`、`VOLCENGINE_API_KEY`、`ANYAIGC_API_KEY`、`DATABASE_URL`。

```bash
cp config.example.toml config.toml
```

编辑 `config.toml`（示例：使用 OpenRouter）：

```toml
[llm]
provider = "openrouter"
openrouter_model = "google/gemini-3-flash-preview"
```

### 运行

```bash
# 基础用法
python -m inspoflow_v1 input/daming_ep01.txt

# 完整参数
python -m inspoflow_v1 input/daming_ep01.txt \
  --output output/result \
  --shot-style creative \
  --genre anime \
  -v \
  --verbose-log \
  --no-viewer-json
```

## 生产环境启动

本项目没有 HTTP API Server（核心是 CLI + DB Worker），生产环境常见几种启动方式：

### 方式 A：一次性 CLI 任务（离线/批处理）

适合：手动运行、Cron、CI、容器 Job。

```bash
# 建议用可执行脚本（安装后会有 inspoflow 命令）
inspoflow input/daming_ep01.txt --config /etc/inspoflow/config.toml --output /data/inspoflow/output
```

确保 `/etc/inspoflow/config.toml` 里配置了 `[llm].provider`（以及对应的 model/base_url 等）。API Key / DATABASE_URL 建议用环境变量注入（也可写在 config.toml 里）。

### 方式 B：常驻 DB Worker（消费 Postgres 队列）

适合：接入主站数据库，自动消费 `project_parse_jobs` 队列，支持多实例并发（`FOR UPDATE SKIP LOCKED`）。

```bash
# 常驻运行
inspoflow-db-worker --config /etc/inspoflow/config.toml --batch-size 5 --poll-interval 2

# 或者：只跑一轮后退出（适合 Cron / 任务调度）
inspoflow-db-worker --config /etc/inspoflow/config.toml --once
```

### 方式 C：Docker / Docker Compose（推荐）

仓库已提供 `Dockerfile` + `docker-compose.yml`，适合生产用 Docker 部署常驻 DB Worker（也支持 one-off CLI 任务）。

1) 准备配置（建议把真实配置放仓库外，例如宿主机 `/etc/inspoflow/config.toml`；compose 可用 `CONFIG_PATH` 指向宿主机路径）：

```bash
cp config.example.toml config.toml
# 编辑 config.toml：设置 provider/model/base_url 等非敏感项（不要提交真实 Key）
```

如果你把配置放在仓库外（宿主机路径），启动前设置：

```bash
export CONFIG_PATH="/etc/inspoflow/config.toml"   # 宿主机路径
export OUTPUT_DIR="/data/inspoflow/output"        # 宿主机路径（可选）
export INPUT_DIR="/data/inspoflow/input"          # 宿主机路径（仅 CLI service 用到，可选）
```

2) 注入敏感配置（示例：OpenRouter + Postgres；如果你把 `DATABASE_URL` 写在 `config.toml` 的 `[db].database_url`，这里就不需要导出 `DATABASE_URL`）：

```bash
export OPENROUTER_API_KEY="..."
export DATABASE_URL="postgresql://user:pass@host:5432/dbname?sslmode=require"
```

注意：如果你的 Postgres 跑在“宿主机”而不是容器网络里，`host` 不能写 `localhost`（容器内的 `localhost` 指向容器自己）。
常见写法是把 `host` 改成 `host.docker.internal`（Docker Desktop 默认支持；本仓库的 `docker-compose.yml` 也额外做了映射以兼容更多环境）。

3) 启动 worker：

```bash
docker compose up -d --build
docker compose logs -f inspoflow-db-worker
```

4) 运行一次性 CLI 任务（可选）：

```bash
docker compose --profile cli run --rm inspoflow-cli /data/inspoflow/input/daming_ep01.txt --config /etc/inspoflow/config.toml --output /data/inspoflow/output
```

### systemd 示例（推荐）

Unit 文件（示例）：`/etc/systemd/system/inspoflow-db-worker.service`

```ini
[Unit]
Description=InspoFlow DB Worker
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/opt/inspoflow
ExecStart=/opt/inspoflow/.venv/bin/inspoflow-db-worker --config /etc/inspoflow/config.toml --batch-size 5 --poll-interval 2
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
```

启动：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now inspoflow-db-worker
sudo journalctl -u inspoflow-db-worker -f
```

### 安全提醒（重要）

- 不要把真实 `*_API_KEY` 写进仓库并提交；建议使用环境变量或 Secret Manager。
- 如果你的 `config.toml` 曾经包含真实 Key，并且已经提交到 Git，请尽快**轮换/作废**这些 Key。

## 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `input_file` | 输入文本文件路径 (.txt) | 必需 |
| `--output, -o` | 输出目录 | `./output` |
| `--shot-style` | 分镜风格: `faithful` / `creative` | `faithful` |
| `--genre` | 题材风格 | `anime` |
| `--episode-title` | 集数标题 | 自动从文件第一行提取 |
| `--verbose, -v` | 详细输出 | - |
| `--verbose-log` | 输出 LLM 调用报告 | - |
| `--no-viewer-json` | 禁止生成 viewer.json | - |
| `--config, -c` | 配置文件路径 | `config.toml` |
| `--run-id` | 运行 ID | 时间戳 |

## 输出文件

```
output/<run_id>/
├── entities.json     # 实体数据（角色/场景/物品）
├── shots.json        # 分镜数据
├── meta.json         # 元信息 + 统计
├── prompts.json      # AI 绘画 Prompt
├── viewer.json       # 整合版（前端阅读器用，可通过 --no-viewer-json 禁用）
└── llm_calls_report.txt  # LLM 调用报告（--verbose-log 时生成）
```

## Pipeline 流程

```
输入文本
    │
    ▼
┌─────────────────────────────────┐
│ Phase 1: EntityPreprocessor     │ ← 1 次 LLM
│   前置实体提取（名词表）          │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│ Phase 2: 并行执行                │
│   ├── ShotAgent (分镜)    ← 1 次 LLM
│   └── EntityAgent (详情)  ← 1 次 LLM
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│ Phase 3: Aggregator             │ ← 无 LLM
│   实体合并 + ID 分配             │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│ Phase 4: PromptGenerator        │ ← 4 次 LLM
│   ├── 角色 Prompt (批量)         │
│   ├── 场景 Prompt (批量)         │
│   ├── 物品 Prompt (批量)         │
│   └── 分镜 Prompt (批量)         │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│ Phase 5: Validator              │ ← 无 LLM
│   数据完整性检查                 │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│ Phase 6: Output                 │
│   输出 JSON 文件                 │
└─────────────────────────────────┘

总计: 7 次 LLM 调用
```

## 数据模型

### 实体类型

| 类型 | ID 前缀 | 字段 |
|------|---------|------|
| Character | `CHAR_xxx` | identity, gender, age, appearance, attire, demeanor |
| Scene | `SCENE_xxx` | setting, atmosphere, key_elements |
| Prop | `PROP_xxx` | description, function |

### 分镜结构

| 字段 | 说明 |
|------|------|
| `scene_heading` | 场景标题 |
| `visual_description` | 视觉描述 |
| `dialogue` | 对白 |
| `entity_refs` | 关联实体 ID |
| `duration` | 镜头时长 (1-10秒) |
| `evidence` | 原文依据 |

### Prompt 输出

**实体 Prompt**:
- `asset_prompts`: 4 个素材 Prompt 变体
- `identity_prompt`: 身份锚点（用于分镜一致性）

**分镜 Prompt**:
- `first_frame`: 首帧图片 Prompt
- `last_frame`: 尾帧图片 Prompt
- `video_prompt`: 视频生成 Prompt（运动 + 运镜）

## 配置文件

`config.toml`:

```toml
[llm]
# 提供商: "vertex" (推荐) | "openrouter" | "volcengine" | "anyaigc"
provider = "openrouter"

# Vertex AI
vertex_model = "gemini-3-flash-preview"
vertex_thinking_level = "minimal"  # minimal | low | medium | high
vertex_api_key = ""

# OpenRouter
openrouter_model = "google/gemini-3-flash-preview"
openrouter_api_key = ""

# 火山引擎
volcengine_model = "doubao-seed-1-8-251228"
volcengine_api_key = ""

# AnyAIGC
anyaigc_model = "gpt-4o"
anyaigc_api_key = ""

timeout_s = 360
max_attempts = 3

[pipeline]
shot_style = "faithful"

[output]
dir = "./output"
write_viewer_json = true  # 设为 false 可禁用 viewer.json 生成

[db]
database_url = ""
```

## LLM 提供商

| 提供商 | config.toml 字段 | 模型 | 性能 |
|--------|------------------|------|------|
| **Vertex AI** | `[llm].vertex_api_key` | gemini-3-flash-preview | ~152 TPS |
| OpenRouter | `[llm].openrouter_api_key` | google/gemini-3-flash-preview | ~100 TPS |
| AnyAIGC | `[llm].anyaigc_api_key` | gemini-3-flash-preview | ~84 TPS |
| 火山引擎 | `[llm].volcengine_api_key` | doubao-seed-1-8 | 国内可用 |

切换提供商：修改 `config.toml` 的 `[llm].provider`（如 vertex/openrouter/volcengine/anyaigc）

## 分镜风格

| 风格 | 说明 | 适用场景 |
|------|------|----------|
| `faithful` | 忠实还原原文 | 影视改编、完整还原 |
| `creative` | 创意发挥，添加爽点标注 | 漫剧/短剧制作 |

## 题材风格

| 风格 | 说明 |
|------|------|
| `anime` | 动画风格 (默认) |
| `realistic` | 写实风格 |
| `3d` | 3D 渲染 |
| `watercolor` | 水彩风格 |
| `comic` | 漫画风格 |
| `chinese_painting` | 国风水墨 |
| `oil_painting` | 油画风格 |

## 项目结构

```
inspoflow-v1-demo/
├── src/inspoflow_v1/           # 核心代码
│   ├── __init__.py             # 包初始化
│   ├── __main__.py             # 命令行入口
│   ├── cli.py                  # 参数解析
│   ├── config.py               # 配置管理
│   ├── core.py                 # ★ 核心处理函数（供 CLI 和 API 共用）
│   ├── pipeline.py             # 主流程（文件 I/O）
│   ├── models.py               # 数据模型
│   ├── llm_client.py           # LLM 调用
│   ├── prompts.py              # Prompt 模板
│   ├── prompt_generator.py     # Prompt 生成器
│   ├── aggregator.py           # 实体聚合
│   ├── validator.py            # 验证器
│   ├── output.py               # 输出写入
│   ├── io.py                   # 文件 I/O
│   ├── json_utils.py           # JSON 工具
│   ├── genre_presets.py        # 题材预设
│   ├── agents/                 # Agent 模块
│   │   ├── preprocessor.py     # 前置实体提取
│   │   ├── shot_agent.py       # 分镜提取
│   │   └── entity_agent.py     # 实体详情
│
├── scripts/                    # 脚本
│   └── tps_test.py             # TPS 性能测试
│
├── input/                      # 测试输入
│   ├── daming_ep01.txt
│   ├── daming_ep02.txt
│   └── daming_ep03.txt
│
├── output/                     # 运行输出
├── docs/                       # 技术文档
├── viewer.html                 # 前端阅读器
├── config.toml                 # 配置文件
├── pyproject.toml              # 项目配置
└── README.md                   # 本文档
```

## 前端阅读器

使用 `viewer.html` 查看输出结果：

1. 用浏览器打开 `viewer.html`
2. 上传 `viewer.json` 文件（或分别上传各 JSON 文件）
3. 浏览实体和分镜数据

## 性能参考

使用 Vertex AI + Gemini 3 Flash 测试结果：

| 配置 | 分镜数 | 耗时 | TPS | 成本 |
|------|--------|------|-----|------|
| faithful + minimal | 14 | 95s | 152 | $0.009 |
| creative + minimal | 9 | 91s | 142 | $0.008 |
| faithful + high | 17 | 156s | 103 | $0.010 |

## 输入文件格式

文本文件第一行如果是 `# 第X集` 格式，会自动提取为集数标题：

```
# 第一集

第一章 再见，郑乾

他叫郑乾，这是他离开孤儿院时给自己取的名字...
```

## 依赖

```
Python >= 3.12
openai >= 1.0.0
requests
json-repair >= 0.30.0
psycopg[binary] >= 3.2.0
```

## DB Worker

本仓库现在不再提供 FastAPI/uvicorn Web API 服务。解析任务由主站写入 Postgres 的 `project_parse_jobs` 队列，本工程通过 DB Worker 直接消费并落地数据。

### 运行 worker

```bash
# 轮询消费 queued 任务
inspoflow-db-worker --config config.toml

# 或只跑一轮后退出（便于调试）
inspoflow-db-worker --config config.toml --once
```

把数据库连接串和 LLM Key 写进 `config.toml`（示例）：

```toml
[llm]
provider = "openrouter"
openrouter_api_key = "your-openrouter-key"

[db]
database_url = "postgres://user:pass@host:5432/db?sslmode=disable"
```

### 任务状态查询

由主站提供：
- `GET /api/v1/projects/{projectId}/parse-jobs`
- `GET /api/v1/projects/{projectId}/parse-jobs/{jobId}`
