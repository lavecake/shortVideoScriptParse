"""InspoFlow v3 Pipeline

流程: EntityPreprocessor -> ShotAgent + EntityAgent (并行) -> Aggregator -> PromptGenerator -> Validator -> Output

v3 变更：
- 新增前置实体提取步骤
- ShotAgent 和 EntityAgent 并行执行
- 新增 PromptGenerator 统一生成 prompt
- 输出 prompts.json

v3.1 变更：
- 核心逻辑抽取到 core.py，支持 API 调用
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from .core import process_text, extract_episode_title
from .genre_presets import DEFAULT_GENRE
from .llm_client import (
    enable_call_recording,
    disable_call_recording,
    print_call_report,
)
from .models import PipelineResult
from .output import OutputWriter

if TYPE_CHECKING:
    from .config import Config

logger = logging.getLogger(__name__)


def run(
    input_file: Path | str,
    cfg: "Config",
    episode_title: str | None = None,
    verbose_log: bool = False,
    genre: str = DEFAULT_GENRE,
) -> PipelineResult:
    """运行 v3 Pipeline

    Args:
        input_file: 输入文件路径（剧本/小说文本）
        cfg: 配置对象
        episode_title: 集数标题（如果为 None，从文件第一行自动提取）
        verbose_log: 是否输出详细的 LLM 调用日志
        genre: 题材风格（anime, realistic, 3d 等）

    Returns:
        PipelineResult 包含完整结果
    """
    input_path = Path(input_file)
    logger.info(f"开始处理: {input_path.name}")

    # 启用 LLM 调用记录
    if verbose_log:
        enable_call_recording()
        logger.info("已启用 LLM 调用记录")

    # 读取输入文件
    episode_text = input_path.read_text(encoding="utf-8")
    logger.info(f"读取文本: {len(episode_text)} 字符")

    # 调用核心处理函数
    processing_result = process_text(
        text=episode_text,
        cfg=cfg,
        source_name=input_path.stem,
        episode_title=episode_title,
        genre=genre,
    )

    result = processing_result.pipeline_result
    prompts_output = processing_result.prompts

    # =========================================================================
    # Phase 6: 输出
    # =========================================================================
    logger.info("=== Phase 6: 输出 ===")
    output_dir = cfg.output.dir / result.meta.project.run_id
    writer = OutputWriter(output_dir)
    files = writer.write(result, prompts=prompts_output)

    # 生成整合版 viewer.json（单文件，前端阅读器使用）
    if cfg.output.write_viewer_json:
        writer.write_viewer_json(result, prompts=prompts_output)
    else:
        logger.info("跳过 viewer.json 生成 (--no-viewer-json)")

    logger.info(f"处理完成: {output_dir}")

    # =========================================================================
    # 输出 LLM 调用报告
    # =========================================================================
    if verbose_log:
        report_path = output_dir / "llm_calls_report.txt"
        print_call_report(str(report_path))
        disable_call_recording()

    return result
