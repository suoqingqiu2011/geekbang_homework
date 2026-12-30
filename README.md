# AI Agent 全栈工程师训练营的项目交付

## Navigation

- [ch1：第一章 llm gateway (大模型网关)](ch1/llm-gateway/)
- [ch2：第二章 工具治理 - 新增转账功能版](ch2/tool_governance/)
- [ch3：第三章 guarded coding harness 框架](ch3/guarded_coding_harness/)
- [ch4：第四章](ch4/)
  - [ch4-1：第四章 - 1 pi增加项目长期记忆 (pi-Long-Term-Memory)](ch4/pi-ltm/)
  - [ch4-2：第四章 - 2 向量 + 关键词混合检索 RAG](ch4/rag/)
- [ch5：第五章 Agent 对话轨迹图可视化工具 (agent_trajectory)](ch5/agent_trajectory/)

## Summary

### [ch1：第一章 llm gateway (大模型网关)](ch1/llm-gateway/)

**【定位】** 自建 LLM 网关（llm-gateway），基于 **Python + FastAPI**，对外暴露 **OpenAI 兼容的 HTTP / SSE 接口**，通过 Adapter 模式统一接入 **DeepSeek、OpenAI、Kimi、Qwen、GLM、Anthropic、Ollama** 七家供应商，把鉴权、限流、校验、渲染、路由、容错、计费与观测收敛为一条统一调用链路。

**【架构】**

```text
主链：Bearer 鉴权 → 分层限流 → 边界校验 → Trace 固化 → 注入检测 → 模板渲染（可选）
  → 动态路由 → 重试 / fallback / 熔断 → Provider 适配 → 结构化输出校验与修复
  → 分价幂等计费 → 响应（普通 / SSE）
流式线：SSE 共用主链，额外产出 TTFT 统计、partial_failed 标记与客户端断连取消
观测线：/healthz /readyz /metrics（延迟直方图）→ summary / traces / daily / outcomes
  → 成本基线 outcomes --snapshot/--compare
横切面：配置原子热更新；计费 / Trace / 指标落 SQLite（跨 worker 熔断状态一致）
```

**【核心能力】**

- **多供应商接入：** Adapter 模式屏蔽 OpenAI-compatible 与 Anthropic 协议差异，同一入口接入七家供应商。
- **多租户配额：** Key 可绑定 user / project，并按 `budget_period=all|day|week|month` 施加周期硬预算。
- **提示词模板：** Jinja2 沙箱渲染，支持多版本，提供 HTTP / Web UI / CLI 三种管理方式。
- **任务链路由：** 按成本、thinking 能力、`routing_weight`、上下文窗口、预算及 `task_type` / `task_tags` 有序选择候选。
- **结构化输出：** 能力降级、JSON Schema 本地校验与自动修复，流式场景提供 `validation` 事件与 `buffer_until_valid` 缓冲模式。

**【关键机制】**

- **鉴权与限流：** Bearer 校验 Key 归属与预算 → 分层 Token Bucket（per-model / endpoint / project / user）限流，客户端不可绕过；生产环境拒绝弱密钥。
- **请求边界：** 校验消息条数、单条与总字符数、JSON Schema 节点与深度、模板变量体积，并做 Prompt 注入启发式检测。
- **容错链路：** 非流式与流式共用 `RetryFallbackManager` 候选链，支持重试、fallback 与跨 worker 持久化熔断。
- **计费幂等：** 按 prompt / completion 分价计费并以 `billing_id` 幂等写入；失败请求的 provider / model 归因与潜在成本写入 `unbilled_attempt_costs` / `stream_attempt_failures` 观察表。
- **流式治理：** SSE 支持 TTFT 统计、`partial_failed` 标记与客户端断连取消。

**【工程保障】**

- **测试：** 31 个全 mock 测试文件，容器内 314 项用例通过，无需真实 Provider Key 或外网。
- **部署：** GitHub Actions 与 docker-compose 测试入口。
- **观测：** 配置原子热更新；`/healthz`、`/readyz`、`/metrics`（含延迟直方图）；summary / traces / daily / outcomes 报表（P50 / P95 / P99、TTFT P95、fallback 率、日调用、单请求成本、provider / model 明细）；请求内阶段 spans。
- **运营：** 成本基线 `outcomes --snapshot/--compare` 输出 A% 降本对比；提供压测脚本（QPS / 并发 / P95）与 7 项一键功能验收。

**【交付结果】**

- 可运行的网关服务，提供 OpenAI 兼容的 HTTP / SSE 接口，单一入口覆盖七家供应商。
- 鉴权、限流、校验、模板、路由、容错、计费、观测全链路落地。
- 314 项全 mock 用例在容器内通过，具备一键验收、压测与降本对比能力。

**【边界说明】**

- **运行依赖：** 需 Python 虚拟环境与 `requirements-dev.txt`，Provider Key 与 `GATEWAY_API_KEYS` 通过 `.env` / 环境变量注入；配置热更新依赖文件系统 Watcher，指标、Trace 与计费依赖 SQLite。
- **存储与并发：** 单机 SQLite 在 200 并发下为潜在瓶颈，依赖 WAL + 异步 + 幂等写入缓解，QPS 上探需重新评估。
- **指标口径：** `/metrics` 与延迟直方图为每进程视角，多 worker 部署时各自独立计数、单次请求只命中一个 worker，跨进程精确 P95 需改用 `/v1/admin/outcomes` 或 `cli.gateway_cli outcomes`。
- **计费缺口：** 上游未返回 usage 的请求按估算 token 记录并标记 `estimated=1`、`cost_usd=0`，日报成本可能偏低；三个价格字段全部缺失时按 `$1/M` 计费并打印 warning。
- **协议兼容：** Anthropic 仅支持 `top_p` 与 `stop`（映射为 `stop_sequences`，最多 4 条），`presence_penalty` / `frequency_penalty` / `seed` / `logprobs` / `top_logprobs` 显式忽略；流式请求不支持 `logprobs`；`tools`、`n` 等未声明字段按忽略处理，不会生效。
- **安全与可用性：** Prompt 注入防护为启发式规则，不构成绝对安全边界；99.9% 可用性依赖上游质量，网关侧仅以熔断 / fallback 兜底。
- **不支持场景：** 不集成 Prometheus / Grafana 与 Jaeger / Tempo（仅预留导出接口与 trace_id）；不做脱敏 / 审计、prompt 与 response 原文记录、内容过滤与合规设定；不做多区域 / 跨区域容灾、缓存策略、Token 配额与突发量限流、基础设施即代码 / 云托管。
- **后续方向：** `/v1/batches` 批量接口、监控导出、W3C traceparent 映射等为预留项，L1~L5 改进策略明确延后。

### [ch2：第二章 工具治理 - 新增转账功能版](ch2/tool_governance/)

**【定位】** 工具治理演示框架（tool_governance），模拟 AI Agent 调用工具时的完整治理链路：**参数校验 → 权限判断 → 业务预检 → 人工审批 → 超时处理 → 结果脱敏 → 审计追踪**。

**【架构】**

```text
决策链：参数校验 → 权限状态机（deny → plan → whitelist → RBAC → 业务预检（幂等去重）
  → 一次性审批 → bypass → allow → default）→ 决策审计
执行链：执行（超时兜底）→ 结果脱敏 → 执行审计
工具面：get_order / create_refund / run_shell / transfer 共用同一条决策链与执行链
```

**【核心能力】**

- **示例工具：** 内置 `get_order`、`create_refund`、`run_shell` 与新增 `transfer` 四个工具。
- **入参防注入：** Pydantic 严格类型、正则与范围校验。
- **权限判定：** 9 级固定优先级状态机，deny → plan → whitelist → RBAC → 业务预检 → 一次性审批 → bypass → allow → default。
- **人工审批：** 基于 SHA-256 规范化参数摘要的一次性内容绑定审批。
- **结果脱敏：** 敏感字段、邮箱、账户号递归脱敏。

**【关键机制】**

- **审批绑定：** 校验用户 / 租户 / 工具 / 参数，带 TTL、`used` 消费标记与可注入时钟。
- **幂等去重：** `idempotency_key` 去重，重复请求返回 `DUPLICATE_REQUEST`。
- **超时兜底：** `asyncio.timeout` 处理超时，幂等读可重试，非幂等写返回 `TIMEOUT_UNKNOWN` 且不改余额。
- **两阶段审计：** decision / execution 分阶段记录，含 `trace_id`、`decision`、`code`、`latency_ms`。

**【工程保障】**

- **测试：** 配套 14 项验收测试。
- **运行模式：** 默认离线运行，可选 `--agent` 接入真实模型（DeepSeek）完成自然语言闭环。

**【交付结果】**

- 可运行的治理框架，四类工具（`get_order` / `create_refund` / `run_shell` / `transfer`）走通参数校验到审计追踪的完整链路。
- 支持离线演示与可选的真实模型自然语言闭环（DeepSeek）。

**【边界说明】**

- **运行依赖：** Python ≥ 3.11（依赖 `asyncio.timeout`、`StrEnum`、Pydantic v2），需安装 `pydantic pytest anyio`；离线演示无需模型，`--agent` 模式需设置 `DEEPSEEK_API_KEY`。
- **状态存储：** `ACCOUNTS` 为模块级可变状态，手动测试后余额变动需重启解释器恢复，测试通过 `isolated_accounts` fixture 隔离。
- **审计落点：** `AuditSink` 为内存列表实现，审计日志不持久化，可按同一接口替换为数据库 sink。
- **并发：** 尚未引入 `asyncio.Lock` 保护 `ACCOUNTS` 读写，并发下存在超卖风险。
- **业务预检口径：** `50000 < amount <= 80000` 为教学专用拦截；`amount > 80000` 仍须通过审批并进入超时分支，超时模拟发生在扣款之前，不改余额。
- **不可改动项：** 禁止修改 `PermissionEngine.decide`、禁止绕过 `ToolRuntime.invoke` 直接调用 handler、禁止删除 `TransferArgs.extra="forbid"`。
- **后续方向：** 持久化审计日志、并发保护，以及把 `ApprovalStore` 可注入时钟替换为 `time.monotonic` / NTP / 分布式时钟源。

### [ch3：第三章 guarded coding harness 框架](ch3/guarded_coding_harness/)

**【定位】** 受控编码执行框架（guarded_coding_harness），基于 **Python + smolagents 的 `ToolCallingAgent`**，在不改写内核源码的前提下仅覆写 `process_tool_calls` 一处拦截缝，为自主 Coding Agent 增加一层可恢复的治理层。

**【架构】**

```text
执行链：任务入口 → 执行前统一门禁（参数校验 → 沙箱前置 → 重复与预算 → 写审批）
  → 沙箱内工具执行（ToolRuntime 复核 ALLOW 票据）→ 意图登记与测试证据（完成契约）
横切面：Checkpoint 于每个安全步骤后持久化；append-only 哈希链审计贯穿全程
恢复线：resume → 恢复判定（阻断 → 进程退出未确认 → 未销记测试意图
  → 终态 → 指纹变化 → 待对账 → 预算）→ 续跑
```

**【核心能力】**

- **单一拦截缝：** 所有工具执行统一经 `ToolRuntime.invoke` 复核当前批次的 `ALLOW` 票据，绕过 `agent.run` 直接调用会被拒绝。
- **十个内置工具：** `list_files`、`search_code`、`read_file`、`inspect_workspace`、`write_file`、`apply_patch`、`run_test`、`record_evidence`、`update_plan`、`final_answer`。
- **沙箱边界：** 路径三区与 `realpath` 真实落点校验、敏感目录与密钥文件硬阻断、命令白名单与元字符检查。
- **失败可恢复：** 按 run 隔离的原子 Checkpoint 支持暂停续跑与取消终态。
- **审计可还原：** append-only 哈希链审计，支持按 `run_id` / `tool_call_id` 还原决策链。

**【关键机制】**

- **统一门禁：** 参数校验 → 沙箱前置检查 → 重复写入 / 重复上限双口径（风险累计：写 2 / 读 6 / 控制 8；相邻连续：2；审批挂起另受 `pending_retry_limit` 约束）→ 预算 → 写审批；批次预占，任一请求被拒即整批中止。
- **进程治理：** 超时与取消，Windows Job Object / POSIX `killpg` 真实终止进程组，最小环境变量，输出尾部裁剪 + 全量日志。
- **意图对账：** 写入与测试运行登记 `EXECUTED / NOT_EXECUTED / UNCERTAIN` 三态；`NOT_EXECUTED` 释放签名允许合法重试，重复写入拒绝并返回首次结果回执，未销记测试意图可用 `abandon_tests` 人工销记。
- **审批校验：** 签名 + 工区指纹 + 步骤 + TTL + actor 绑定，覆盖拒绝 / 过期 / 指纹失效处理。
- **恢复判定：** Checkpoint 带校验和，按阻断 → 进程退出未确认 → 未销记测试意图 → 终态 → 指纹变化 → 待对账 → 预算的固定优先级判定，阻断标记不可洗白。
- **完成契约：** 只认当前指纹下最新测试证据。
- **审计防篡改：** `audit.jsonl.head` 锚点检测尾部截断与清空。

**【工程保障】**

- **测试：** 6 个测试文件共 102 项用例。
- **运行模式：** 提供 CLI / REPL（`run` / `resume` / `status` / `audit` / `approve` / `reject` / `reconcile` / `abandon-tests` 与 `repl`），支持 `--scripted` 离线与真实模型两种模式。
- **演示与记录：** 四套演示脚本（离线、真实模型、真实模型完整审批、真实模型开放式任务）与 5 套运行记录（含 CLI 跨进程恢复记录）。
- **文档：** CLI、运行记录与审计明细拆分至 `docs/cli-guide.md` / `run-records.md` / `audit-record.md`，交付记录落盘于 `ch3/artifacts`。

**【交付结果】**

- 可运行的框架，提供 CLI 与 REPL 两种入口，支持暂停恢复、审批、对账与审计查询。
- 102 项用例覆盖门禁、沙箱、对账、审批、恢复与审计。
- 交付物包含演示脚本、运行记录、审计明细与配套文档。

**【边界说明】**

- **运行依赖：** Python ≥ 3.10，需 smolagents（本地源码或 PyPI）与独立 venv / conda / uv 环境；`--scripted` 离线演示无需 API Key，真实模型演示需在 `.env` 配置 DeepSeek API Key；支持 Windows / Linux / macOS。
- **隔离强度：** v1 为本地沙箱，不实现 Docker / VM 级隔离；本地网络无法完全隔离，子进程仍可访问内网，靠命令白名单、禁止外发命令与部署网络策略兜底。
- **进程控制：** Windows Job Object 可能因权限受限无法分配，回退 `taskkill /F /T`；符号链接在部分 Windows 环境不可用，相关用例可能 skip。
- **取消语义：** 取消不撤销已写入内容；真实模型请求在途不可中断，需等本轮返回；取消后未确认进程退出则记 `termination.unconfirmed=true`，禁止同一工作区再次运行；`CANCELLED` 为终态不可续，`PAUSED` 可续。
- **读写区权限：** `tests/` 只读（不改现有测试），目标源码区写入需审批，禁止区（`.ssh/`、`.aws/`、`.env*`、`*.pem`、`*.key`、系统目录）读写均拒绝且不走审批。
- **不支持场景：** 不重写或不修改 smolagents 内核源码；不做多租户、分布式调度、Web UI 与自动 Planning，完成契约只校验步骤证据。

### [ch4：第四章](ch4/)

#### [ch4-1：第四章 - 1 pi增加项目长期记忆 (pi-Long-Term-Memory)](ch4/pi-ltm/)

**【定位】** pi 的项目级长期记忆扩展（pi-okf-memory），基于 **TypeScript 薄桥接 + Python 3 标准库内核**，以 **OKF v0.2 Markdown 知识包**为唯一真源，把已确认的项目知识持久化为可读、可 diff、可追溯的概念文档，并在全新会话中按需召回。

**【架构】**

```text
写入链：TypeScript 薄桥接（工具 / 命令，spawn 子进程 + stdin/stdout JSON）
  → Python 3 内核（参数校验 / O_EXCL 跨进程锁 / 原子写 / .index 缓存同步）
  → pi-okf 引擎（validate / index / capture，唯一 OKF 引擎）
  → OKF v0.2 知识包（<project>/.pi/ltm/okf/ 或全局 ~/.pi/ltm/）
读取链：session_start 预热 → memory_read / /memory show → .index 缓存（可删重建）
  → 未命中回退全量 index.md → 预算化注入（briefMaxChars，Debug Report 落 last-brief.json）
横切面：ops.verify / ops.export 校验与导出；开关与配额（enabled / maxKeysPerScope）贯穿读写
```

**【核心能力】**

- **记忆工具：** `memory_write` / `memory_read` / `memory_update` / `memory_delete`。
- **命令管理：** `/memory list|show|delete|repair|where`。
- **双作用域存储：** 项目级 `<project>/.pi/ltm/okf/` 与全局 `~/.pi/ltm/`。
- **会话召回：** `session_start` 预热索引，只注入「目录摘要 + 使用纪律」的预算化上下文。
- **运维脚本：** `ops.verify` / `ops.export`。

**【关键机制】**

- **写入安全：** `realpath` 路径归一与白名单、`O_EXCL` 跨进程锁与陈旧抢占、原子写 + `pi-okf validate` 门禁与失败回滚。
- **一致性维护：** `index.md` / `log.md` 同步，失败时返回 `data.warnings`；`[n]` 引用一致性校验。
- **读取路径：** 先按 `index.md` 筛候选，未命中回退全量；缓存可删除重建，新进程能读到持久记录。
- **配额与预算：** `enabled` / `injectOnSessionStart` / `warmIndexOnSessionStart` 开关，`maxKeysPerScope` 配额与 `briefMaxChars` 注入预算（超限截断并记录 `omittedKeys` / `reason`）。
- **错误与冲突：** 同项目同 key 返回 `CONFLICT` / `AMBIGUOUS` / `NOT_FOUND`，以及 `PATH_FORBIDDEN` / `LOCK_TIMEOUT` / `DISABLED`；key 必须为稳定语义标识，路径 / 文件名返回 `INVALID_ARGS`。
- **内容治理：** 凭证敏感内容拦截；`source` 支持字符串或数组，按来源保存 `sourceFingerprints`（sha256 / mtime / size）与 `source_details` / `stale`，`source_status`（`ok` / `changed` / `missing` / `unknown`），变更后 `confirm + reason` 强制确认。
- **版本与生命周期：** `revision` 递增与 `supersedes`，`lifecycle=expired` 软过期，软删除归档到 `okf/trash/`。
- **调试验证：** Debug Report 落 `.index/last-brief.json`。

**【工程保障】**

- **测试：** Python 核心 / 登录会话测试 51 条（46 + 5，后者自动拉起 login_demo 并回收进程组），Node 扩展侧测试 10 条。
- **验证方式：** 无需真实模型即可验证落盘、缓存重建、会话注入与开关行为。

**【交付结果】**

- 可运行的 pi 扩展，提供四个记忆工具与 `/memory` 命令族。
- Python 侧 51 条与 Node 侧 10 条用例覆盖核心链路、缓存重建、会话注入与开关行为。

**【边界说明】**

- **运行依赖：** Node.js ≥ 22.19、npm ≥ 10、Python ≥ 3.10（纯标准库，无 pip 依赖）、pi ≥ 1.2.0；会话测试需同级存在 `login_demo`；Windows 下无 `python3` 时自动回退 `python`，也可用 `PI_LTM_PYTHON` 指定。
- **知识格式：** 以 OKF v0.2 Markdown 包为唯一真源，复用 `pi-okf` 作为唯一 OKF 引擎，不自研解析器。
- **检索能力：** 当前为 key + 子串的关键词匹配，不接向量数据库、不实现语义检索，BM25 / 向量接口仅预留。
- **作用域约束：** 写入 / 更新 / 删除仅允许 `project|global`，读取额外允许 `all`，非法 scope 返回 `INVALID_ARGS`；同 key 冲突时项目级优先于全局。
- **并发与缓存：** `.pi/ltm/.lock` 的 `O_EXCL` 独占锁 + 退避重试 + 陈旧锁抢占，属单机文件锁；索引缓存为 JSON 并按 `mtime+size` 增量校验，可删除重建。
- **不支持场景：** 不实现自动记忆（由模型主动调用工具）、不恢复任务进度、不实现 RBAC / 白名单审批队列；`key` 必须为稳定语义标识，路径或文件名形态返回 `INVALID_ARGS`。

#### [ch4-2：第四章 - 2 向量 + 关键词混合检索 RAG](ch4/rag/)

**【定位】** 基于 **Python 3.12 + LlamaIndex 0.12** 的向量与关键词混合检索 RAG，以 `login_demo` 资料副本为唯一检索语料，按建库、查询对比、更新验证三步贯穿完整链路。

**【架构】**

```text
建库链：语料副本 → 扫描过滤 / 分块 / 去重 / 元数据回填
  → 双路索引（Embedding 后端二选一：本地 BGE / 云端 DashScope）
  → 版本化落盘（index-<hash8> + manifest → current.json 原子切换）
查询链：三路召回（向量 / BM25 / 加权 RRF）→ 引用约束生成（DeepSeek 主 / Qwen 备）
更新链：语料更新 → 全量重建双路索引 → 切换 current.json → A1–A8 断言验证
```

**【核心能力】**

- **建库：** `.md` / `.ts` 扫描过滤 → `SentenceSplitter` 分块 384 / 76 → 块级去重 → 回填来源、章节、行号与内容哈希。
- **双路索引：** 同一批节点建立 `SimpleVectorStore` 向量索引与 jieba 中文 BM25 索引。
- **查询对比：** 向量 / BM25 / 加权 RRF 三路各输出 Top-5，并统计命中构成。
- **带引用回答：** 混合证据经 `[n]` 引用约束提示词交给 DeepSeek 生成，主备自动切换 Qwen。
- **更新验证：** 副本有效期 15 → 20 分钟后全量重建双路索引，A1–A8 断言旧分块退出、新值进入、回答与引用均指向新资料。

**【关键机制】**

- **索引发布：** 双路落盘到版本化 `storage/index-<hash8>/` 并携带 manifest，临时目录自检通过后原子切换 `current.json`。
- **检索参数：** 候选深度 20、RRF 平滑 60、默认 1:1 权重；零分候选先过滤再重排。
- **版本一致性：** 索引版本保留、加载一致性校验、陈旧语料检测与 `--allow-stale`。
- **语料更新：** step3 只改目标小节、保留 CRLF、支持幂等重跑与 `--restore` 回到 15 分钟基线，基线快照不被覆盖。
- **后端与校验：** 本地 BGE / 云端 DashScope 双 Embedding 后端；BM25 参数与分词 stopwords 一致性校验；语料指纹与索引版本校验；`RAG-E01..E07` 统一错误码。
- **输出降级：** stdout 与 `output/*.md` 同源输出，写报告失败降级为仅屏幕。

**【工程保障】**

- **测试：** 71 个完全离线（MockEmbedding / MockLLM）的 pytest 用例。
- **端到端：** 走公开入口的 E2E 用例完整跑通 A1–A8、报告落盘与索引切换。

**【交付结果】**

- 可运行的建库 / 查询 / 更新三段式 RAG 流程，双 Embedding 后端可选。
- 71 个离线用例覆盖分块去重、双路索引、三路检索与更新断言。

**【边界说明】**

- **运行依赖：** Python 3.12 独立 `.venv`，核心依赖 LlamaIndex 0.12、BM25、jieba、python-dotenv；本地 Embedding 需 `torch` / `sentence-transformers`，云端 Embedding 需 DashScope Key；运行前须准备 `rag/data/` 副本并在 `.env` 填写 `RAG_EMBED_BACKEND` 与 `DEEPSEEK_API_KEY`。
- **语料范围：** 仅扫描 `rag/data/**` 副本中的 `.md` / `.ts`，排除 `node_modules`、`dist`、`.git`、`.venv`、`__pycache__`、`storage`、`output`；不修改 `login_demo` 源码。
- **索引约束：** Embedding 后端二选一（云端 `text-embedding-v3` 1024 维 / 本地 BGE 512 维），切换后端必须重建索引；加载时校验后端、模型、维度、分块参数与语料指纹，不一致即快速失败。
- **引用校验：** 仅实现编号合法性校验，实体核对与结论支持只在固定问题与 step3 断言中实现，尚未通用化。
- **不支持场景：** 不接 Agent / 工具运行时；不实现 Rerank、评估集与召回率 / 命中率统计、Metadata Filter、查询改写 / 澄清；不接入 Elasticsearch 或外置向量数据库；不做多项目隔离与权限模型。

### [ch5：第五章 Agent 对话轨迹图可视化工具 (agent_trajectory)](ch5/agent_trajectory/)

**【定位】** Agent 对话轨迹图可视化工具（Agent Trajectory Visualizer），以三栏工作台呈现会话中的调用时序、并行关系与调用详情，按 **software-delivery skill 的阶段 0~7 流水线**完成交付。

**【架构】**

```text
展示链：Vue 3 + Vite 6 前端（三栏工作台）→ FastAPI（/api/v1 + 静态托管 / SPA 回退）
  → 服务层（schema v1.0 校验 / 多格式转换器 app/services/converters/）
  → 本地 JSON 文件（内置示例只读 / 导入数据可写）
导入链：.json 上传（≤5MB）→ 边界校验 → uuid4 命名 + os.replace 原子落盘（删除导入会话需二次确认）
转换链：DeepSeek Harness / Pi v3 / Qoder / Codex 日志（≤50MB）→ 解压识别 → 活动分支归并 → schema v1.0
横切面：threading.Lock 串行化、前后端两层校验、脱敏与 v-html 禁用
```

单体架构：Python FastAPI 同时提供接口与前端构建产物托管，无数据库与中间件，前端不依赖第三方 UI 库与外部 CDN，离线可运行，以 Docker 多阶段构建 + compose 部署。

**【核心能力】**

- **对话级视图：** 总运行时长、轮次、调用数与状态细分、Token 合计。
- **调用级视图：** 开始时间（绝对时间 + 相对偏移）、持续时长、内容摘要 / 预览 / 原始内容、调用类型与状态、模型 / 工具名称、错误信息、Token 与请求计时（首 Token 延迟 / 生成耗时 / 吞吐量）及父子调用关系。
- **时间比例尺：** 顶部概览条与行内甘特条共享 `[0, totalDurationMs]`，以 `offsetRatio` / `widthRatio` 反映先后与重叠，并行调用各自成行不合并。
- **交互：** 关键词搜索与类型 / 状态多选筛选、父子调用折叠展开、详情三标签与格式化 JSON 复制、会话切换联动。
- **导入与转换：** 本地 `.json`（≤5MB）边界校验与原子持久化；一键转换 DeepSeek Harness `.zip` / `.jsonl` / `.jsonl.zstd` 与 Pi v3、Qoder、Codex `.jsonl` 日志（≤50MB）。

**【关键机制】**

- **格式归一：** 自动解压、识别格式、按活动分支归并事件并映射为 schema v1.0，转换器按格式拆分于 `app/services/converters/`。
- **终态推导：** 会话终态按末次调用状态推导，中途失败后重试恢复仍记为 `success`。
- **数据安全：** 前后端两层数据校验、`threading.Lock` 串行化与 `os.replace` 原子写、服务端 `uuid4` 文件名、脱敏与 `v-html` 禁用。
- **只读保护：** 内置示例只读，删除导入会话需二次确认，示例会话删除返回 403。

**【工程保障】**

- **测试：** 后端 99 用例（行 89.80% / 分支 76.24%）、前端 31 文件 310 用例（行 98.57% / 分支 86.69% / 函数 98.25%）、真实服务集成 16 项、真实 Chromium 浏览器验收 2 组 7 项。
- **部署：** Docker 多阶段构建 + compose + 健康检查 + 部署 / 探针脚本 + GitHub Actions 模板。
- **流程：** 按 software-delivery skill 阶段 0~7（环境准备 → 需求拆分与规则提取 → 系统设计 → 任务计划 → 编码实现 → 设计符合性审查 → 代码质量审查 → 测试与覆盖 → 交付汇总）完成交付。

**【交付结果】**

- 可运行的可视化工具，内置 2 个工作区、3 个会话示例，默认加载 `sess-main`（3 轮、22 次调用、总时长 1 分 52 秒）。
- 质量门禁：设计符合性 41/41、需求 REQ 22/22 与规则 RULE 21/21 全覆盖。
- 产物统一落于 `ch5/agent_trajectory/`。

**【边界说明】**

- **运行依赖：** Node.js ≥ 20（容器构建使用 `node:22-alpine`）、Python ≥ 3.11、支持 ES2022 的现代浏览器（推荐 Chrome / Edge 最新版，基准视口 1280×720）；无数据库与 Redis / 消息队列，无外部 CDN，离线可运行，不需要 API Key / Token。
- **存储与并发：** 数据以 UTF-8 JSON 文件存储，靠单把 `threading.Lock` 串行化，适用于单进程部署。
- **输入边界：** 导入 `.json` 限制 5MB、日志转换限制 50MB；示例数据只读，删除示例会话返回 403。
- **展示口径：** 后端只做读取 / 合并 / 导入校验 / 删除 / 转换 / 静态托管，不计算 SessionSummary / CallVM / 甘特比例；时长缺失时显示占位条，最短 2px 保证可见性。
- **数据约束：** 时间字段为 ISO 8601 带时区偏移、毫秒精度，需满足起止顺序且调用落在会话区间内，`id` / `seq` 唯一，`parentId` 需合法（非法时降级为根调用），`status=error` 必须带 `error.code` 与 `error.message`。
- **不支持场景：** 不实时接入 / 录制 Agent 运行时在线数据流；不做登录、权限、多租户、云端存储与协作；不做数据库持久化、微服务化部署、实时流式刷新与长连接推送、跨对话统计大盘、生产级监控告警。
