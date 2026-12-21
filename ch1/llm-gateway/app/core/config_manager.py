"""
ConfigurationManager — 配置加载与原子热更新（G17 修复，对应 SPEC §4.12）。

要点：
  - 配置来源优先级：环境变量 > .env > YAML 配置文件 > 默认值
  - reload() 先完整解析到新对象，成功后才原子替换指针，失败保留旧配置
  - 由文件系统 Watcher（见 main.py）触发 reload，无需重启服务（M4）
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

logger = logging.getLogger("llm-gateway.config")

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "gateway.yaml"

# 预算统计周期合法取值：all（历史累计，默认）/ day / week（周一起）/ month
BUDGET_PERIODS = ("all", "day", "week", "month")


@dataclass
class ProviderConfig:
    name: str
    api_base_url: str
    api_key_env: str = ""
    # 向后兼容的单一均价字段：若 YAML 只写这一项，则 prompt/completion 两价都等于它；
    # 若显式写了 cost_prompt_per_million_tokens / cost_completion_per_million_tokens，
    # 则以这两个字段为准，单一均价字段被忽略（路由加权价同样由分价重算，不读取均价）。
    cost_per_million_tokens: float = 1.0
    cost_prompt_per_million_tokens: Optional[float] = None
    cost_completion_per_million_tokens: Optional[float] = None
    thinking_capability: float = 0.5
    capacity: int = 10
    # 上游读取超时（秒）；None 表示继承 http_pool.read_timeout。
    # 显式配置时覆盖池级读取超时（连接/写入/池等待仍沿用池级配置）。
    timeout: Optional[float] = None
    model_aliases: dict[str, str] = field(default_factory=dict)
    # 原生结构化输出能力：json_schema | json_object | none
    #（none 表示不支持 response_format，由适配器用提示约束兜底，如 Anthropic）
    structured_output: str = "json_object"
    # 流式是否请求上游回传真实 usage（OpenAI stream_options.include_usage）。
    # 少数兼容上游不认该参数会直接 400，可在 provider 配置中置 false 关闭；
    # 适配器另有运行时 400 自动降级兜底（去掉参数重试一次）。
    stream_usage: bool = True

    def resolve_effective_costs(self) -> tuple[float, float]:
        """返回 (cost_prompt_per_million, cost_completion_per_million)。

        优先使用显式分价；若都未配置则回退到单一均价。
        """
        prompt = self.cost_prompt_per_million_tokens
        completion = self.cost_completion_per_million_tokens
        if prompt is None:
            prompt = self.cost_per_million_tokens
        if completion is None:
            completion = self.cost_per_million_tokens
        return float(prompt), float(completion)

    def resolve_api_key(self) -> str:
        """从环境变量动态解析 API Key（支持后续轮换，H4）。"""
        if not self.api_key_env:
            return ""
        return os.environ.get(self.api_key_env, "")

    def has_api_key(self) -> bool:
        """是否具备可用 Key（路由/适配器据此过滤不可用候选）。

        api_key_env 为空 = 无需 Key（如本地 ollama），视为可用；
        api_key_env 非空但对应环境变量缺失 = 配置缺失，不可用。
        """
        if not self.api_key_env:
            return True
        return bool(self.resolve_api_key())

    def resolve_read_timeout(self, default: float) -> float:
        """生效的上游读取超时：provider 显式配置优先，否则回退到池级默认值。"""
        if self.timeout is not None and self.timeout > 0:
            return float(self.timeout)
        return float(default)


@dataclass
class RateLimitConfig:
    refill_rate: float = 10.0
    bucket_capacity: float = 50.0
    per_model: float = 10.0
    per_endpoint: float = 100.0
    per_project: float = 1000.0
    per_user: float = 5000.0


@dataclass
class CircuitConfig:
    failure_threshold: int = 5
    recovery_timeout: float = 30.0
    half_open_max_calls: int = 3


@dataclass
class HttpPoolConfig:
    max_connections: int = 100
    max_keepalive: int = 20
    connect_timeout: float = 5.0
    read_timeout: float = 60.0


@dataclass
class KeyBinding:
    """API Key 的服务端主体绑定与硬配额（SPEC §4.1 / §8.1）。

    绑定后网关不再信任客户端自述的 user/project/budget_usd：
    - user/project 由服务端覆盖，避免换 project 重置预算、轮换限流桶；
    - budget_usd > 0 时作为该 Key 的硬性单请求上限，客户端只能收紧不能放开；
    - budget_period 为预算统计周期（all/day/week/month），绑定配置了 budget_usd
      时强制以服务端周期为准，客户端不能用不同周期绕开配额窗口。
    """

    user: str = "anonymous"
    project: str = "default"
    budget_usd: float = 0.0
    budget_period: str = "all"


@dataclass
class ModelEntry:
    name: str
    provider: str
    routing_weight: float = 1.0
    # 0 = 不限制（默认关闭，行为与改造前完全一致）
    context_window: int = 0


def _parse_task_routes(raw: Any) -> dict[str, list[str]]:
    """解析任务路由表：{任务名: [模型名, ...]}（也接受单个模型名字符串）。

    非列表/空值条目忽略，避免一处笔误让整次配置加载失败。
    """
    routes: dict[str, list[str]] = {}
    if not isinstance(raw, dict):
        return routes
    for key, value in raw.items():
        name = str(key).strip()
        if not name:
            continue
        if isinstance(value, str):
            chain = [value.strip()]
        elif isinstance(value, (list, tuple)):
            chain = [str(item).strip() for item in value if str(item).strip()]
        else:
            continue
        chain = [m for m in chain if m]
        if chain:
            routes[name] = chain
    return routes


@dataclass
class AppConfig:
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 4
    log_level: str = "INFO"
    # 反向代理信任边界：仅当直连对端命中 trusted_proxies 时才采信 X-Forwarded-For，
    # 否则一律使用 TCP 对端地址，防止客户端伪造 trace 中的 client_ip。
    trust_proxy_headers: bool = False
    trusted_proxies: list[str] = field(default_factory=list)
    db_path: str = "data/metrics.db"
    tracing_ttl: float = 3600.0
    # 观察表（unbilled_attempt_costs）保留天数，用于评估失败开销的漏算规模。
    # <= 0 表示不清理（不建议）。仅影响该观察表，不影响 usage_metrics / traces。
    unbilled_retention_days: int = 30
    rate_limit: RateLimitConfig = field(default_factory=RateLimitConfig)
    circuit: CircuitConfig = field(default_factory=CircuitConfig)
    http_pool: HttpPoolConfig = field(default_factory=HttpPoolConfig)
    api_keys: list[str] = field(default_factory=list)
    # key -> 主体绑定/硬配额；仅对以对象形式声明 api_keys 的条目生效
    key_bindings: dict[str, KeyBinding] = field(default_factory=dict)
    providers: dict[str, ProviderConfig] = field(default_factory=dict)
    available_models: list[ModelEntry] = field(default_factory=list)
    # 任务类型 / 任务标签 → 有序候选链（模型名列表，route 时按链内顺序优先）
    task_type_routes: dict[str, list[str]] = field(default_factory=dict)
    task_tag_routes: dict[str, list[str]] = field(default_factory=dict)

    @property
    def loaded(self) -> bool:
        return len(self.providers) > 0


def _get(d: dict, key: str, default: Any = None) -> Any:
    # 显式 null（YAML 里写成 `key:`）按“未配置”处理，避免 float(None)/int(None)
    # 让整次热更新失败（reload 会保留旧配置，表现为改文件却不生效）。
    if not d:
        return default
    value = d.get(key, default)
    return default if value is None else value


def _opt_float(d: dict, key: str) -> Optional[float]:
    """读取可选浮点配置：键缺失或值为 null 时返回 None。"""
    value = _get(d, key)
    return float(value) if value is not None else None


class ConfigurationManager:
    """带原子热更新的配置管理器。"""

    def __init__(self, config_path: Optional[str] = None, env_prefix: str = "GATEWAY_"):
        self._config = AppConfig()
        self._config_file_path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
        self._env_prefix = env_prefix
        self._lock = asyncio.Lock()
        self._version = 0
        self._last_load_time: float = 0.0

    # ── 公开访问 ─────────────────────────────────────────────
    @property
    def config(self) -> AppConfig:
        return self._config

    @property
    def version(self) -> int:
        return self._version

    @property
    def last_load_time(self) -> float:
        return self._last_load_time

    def get_api_keys(self) -> list[str]:
        """网关级 API Key（env 覆盖优先）。"""
        env_keys = os.environ.get(f"{self._env_prefix}API_KEYS", "")
        if env_keys.strip():
            return [k.strip() for k in env_keys.split(",") if k.strip()]
        return list(self._config.api_keys)

    def get_key_binding(self, key: str) -> Optional[KeyBinding]:
        """返回该 Key 的服务端主体绑定；未绑定（含 env 注入的 Key）返回 None。"""
        return self._config.key_bindings.get(key)

    # ── 加载与热更新 ─────────────────────────────────────────
    async def reload(self) -> bool:
        """
        ★ G17：原子重载。
          1) 从磁盘完整解析出新配置
          2) 成功后才原子替换 self._config
          3) 任何异常保留旧配置
        """
        async with self._lock:
            old_version = self._version
            try:
                new_config = await asyncio.to_thread(self._parse_full_config)
                object.__setattr__(self._config, "__dict__", dict(new_config.__dict__))
                self._version += 1
                self._last_load_time = time.time()
                logger.info(
                    "Configuration reloaded (v%d): %d providers, %d models",
                    self._version,
                    len(self._config.providers),
                    len(self._config.available_models),
                )
                return True
            except Exception as exc:  # noqa: BLE001 - 解析失败不崩溃
                logger.error("Config reload FAILED (kept v%d): %s", old_version, exc, exc_info=True)
                return False

    # ── 解析 ─────────────────────────────────────────────────
    def _parse_full_config(self) -> AppConfig:
        cfg = AppConfig()
        raw: dict = {}
        if self._config_file_path.exists():
            with open(self._config_file_path, "r", encoding="utf-8") as fh:
                raw = yaml.safe_load(fh) or {}

        # server
        server = raw.get("server", {}) or {}
        cfg.host = self._env_str("HOST", _get(server, "host", cfg.host))
        cfg.port = self._env_int("PORT", _get(server, "port", cfg.port))
        cfg.workers = self._env_int("WORKERS", _get(server, "workers", cfg.workers))
        cfg.log_level = self._env_str("LOG_LEVEL", _get(server, "log_level", cfg.log_level))
        cfg.trust_proxy_headers = self._env_bool(
            "TRUST_PROXY_HEADERS",
            _get(server, "trust_proxy_headers", cfg.trust_proxy_headers),
        )
        cfg.trusted_proxies = self._env_list(
            "TRUSTED_PROXIES", _get(server, "trusted_proxies", cfg.trusted_proxies)
        )

        # storage
        storage = raw.get("storage", {}) or {}
        cfg.db_path = self._env_str("DB_PATH", _get(storage, "db_path", cfg.db_path))
        cfg.tracing_ttl = self._env_float("TRACING_TTL", _get(storage, "tracing_ttl", cfg.tracing_ttl))
        cfg.unbilled_retention_days = int(self._env_float(
            "UNBILLED_RETENTION_DAYS",
            _get(storage, "unbilled_retention_days", cfg.unbilled_retention_days),
        ))

        # rate_limit
        rl = raw.get("rate_limit", {}) or {}
        cfg.rate_limit = RateLimitConfig(
            refill_rate=self._env_float("RATE_REFILL", _get(rl, "refill_rate", 10.0)),
            bucket_capacity=self._env_float("RATE_BUCKET", _get(rl, "bucket_capacity", 50.0)),
            per_model=self._env_float("RATE_MODEL", _get(rl, "per_model", 10.0)),
            per_endpoint=self._env_float("RATE_ENDPOINT", _get(rl, "per_endpoint", 100.0)),
            per_project=self._env_float("RATE_PROJECT", _get(rl, "per_project", 1000.0)),
            per_user=self._env_float("RATE_USER", _get(rl, "per_user", 5000.0)),
        )

        # circuit_breaker
        cb = raw.get("circuit_breaker", {}) or {}
        cfg.circuit = CircuitConfig(
            failure_threshold=self._env_int("CB_THRESHOLD", _get(cb, "failure_threshold", 5)),
            recovery_timeout=self._env_float("CB_RECOVERY", _get(cb, "recovery_timeout", 30.0)),
            half_open_max_calls=self._env_int("CB_HALF_OPEN", _get(cb, "half_open_max_calls", 3)),
        )

        # http_pool
        hp = raw.get("http_pool", {}) or {}
        cfg.http_pool = HttpPoolConfig(
            max_connections=self._env_int("POOL_CONNS", _get(hp, "max_connections", 100)),
            max_keepalive=self._env_int("POOL_KEEPALIVE", _get(hp, "max_keepalive", 20)),
            connect_timeout=self._env_float("POOL_CONNECT_TO", _get(hp, "connect_timeout", 5.0)),
            read_timeout=self._env_float("POOL_READ_TO", _get(hp, "read_timeout", 60.0)),
        )

        # api_keys：支持纯字符串（向后兼容）或
        #   {key, user, project, budget_usd} 对象（服务端主体绑定 + 硬配额）
        cfg.api_keys = []
        cfg.key_bindings = {}
        for item in (_get(raw, "api_keys", []) or []):
            if isinstance(item, dict):
                key = str(_get(item, "key", "") or "")
                if not key:
                    continue
                cfg.api_keys.append(key)
                raw_period = _get(item, "budget_period", "all")
                period = str(raw_period).strip().lower()
                if period not in BUDGET_PERIODS:
                    raise ValueError(
                        "api_keys budget_period must be one of "
                        f"{'/'.join(BUDGET_PERIODS)}: got {raw_period!r}"
                    )
                cfg.key_bindings[key] = KeyBinding(
                    user=str(_get(item, "user", "anonymous")),
                    project=str(_get(item, "project", "default")),
                    budget_usd=float(_get(item, "budget_usd", 0.0)),
                    budget_period=period,
                )
                continue
            key = str(item)
            if key:
                cfg.api_keys.append(key)

        # providers
        cfg.providers = {}
        for name, p in (_get(raw, "providers", {}) or {}).items():
            provider_cfg = ProviderConfig(
                name=str(name),
                api_base_url=str(_get(p, "api_base_url", "")),
                api_key_env=str(_get(p, "api_key_env", "")),
                # 向后兼容：单一均价仍读取，若显式写了分价则优先使用
                cost_per_million_tokens=float(_get(p, "cost_per_million_tokens", 1.0)),
                cost_prompt_per_million_tokens=_opt_float(p, "cost_prompt_per_million_tokens"),
                cost_completion_per_million_tokens=_opt_float(p, "cost_completion_per_million_tokens"),
                thinking_capability=float(_get(p, "thinking_capability", 0.5)),
                capacity=int(_get(p, "capacity", 10)),
                timeout=_opt_float(p, "timeout"),
                model_aliases={str(k): str(v) for k, v in (_get(p, "model_aliases", {}) or {}).items()},
                structured_output=str(_get(p, "structured_output", "json_object")),
                stream_usage=bool(_get(p, "stream_usage", True)),
            )
            if not any(
                _get(p, k) is not None
                for k in (
                    "cost_per_million_tokens",
                    "cost_prompt_per_million_tokens",
                    "cost_completion_per_million_tokens",
                )
            ):
                logger.warning(
                    "Provider '%s' 未配置任何价格字段，按 $%.1f/M 计费；"
                    "请补充 cost_per_million_tokens 或分价字段",
                    name,
                    provider_cfg.cost_per_million_tokens,
                )
            cfg.providers[name] = provider_cfg

        # available_models
        cfg.available_models = []
        for m in (_get(raw, "available_models", []) or []):
            if isinstance(m, dict) and m.get("name") and m.get("provider"):
                cfg.available_models.append(
                    ModelEntry(
                        name=str(m["name"]),
                        provider=str(m["provider"]),
                        routing_weight=float(_get(m, "routing_weight", 1.0)),
                        context_window=int(_get(m, "context_window", 0) or 0),
                    )
                )

        # task_routing：任务类型/任务标签 → 有序候选链
        tr = raw.get("task_routing", {}) or {}
        if isinstance(tr, dict):
            cfg.task_type_routes = _parse_task_routes(tr.get("types"))
            cfg.task_tag_routes = _parse_task_routes(tr.get("tags"))
        # 严格校验：链内模型必须已在 available_models 中声明，否则拒绝整份配置
        # （热更新失败时 reload 保留旧配置，不会半量生效；首次加载失败则启动报错）。
        known_models = {m.name for m in cfg.available_models}
        unknown_refs: list[str] = []
        for kind, routes in (("types", cfg.task_type_routes), ("tags", cfg.task_tag_routes)):
            for key, chain in routes.items():
                missing = [m for m in chain if m not in known_models]
                if missing:
                    unknown_refs.append(f"{kind}.{key}: {', '.join(missing)}")
        if unknown_refs:
            raise ValueError(
                "task_routing references unknown models (not declared in available_models): "
                + "; ".join(unknown_refs)
            )

        if not cfg.providers:
            raise ValueError("No providers defined in config")
        return cfg

    # ── env 辅助 ─────────────────────────────────────────────
    def _env_str(self, key: str, default: Any) -> str:
        return os.environ.get(f"{self._env_prefix}{key}", str(default))

    def _env_int(self, key: str, default: Any) -> int:
        try:
            return int(os.environ.get(f"{self._env_prefix}{key}", str(default)))
        except (TypeError, ValueError):
            return int(default)

    def _env_bool(self, key: str, default: Any) -> bool:
        raw: Any = os.environ.get(f"{self._env_prefix}{key}")
        if raw is None:
            raw = default
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in {"1", "true", "yes", "on"}

    def _env_list(self, key: str, default: Any) -> list[str]:
        raw: Any = os.environ.get(f"{self._env_prefix}{key}")
        if raw is None:
            raw = default
        items = raw.split(",") if isinstance(raw, str) else list(raw or [])
        return [str(item).strip() for item in items if str(item).strip()]

    def _env_float(self, key: str, default: Any) -> float:
        try:
            return float(os.environ.get(f"{self._env_prefix}{key}", str(default)))
        except (TypeError, ValueError):
            return float(default)
