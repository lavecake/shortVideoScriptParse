"""命令行入口：参数解析、启动 pipeline

v3 变更：
- 添加 --shot-style 参数
- 添加 --verbose-log 参数输出详细 LLM 调用日志
- 添加 --genre 参数支持多种题材风格
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from .config import load_config
from .genre_presets import DEFAULT_GENRE, list_available_genres
from .models import ShotStyle
from .pipeline import run


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="inspoflow",
        description="AI 漫剧生产工具 v3 - 剧本/小说文本自动解析为结构化数据",
    )
    parser.add_argument("input_file", type=Path, help="输入文本文件路径 (.txt)")
    parser.add_argument(
        "--output", "-o", type=Path, default=Path("./output"), help="输出目录"
    )
    parser.add_argument(
        "--config", "-c", type=Path, default=Path("config.toml"), help="配置文件路径"
    )
    parser.add_argument("--run-id", type=str, default=None, help="运行 ID（如 run001，默认使用时间戳）")
    parser.add_argument(
        "--shot-style",
        type=str,
        choices=["faithful", "creative"],
        default="faithful",
        help="分镜风格: faithful (忠实还原) 或 creative (创意发挥)",
    )
    parser.add_argument(
        "--episode-title",
        type=str,
        default=None,
        help="集数标题（默认从文件第一行自动提取）",
    )
    parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
    parser.add_argument(
        "--verbose-log",
        action="store_true",
        help="输出详细 LLM 调用报告 (prompt/response/TPS)",
    )
    parser.add_argument(
        "--genre",
        type=str,
        choices=list_available_genres(),
        default=DEFAULT_GENRE,
        help=f"题材风格: {', '.join(list_available_genres())} (默认: {DEFAULT_GENRE})",
    )
    parser.add_argument(
        "--no-viewer-json",
        action="store_true",
        help="禁止生成 viewer.json（默认生成）",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    # 限制第三方库日志级别
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("volcenginesdkarkruntime").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)

    logger = logging.getLogger(__name__)

    if not args.input_file.exists():
        logger.error(f"输入文件不存在: {args.input_file}")
        return 1

    # 使用用户指定的 run_id，或默认时间戳
    run_id = args.run_id
    if not run_id:
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        run_id = f"{ts}_{args.input_file.stem}"

    try:
        cfg = load_config(args.config)
        cfg.output.dir = args.output
        cfg.run_id = run_id
        cfg.shot_style = ShotStyle(args.shot_style)

        # 处理 --no-viewer-json 参数
        if args.no_viewer_json:
            cfg.output.write_viewer_json = False

        logger.info(f"开始处理: {args.input_file}")
        logger.info(f"运行 ID: {run_id}")
        logger.info(f"分镜风格: {args.shot_style}")
        logger.info(f"题材风格: {args.genre}")

        _ = run(
            input_file=args.input_file,
            cfg=cfg,
            episode_title=args.episode_title,
            verbose_log=args.verbose_log,
            genre=args.genre,
        )

        logger.info(f"处理完成，输出目录: {args.output / run_id}")
        return 0

    except Exception as e:
        logger.exception(f"处理失败: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
