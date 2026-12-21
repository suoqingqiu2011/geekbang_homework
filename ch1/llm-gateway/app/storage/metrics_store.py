"""
MetricsStore — 异步 SQLite 指标/追踪/计费/熔断存储（G2+G3 修复）。

对应 SPEC §4.11：
  - WAL 模式 + busy_timeout：并发读写安全
  - INSERT OR IGNORE + 唯一约束：计费"恰好一次"（billing_id）
  - 熔断状态持久化：跨 worker 单一事实来源
  - 单连接复用 + 事件循环线程绑定（aiosqlite 内部处理）
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import time
from datetime import datetime, timedelta
from typing import Any, Optional

import aiosqlite

logger = logging.getLogger("llm-gateway.metrics-store")

DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "metrics.db"
)


def budget_period_start(period: str, now: Optional[float] = None) -> float:
    """返回预算统计窗口起点的 Unix 时间戳（网关本地时区）。

    - all: 0.0（不限起点，历史累计）
    - day: 本地当日 00:00:00
    - week: 本地本周一 00:00:00
    - month: 本地本月 1 日 00:00:00
    """
    if period == "all":
        return 0.0
    current = datetime.fromtimestamp(time.time() if now is None else now)
    if period == "day":
        start = current.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        start = (current - timedelta(days=current.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    elif period == "month":
        start = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        raise ValueError(f"Unknown budget period: {period!r}")
    return start.timestamp()

_TABLES = """
CREATE TABLE IF NOT EXISTS usage_metrics (
    billing_id     TEXT PRIMARY KEY,          -- 幂等计费键（恰好一次）
    trace_id       TEXT NOT NULL,
    provider       TEXT NOT NULL,
    model          TEXT NOT NULL,
    user_id        TEXT DEFAULT 'anonymous',
    project_id     TEXT DEFAULT 'default',
    endpoint       TEXT DEFAULT 'chat/completions',
    prompt_tokens  INTEGER NOT NULL,
    completion_tokens INTEGER NOT NULL,
    total_tokens   INTEGER NOT NULL,
    complete       INTEGER NOT NULL DEFAULT 1,   -- 是否完整(上游真实)用量
    estimated      INTEGER NOT NULL DEFAULT 0,   -- 是否本地估算(如字符数)而非真实 token
    latency_ms     REAL NOT NULL,
    ttft_ms        REAL NOT NULL,
    cost_usd       REAL NOT NULL,
    attempts       INTEGER DEFAULT 1,
    fallback_used  INTEGER DEFAULT 0,
    stream         INTEGER DEFAULT 0,
    created_at     REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS traces (
    trace_id    TEXT PRIMARY KEY,
    created_at  REAL NOT NULL,
    endpoint    TEXT,
    user_id     TEXT,
    project_id  TEXT,
    client_ip   TEXT,
    model       TEXT,
    provider    TEXT,
    status      TEXT,                          -- success | error | cancelled
    error_code  TEXT,
    latency_ms  REAL,
    payload     TEXT                            -- JSON 快照（元数据，不含原文）
);

CREATE TABLE IF NOT EXISTS error_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    trace_id    TEXT,
    provider    TEXT,
    model       TEXT DEFAULT '',
    error_code  TEXT,
    message     TEXT,
    created_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS circuit_states (
    provider          TEXT PRIMARY KEY,
    state             TEXT NOT NULL,           -- closed | open | half_open
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    opened_at         REAL NOT NULL DEFAULT 0,
    half_open_calls   INTEGER NOT NULL DEFAULT 0,
    updated_at        REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS prompt_templates (
    template_id   TEXT NOT NULL,
    name          TEXT NOT NULL,
    content       TEXT NOT NULL,
    version       INTEGER NOT NULL DEFAULT 1,
    updated_at    REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (template_id, version)
);

CREATE TABLE IF NOT EXISTS daily_aggregates (
    day          TEXT NOT NULL,                -- YYYY-MM-DD
    provider     TEXT NOT NULL,
    model        TEXT NOT NULL,
    requests     INTEGER NOT NULL DEFAULT 0,
    errors       INTEGER NOT NULL DEFAULT 0,
    prompt_tokens     INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd     REAL NOT NULL DEFAULT 0.0,
    total_latency_ms REAL NOT NULL DEFAULT 0.0,
    PRIMARY KEY (day, provider, model)
);

CREATE TABLE IF NOT EXISTS unbilled_attempt_costs (
    attempt_key   TEXT PRIMARY KEY,               -- billing_id:provider:model:attempt，防重复累加
    billing_id    TEXT NOT NULL,                  -- 与 usage_metrics 幂等键对齐
    trace_id      TEXT NOT NULL,
    project_id    TEXT,
    provider      TEXT NOT NULL DEFAULT '',
    model         TEXT NOT NULL DEFAULT '',
    reason        TEXT NOT NULL,                  -- 失败错误码（如 upstream_error）
    prompt_tokens INTEGER NOT NULL DEFAULT 0,     -- 本地估算（失败尝试无上游 usage）
    cost_usd      REAL NOT NULL DEFAULT 0.0,      -- 仅按 prompt 估算，completion 记 0
    estimated     INTEGER NOT NULL DEFAULT 1,     -- 恒为 1：该表只存估算值
    created_at    REAL NOT NULL
);

-- 流式半程失败观测（append-only）：已向客户端吐字后失败的上游尝试。
-- 与 traces 分离，避免中途写入冻结最终 trace（traces 使用 INSERT OR IGNORE），
-- 也避免写入 error_log 虚增 summary.errors。
CREATE TABLE IF NOT EXISTS stream_attempt_failures (
    attempt_key   TEXT PRIMARY KEY,               -- billing_id:provider:model:attempt，防重复累加
    billing_id    TEXT NOT NULL,
    trace_id      TEXT NOT NULL,
    provider      TEXT NOT NULL,
    model         TEXT NOT NULL,
    attempt       INTEGER NOT NULL,
    stream_chars  INTEGER NOT NULL,
    error_code    TEXT NOT NULL,
    created_at    REAL NOT NULL
);

"""

# 索引单独拆分：必须在旧库补列迁移（如 error_log.model）之后执行，
# 否则旧库缺列时 CREATE INDEX 会在启动阶段直接报 no such column。
_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_usage_created ON usage_metrics (created_at);
CREATE INDEX IF NOT EXISTS idx_usage_provider ON usage_metrics (provider);
-- summary group_by=provider|model|provider_model 的覆盖索引
CREATE INDEX IF NOT EXISTS idx_usage_provider_model ON usage_metrics (provider, model);
CREATE INDEX IF NOT EXISTS idx_usage_model ON usage_metrics (model);
-- 带 days 时间窗的分组汇总：时间过滤 + provider/model 分组
CREATE INDEX IF NOT EXISTS idx_usage_created_provider_model
    ON usage_metrics (created_at, provider, model);
-- 预算查询（query_spent_usd 按 project_id 求和 cost_usd）覆盖索引：
-- 避免每个带预算请求都对 usage_metrics 全表扫描。
CREATE INDEX IF NOT EXISTS idx_usage_project_cost ON usage_metrics (project_id, cost_usd);
-- 周期预算查询（query_spent_usd with since）：项目 + 时间范围 + cost 覆盖索引
CREATE INDEX IF NOT EXISTS idx_usage_project_created_cost
    ON usage_metrics (project_id, created_at, cost_usd);
CREATE INDEX IF NOT EXISTS idx_traces_created ON traces (created_at);
-- traces 按 provider/model 过滤 + 时间倒序
CREATE INDEX IF NOT EXISTS idx_traces_provider_model ON traces (provider, model, created_at);
CREATE INDEX IF NOT EXISTS idx_error_created ON error_log (created_at);
-- summary grouped errors：按 provider / provider+model + 时间窗聚合
CREATE INDEX IF NOT EXISTS idx_error_provider_created ON error_log (provider, created_at);
CREATE INDEX IF NOT EXISTS idx_error_provider_model_created ON error_log (provider, model, created_at);
CREATE INDEX IF NOT EXISTS idx_unbilled_created ON unbilled_attempt_costs (created_at);
CREATE INDEX IF NOT EXISTS idx_unbilled_project ON unbilled_attempt_costs (project_id, created_at);
CREATE INDEX IF NOT EXISTS idx_stream_attempt_created ON stream_attempt_failures (created_at);
CREATE INDEX IF NOT EXISTS idx_stream_attempt_trace ON stream_attempt_failures (trace_id);
"""


class MetricsStore:
    """异步 SQLite 存储（WAL）。"""

    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._db: Optional[aiosqlite.Connection] = None
        self._closed = False

    # ── 生命周期 ─────────────────────────────────────────────
    async def initialize(self) -> None:
        if self._db is not None:
            return
        self._db = await aiosqlite.connect(self.db_path, timeout=10.0)
        self._db.row_factory = sqlite3.Row
        await self._db.execute("PRAGMA journal_mode=WAL;")
        await self._db.execute("PRAGMA busy_timeout=5000;")
        await self._db.execute("PRAGMA synchronous=NORMAL;")
        await self._db.executescript(_TABLES)
        await self._migrate_prompt_templates_if_needed()
        await self._migrate_usage_columns_if_needed()
        await self._migrate_daily_aggregates_if_needed()
        await self._migrate_error_log_if_needed()
        await self._db.executescript(_INDEXES)
        await self._db.commit()
        logger.info("MetricsStore initialized: %s", self.db_path)

    async def close(self) -> None:
        if self._db is not None and not self._closed:
            await self._db.close()
            self._closed = True

    def _require_db(self) -> aiosqlite.Connection:
        if self._db is None:
            raise RuntimeError("MetricsStore.initialize() must be called first")
        return self._db

    # ── 就绪探测 ─────────────────────────────────────────────
    async def ping(self) -> None:
        """轻量存活探测：只读 SELECT 1，不产生写放大（/readyz 使用）。"""
        db = self._require_db()
        cursor = await db.execute("SELECT 1")
        await cursor.fetchone()

    # ── 用量与计费（恰好一次）─────────────────────────────────
    async def record_usage(
        self,
        *,
        billing_id: str,
        trace_id: str,
        provider: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: float,
        ttft_ms: float = 0.0,
        cost_usd: float = 0.0,
        attempts: int = 1,
        fallback_used: bool = False,
        stream: bool = False,
        complete: bool = True,
        estimated: bool = False,
        user_id: str = "anonymous",
        project_id: str = "default",
    ) -> bool:
        """
        幂等写入用量记录（INSERT OR IGNORE）。

        返回 True=新插入，False=已存在（重复计费被忽略）。
        """
        db = self._require_db()
        total = prompt_tokens + completion_tokens
        # 明细与日报必须同事务提交：任一语句失败整体回滚，避免"明细已记账、
        # 日报未累计"的永久不一致（崩溃/异常时不再留下半条账）。
        try:
            cursor = await db.execute(
                """
                INSERT OR IGNORE INTO usage_metrics (
                    billing_id, trace_id, provider, model, user_id, project_id, endpoint,
                    prompt_tokens, completion_tokens, total_tokens, complete, estimated,
                    latency_ms, ttft_ms, cost_usd, attempts, fallback_used, stream, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'chat/completions', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    billing_id, trace_id, provider, model, user_id, project_id,
                    prompt_tokens, completion_tokens, total, int(complete), int(estimated),
                    latency_ms, ttft_ms, cost_usd, attempts, int(fallback_used), int(stream),
                    time.time(),
                ),
            )
            inserted = cursor.rowcount == 1
            if inserted:
                # 内部不再 commit，由本函数统一提交
                await self._bump_daily_aggregate(
                    provider, model, prompt_tokens, completion_tokens, total,
                    latency_ms, cost_usd,
                )
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        return inserted

    async def _bump_daily_aggregate(
        self, provider: str, model: str,
        prompt_tokens: int, completion_tokens: int, total_tokens: int,
        latency_ms: float, cost_usd: float,
    ) -> None:
        """累加日报。仅由 record_usage 在同一事务内调用，本函数不再 commit。"""
        db = self._require_db()
        day = time.strftime("%Y-%m-%d")
        await db.execute(
            """
            INSERT INTO daily_aggregates (
                day, provider, model, requests, errors,
                prompt_tokens, completion_tokens, total_tokens, cost_usd, total_latency_ms
            ) VALUES (?, ?, ?, 1, 0, ?, ?, ?, ?, ?)
            ON CONFLICT(day, provider, model) DO UPDATE SET
                requests = requests + 1,
                prompt_tokens = prompt_tokens + excluded.prompt_tokens,
                completion_tokens = completion_tokens + excluded.completion_tokens,
                total_tokens = total_tokens + excluded.total_tokens,
                cost_usd = cost_usd + excluded.cost_usd,
                total_latency_ms = total_latency_ms + excluded.total_latency_ms
            """,
            (
                day, provider, model,
                prompt_tokens, completion_tokens, total_tokens,
                cost_usd, latency_ms,
            ),
        )

    async def record_daily_error(self, provider: str, model: str) -> None:
        """累加某 provider/model 的终态失败数（供 daily 错误率使用）。

        只统计已进入 provider 候选链的失败（上游错误 / 部分输出后失败），
        不包含限流、鉴权、参数校验等请求前置拒绝，也不包含客户端取消。
        """
        db = self._require_db()
        day = time.strftime("%Y-%m-%d")
        await db.execute(
            """
            INSERT INTO daily_aggregates (
                day, provider, model, requests, errors,
                prompt_tokens, completion_tokens, total_tokens, cost_usd, total_latency_ms
            ) VALUES (?, ?, ?, 0, 1, 0, 0, 0, 0.0, 0.0)
            ON CONFLICT(day, provider, model) DO UPDATE SET
                errors = errors + 1
            """,
            (day, provider, model),
        )
        await db.commit()

    # ── 预算：按实际 token 用量核算累计花费 ────────────────────
    async def query_spent_usd(
        self, project_id: str, *, since: Optional[float] = None
    ) -> float:
        """查询某项目累计真实花费（用于预算路由的 spent_usd）。

        since > 0 时只统计 created_at >= since 的记录（按预算周期窗口），
        None / <= 0 统计全部历史。估算行（estimated=1）落库时 cost_usd 已强制为 0，
        天然不计入累计；因此累计值即"实际 token 用量对应的真实花费"。
        """
        db = self._require_db()
        if since is not None and since > 0:
            cursor = await db.execute(
                "SELECT COALESCE(SUM(cost_usd), 0.0) AS spent FROM usage_metrics "
                "WHERE project_id = ? AND created_at >= ?",
                (project_id, since),
            )
        else:
            cursor = await db.execute(
                "SELECT COALESCE(SUM(cost_usd), 0.0) AS spent FROM usage_metrics WHERE project_id = ?",
                (project_id,),
            )
        row = await cursor.fetchone()
        return float(row["spent"])

    # ── 观察模式：失败请求可能已产生的上游花费 ─────────────────
    async def record_unbilled_attempt_cost(
        self,
        *,
        billing_id: str,
        trace_id: str,
        project_id: str,
        provider: str,
        model: str,
        reason: str,
        prompt_tokens: int,
        cost_usd: float,
    ) -> bool:
        """记录失败请求的上游花费，**仅供观察，不参与预算累计**。

        失败尝试拿不到上游 usage，prompt_tokens 为本地估算、completion 记 0，
        因此该值用于评估「漏算规模」（量级判断），不作为对账依据。
        attempt_key 幂等：同一请求重复失败（客户端重试）不会重复累加。
        """
        db = self._require_db()
        key = f"{billing_id}:{provider}:{model}"
        cursor = await db.execute(
            "INSERT OR IGNORE INTO unbilled_attempt_costs "
            "(attempt_key, billing_id, trace_id, project_id, provider, model, "
            " reason, prompt_tokens, cost_usd, estimated, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (
                key, billing_id, trace_id, project_id, provider, model,
                reason, prompt_tokens, cost_usd, time.time(),
            ),
        )
        await db.commit()
        return cursor.rowcount > 0

    async def purge_unbilled_attempt_costs(self, retention_days: int) -> int:
        """删除超过保留期的观察数据（仅 unbilled_attempt_costs，不影响账目表）。

        retention_days <= 0 时不做任何事并返回 0。
        """
        if retention_days <= 0:
            return 0
        cutoff = time.time() - retention_days * 86400.0
        db = self._require_db()
        cursor = await db.execute(
            "DELETE FROM unbilled_attempt_costs WHERE created_at < ?", (cutoff,)
        )
        await db.commit()
        return cursor.rowcount

    # ── 流式半程失败观测（append-only，不影响 trace/错误率）─────
    async def record_stream_attempt_failure(
        self,
        *,
        billing_id: str,
        trace_id: str,
        provider: str,
        model: str,
        attempt: int,
        stream_chars: int,
        error_code: str,
    ) -> bool:
        """记录一次"已向客户端吐字后失败"的上游尝试。

        attempt_key 幂等：同一请求的同一候选/尝试重复上报不会重复累加。
        该表仅用于审计半程失败，不参与 error_log / summary.errors 统计。
        """
        db = self._require_db()
        key = f"{billing_id}:{provider}:{model}:{attempt}"
        cursor = await db.execute(
            "INSERT OR IGNORE INTO stream_attempt_failures "
            "(attempt_key, billing_id, trace_id, provider, model, attempt, "
            " stream_chars, error_code, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                key, billing_id, trace_id, provider, model, attempt,
                stream_chars, error_code, time.time(),
            ),
        )
        await db.commit()
        return cursor.rowcount > 0

    async def purge_stream_attempt_failures(self, retention_days: int) -> int:
        """删除超过保留期的流式半程失败观测数据。"""
        if retention_days <= 0:
            return 0
        cutoff = time.time() - retention_days * 86400.0
        db = self._require_db()
        cursor = await db.execute(
            "DELETE FROM stream_attempt_failures WHERE created_at < ?", (cutoff,)
        )
        await db.commit()
        return cursor.rowcount

    async def summarize_unbilled_attempt_costs(self, days: int = 7) -> dict[str, Any]:
        """按天窗口汇总观察数据：总量 + 按 reason 分组（用于评估漏算规模）。"""
        db = self._require_db()
        since = time.time() - max(days, 1) * 86400.0
        cursor = await db.execute(
            "SELECT COUNT(*) AS count, COALESCE(SUM(cost_usd), 0.0) AS cost_usd "
            "FROM unbilled_attempt_costs WHERE created_at >= ?",
            (since,),
        )
        total = await cursor.fetchone()
        cursor = await db.execute(
            "SELECT reason, COUNT(*) AS count, COALESCE(SUM(cost_usd), 0.0) AS cost_usd "
            "FROM unbilled_attempt_costs WHERE created_at >= ? "
            "GROUP BY reason ORDER BY cost_usd DESC",
            (since,),
        )
        by_reason = [dict(row) for row in await cursor.fetchall()]
        return {
            "days": days,
            "count": int(total["count"]),
            "cost_usd": float(total["cost_usd"]),
            "by_reason": by_reason,
            "note": "观察数据：prompt 估算、completion 记 0，不参与预算累计",
        }

    # ── Trace ─────────────────────────────────────────────────
    async def record_trace(self, trace: dict[str, Any]) -> None:
        db = self._require_db()
        # 运行时指标固化在 trace["runtime"]（TraceFreezeRecord.snapshot()），
        # 状态列须从 runtime 读取，否则恒为默认值 success，与 payload 不一致。
        runtime = trace.get("runtime", {})
        await db.execute(
            """
            INSERT OR IGNORE INTO traces (
                trace_id, created_at, endpoint, user_id, project_id, client_ip,
                model, provider, status, error_code, latency_ms, payload
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trace.get("trace_id", ""),
                trace.get("timestamp_us", time.time()),
                trace.get("endpoint", "chat/completions"),
                trace.get("user_id", "anonymous"),
                trace.get("project_id", "default"),
                trace.get("client_ip", "unknown"),
                runtime.get("model", trace.get("model", "")),
                runtime.get("provider", trace.get("provider", "")),
                runtime.get("status", trace.get("status", "success")),
                runtime.get("error_code", trace.get("error_code")),
                runtime.get("latency_ms", trace.get("latency_ms")),
                json.dumps(runtime, ensure_ascii=False),
            ),
        )
        await db.commit()

    async def record_error(
        self, trace_id: str, provider: str, error_code: str, message: str,
        model: str = "",
    ) -> None:
        db = self._require_db()
        await db.execute(
            "INSERT INTO error_log (trace_id, provider, model, error_code, message, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (trace_id, provider, model, error_code, message[:1000], time.time()),
        )
        await db.commit()

    # ── 熔断器状态（跨 worker 单一事实来源）────────────────────
    async def get_circuit_state(self, provider: str) -> dict[str, Any]:
        db = self._require_db()
        cursor = await db.execute(
            "SELECT * FROM circuit_states WHERE provider = ?", (provider,)
        )
        row = await cursor.fetchone()
        if row is None:
            return {
                "provider": provider, "state": "closed", "consecutive_failures": 0,
                "opened_at": 0.0, "half_open_calls": 0,
            }
        return dict(row)

    async def should_block_provider(
        self, provider: str, threshold: int, recovery_timeout: float, half_open_max_calls: int
    ) -> tuple[bool, str]:
        """
        熔断判定（对应 SPEC §4.7）。
        返回 (blocked, reason)：reason ∈ {"", "circuit_open", "half_open_probe"}
        """
        db = self._require_db()
        st = await self.get_circuit_state(provider)
        now = time.time()

        if st["state"] == "closed":
            if st["consecutive_failures"] >= threshold:
                await db.execute(
                    """
                    INSERT INTO circuit_states (provider, state, consecutive_failures, opened_at, half_open_calls, updated_at)
                    VALUES (?, 'open', ?, ?, 0, ?)
                    ON CONFLICT(provider) DO UPDATE SET
                        state='open', opened_at=excluded.opened_at, updated_at=excluded.updated_at
                    """,
                    (provider, st["consecutive_failures"], now, now),
                )
                await db.commit()
                logger.warning("Circuit OPEN for provider=%s (failures=%d)", provider, st["consecutive_failures"])
                return True, "circuit_open"
            return False, ""

        if st["state"] == "open":
            if now - st["opened_at"] >= recovery_timeout:
                # OPEN → HALF_OPEN，放行一枚探针
                await db.execute(
                    """
                    INSERT INTO circuit_states (provider, state, consecutive_failures, opened_at, half_open_calls, updated_at)
                    VALUES (?, 'half_open', ?, ?, 1, ?)
                    ON CONFLICT(provider) DO UPDATE SET
                        state='half_open', half_open_calls=1, updated_at=excluded.updated_at
                    """,
                    (provider, st["consecutive_failures"], now, now),
                )
                await db.commit()
                return False, "half_open_probe"
            return True, "circuit_open"

        # half_open
        if st["half_open_calls"] < half_open_max_calls:
            await db.execute(
                """
                INSERT INTO circuit_states (provider, state, consecutive_failures, opened_at, half_open_calls, updated_at)
                VALUES (?, 'half_open', ?, ?, ?, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    half_open_calls = half_open_calls + 1, updated_at=excluded.updated_at
                """,
                (provider, st["consecutive_failures"], st["opened_at"], st["half_open_calls"] + 1, now),
            )
            await db.commit()
            return False, "half_open_probe"
        return True, "circuit_open"

    async def record_provider_success(self, provider: str) -> None:
        db = self._require_db()
        st = await self.get_circuit_state(provider)
        if st["state"] in ("half_open", "open"):
            await db.execute(
                """
                INSERT INTO circuit_states (provider, state, consecutive_failures, opened_at, half_open_calls, updated_at)
                VALUES (?, 'closed', 0, 0, 0, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    state='closed', consecutive_failures=0, half_open_calls=0, updated_at=excluded.updated_at
                """,
                (provider, time.time()),
            )
        else:
            await db.execute(
                """
                INSERT INTO circuit_states (provider, state, consecutive_failures, opened_at, half_open_calls, updated_at)
                VALUES (?, 'closed', 0, 0, 0, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    consecutive_failures=0, updated_at=excluded.updated_at
                """,
                (provider, time.time()),
            )
        await db.commit()

    async def record_provider_failure(self, provider: str, threshold: int) -> None:
        db = self._require_db()
        st = await self.get_circuit_state(provider)
        failures = st["consecutive_failures"] + 1
        now = time.time()
        if st["state"] == "half_open":
            # 探针失败 → 立即重新 OPEN
            await db.execute(
                """
                INSERT INTO circuit_states (provider, state, consecutive_failures, opened_at, half_open_calls, updated_at)
                VALUES (?, 'open', ?, ?, 0, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    state='open', consecutive_failures=excluded.consecutive_failures,
                    opened_at=excluded.opened_at, half_open_calls=0, updated_at=excluded.updated_at
                """,
                (provider, failures, now, now),
            )
            logger.warning("Circuit RE-OPENED for provider=%s (probe failed)", provider)
        else:
            if failures >= threshold:
                await db.execute(
                    """
                    INSERT INTO circuit_states (provider, state, consecutive_failures, opened_at, half_open_calls, updated_at)
                    VALUES (?, 'open', ?, ?, 0, ?)
                    ON CONFLICT(provider) DO UPDATE SET
                        state='open', consecutive_failures=excluded.consecutive_failures,
                        opened_at=excluded.opened_at, half_open_calls=0, updated_at=excluded.updated_at
                    """,
                    (provider, failures, now, now),
                )
                logger.warning("Circuit OPEN for provider=%s (failures=%d)", provider, failures)
            else:
                await db.execute(
                    """
                    INSERT INTO circuit_states (provider, state, consecutive_failures, opened_at, half_open_calls, updated_at)
                    VALUES (?, 'closed', ?, 0, 0, ?)
                    ON CONFLICT(provider) DO UPDATE SET
                        consecutive_failures=excluded.consecutive_failures, updated_at=excluded.updated_at
                    """,
                    (provider, failures, now),
                )
        await db.commit()

    # ── CLI 查询（SPEC §13 / M5）──────────────────────────────
    async def query_daily_aggregates(
        self, days: int = 7, provider: str | None = None, model: str | None = None
    ) -> list[dict[str, Any]]:
        db = self._require_db()
        sql = "SELECT * FROM daily_aggregates WHERE day >= date('now', ?) "
        params: list[Any] = [f"-{days} days"]
        if provider:
            sql += "AND provider = ? "
            params.append(provider)
        if model:
            sql += "AND model = ? "
            params.append(model)
        sql += "ORDER BY day DESC, cost_usd DESC"
        cursor = await db.execute(sql, params)
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def query_recent_traces(
        self,
        limit: int = 20,
        status: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        days: int = 0,
    ) -> list[dict[str, Any]]:
        db = self._require_db()
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if provider:
            clauses.append("provider = ?")
            params.append(provider)
        if model:
            clauses.append("model = ?")
            params.append(model)
        if days > 0:
            clauses.append("created_at >= ?")
            params.append(time.time() - days * 86400.0)

        sql = "SELECT * FROM traces "
        if clauses:
            sql += "WHERE " + " AND ".join(clauses) + " "
        sql += "ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        cursor = await db.execute(sql, params)
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    _SUMMARY_GROUP_COLUMNS = {
        "provider": ("provider",),
        "model": ("model",),
        "provider_model": ("provider", "model"),
    }

    @staticmethod
    def _time_window(
        days: int, since: float | None = None
    ) -> tuple[str, tuple[Any, ...]]:
        """返回 created_at 的 epoch 时间窗条件（与 time.time() 写入保持一致）。

        since 可由调用方预先计算并在多次查询间复用，避免 totals/items 使用
        不同 cutoff 造成边界不一致。
        """
        if since is None and days > 0:
            since = time.time() - days * 86400.0
        if since is not None:
            return "WHERE created_at >= ?", (since,)
        return "", ()

    async def query_summary(
        self, group_by: str | None = None, days: int = 0
    ) -> dict[str, Any]:
        """累计用量概览；可选按 provider/model 维度分组。

        默认（group_by=None）保持原扁平结构，向后兼容 CLI/看板。
        """
        since = time.time() - days * 86400.0 if days > 0 else None
        totals = await self._query_summary_totals(days, since)
        if group_by is None:
            totals["days"] = days
            return totals

        columns = self._SUMMARY_GROUP_COLUMNS.get(group_by)
        if columns is None:
            raise ValueError(f"Unsupported summary group_by: {group_by}")

        where, params = self._time_window(days, since)
        group_expr = ", ".join(columns)
        select_expr = ", ".join(columns)

        sql = f"""
            SELECT {select_expr},
                   COUNT(*) AS requests,
                   COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                   COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                   COALESCE(SUM(total_tokens), 0) AS total_tokens,
                   COALESCE(SUM(cost_usd), 0.0) AS cost_usd,
                   COALESCE(AVG(latency_ms), 0.0) AS avg_latency_ms,
                   COALESCE(AVG(ttft_ms), 0.0) AS avg_ttft_ms,
                   SUM(CASE WHEN estimated = 1 THEN 1 ELSE 0 END) AS estimated_requests,
                   SUM(CASE WHEN estimated = 1 THEN total_tokens ELSE 0 END) AS estimated_tokens,
                   SUM(CASE WHEN stream = 1 THEN 1 ELSE 0 END) AS stream_requests,
                   SUM(CASE WHEN fallback_used = 1 THEN 1 ELSE 0 END) AS fallback_requests
            FROM usage_metrics
            {where}
            GROUP BY {group_expr}
            ORDER BY cost_usd DESC, requests DESC
        """
        db = self._require_db()
        cursor = await db.execute(sql, params)
        items = [dict(row) for row in await cursor.fetchall()]

        # 错误数按同一维度、同一时间窗从 error_log 聚合后合并
        err_sql = f"""
            SELECT {select_expr}, COUNT(*) AS errors
            FROM error_log
            {where}
            GROUP BY {group_expr}
        """
        cursor = await db.execute(err_sql, params)
        err_map = {
            tuple(row[col] for col in columns): int(row["errors"])
            for row in await cursor.fetchall()
        }
        for item in items:
            item["errors"] = err_map.get(tuple(item[col] for col in columns), 0)

        # 只有失败、没有成功用量的 provider/model 也要出现在分组结果里，
        # 否则 grouped summary 会隐藏"全失败"的组（requests=0, errors>0）。
        known = {tuple(item[col] for col in columns) for item in items}
        for key, errors in err_map.items():
            if key in known or not all(key):
                continue
            item = {col: key[i] for i, col in enumerate(columns)}
            item.update({
                "requests": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "cost_usd": 0.0,
                "avg_latency_ms": 0.0,
                "avg_ttft_ms": 0.0,
                "estimated_requests": 0,
                "estimated_tokens": 0,
                "stream_requests": 0,
                "fallback_requests": 0,
                "errors": errors,
            })
            items.append(item)
        items.sort(
            key=lambda x: (x["cost_usd"], x["requests"], x["errors"]),
            reverse=True,
        )
        for item in items:
            total = item["requests"] + item["errors"]
            item["total_requests"] = total
            item["error_rate"] = round(item["errors"] / total, 6) if total else 0.0

        return {
            "group_by": group_by,
            "days": days,
            "totals": totals,
            "items": items,
        }

    async def _query_summary_totals(
        self, days: int = 0, since: float | None = None
    ) -> dict[str, Any]:
        """全局累计概览（原 query_summary 的默认返回结构）。"""
        db = self._require_db()
        where, params = self._time_window(days, since)
        cursor = await db.execute(
            f"""
            SELECT COUNT(*) AS requests,
                   SUM(prompt_tokens) AS prompt_tokens,
                   SUM(completion_tokens) AS completion_tokens,
                   SUM(total_tokens) AS total_tokens,
                   SUM(cost_usd) AS total_cost,
                   AVG(latency_ms) AS avg_latency_ms,
                   AVG(ttft_ms) AS avg_ttft_ms,
                   COUNT(DISTINCT provider) AS providers
            FROM usage_metrics
            {where}
            """,
            params,
        )
        row = await cursor.fetchone()
        summary = dict(row) if row else {}
        cursor2 = await db.execute(
            f"SELECT COUNT(*) AS c FROM error_log {where}", params
        )
        row2 = await cursor2.fetchone()
        summary["errors"] = dict(row2)["c"] if row2 else 0
        requests = int(summary.get("requests") or 0)
        errors = int(summary["errors"] or 0)
        total_requests = requests + errors
        summary["total_requests"] = total_requests
        summary["error_rate"] = (
            round(errors / total_requests, 6) if total_requests else 0.0
        )
        return summary

    # ── 上线运营结果指标（只读聚合；不新增表、不改变既有写入/接口）──
    async def _query_percentile_stats(
        self,
        where_sql: str,
        params: list[Any],
        *,
        column: str,
        percentiles: tuple[int, ...],
    ) -> tuple[float, dict[int, Optional[float]]]:
        """计算指定列的 AVG 与 nearest-rank 分位（如 P50/P95/P99）。

        where_sql 为不含 WHERE 关键字的过滤条件；column 仅允许内部白名单列。
        """
        allowed = {"latency_ms": "latency_ms", "ttft_ms": "ttft_ms"}
        col = allowed.get(column)
        if col is None:
            raise ValueError(f"Unsupported percentile column: {column}")
        p_cols = ",\n                   ".join(
            f"MAX(CASE WHEN rn = CAST((cnt * {int(p)} + 99) / 100 AS INTEGER) "
            f"THEN {col} END) AS p{int(p)}"
            for p in percentiles
        )
        sql = f"""
            SELECT AVG({col}) AS avg_value,
                   {p_cols}
            FROM (
                SELECT {col},
                       ROW_NUMBER() OVER (ORDER BY {col}) AS rn,
                       COUNT(*) OVER () AS cnt
                FROM usage_metrics
                WHERE {where_sql}
            )
        """
        db = self._require_db()
        cursor = await db.execute(sql, params)
        row = await cursor.fetchone()
        avg_value = float(row["avg_value"]) if row and row["avg_value"] is not None else 0.0
        values: dict[int, Optional[float]] = {}
        for p in percentiles:
            raw = row[f"p{int(p)}"] if row is not None else None
            values[int(p)] = round(float(raw), 3) if raw is not None else None
        return round(avg_value, 3), values

    @staticmethod
    def _build_outcome_filter(
        days: int,
        provider: str | None,
        model: str | None,
    ) -> tuple[str, list[Any]]:
        """校验窗口并构造 usage_metrics / error_log 共用的过滤条件与参数。"""
        if days < 1 or days > 365:
            raise ValueError("days must be between 1 and 365")
        since = time.time() - days * 86400.0
        clauses = ["created_at >= ?"]
        params: list[Any] = [since]
        if provider:
            clauses.append("provider = ?")
            params.append(provider)
        if model:
            clauses.append("model = ?")
            params.append(model)
        return " AND ".join(clauses), params

    async def _query_outcome_totals(
        self, where_sql: str, params: list[Any]
    ) -> dict[str, Any]:
        """查询成功请求/错误/fallback/成本总量指标。"""
        db = self._require_db()
        cursor = await db.execute(
            f"""
            SELECT COUNT(*) AS requests,
                   COALESCE(SUM(CASE WHEN fallback_used = 1 THEN 1 ELSE 0 END), 0) AS fallback_requests,
                   COALESCE(SUM(cost_usd), 0.0) AS total_cost_usd
            FROM usage_metrics
            WHERE {where_sql}
            """,
            params,
        )
        urow = await cursor.fetchone()
        requests = int(urow["requests"] or 0) if urow else 0
        fallback_requests = int(urow["fallback_requests"] or 0) if urow else 0
        total_cost_raw = float(urow["total_cost_usd"] or 0.0) if urow else 0.0

        cursor = await db.execute(
            f"SELECT COUNT(*) AS errors FROM error_log WHERE {where_sql}",
            params,
        )
        erow = await cursor.fetchone()
        errors = int(erow["errors"] or 0) if erow else 0
        total_requests = requests + errors
        return {
            "requests": requests,
            "errors": errors,
            "total_requests": total_requests,
            "error_rate": round(errors / total_requests, 6) if total_requests else 0.0,
            "fallback_requests": fallback_requests,
            "fallback_rate": round(fallback_requests / requests, 6) if requests else 0.0,
            "total_cost_usd": round(total_cost_raw, 8),
            "avg_cost_per_request_usd": (
                round(total_cost_raw / requests, 8) if requests else 0.0
            ),
        }

    async def _query_outcome_latency(
        self, where_sql: str, params: list[Any]
    ) -> dict[str, Optional[float]]:
        """查询延迟 P50/P95/P99（成功样本）与流式 TTFT 均值/P95。"""
        avg_latency_ms, latency_pct = await self._query_percentile_stats(
            where_sql,
            params,
            column="latency_ms",
            percentiles=(50, 95, 99),
        )
        avg_ttft_ms, ttft_pct = await self._query_percentile_stats(
            f"{where_sql} AND stream = 1",
            params,
            column="ttft_ms",
            percentiles=(95,),
        )
        return {
            "avg_latency_ms": avg_latency_ms,
            "p50_latency_ms": latency_pct.get(50),
            "p95_latency_ms": latency_pct.get(95),
            "p99_latency_ms": latency_pct.get(99),
            "avg_ttft_ms": avg_ttft_ms,
            "p95_ttft_ms": ttft_pct.get(95),
        }

    async def _query_outcome_daily(
        self, where_sql: str, params: list[Any]
    ) -> list[dict[str, Any]]:
        """按本地自然日聚合成功请求、终态错误、fallback 与成本。"""
        db = self._require_db()
        cursor = await db.execute(
            f"""
            SELECT date(created_at, 'unixepoch', 'localtime') AS day,
                   COUNT(*) AS requests,
                   COALESCE(SUM(CASE WHEN fallback_used = 1 THEN 1 ELSE 0 END), 0) AS fallback_requests,
                   COALESCE(SUM(cost_usd), 0.0) AS cost_usd
            FROM usage_metrics
            WHERE {where_sql}
            GROUP BY day
            """,
            params,
        )
        daily_map: dict[str, dict[str, Any]] = {}
        for row in await cursor.fetchall():
            day = str(row["day"] or "")
            daily_map[day] = {
                "day": day,
                "requests": int(row["requests"] or 0),
                "errors": 0,
                "total_requests": 0,
                "fallback_requests": int(row["fallback_requests"] or 0),
                "cost_usd": round(float(row["cost_usd"] or 0.0), 8),
            }
        cursor = await db.execute(
            f"""
            SELECT date(created_at, 'unixepoch', 'localtime') AS day,
                   COUNT(*) AS errors
            FROM error_log
            WHERE {where_sql}
            GROUP BY day
            """,
            params,
        )
        for row in await cursor.fetchall():
            day = str(row["day"] or "")
            item = daily_map.setdefault(day, {
                "day": day,
                "requests": 0,
                "errors": 0,
                "total_requests": 0,
                "fallback_requests": 0,
                "cost_usd": 0.0,
            })
            item["errors"] = int(row["errors"] or 0)
        daily_requests: list[dict[str, Any]] = []
        for day in sorted(daily_map):
            item = daily_map[day]
            item["total_requests"] = item["requests"] + item["errors"]
            daily_requests.append(item)
        return daily_requests

    async def _query_outcome_breakdown(
        self, where_sql: str, params: list[Any]
    ) -> list[dict[str, Any]]:
        """按 provider/model 聚合成功用量与终态错误并计算成本指标。"""
        db = self._require_db()
        cursor = await db.execute(
            f"""
            SELECT provider, model,
                   COUNT(*) AS requests,
                   COALESCE(SUM(CASE WHEN fallback_used = 1 THEN 1 ELSE 0 END), 0) AS fallback_requests,
                   COALESCE(AVG(latency_ms), 0.0) AS avg_latency_ms,
                   COALESCE(SUM(cost_usd), 0.0) AS cost_usd
            FROM usage_metrics
            WHERE {where_sql}
            GROUP BY provider, model
            """,
            params,
        )
        usage_groups: dict[tuple[str, str], Any] = {}
        for row in await cursor.fetchall():
            key = (str(row["provider"] or ""), str(row["model"] or ""))
            usage_groups[key] = row
        cursor = await db.execute(
            f"""
            SELECT provider, model, COUNT(*) AS errors
            FROM error_log
            WHERE {where_sql}
            GROUP BY provider, model
            """,
            params,
        )
        error_groups: dict[tuple[str, str], int] = {}
        for row in await cursor.fetchall():
            key = (str(row["provider"] or ""), str(row["model"] or ""))
            error_groups[key] = int(row["errors"] or 0)

        breakdown: list[dict[str, Any]] = []
        for key in sorted(set(usage_groups) | set(error_groups)):
            p, m = key
            row = usage_groups.get(key)
            req = int(row["requests"] or 0) if row is not None else 0
            fb = int(row["fallback_requests"] or 0) if row is not None else 0
            err = error_groups.get(key, 0)
            total = req + err
            cost = round(float(row["cost_usd"] or 0.0), 8) if row is not None else 0.0
            breakdown.append({
                "provider": p,
                "model": m,
                "requests": req,
                "errors": err,
                "total_requests": total,
                "error_rate": round(err / total, 6) if total else 0.0,
                "fallback_requests": fb,
                "fallback_rate": round(fb / req, 6) if req else 0.0,
                "avg_latency_ms": (
                    round(float(row["avg_latency_ms"] or 0.0), 3)
                    if row is not None else 0.0
                ),
                "cost_usd": cost,
                "avg_cost_per_request_usd": round(cost / req, 8) if req else 0.0,
            })
        breakdown.sort(
            key=lambda x: (x["cost_usd"], x["requests"], x["errors"]), reverse=True
        )
        return breakdown

    async def query_outcomes(
        self,
        *,
        days: int = 30,
        provider: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        """上线运营结果指标只读聚合（不改表、不改变计费/错误/路由口径）。

        返回 period / traffic / fallback / latency / cost / breakdown：
          - period: 成功请求数、终态错误数、总请求数、错误率
          - traffic: 平均 QPS（requests / 窗口秒数）与按本地自然日统计的调用量
          - fallback: fallback_used=1 的成功请求数及回退率
          - latency: 平均/P50/P95/P99 延迟（全部成功样本）+ 流式 TTFT P95/均值
          - cost: 总成本与单次成功请求平均成本
          - breakdown: 按 provider/model 的请求、错误、回退、延迟与成本明细

        P95/P50/P99 采用 nearest-rank（第 ceil(n*p) 个样本）；无样本时返回 None，
        avg 字段无样本时为 0.0；TTFT 分位仅统计 stream=1 样本。
        """
        where_sql, params = self._build_outcome_filter(days, provider, model)
        totals = await self._query_outcome_totals(where_sql, params)
        latency = await self._query_outcome_latency(where_sql, params)
        daily_requests = await self._query_outcome_daily(where_sql, params)
        breakdown = await self._query_outcome_breakdown(where_sql, params)

        requests = totals["requests"]
        return {
            "period": {
                "days": days,
                "requests": requests,
                "errors": totals["errors"],
                "total_requests": totals["total_requests"],
                "error_rate": totals["error_rate"],
            },
            "traffic": {
                "avg_qps": round(requests / (days * 86400.0), 10),
                "daily_requests": daily_requests,
            },
            "fallback": {
                "fallback_requests": totals["fallback_requests"],
                "fallback_rate": totals["fallback_rate"],
            },
            "latency": latency,
            "cost": {
                "total_cost_usd": totals["total_cost_usd"],
                "avg_cost_per_request_usd": totals["avg_cost_per_request_usd"],
            },
            "breakdown": breakdown,
        }

    # ── Prompt 模板（SPEC §4.5，按 template_id/version 保留历史）───────
    async def _migrate_usage_columns_if_needed(self) -> None:
        """旧库 usage_metrics 表补齐 complete/estimated 列（原有行按真实用量处理）。"""
        db = self._require_db()
        info = await (await db.execute("PRAGMA table_info(usage_metrics)")).fetchall()
        have = {row["name"] for row in info}
        if "complete" not in have:
            await db.execute(
                "ALTER TABLE usage_metrics ADD COLUMN complete INTEGER NOT NULL DEFAULT 1"
            )
        if "estimated" not in have:
            await db.execute(
                "ALTER TABLE usage_metrics ADD COLUMN estimated INTEGER NOT NULL DEFAULT 0"
            )

    async def _migrate_daily_aggregates_if_needed(self) -> None:
        """旧库 daily_aggregates 补齐 prompt/completion 分列。

        历史行无分列、无法反推拆分，按 0 处理；需要精确历史拆分请回查 usage_metrics。
        """
        db = self._require_db()
        info = await (await db.execute("PRAGMA table_info(daily_aggregates)")).fetchall()
        have = {row["name"] for row in info}
        if "prompt_tokens" not in have:
            await db.execute(
                "ALTER TABLE daily_aggregates ADD COLUMN prompt_tokens INTEGER NOT NULL DEFAULT 0"
            )
        if "completion_tokens" not in have:
            await db.execute(
                "ALTER TABLE daily_aggregates ADD COLUMN completion_tokens INTEGER NOT NULL DEFAULT 0"
            )

    async def _migrate_error_log_if_needed(self) -> None:
        """旧库 error_log 补齐 model 列（历史行无法反推模型，按空串处理）。"""
        db = self._require_db()
        info = await (await db.execute("PRAGMA table_info(error_log)")).fetchall()
        have = {row["name"] for row in info}
        if "model" not in have:
            await db.execute(
                "ALTER TABLE error_log ADD COLUMN model TEXT NOT NULL DEFAULT ''"
            )

    async def _migrate_prompt_templates_if_needed(self) -> None:
        """旧库中 prompt_templates 以 template_id 单主键存储（内容被覆盖）。

        检测到非 (template_id, version) 联合主键时，重建表并将每个模板
        现有最新内容迁移为 version=1，从而支持保留历史。
        """
        db = self._require_db()
        info = await (await db.execute("PRAGMA table_info(prompt_templates)")).fetchall()
        pk_cols = [row["name"] for row in info if row["pk"] > 0]
        if pk_cols == ["template_id", "version"]:
            return  # 已是联合主键的新结构，无需迁移
        old = await (await db.execute("SELECT * FROM prompt_templates")).fetchall()
        await db.execute("DROP TABLE prompt_templates")
        await db.executescript(_TABLES)
        for row in old:
            await db.execute(
                "INSERT OR IGNORE INTO prompt_templates (template_id, name, content, version, updated_at) "
                "VALUES (?, ?, ?, 1, ?)",
                (row["template_id"], row["name"], row["content"], row["updated_at"]),
            )

    async def upsert_template(self, template_id: str, name: str, content: str) -> int:
        """新增一个模板版本（自增 version），保留历史。返回新版本号。"""
        db = self._require_db()
        cursor = await db.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 AS next FROM prompt_templates WHERE template_id = ?",
            (template_id,),
        )
        next_version = int((await cursor.fetchone())["next"])
        await db.execute(
            "INSERT INTO prompt_templates (template_id, name, content, version, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (template_id, name, content, next_version, time.time()),
        )
        await db.commit()
        return next_version

    async def get_template(
        self, template_id: str, version: int | None = None
    ) -> dict[str, Any] | None:
        """按 template_id 定位模板。

        version=None → 返回最新版本；否则精确返回指定版本。无记录返回 None。
        """
        db = self._require_db()
        if version is not None:
            cursor = await db.execute(
                "SELECT * FROM prompt_templates WHERE template_id = ? AND version = ?",
                (template_id, version),
            )
        else:
            cursor = await db.execute(
                "SELECT * FROM prompt_templates WHERE template_id = ? ORDER BY version DESC LIMIT 1",
                (template_id,),
            )
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def list_template_versions(self, template_id: str) -> list[dict[str, Any]]:
        """返回该模板的全部历史版本，按版本号升序。"""
        db = self._require_db()
        cursor = await db.execute(
            "SELECT template_id, name, content, version, updated_at "
            "FROM prompt_templates WHERE template_id = ? ORDER BY version ASC",
            (template_id,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def list_templates(self) -> list[dict[str, Any]]:
        """返回每个 template_id 的最新版本（按 template_id 升序）。"""
        db = self._require_db()
        cursor = await db.execute(
            "SELECT template_id, name, content, version, updated_at "
            "FROM prompt_templates p "
            "WHERE version = (SELECT MAX(version) FROM prompt_templates "
            "                 WHERE template_id = p.template_id) "
            "ORDER BY template_id ASC"
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def delete_template(self, template_id: str, version: int | None = None) -> None:
        """删除模板。version=None → 删除所有版本；否则仅删除指定版本。"""
        db = self._require_db()
        if version is not None:
            await db.execute(
                "DELETE FROM prompt_templates WHERE template_id = ? AND version = ?",
                (template_id, version),
            )
        else:
            await db.execute(
                "DELETE FROM prompt_templates WHERE template_id = ?",
                (template_id,),
            )
        await db.commit()
