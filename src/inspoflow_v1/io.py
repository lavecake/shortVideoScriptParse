"""文件操作：读取输入文本、输出 JSON

通用 I/O 工具函数。主要使用 output.py 中的 OutputWriter。
"""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any


def read_text_file(file_path: str | Path) -> str:
    """读取文本文件（UTF-8 编码）"""
    path = Path(file_path)
    return path.read_text(encoding="utf-8")


class DataclassJSONEncoder(json.JSONEncoder):
    """支持 dataclass 和 Enum 的 JSON 编码器"""

    def default(self, obj: Any) -> Any:
        if is_dataclass(obj) and not isinstance(obj, type):
            return asdict(obj)
        if isinstance(obj, Enum):
            return obj.value
        if isinstance(obj, Path):
            return str(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


def write_json(data: Any, file_path: str | Path) -> None:
    """写入 JSON 文件"""
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, cls=DataclassJSONEncoder)
