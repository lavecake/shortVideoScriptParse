# 测试运行命令记录

> 运行时间: 2026-01-29
> 测试内容: ep01-ep03 × 2 种分镜风格 (faithful/creative)

## 目录结构

```
output/test_20260129_styles/
├── faithful/
│   ├── ep01/
│   ├── ep02/
│   └── ep03/
├── creative/
│   ├── ep01/
│   ├── ep02/
│   └── ep03/
└── RUN_COMMANDS.md
```

# 环境变量                                                                                                                          
                                                                                                                                      
  export VERTEX_API_KEY="your-vertex-key"
  # 或 OpenRouter
  export OPENROUTER_API_KEY="your-openrouter-key"
  # 或火山引擎
  export ARK_API_KEY="your-ark-key"

## 启动命令

### Faithful 风格 (忠实还原)

```bash
# EP01
python -m inspoflow_v1 input/daming_ep01.txt \
  --output output/test_20260129_styles/faithful/ep01 \
  --shot-style faithful -v

# EP02
python -m inspoflow_v1 input/daming_ep02.txt \
  --output output/test_20260129_styles/faithful/ep02 \
  --shot-style faithful -v

# EP03
python -m inspoflow_v1 input/daming_ep03.txt \
  --output output/test_20260129_styles/faithful/ep03 \
  --shot-style faithful -v
```

### Creative 风格 (创意发挥)

```bash
# EP01
python -m inspoflow_v1 input/daming_ep01.txt \
  --output output/test_20260129_styles/creative/ep01 \
  --shot-style creative -v

# EP02
python -m inspoflow_v1 input/daming_ep02.txt \
  --output output/test_20260129_styles/creative/ep02 \
  --shot-style creative -v

# EP03
python -m inspoflow_v1 input/daming_ep03.txt \
  --output output/test_20260129_styles/creative/ep03 \
  --shot-style creative -v
```

## 批量运行 (并行)

```bash
# 并行运行所有 6 个测试
for style in faithful creative; do
  for ep in 01 02 03; do
    python -m inspoflow_v1 input/daming_ep${ep}.txt \
      --output output/test_20260129_styles/${style}/ep${ep} \
      --shot-style ${style} -v &
  done
done
wait
```

## 配置

- **LLM Provider**: Vertex AI Express
- **Model**: gemini-3-flash-preview
- **Thinking Level**: minimal

---

## 测试结果

### 输出目录

```
output/test_20260129_styles/
├── RUN_COMMANDS.md
├── faithful/
│   ├── ep01/20260129-151548_daming_ep01/
│   ├── ep02/20260129-151606_daming_ep02/
│   └── ep03/20260129-152028_daming_ep03/
└── creative/
    ├── ep01/20260129-152234_daming_ep01/
    ├── ep02/20260129-152435_daming_ep02/
    └── ep03/20260129-151649_daming_ep03/
```

### 统计数据

| 风格 | EP01 | EP02 | EP03 |
|------|------|------|------|
| **faithful** | 12 分镜, 15 角色 | 24 分镜, 18 角色 | 14 分镜, 12 角色 |
| **creative** | 10 分镜, 15 角色 | 17 分镜, 23 角色 | 11 分镜, 15 角色 |

### 详细统计

#### Faithful 风格

| 集数 | 分镜数 | 角色数 | 场景数 | 物品数 | 运行 ID |
|------|--------|--------|--------|--------|---------|
| EP01 | 12 | 15 | 5 | 3 | 20260129-151548_daming_ep01 |
| EP02 | 24 | 18 | 7 | 1 | 20260129-151606_daming_ep02 |
| EP03 | 14 | 12 | 5 | 4 | 20260129-152028_daming_ep03 |

#### Creative 风格

| 集数 | 分镜数 | 角色数 | 场景数 | 物品数 | 运行 ID |
|------|--------|--------|--------|--------|---------|
| EP01 | 10 | 15 | 5 | 2 | 20260129-152234_daming_ep01 |
| EP02 | 17 | 23 | 7 | 2 | 20260129-152435_daming_ep02 |
| EP03 | 11 | 15 | 5 | 5 | 20260129-151649_daming_ep03 |

### 输出文件

每个运行目录包含:
- `entities.json` - 实体数据
- `shots.json` - 分镜数据
- `meta.json` - 元信息 + 统计
- `prompts.json` - AI 绘画 Prompt
- `viewer.json` - 整合版 (前端阅读器用)

### 风格对比观察

- **faithful**: 分镜数量较多，更完整地还原原文内容
- **creative**: 分镜数量较少，但包含爽点标注
