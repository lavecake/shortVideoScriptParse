"""配置管理：环境变量 + TOML 配置加载/校验

v3 变更：
- 支持多 LLM 提供商（Vertex AI / OpenRouter / 火山引擎）
- 添加 shot_style 配置
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

# Python 3.11+ 内置 tomllib，3.10 需要用 tomli
if sys.version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None  # type: ignore
from pathlib import Path
from typing import Any

from .models import ShotStyle


@dataclass
class LLMConfig:
    """LLM 配置 - 支持多提供商切换"""

    provider: str = "anyaigc"  # "vertex" | "openrouter" | "volcengine" | "anyaigc"

    # Vertex AI Express 配置 (推荐 - 最快)
    vertex_base_url: str = "https://aiplatform.googleapis.com/v1/publishers/google/models"
    vertex_model: str = "gemini-3-flash-preview"
    vertex_thinking_level: str = "minimal"  # minimal | low | medium | high

    # OpenRouter 配置
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "google/gemini-3-flash-preview"

    # 火山引擎配置 (保留)
    volcengine_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    volcengine_model: str = "doubao-seed-1-8-251228"

    # AnyAIGC 配置
    anyaigc_base_url: str = "https://anyaigc.xyz/v1"
    anyaigc_model: str = "gpt-4o"  # 默认模型，可配置

    # API Keys (Priority: Env > Config > None)
    vertex_api_key: str = ""
    openrouter_api_key: str = ""
    volcengine_api_key: str = ""
    anyaigc_api_key: str = ""

    timeout_s: int = 180
    max_attempts: int = 3

    @property
    def base_url(self) -> str:
        """根据 provider 返回对应的 base_url"""
        provider_urls = {
            "vertex": self.vertex_base_url,
            "openrouter": self.openrouter_base_url,
            "volcengine": self.volcengine_base_url,
            "anyaigc": self.anyaigc_base_url,
        }
        return provider_urls.get(self.provider, self.volcengine_base_url)

    @property
    def model(self) -> str:
        """根据 provider 返回对应的 model"""
        provider_models = {
            "vertex": self.vertex_model,
            "openrouter": self.openrouter_model,
            "volcengine": self.volcengine_model,
            "anyaigc": self.anyaigc_model,
        }
        return provider_models.get(self.provider, self.volcengine_model)


@dataclass
class OutputConfig:
    dir: Path = field(default_factory=lambda: Path("./output"))
    write_split_files: bool = True
    save_partial_results: bool = False
    write_viewer_json: bool = True


@dataclass
class DBConfig:
    """Database configuration for DB worker (optional for pure CLI pipeline)."""

    database_url: str = ""


@dataclass
class Config:
    llm: LLMConfig = field(default_factory=LLMConfig)
    db: DBConfig = field(default_factory=DBConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    shot_style: ShotStyle = ShotStyle.FAITHFUL
    run_id: str = ""

    @property
    def api_key(self) -> str:
        """根据 provider 获取对应的 API Key
        
        优先级: 环境变量 > 配置文件 > 默认值(空)
        """
        # 1. 尝试从环境变量获取
        provider_env_keys = {
            "vertex": "VERTEX_API_KEY",
            "openrouter": "OPENROUTER_API_KEY",
            "volcengine": "ARK_API_KEY",
            "anyaigc": "ANYAIGC_API_KEY",
        }
        env_var = provider_env_keys.get(self.llm.provider, "ARK_API_KEY")
        if key := os.environ.get(env_var):
            return key
            
        # 2. 尝试从配置对象获取
        provider_config_keys = {
            "vertex": self.llm.vertex_api_key,
            "openrouter": self.llm.openrouter_api_key,
            "volcengine": self.llm.volcengine_api_key,
            "anyaigc": self.llm.anyaigc_api_key,
        }
        if key := provider_config_keys.get(self.llm.provider):
            return key
            
        # 3. 错误处理 (仅当两者都未找到时)
        raise ValueError(f"未找到 {self.llm.provider} 的 API Key (请设置环境变量 {env_var} 或在 config.toml 中配置)")


def load_config(config_path: Path | str = "config.toml") -> Config:
    """加载配置，优先级：环境变量 > config.toml > 默认值"""
    cfg = Config()

    config_path = Path(config_path)
    
    # 如果路径不存在且是相对路径，尝试从项目根目录查找
    if not config_path.exists() and not config_path.is_absolute():
        # 假设 config.py 在 src/inspoflow_v1/config.py
        # 项目根目录为 ../../../
        project_root = Path(__file__).resolve().parents[2]
        possible_path = project_root / config_path
        if possible_path.exists():
            config_path = possible_path

    if config_path.exists() and tomllib is not None:
        with open(config_path, "rb") as f:
            data = tomllib.load(f)
        cfg = _merge_config(cfg, data)

    cfg = _apply_env_overrides(cfg)
    return cfg


def _merge_config(cfg: Config, data: dict[str, Any]) -> Config:
    """将 TOML 数据合并到配置"""
    if "llm" in data:
        llm = data["llm"]
        # LLM 配置字段映射
        llm_fields = [
            "provider",
            "vertex_base_url", "vertex_model", "vertex_thinking_level",
            "openrouter_base_url", "openrouter_model",
            "volcengine_base_url", "volcengine_model",
            "anyaigc_base_url", "anyaigc_model",
            "timeout_s", "max_attempts",
            # API Keys
            "vertex_api_key", "openrouter_api_key", 
            "volcengine_api_key", "anyaigc_api_key"
        ]
        
        # 特殊映射: ark_api_key -> volcengine_api_key
        if "ark_api_key" in llm:
            cfg.llm.volcengine_api_key = llm["ark_api_key"]
            
        for field_name in llm_fields:
            if field_name in llm:
                setattr(cfg.llm, field_name, llm[field_name])

    if "output" in data:
        out = data["output"]
        if "dir" in out:
            cfg.output.dir = Path(out["dir"])
        if "write_split_files" in out:
            cfg.output.write_split_files = out["write_split_files"]
        if "save_partial_results" in out:
            cfg.output.save_partial_results = out["save_partial_results"]
        if "write_viewer_json" in out:
            cfg.output.write_viewer_json = out["write_viewer_json"]

    if "db" in data:
        db = data["db"]
        if "database_url" in db:
            cfg.db.database_url = str(db["database_url"] or "")

    if "pipeline" in data:
        pipe = data["pipeline"]
        if "shot_style" in pipe and pipe["shot_style"] in ("faithful", "creative"):
            cfg.shot_style = ShotStyle(pipe["shot_style"])

    return cfg


def _apply_env_overrides(cfg: Config) -> Config:
    """应用环境变量覆盖"""
    # Provider 切换
    if provider := os.environ.get("LLM_PROVIDER"):
        cfg.llm.provider = provider
    # Vertex AI 环境变量
    if vertex_model := os.environ.get("VERTEX_MODEL"):
        cfg.llm.vertex_model = vertex_model
    if thinking := os.environ.get("VERTEX_THINKING_LEVEL"):
        cfg.llm.vertex_thinking_level = thinking
    # 兼容原有环境变量（用于火山引擎）
    if base_url := os.environ.get("ARK_BASE_URL"):
        cfg.llm.volcengine_base_url = base_url
    if ark_model := os.environ.get("ARK_MODEL"):
        cfg.llm.volcengine_model = ark_model
    # AnyAIGC 环境变量
    if anyaigc_model := os.environ.get("ANYAIGC_MODEL"):
        cfg.llm.anyaigc_model = anyaigc_model
    return cfg
