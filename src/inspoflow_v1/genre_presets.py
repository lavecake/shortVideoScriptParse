"""InspoFlow 题材风格预设

定义不同画面风格的标签和参数，用于 Prompt 生成时注入风格信息。

使用方式:
    from inspoflow_v1.genre_presets import GENRE_STYLE_PRESETS, DEFAULT_GENRE

    style = GENRE_STYLE_PRESETS.get("anime")
    style_tags = ", ".join(style["style_tags"])
"""

from typing import TypedDict


class GenreStyle(TypedDict):
    """题材风格配置"""
    name: str                    # 风格名称（中文）
    style_tags: list[str]        # 风格标签
    quality_tags: list[str]      # 质量标签
    negative_prompt: str         # 负面提示词


# =============================================================================
# 题材风格预设
# =============================================================================

GENRE_STYLE_PRESETS: dict[str, GenreStyle] = {
    # 动画风格（默认）
    "anime": {
        "name": "动画",
        "style_tags": [
            "anime style",
            "cel shading",
            "clean lines",
            "vibrant colors",
        ],
        "quality_tags": [
            "masterpiece",
            "best quality",
            "highly detailed",
        ],
        "negative_prompt": "realistic, 3d, photo, blurry, low quality, watermark, signature, text",
    },

    # 写实风格
    "realistic": {
        "name": "写实",
        "style_tags": [
            "photorealistic",
            "highly detailed",
            "8k",
            "professional photography",
        ],
        "quality_tags": [
            "masterpiece",
            "ultra realistic",
            "8k resolution",
            "sharp focus",
        ],
        "negative_prompt": "anime, cartoon, illustration, painting, low quality, blurry, watermark",
    },

    # 3D 渲染风格
    "3d": {
        "name": "3D渲染",
        "style_tags": [
            "3D render",
            "octane render",
            "unreal engine",
            "high poly",
            "realistic lighting",
        ],
        "quality_tags": [
            "masterpiece",
            "8k render",
            "highly detailed 3D",
            "volumetric lighting",
        ],
        "negative_prompt": "2D, flat, anime, cartoon, low poly, low quality, blurry",
    },

    # 水彩风格
    "watercolor": {
        "name": "水彩",
        "style_tags": [
            "watercolor painting",
            "soft edges",
            "flowing colors",
            "artistic",
            "traditional media",
        ],
        "quality_tags": [
            "masterpiece",
            "beautiful artwork",
            "delicate brushwork",
        ],
        "negative_prompt": "photo, 3d, anime, digital art, harsh lines, low quality",
    },

    # 漫画风格
    "comic": {
        "name": "漫画",
        "style_tags": [
            "comic style",
            "bold outlines",
            "halftone dots",
            "dynamic composition",
        ],
        "quality_tags": [
            "masterpiece",
            "professional comic art",
            "clean linework",
        ],
        "negative_prompt": "photo, 3d, realistic, blurry, low quality, watermark",
    },

    # 国风/古风
    "chinese_painting": {
        "name": "国风",
        "style_tags": [
            "chinese ink painting style",
            "traditional chinese art",
            "elegant brushwork",
            "subtle colors",
        ],
        "quality_tags": [
            "masterpiece",
            "exquisite details",
            "artistic",
        ],
        "negative_prompt": "western art, photo, 3d, anime, low quality, blurry",
    },

    # 油画风格
    "oil_painting": {
        "name": "油画",
        "style_tags": [
            "oil painting",
            "classical art style",
            "rich textures",
            "dramatic lighting",
        ],
        "quality_tags": [
            "masterpiece",
            "museum quality",
            "fine art",
        ],
        "negative_prompt": "photo, anime, 3d, digital art, low quality, blurry",
    },
}


# 默认风格
DEFAULT_GENRE = "anime"


# =============================================================================
# 辅助函数
# =============================================================================

def get_style(genre: str) -> GenreStyle:
    """获取风格配置，不存在则返回默认动画风格"""
    return GENRE_STYLE_PRESETS.get(genre, GENRE_STYLE_PRESETS[DEFAULT_GENRE])


def get_style_tags_string(genre: str) -> str:
    """获取风格标签字符串（逗号分隔）"""
    style = get_style(genre)
    return ", ".join(style["style_tags"])


def get_quality_tags_string(genre: str) -> str:
    """获取质量标签字符串（逗号分隔）"""
    style = get_style(genre)
    return ", ".join(style["quality_tags"])


def get_negative_prompt(genre: str) -> str:
    """获取负面提示词"""
    style = get_style(genre)
    return style["negative_prompt"]


def list_available_genres() -> list[str]:
    """列出所有可用的风格"""
    return list(GENRE_STYLE_PRESETS.keys())
