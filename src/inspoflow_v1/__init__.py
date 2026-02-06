"""InspoFlow v1 - AI 漫剧生产工具"""

__version__ = "1.0.0"

# 导出核心模块
from .core import process_text, ProcessingResult
from .config import Config, load_config
from .prompt_generator import PromptGenerator, PromptsOutput
from .genre_presets import (
    GENRE_STYLE_PRESETS,
    DEFAULT_GENRE,
    get_style,
    list_available_genres,
)

__all__ = [
    # 核心处理
    "process_text",
    "ProcessingResult",
    # 配置
    "Config",
    "load_config",
    # Prompt 生成
    "PromptGenerator",
    "PromptsOutput",
    # 题材风格
    "GENRE_STYLE_PRESETS",
    "DEFAULT_GENRE",
    "get_style",
    "list_available_genres",
]
