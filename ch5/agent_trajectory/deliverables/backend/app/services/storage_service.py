"""存储服务：JSON 文件读写、进程内互斥锁、临时文件 + os.replace 原子写入与导入文件管理。

依据：design/03-database-design.md §2（存储目录与合并规则）、§7（生命周期与并发控制）、
design/08-security-design.md §3.4/§3.5（原子写入、路径与文件名安全）。

约束：
- 读取范围限定在 DATA_DIR/samples/dataset.json 与 DATA_DIR/imported/*.json；
- 忽略 `.gitkeep`、隐藏文件与 `.tmp-*` 临时文件；
- 导入文件名仅由服务端 uuid4 生成，不使用任何用户输入拼接路径；
- 任一读取/解析/写入/删除失败统一转换为 StorageError（500 STORAGE_ERROR），
  不泄漏内部路径与原始内容；
- 进程内单把 threading.Lock 串行化「读取合并 / 导入写入 / 删除」，由调用方通过 storage_lock() 持有。
"""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from app.core.config import get_settings
from app.core.errors import StorageError
from app.schemas.trajectory import Dataset

logger = logging.getLogger("app.storage")

_LOCK = threading.Lock()
_SAMPLE_FILENAME = "dataset.json"


@contextmanager
def storage_lock() -> Iterator[None]:
    """进程内互斥锁：串行化数据集读取合并、导入写入与删除（单进程单 worker）。"""
    with _LOCK:
        yield


def get_data_dir() -> Path:
    """数据根目录（环境变量 DATA_DIR，默认 ./data）。"""
    return Path(get_settings().data_dir)


def samples_dir() -> Path:
    """只读示例数据目录：DATA_DIR/samples。"""
    return get_data_dir() / "samples"


def imported_dir() -> Path:
    """可写导入数据目录：DATA_DIR/imported。"""
    return get_data_dir() / "imported"


def sample_dataset_path() -> Path:
    """内置示例数据集文件路径：DATA_DIR/samples/dataset.json。"""
    return samples_dir() / _SAMPLE_FILENAME


def _is_import_data_file(path: Path) -> bool:
    """仅接受 imported 目录下的普通 *.json 文件，排除隐藏文件与 .tmp-* 临时文件。"""
    name = path.name
    if not path.is_file() or not name.endswith(".json") or name.startswith("."):
        return False
    return True


def list_imported_files() -> list[Path]:
    """按文件名字典序返回导入数据文件；目录不存在时按空导入集合处理。"""
    directory = imported_dir()
    if not directory.exists():
        return []
    if not directory.is_dir():
        logger.error("导入数据路径不是目录")
        raise StorageError("轨迹数据存储读取失败")
    try:
        files = [path for path in directory.iterdir() if _is_import_data_file(path)]
    except OSError as exc:
        logger.error("枚举导入数据目录失败: %s", exc.__class__.__name__)
        raise StorageError("轨迹数据存储读取失败") from exc
    return sorted(files, key=lambda path: path.name)


def _read_json_file(path: Path, *, label: str) -> Any:
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        logger.error("读取%s失败: %s", label, exc.__class__.__name__)
        raise StorageError("轨迹数据存储读取失败") from exc


def _validate_dataset(data: Any, *, label: str) -> Dataset:
    try:
        return Dataset.model_validate(data)
    except PydanticValidationError as exc:
        logger.error("%s结构校验失败: %d 项错误", label, exc.error_count())
        raise StorageError("轨迹数据存储读取失败") from exc


def read_sample_dataset() -> Dataset:
    """读取并校验只读示例数据集；缺失、不可读或结构非法均抛出 StorageError。"""
    path = sample_dataset_path()
    if not path.is_file():
        logger.error("内置示例数据集缺失")
        raise StorageError("轨迹数据存储读取失败")
    data = _read_json_file(path, label="示例数据集")
    return _validate_dataset(data, label="示例数据集")


def read_imported_dataset(path: Path) -> Dataset:
    """读取并校验单个导入数据文件；损坏或结构非法均抛出 StorageError。"""
    data = _read_json_file(path, label="导入数据集")
    return _validate_dataset(data, label="导入数据集")


def read_imported_datasets() -> list[tuple[Path, Dataset]]:
    """按文件名字典序读取全部导入数据文件。"""
    return [(path, read_imported_dataset(path)) for path in list_imported_files()]


def _safe_unlink(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.error("清理临时文件失败: %s", path.name)


def _atomic_write_json(target: Path, data: dict[str, Any]) -> None:
    """先写同目录临时文件 `.tmp-<目标文件名>`，再 os.replace 原子替换目标文件。"""
    tmp = target.parent / f".tmp-{target.name}"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(data, ensure_ascii=False, indent=2)
        with open(tmp, "w", encoding="utf-8", newline="\n") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp, target)
    except (OSError, TypeError, ValueError) as exc:
        _safe_unlink(tmp)
        logger.error("原子写入失败: %s", exc.__class__.__name__)
        raise StorageError("轨迹数据存储写入失败") from exc


def write_imported_dataset(dataset: dict[str, Any]) -> str:
    """原子写入一份导入数据集，返回服务端生成的 importId（uuid4 小写带连字符）。"""
    import_id = str(uuid.uuid4())
    target = imported_dir() / f"{import_id}.json"
    _atomic_write_json(target, dataset)
    return import_id


def rewrite_imported_dataset(path: Path, dataset: dict[str, Any]) -> None:
    """原子回写已有导入数据文件（删除会话后仍有剩余会话时使用）。"""
    _atomic_write_json(path, dataset)


def delete_imported_file(path: Path) -> None:
    """删除导入数据文件（该文件已无剩余会话时使用）。"""
    try:
        path.unlink()
    except OSError as exc:
        logger.error("删除导入数据文件失败: %s", exc.__class__.__name__)
        raise StorageError("轨迹数据存储删除失败") from exc
