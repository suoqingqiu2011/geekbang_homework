"""应用配置：从环境变量与本地 .env 文件读取运行参数，并提供开箱可用的默认值。"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """后端服务配置，环境变量名与字段名大小写不敏感匹配（如 APP_HOST -> app_host）。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_host: str = Field(default="127.0.0.1")
    app_port: int = Field(default=8000, ge=1, le=65535)
    data_dir: Path = Field(default=Path("./data"))
    cors_origins: str = Field(default="http://127.0.0.1:5173,http://localhost:5173")
    max_import_bytes: int = Field(default=5242880, gt=0)
    max_convert_bytes: int = Field(default=52428800, gt=0)
    frontend_dist_dir: Path = Field(default=Path("../frontend/dist"))
    log_level: str = Field(default="INFO")

    @property
    def cors_origin_list(self) -> list[str]:
        """将逗号分隔的 CORS_ORIGINS 解析为去空白的来源列表。"""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """返回进程内单例配置对象。"""
    return Settings()
