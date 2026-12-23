"""pytest 公共 fixtures：隔离的临时 DATA_DIR（含示例数据集副本）与 TestClient。"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]
REAL_SAMPLE_PATH = BACKEND_DIR / "data" / "samples" / "dataset.json"


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """为每个测试创建隔离的 DATA_DIR（复制真实示例数据集），测试之间互不影响。"""
    root = tmp_path / "data"
    (root / "samples").mkdir(parents=True)
    (root / "imported").mkdir(parents=True)
    shutil.copyfile(REAL_SAMPLE_PATH, root / "samples" / "dataset.json")
    monkeypatch.setenv("DATA_DIR", str(root))
    get_settings.cache_clear()
    yield root
    get_settings.cache_clear()


@pytest.fixture()
def client(data_dir: Path) -> Iterator[TestClient]:
    """基于应用工厂创建 TestClient，使用隔离的临时数据目录。"""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
