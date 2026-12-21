# LLM Gateway

OpenAI 兼容的自建 LLM 网关：统一接入多家供应商，提供智能路由、重试/降级/熔断、分层限流、SSE 流式、结构化输出校验与自动修复、模板管理，以及用量/追踪/计费（幂等）能力。

规格依据：[docs/SPEC.md](../docs/SPEC.md)

> 本文档中的示例命令均经过实际运行验证。PowerShell 与 Bash 命令请勿混用：续行符、引号和 JSON 转义规则不同。

## 功能地图

| 能力 | 实现位置 | 对外入口 |
|---|---|---|
| OpenAI 兼容对话 / 模型列表 | `app/api/chat.py` | `POST /v1/chat/completions`、`GET /v1/models` |
| 智能路由与候选链 | `app/core/router.py` | 请求省略 `model` 时自动选路 |
| 重试 / fallback / 熔断 | `app/core/retry_fallback.py`、`app/core/circuit_breaker.py` | 内部管道 |
| 分层限流 | `app/core/rate_limiter.py` | `429 rate_limit_exceeded` |
| Bearer 鉴权 | `app/core/auth.py` | 所有 `/v1/*` 管理类端点 |
| 结构化输出校验与修复 | `app/core/validator.py` | `response_format` |
| Prompt 注入检测 | `app/core/validator.py` | 消息内容命中规则即拒绝 |
| 提示词模板 | `app/core/prompt_renderer.py`、`app/api/templates.py` | `/v1/templates`、`/ui/templates`、CLI |
| 用量 / 追踪 / 计费 | `app/storage/metrics_store.py` | SQLite + CLI + `/v1/admin` |
| 上线运营结果指标 | `app/storage/metrics_store.py` | `/v1/admin/outcomes`、`cli.gateway_cli outcomes` |
| 指标与健康检查 | `app/main.py`、`app/core/metrics_collector.py` | `/healthz`、`/readyz`、`/metrics` |
| 配置加载与热更新 | `app/core/config_manager.py` | `config/gateway.yaml` + 环境变量 |
| 运维 CLI | `cli/gateway_cli.py` | `python -m cli.gateway_cli ...` |
| 压测脚本（QPS / 并发 / P95） | `scripts/benchmark.py` | 手动运行 `python scripts/benchmark.py --mock ...` |
| 一键功能验收（7 项 CLI 检查） | `scripts/verify.py`、`scripts/verify.sh` | 手动运行 `python scripts/verify.py --mock` |

### 请求管道

```text
鉴权 → 分层限流 → 请求校验 → Trace 固化 → Prompt 注入检测
→ 模板渲染（可选）→ 路由 → 重试 / fallback → Provider 适配器
→ 结构化输出校验 / 修复 → 幂等计费 → 响应（普通 / SSE）
```

## 快速开始

### Windows（PowerShell）

```powershell
# 1. 环境
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # Windows 激活虚拟环境
pip install -r requirements-dev.txt

# 2. 配置（填入各 Provider Key；密钥不硬编码，均从环境变量读取）
#    复制 .env.example 为 .env 并填入真实 Key（.env 已被 .gitignore 忽略，勿提交）
$env:DEEPSEEK_API_KEY = "sk-your-key"   # 或临时设置单个变量

# 3. 启动（务必用虚拟环境解释器；系统 python 未装项目依赖，
#    会报 ModuleNotFoundError: No module named 'dotenv'）
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 4. 冒烟
curl.exe http://127.0.0.1:8000/healthz
curl.exe http://127.0.0.1:8000/readyz
curl.exe http://127.0.0.1:8000/metrics
curl.exe http://127.0.0.1:8000/v1/models -H "Authorization: Bearer sk-gateway-dev"
```

### Linux / macOS（Bash）

```bash
# 1. 环境
python3 -m venv .venv
source .venv/bin/activate             # Linux/macOS 激活虚拟环境
pip install -r requirements-dev.txt

# 2. 配置（填入各 Provider Key；密钥不硬编码，均从环境变量读取）
#    复制 .env.example 为 .env 并填入真实 Key（.env 已被 .gitignore 忽略，勿提交）
export DEEPSEEK_API_KEY="sk-your-key"   # 或临时设置单个变量

# 3. 启动（务必用虚拟环境解释器；系统 python 未装项目依赖，
#    会报 ModuleNotFoundError: No module named 'dotenv'）
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 4. 冒烟
curl http://127.0.0.1:8000/healthz
curl http://127.0.0.1:8000/readyz
curl http://127.0.0.1:8000/metrics
curl http://127.0.0.1:8000/v1/models -H "Authorization: Bearer sk-gateway-dev"
```

> **虚拟环境目录布局由创建它的系统决定**：Linux / macOS 生成 `.venv/bin/`，Windows（含 Git Bash）生成 `.venv/Scripts/`，两者不能混用。切换系统后请重新执行 `python3 -m venv .venv`（Windows 为 `python -m venv .venv`）。本文其余标注“Linux / macOS / Git Bash”的 Bash 示例默认按 Windows Git Bash 布局 `.venv/Scripts/python` 编写；在真正的 Linux / macOS 上请改为 `.venv/bin/python`。

> 首次调用对话接口前注意：`model` 可省略，但省略时网关会按成本/思考能力评分自动选路，实际命中的供应商/模型可能出乎意料（响应体 `model` 会回显）。需要固定时显式传 `model`（如 `"deepseek-chat"`），可选值见 `GET /v1/models` 或 `config/gateway.yaml` 的 `available_models`。

### 鉴权与 Provider Key

网关准入使用统一 Bearer Key，来源优先级为 **环境变量 > `gateway.yaml`**：

- `gateway.yaml` 的 `api_keys` 默认为空（不把任何 Key 写入版本库）；
- 设置 `GATEWAY_API_KEYS`（逗号分隔）后生效。本地开发可沿用 `.env.example` 中的占位 Key，生产环境请替换为随机串。

> **生产部署必读**：设置 `GATEWAY_ENV=production` 后，若 Key 长度 < 32 或命中默认弱口令（如 `sk-gateway-dev`），网关会**拒绝启动**。生成随机 Key：`python -c "import secrets; print(secrets.token_urlsafe(32))"`。dev 环境仅打印告警；Key 列表为空时所有请求返回 `401`（fail-closed）。

`api_keys` 除纯字符串外，还支持对象写法，用于把 Key 绑定到固定主体并施加硬配额：

```yaml
api_keys:
  - sk-gateway-dev              # 纯字符串：不绑定主体，行为与旧版一致
  - key: sk-gateway-team-a
    user: team-a                # 服务端覆盖请求体 user
    project: proj-a             # 服务端覆盖请求体 project（限流桶与预算累计按此归集）
    budget_usd: 0.05            # 该 Key 的硬性预算上限（按 budget_period 周期累计）
    budget_period: day          # 预算统计周期：all（默认）| day | week | month
```

> **接入注意（绑定 Key）**：绑定后 `user` / `project` 以服务端配置为准，请求体中的同名字段会被忽略；`budget_usd` 不再是"客户端说了算"——实际生效值取 **服务端硬配额与请求值中更严者**。因此客户端传 `budget_usd: 0`（旧约定为"不限制"）在绑定 Key 上会变为受硬配额约束，可能首次出现 `402 budget_exhausted`。绑定配置了 `budget_usd` 时，统计周期强制以服务端 `budget_period` 为准（缺省 `all`），客户端传 `budget_period` 不生效。接入绑定 Key 时请按服务端配额评估单次请求成本，不要再依赖 `0 = 不限制`。通过 `GATEWAY_API_KEYS` 环境变量注入的 Key 不携带绑定信息，行为与纯字符串一致。

上游 Key 均从环境变量读取，不写入配置文件：

| Provider | 环境变量 | 备注 |
|---|---|---|
| DeepSeek | `DEEPSEEK_API_KEY` | |
| OpenAI | `OPENAI_API_KEY` | |
| Kimi | `KIMI_API_KEY` | |
| Qwen | `QWEN_API_KEY` | |
| GLM（智谱） | `GLM_API_KEY` | OpenAI 兼容端点 `/api/paas/v4` |
| Anthropic | `ANTHROPIC_API_KEY` | |
| Ollama | — | 本地服务，不配置 `api_key_env` |

未配置 Key 的 Provider 会在路由阶段被剔除，不会发出非法请求，也不会计入熔断失败。

> **Anthropic 接入说明**：中国大陆无法直连/充值官方 Claude，`config/gateway.yaml` 中 `providers.anthropic.api_base_url` 默认指向兼容 Anthropic Messages 协议的第三方中转站，并将对外模型名 `claude-3-5-sonnet` 映射到中转站实际可用模型（当前为 `claude-fable-5-2`，旧的 `claude-3-5-sonnet-20241022` 在中转站已停用）。若使用官方 Key，只需把 `api_base_url` 改回 `https://api.anthropic.com` 并按需调整 `model_aliases`（配置支持热更新），无需改动代码。真实调用记录见「验收记录：真实 Anthropic（Messages 协议）调用（经第三方中转站）」。

## 配置说明

### 配置文件结构

配置位于 `config/gateway.yaml`，支持保存后**原子热更新**，无需重启：

| 配置段 | 作用 |
|---|---|
| `server` | 监听地址、worker、日志、反向代理信任边界 |
| `storage` | SQLite 路径、trace TTL、观察表保留天数 |
| `rate_limit` | 令牌桶速率与各层上限 |
| `circuit_breaker` | 失败阈值、恢复时间、半开探针数 |
| `http_pool` | 连接池大小与池级默认超时（`provider.timeout` 可覆盖读取超时） |
| `api_keys` | 网关准入 Key；支持 `{key, user, project, budget_usd, budget_period}` 对象写法做主体绑定与硬配额（见「鉴权与 Provider Key」） |
| `providers` | 供应商地址、Key 环境变量、价格、能力、模型别名、读取超时 |
| `available_models` | 对外模型名、所属供应商、路由权重、可选上下文窗口 |
| `task_routing` | 任务类型 / 任务标签 → 有序候选链（按任务选路，见「智能路由」） |

### 环境变量覆盖

| 变量 | 覆盖项 |
|---|---|
| `GATEWAY_CONFIG_FILE` | 配置文件路径 |
| `GATEWAY_API_KEYS` | 网关准入 Key 列表（逗号分隔） |
| `GATEWAY_DB_PATH` | SQLite 路径 |
| `GATEWAY_HOST` / `GATEWAY_PORT` / `GATEWAY_WORKERS` / `GATEWAY_LOG_LEVEL` | 服务监听与日志 |
| `GATEWAY_TRUST_PROXY_HEADERS` / `GATEWAY_TRUSTED_PROXIES` | X-Forwarded-For 信任策略 |
| `GATEWAY_RATE_REFILL` / `GATEWAY_RATE_BUCKET` | 令牌桶补充速率 / 容量 |
| `GATEWAY_RATE_MODEL` / `GATEWAY_RATE_ENDPOINT` / `GATEWAY_RATE_PROJECT` / `GATEWAY_RATE_USER` | 分层限流上限 |
| `GATEWAY_CB_THRESHOLD` / `GATEWAY_CB_RECOVERY` / `GATEWAY_CB_HALF_OPEN` | 熔断参数 |
| `GATEWAY_POOL_CONNS` / `GATEWAY_POOL_KEEPALIVE` | 连接池容量 |
| `GATEWAY_POOL_CONNECT_TO` / `GATEWAY_POOL_READ_TO` | 连接 / 读取超时 |
| `GATEWAY_UNBILLED_RETENTION_DAYS` | 观察表保留天数 |

### 供应商能力与默认价格

| Provider | `structured_output` | prompt 单价（$/M） | completion 单价（$/M） | thinking 能力 |
|---|---|---|---|---|
| deepseek | `json_object` | 0.5 | 2.0 | 0.8 |
| openai | `json_schema` | 2.5 | 10.0 | 0.9 |
| kimi | `json_object` | 1.0 | 3.5 | 0.85 |
| qwen | `json_object` | 0.8 | 3.0 | 0.75 |
| glm | `json_object` | 0.7 | 0.7 | 0.8 |
| anthropic | `none` | 3.0 | 15.0 | 0.95 |
| ollama | `json_object` | 0.0 | 0.0 | 0.4 |

`structured_output` 决定网关如何向上游传递 `response_format`：`json_schema` 原样透传；`json_object` 降级为 JSON 对象模式并补充提示词；`none` 不转发原生约束，由适配器用提示方式兜底。本地 validator 始终是最终校验权威。

### 上游超时：provider 级覆盖 + 池级默认值

超时按 provider 生效：

```yaml
http_pool:
  connect_timeout: 5.0   # 连接 / 写入 / 池等待（全局）
  read_timeout: 60.0     # 读取超时默认值（全局）

providers:
  deepseek:
    timeout: 30.0        # 可选：覆盖该 provider 的读取超时
```

- `providers.<name>.timeout` 显式配置时，作为该供应商的**读取超时**；连接、写入、池等待仍沿用 `http_pool.connect_timeout`。
- 未配置 `timeout` 时，读取超时回退到 `http_pool.read_timeout`。
- 每次上游请求按当前配置构造超时，配置热更新后**无需重建连接池即可生效**。
- env 覆盖：`GATEWAY_POOL_CONNECT_TO` / `GATEWAY_POOL_READ_TO` 控制池级默认值。

超时异常统一映射为 `upstream_timeout`（504），并按可重试错误进入退避重试 / 熔断 / fallback 链。

### 计费与定价（prompt / completion 分价）

供应商支持按 prompt / completion 分别定价（两者单价通常相差数倍）：

```yaml
providers:
  deepseek:
    cost_prompt_per_million_tokens: 0.5
    cost_completion_per_million_tokens: 2.0
```

- 配置了分价时，**计费、预算预检、路由加权价**均使用分价；只写 `cost_per_million_tokens`（单一均价）时，两价回退为该值，兼容旧配置。
- 单次成本 = `prompt_tokens/1e6 × prompt单价 + completion_tokens/1e6 × completion单价`，落库到 `usage_metrics.cost_usd`，并累计进 `daily_aggregates`。
- 三个价格字段全部缺失时会打印 warning 并按 `$1/M` 计费（避免静默按 0 计费）。
- 上游未返回 usage 的请求按估算 token 记录，并标记 `estimated=1`、`cost_usd=0`，因此日报成本可能偏低；精确账单以返回 usage 的请求为准。

`daily`（CLI 与 `/v1/admin/daily`）已按 `prompt_tokens` / `completion_tokens` 分列累计。

## API 参考

### 端点总览

| 方法 | 路径 | 鉴权 | 说明 |
|---|---|---|---|
| GET | `/v1/models` | Bearer | 列出对外可用模型 |
| POST | `/v1/chat/completions` | Bearer | 对话补全（普通 / 流式 / 结构化输出） |
| GET/POST/DELETE | `/v1/templates...` | Bearer | 模板管理，详见下文 |
| GET | `/v1/admin/summary` | Bearer | 累计用量概览；`group_by=provider\|model\|provider_model` 分组，`days` 时间窗 |
| GET | `/v1/admin/traces` | Bearer | 最近追踪记录；`provider/model/status/days` 过滤 |
| GET | `/v1/admin/daily` | Bearer | 按天聚合用量与成本；`provider/model` 过滤 |
| GET | `/v1/admin/outcomes` | Bearer | 上线运营结果指标（P95 延迟、fallback、日调用、成本均值）；`days/provider/model` 过滤 |
| GET | `/healthz` | 无 | 存活探针 |
| GET | `/readyz` | 无 | 就绪探针 |
| GET | `/metrics` | 无 | Prometheus 文本指标 |
| GET | `/ui/templates` | 无（页面本身） | 模板管理单页，数据操作仍需 Bearer |

### 请求字段（`POST /v1/chat/completions`）

| 字段 | 类型 | 说明 |
|---|---|---|
| `model` | string，可选 | 省略时自动选路；显式指定则只走该模型 |
| `messages` | array | 必填，1~64 条；`role` 支持 system/user/assistant/tool |
| `stream` | bool | 是否 SSE 流式 |
| `buffer_until_valid` | bool | 仅 `stream` + `response_format` 有效；缓冲完整输出并校验通过后再一次性下发 |
| `temperature` | float，0~2 | 采样温度 |
| `max_tokens` | int，1~32768 | 最大生成 token 数 |
| `response_format` | object | `json_object` 或 `json_schema` |
| `top_p` | float，0~1 | 核采样 |
| `stop` | string / string[] | 最多 4 条，不可为空串 |
| `presence_penalty` | float，-2~2 | 话题新鲜度惩罚 |
| `frequency_penalty` | float，-2~2 | 词频惩罚 |
| `seed` | int | 尽力而为的可复现种子 |
| `logprobs` | bool | 返回 token 对数概率，仅非流式生效 |
| `top_logprobs` | int，0~20 | 需同时 `logprobs: true` |
| `user` | string | 用户标识，默认 `anonymous`；Key 绑定主体时被服务端值覆盖 |
| `project` | string | 项目标识，默认 `default`；参与限流与预算累计；Key 绑定主体时被服务端值覆盖 |
| `budget_usd` | float | 项目预算；`0` 表示不限制。Key 配置了硬配额时，实际生效值 = `min(硬配额, budget_usd)`（忽略其中的 `0`），客户端只能收紧 |
| `budget_period` | string，可选 | 预算统计周期：`all`（默认，历史累计）/ `day` / `week`（周一起）/ `month`，按网关本地时区自然日/周/月切分；绑定 Key 配置了 `budget_usd` 时以服务端周期为准 |
| `thinking` | bool | 要求更高思考能力，路由时提高能力权重 |
| `task_type` | string，可选 | 任务类型（如 `code` / `summarize`），按 `task_routing.types` 选择候选链；显式 `model` 优先 |
| `task_tags` | string[]，可选，最多 8 个 | 任务标签（如 `cheap` / `long_context`），按 `task_routing.tags` 依次拼接候选链并去重 |
| `trace_id` | string，可选 | 调用方指定追踪 ID |
| `template_id` | string，可选 | 引用提示词模板 |
| `template_version` | int，可选 | 模板版本，缺省最新 |
| `template_vars` | object | 模板变量；设置 `template_id` 时必填 |

> `model` 为可选字段。省略时：若传了 `task_type` / `task_tags` 且命中 `task_routing` 配置，则沿对应候选链依次尝试；否则在**全部已配置 Key 的候选**里按「成本 + 思考能力」评分自动选路，**可能命中任意供应商**（如 qwen / kimi / anthropic），并非固定走 deepseek。响应体的 `model` 字段会回显实际命中的模型。需要固定供应商/模型时，请显式传 `model`，取值范围见 `config/gateway.yaml` 的 `available_models`（如 `deepseek-chat`、`qwen-max`）。下方示例均显式指定 `model`，便于复现。

### 普通对话（非流式）

**Windows（PowerShell）：** 多行命令用反引号 `` ` `` 续行；JSON Body 先写入临时文件再通过 `--data-binary` 发送（避免引号转义问题）。

```powershell
$body = '{"model":"deepseek-chat","messages":[{"role":"user","content":"1+1=?"}],"stream":false}' |
    Out-File "$env:TEMP\req.json" -Encoding ascii -NoNewline

curl.exe -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req.json"
```

**Linux / macOS / Git Bash：** 单引号包裹 JSON、`\` 续行，无需临时文件。`-sS` 静默进度但保留错误输出（连接失败时可看到 `Failed to connect`），`-i` 打印响应状态码与头（便于区分 401 invalid_auth / 200 OK 等）。网关准入 Key 必须是 `.env` 中 `GATEWAY_API_KEYS` 内的值，如 `sk-gateway-dev`（`sk-test` 等未在名单中的 Key 会返回 `401 invalid_auth`）。如需让测试 Key（如 `sk-test`）也可用，可在 `.env` 中追加后重启服务：`GATEWAY_API_KEYS=sk-gateway-dev,sk-gateway-test,sk-test`；生产环境不建议保留此类弱 Key (`sk-test`)。

```bash
curl -sS -i http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -d '{"model":"deepseek-chat","messages":[{"role":"user","content":"hi"}],"max_tokens":64}'
```

不带 `model` 的自动选路对照（省略即交给网关决定）：

```bash
curl -sS http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -d '{"messages":[{"role":"user","content":"hi"}],"max_tokens":64}'
```

响应体 `"model"` 即实际命中的模型名；需要固定时加回 `"model":"deepseek-chat"`。

### 采样参数（top_p / stop / penalties / seed）

除 `temperature` / `max_tokens` / `response_format` 外，请求体还支持以下**可选**采样参数。均可不传；**不传时上游请求体与改造前完全一致**（严格向后兼容）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `top_p` | float，0~1 | 核采样阈值 |
| `stop` | string 或 string[] | 停止序列，最多 4 条、不可为空串 |
| `presence_penalty` | float，-2~2 | 话题新鲜度惩罚 |
| `frequency_penalty` | float，-2~2 | 词频惩罚 |
| `seed` | integer | 尽力而为的可复现采样种子 |
| `logprobs` | boolean | 返回 token 的对数概率（**仅非流式生效**） |
| `top_logprobs` | integer，0~20 | 每个位置返回 top-N 候选；要求同时 `logprobs: true` |

```bash
curl -sS http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -d '{"model":"deepseek-chat","messages":[{"role":"user","content":"hi"}],
        "top_p":0.9,"stop":["END"],"presence_penalty":0.1,"frequency_penalty":0.2,"seed":42}'
```

> **供应商差异**：OpenAI 兼容供应商原样透传全部字段；Anthropic 仅支持 `top_p` 与 `stop`（映射为 `stop_sequences`，最多 4 条），`presence_penalty` / `frequency_penalty` / `seed` / `logprobs` / `top_logprobs` 会被显式忽略（仅记录 debug 日志，不返回错误）。
>
> `top_logprobs` 上限 20，且必须与 `logprobs: true` 同时使用，否则返回 `400 invalid_request`。未请求 logprobs 时，响应中仍保留 `choices[0].logprobs: null`（对齐 OpenAI 原生行为）。流式请求暂不支持 logprobs，传入会被忽略。
>
> 其余未声明字段（如 `tools`、`n`）仍按「忽略」处理而非报错，避免破坏既有客户端；因此这类参数**不会生效**。

### logprobs：用途与边界

`logprobs` 返回模型生成每个 token 时**采样前的条件概率**（对数形式）：`p = exp(logprob)`，越接近 0 越确定。它描述"模型有多确信"，**不描述"答案是否正确"**。

| 用途 | 做法 |
|---|---|
| 置信度门控 | `exp(logprob)` 低于阈值 → 转人工 / 追问澄清 / 降级到 fallback 模型 |
| 幻觉定位 | 找出低概率 token（通常落在数字、专有名词、日期处），按位置复核而非整段打回 |
| 提示词歧义检测 | 看 `top_logprobs` 前二候选差距；`< 1.0 nat`（概率差 < 2.7 倍）说明模型在摇摆 |
| 版本回归对比 | 同 prompt、同模型跨版本比较几何平均 logprob；**跨模型不可比**（tokenizer 切分不同） |

关键边界：

- **高概率 ≠ 正确**：模型可以"自信地错"，不能替代 `response_format` 校验。
- **条件概率**：整段 `sum(logprob)` 随长度变负，比较长短回答时要用几何平均 `exp(-sum/len)`。
- **top-N 截断**：`top_logprobs` 只返回前 N 名，未列出的候选概率总和可能仍不小。
- **协议限制**：仅非流式生效；Anthropic 显式忽略并返回 `logprobs: null`；部分 OpenAI 兼容供应商即便请求也不返回该字段，网关**原样透传、不伪造**。
- **结构差异**：`logprobs.content` 数组长度 ≠ 字符串长度，首 token 常带前导空格。
- **安全**：等于暴露模型输出分布（可用于蒸馏/提取），多租户对外时应纳入 Key 级能力白名单。

```bash
curl -sS http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -d '{"model":"deepseek-chat","messages":[{"role":"user","content":"Say hi"}],
        "logprobs":true,"top_logprobs":3}'
```

响应中的关键片段：

```json
"choices": [{
  "message": {"role": "assistant", "content": "Hi!"},
  "logprobs": {"content": [
    {"token": "Hi", "logprob": -0.002, "top_logprobs": [
      {"token": "Hi", "logprob": -0.002},
      {"token": "Hello", "logprob": -6.2}
    ]}
  ]}
}]
```

消费侧判定（`logprobs` 为 `null` 表示上游未返回，不能当 0 处理）：

```python
import math

lp = resp["choices"][0]["logprobs"]
if lp:
    items = lp["content"]
    min_p = min(math.exp(t["logprob"]) for t in items)      # 最犹豫的 token
    ppl = math.exp(-sum(t["logprob"] for t in items) / len(items))  # 跨长度可比的困惑度
    if min_p < 0.5 or ppl < 0.6:
        mark_for_review()          # 低置信 → 人工复核 / 转 fallback
```

| 指标 | 建议阈值 | 含义 |
|---|---|---|
| `min(exp(logprob))` | `< 0.5` 需复核 | 存在模型明显犹豫的 token |
| 几何平均概率 | `< 0.6` 低置信 | 整段输出不稳定 |
| 前二候选差距 | `< 1.0 nat` 有歧义 | 提示词可能含糊，而非模型能力问题 |

### 结构化输出（JSON Schema 校验 + 自动修复）

**Windows（PowerShell）：**

```powershell
$body = '{"model":"deepseek-chat","messages":[{"role":"user","content":"解析用户意图"}],
         "response_format":{"type":"json_schema","json_schema":{"name":"intent","schema":{"type":"object","properties":{"intent":{"type":"string"}},"required":["intent"]}}}}' |
    Out-File "$env:TEMP\req.json" -Encoding ascii -NoNewline

curl.exe -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req.json"
```

**Linux / macOS（Bash）：** body 通过 heredoc 走 stdin（`--data-binary @-`），规避 Windows Git Bash 把命令行参数中的中文按 GBK 编码、导致服务端 JSON 解析失败。

```bash
curl -sS -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"model":"deepseek-chat",
 "messages":[{"role":"user","content":"解析用户意图"}],
 "response_format":{"type":"json_schema","json_schema":{"name":"intent",
   "schema":{"type":"object","properties":{"intent":{"type":"string"}},"required":["intent"]}}}}
JSON
```

非流式路径在返回前完成校验，并尝试自动修复（按对象优先、逐个候选用严格 JSON 解析器提取文案中的平衡 `{...}` / `[...]` 块，感知字符串与转义）；严格解析会拒绝 `NaN` / `Infinity` 等非标准常量（按校验失败处理）。校验通过后响应 `content` 统一回写为重新序列化的规范 JSON（去除前后缀说明文本），客户端可直接 `json.loads`。仍不通过则按可重试错误进入重试 / fallback；全部失败返回 `502 structured_output_failed`。

### 流式输出（Server-Sent Events）

**Windows（PowerShell）：** Windows PowerShell 中 `curl` 是 `Invoke-WebRequest` 的别名，必须使用 `curl.exe` 才能支持 `-H`/`--data-binary` 等参数；流式场景还需加 `-N`（`--no-buffer`）关闭缓冲，才能看到逐行输出的效果。幂等写法：先把 JSON 写入临时文件再发送，避免引号转义问题。

```powershell
$json = '{"model":"deepseek-chat","messages":[{"role":"user","content":"数到5"}],"stream":true}'

# PowerShell 5.1 的 -Encoding UTF8 会写入 BOM（非法 JSON 前导字节）；
# 用 .NET 写成无 BOM 的 UTF-8，PS 5.1 / PS 7 行为一致
[System.IO.File]::WriteAllText("$env:TEMP\req.json", $json, (New-Object System.Text.UTF8Encoding($false)))

curl.exe -s -N -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req.json"
```

**Linux / macOS / Git Bash：** `-N` 用于关闭缓冲，逐行输出 SSE 事件。body 走 stdin，避免中文参数被 shell 按 GBK 转码：

```bash
curl -s -N -X POST "http://127.0.0.1:8000/v1/chat/completions" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"model":"deepseek-chat","messages":[{"role":"user","content":"数到5"}],"stream":true}
JSON
```

> **Windows Git Bash 必读**：不要写成 `-d '...中文...'`。中文 Windows 下该参数会按 GBK/CP936 传给 curl，服务端收到非法 UTF-8，在进入业务逻辑前就返回 `400 {"detail":"There was an error parsing the body"}`（与流式输出无关）。请使用上面的 stdin 写法，或先把 JSON 存为 UTF-8 文件再 `--data-binary @req.json`。

响应为多条 `data: {...}` 事件，末行 `data: [DONE]` 表示结束。也可直接使用 Swagger UI 交互式测试：浏览器打开 `http://127.0.0.1:8000/docs`。

### 流式 + 结构化输出（validation 事件契约）

当请求同时满足 `stream:true` 且携带 `response_format`（结构化输出）时，网关会在正常 chunk 事件之后、`[DONE]` 之前追加**一条** `validation` 事件，供调用方判断整段流式输出是否通过 schema 校验。

| 字段 | 值 | 说明 |
|---|---|---|
| `type` | `"validation"` | 事件类型标识 |
| `status` | `"ok"` \| `"error"` | 累积内容是否通过 schema 校验 |
| `error` | `null` \| string | 失败时为 validator 的错误描述 |
| `choices` | `[]` | 恒为空数组（非续写内容） |
| `id` / `object` / `created` / `model` | 与其它 chunk 一致 | 便于按唯一 id 关联同一次请求 |

事件序列（结构化输出流式）：

```text
data: {"id":"chatcmpl-...","object":"chat.completion.chunk","model":"deepseek-chat","choices":[{"index":0,"delta":{"content":"{\"intent\":"},"finish_reason":null}]}
data: {"id":"chatcmpl-...","object":"chat.completion.chunk","model":"deepseek-chat","choices":[{"index":0,"delta":{"content":"\"buy\"}"},"finish_reason":"stop"}]}
data: {"id":"chatcmpl-...","object":"chat.completion.chunk","model":"deepseek-chat","type":"validation","status":"ok","error":null,"choices":[]}
data: [DONE]
```

> 普通对话流（未携带 `response_format`）**不会**发送 `validation` 事件，事件序列与 OpenAI 官方一致。

**语义与取舍：** 默认（`buffer_until_valid: false`）下 delta 已逐块透传给客户端，因此校验只能**事后进行、无法自动修复**；`status:"error"` 表示整段拼接内容不合 schema，调用方应丢弃本次结果或按业务重试。非流式路径则在返回前校验并尝试自动修复，失败会重试/fallback——两者行为不同，需分别处理。

若业务要求“先校验通过再下发”，可设置 `buffer_until_valid: true`（见下节）：网关会先缓冲完整输出并完成校验/修复，校验通过后才发送 SSE，校验失败时**不会先吐字再报错**。代价是首字节延迟等于完整生成时间。

**示例（Bash / Git Bash）：** body 通过 heredoc 走 stdin（`--data-binary @-`），避免 Windows 控制台把参数中的中文转成 GBK 导致服务端 JSON 解析失败。

```bash
curl -sS -N http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-gateway-dev" \
  --data-binary @- <<'JSON'
{"model":"deepseek-chat",
 "messages":[{"role":"user","content":"解析用户意图，返回 JSON"}],
 "stream":true,
 "response_format":{"type":"json_schema","json_schema":{"name":"intent",
   "schema":{"type":"object","properties":{"intent":{"type":"string"}},"required":["intent"]}}}}
JSON
```

#### 缓冲模式（`buffer_until_valid: true`）

请求体需同时满足 `stream:true`、`response_format` 与 `buffer_until_valid:true`，否则返回 `400 invalid_request`。工作方式：

1. 网关改用**非流式上游调用**，完成路由、重试/fallback、schema 校验与自动修复；
2. 校验通过后才发送 SSE：一个完整内容 chunk（`delta.content` 为已校验 JSON）→ finish chunk → `validation status:"ok"` → `[DONE]`；
3. 校验失败时不发送任何内容，只返回一条错误事件（如 `structured_output_failed`），不会先吐字再报错。

> 该模式沿用流式响应约定：HTTP 状态仍为 `200`，失败信息在 SSE 的 `data: {"error":{...}}` 中，调用方应以 `error.code` 判定失败。

因此该模式**不再逐 token 下发**，首字节延迟等于完整生成 + 校验时间；自动修复过的输出会以重新序列化后的 JSON 下发。需要逐 token 进度时保持默认模式。

```bash
curl -sS -N -X POST "http://127.0.0.1:8000/v1/chat/completions" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"model":"deepseek-chat",
 "messages":[{"role":"user","content":"解析用户意图，返回 JSON"}],
 "stream":true,
 "buffer_until_valid":true,
 "response_format":{"type":"json_schema","json_schema":{"name":"intent",
   "schema":{"type":"object","properties":{"intent":{"type":"string"}},"required":["intent"]}}}}
JSON
```

> **与既有 validation 契约的关系：** 上面的“chunks → validation → `[DONE]`”描述的是默认模式；缓冲模式是其可选扩展：成功时仍在 `[DONE]` 前输出 `validation(status:"ok")`，失败时不输出内容、只输出 error 事件，因此不会出现 `status:"error"`。两种模式下，若所有候选均失败、未产生可用输出，都只返回 error 事件（默认模式同样如此），并非契约冲突。
>
> 另注意：validation 判定的是拼接后经 validator 处理（含平衡块提取修复）的结果；默认模式不回写修复内容，所以 `status:"ok"` 不代表客户端已收到的原始 chunk 本身就是纯 JSON（trace 的 `structured_validation` span 会以 `repaired` 标记是否发生修复）。缓冲模式下发的是重新序列化后的合法 JSON，不存在该歧义。

### 模板管理 HTTP 端点（`/v1/templates`）

模板管理原本仅 CLI 可用（`python -m cli.gateway_cli templates ...`），现已暴露为 REST 端点，复用网关统一 Bearer 鉴权（Key 取自 `GATEWAY_API_KEYS`；`config/gateway.yaml` 的 `api_keys` 默认留空，仅在未设置环境变量时作为回退来源）。

语义约定：

- 每次 `POST` upsert 自动自增 `version` 并保留历史版本；
- **模板不存在 → 404 `not_found`**（GET/DELETE/render/chat 引用均一致）；
- **输入类错误 → 400**：缺模板变量 `prompt_missing_vars`、模板语法错误/参数校验失败 `invalid_request`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/v1/templates` | 列出所有模板（每个 template_id 的最新版本） |
| GET | `/v1/templates/{id}` | 查询模板，`?version=N` 取指定版本，缺省最新 |
| GET | `/v1/templates/{id}/versions` | 列出全部历史版本（升序） |
| POST | `/v1/templates` | 新增版本（自增 version、保留历史） |
| POST | `/v1/templates/{id}/render` | 用变量预览渲染结果（不调用上游） |
| DELETE | `/v1/templates/{id}` | 删除；`?version=N` 删单版本，缺省删全部（响应含 `deleted` 数量） |

**网页管理界面：** 网关内置了一个零依赖的单文件管理页（增删改查 + 版本查看 + 渲染预览），由网关同源提供，浏览器打开即用、无跨域问题：

```text
http://127.0.0.1:8000/ui/templates        # 友好短路径
http://127.0.0.1:8000/ui/templates.html   # 等价（静态挂载）
```

页面顶部填入网关 API Key（须为 `.env` 中 `GATEWAY_API_KEYS` 内的值，如 `sk-gateway-dev`；`sk-test` 等未在名单中的 Key 会返回 `401 invalid_auth`）后点「保存并测试」，后续所有操作自动携带 `Authorization: Bearer ...` 头。Key 仅保存在浏览器 `localStorage`，数据操作仍受 `/v1/templates` 统一鉴权保护。HTML 本身可匿名访问，页面源码见 `app/static/templates.html`。

![模板管理页面示例](../docs/tpl_greet_1.png)

**Windows（PowerShell）：** body 通过 here-string 走 stdin（`--data-binary "@-"`），与下面的 Bash heredoc 一一对应。PS 5.1 的管道默认按 ASCII 编码，中文会变成 `?`，故先统一管道编码为 UTF-8（不带 BOM）：

- `--data-binary "@-"` 的引号不能省：`@` 在 PowerShell 中是保留字符，裸写 `@-` 会报语法错误；
- `$OutputEncoding` 只影响"字符串 → 原生程序 stdin"，不影响控制台显示；
- 用 `New-Object System.Text.UTF8Encoding($false)` 保证不带 BOM；
- 若忘了这一步，中文 body 会得到 `400 {"detail":"There was an error parsing the body"}`。

验证通过时，渲染预览应返回 `HTTP 200` 与 `{"template_id":"tpl-greet","rendered":"你是销售助手，请回答：报价策略"}`。

```powershell
# 0) 统一管道编码为 UTF-8（PS 5.1 默认 ASCII，中文会变成 ?）
$OutputEncoding = New-Object System.Text.UTF8Encoding($false)

# 1) 创建/更新模板（返回新版本号；再次调用同一 id 会自增 version）
@'
{"template_id":"tpl-greet","name":"greet","content":"你是{{role}}助手，请回答：{{question}}"}
'@ | curl.exe -X POST "http://127.0.0.1:8000/v1/templates" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@-"

# 2) 列出所有模板
curl.exe http://127.0.0.1:8000/v1/templates -H "Authorization: Bearer sk-gateway-dev"

# 3) 查询模板（缺省最新；?version=1 取历史版本）
curl.exe http://127.0.0.1:8000/v1/templates/tpl-greet -H "Authorization: Bearer sk-gateway-dev"
curl.exe "http://127.0.0.1:8000/v1/templates/tpl-greet?version=1" -H "Authorization: Bearer sk-gateway-dev"

# 4) 列出历史版本
curl.exe http://127.0.0.1:8000/v1/templates/tpl-greet/versions -H "Authorization: Bearer sk-gateway-dev"

# 5) 渲染预览（不调用上游，适合调试模板）
@'
{"variables":{"role":"销售","question":"报价策略"}}
'@ | curl.exe -X POST "http://127.0.0.1:8000/v1/templates/tpl-greet/render" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@-"

# 5b) 排查接口本身（纯 ASCII，不依赖管道编码）
@'
{"variables":{"role":"sales","question":"pricing"}}
'@ | curl.exe -X POST "http://127.0.0.1:8000/v1/templates/tpl-greet/render" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@-"

# 6) 删除（?version=1 删指定版本；缺省删全部）
curl.exe -X DELETE "http://127.0.0.1:8000/v1/templates/tpl-greet?version=1" `
  -H "Authorization: Bearer sk-gateway-dev"
curl.exe -X DELETE http://127.0.0.1:8000/v1/templates/tpl-greet -H "Authorization: Bearer sk-gateway-dev"
```

**Linux / macOS（Bash）：** body 通过 heredoc 走 stdin，与上面的 PowerShell here-string 一一对应；heredoc 直接按 UTF-8 写入 stdin，**无需**像 PowerShell 那样额外设置管道编码。若在 **Windows Git Bash** 中直接把中文写进 `-d '...'`，命令行参数会被按 GBK 编码传入，服务端收到非 UTF-8 字节 → `400 {"detail":"There was an error parsing the body"}`。

```bash
# 1) 创建/更新模板（返回新版本号；再次调用同一 id 会自增 version）
curl -X POST "http://127.0.0.1:8000/v1/templates" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"template_id":"tpl-greet","name":"greet","content":"你是{{role}}助手，请回答：{{question}}"}
JSON
```

```bash
# 2) 列出所有模板
curl http://127.0.0.1:8000/v1/templates -H "Authorization: Bearer sk-gateway-dev"

# 3) 查询模板（缺省最新；?version=1 取历史版本）
curl http://127.0.0.1:8000/v1/templates/tpl-greet -H "Authorization: Bearer sk-gateway-dev"
curl "http://127.0.0.1:8000/v1/templates/tpl-greet?version=1" -H "Authorization: Bearer sk-gateway-dev"

# 4) 列出历史版本
curl http://127.0.0.1:8000/v1/templates/tpl-greet/versions -H "Authorization: Bearer sk-gateway-dev"

# 5) 渲染预览（不调用上游，适合调试模板）
curl -X POST "http://127.0.0.1:8000/v1/templates/tpl-greet/render" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"variables":{"role":"销售","question":"报价策略"}}
JSON
```

```bash
# 5b) 排查接口本身（纯 ASCII，不依赖命令行参数编码）
curl -X POST "http://127.0.0.1:8000/v1/templates/tpl-greet/render" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"variables":{"role":"sales","question":"pricing"}}
JSON
```

```bash
# 6) 删除（?version=1 删指定版本；缺省删全部）
curl -X DELETE "http://127.0.0.1:8000/v1/templates/tpl-greet?version=1" \
  -H "Authorization: Bearer sk-gateway-dev"
curl -X DELETE http://127.0.0.1:8000/v1/templates/tpl-greet -H "Authorization: Bearer sk-gateway-dev"
```

> body 统一用 `--data-binary @- <<'JSON'` 走 stdin（纯 ASCII 同理），避免 `-d '...'` 的引号/转义在跨 shell 粘贴时出错。**不要把 PowerShell 命令直接粘进 Git Bash**：续行符是 `\` 而不是反引号，JSON 内也不要写 `\"` 转义；反引号在 Bash 中是命令替换，会报 `-H: command not found`，curl 最终因缺少 body 得到 422 `{"type":"missing","loc":["body"],"msg":"Field required"}`。

聊天中引用模板：在 `POST /v1/chat/completions` 请求体中通过扩展字段 `template_id` / `template_version`（缺省最新）/ `template_vars` 注入，渲染结果作为 system 消息参与对话：

```json
{"model":"deepseek-chat",
 "messages":[{"role":"user","content":"hello"}],
 "template_id":"tpl-greet",
 "template_vars":{"role":"销售","question":"报价策略"}}
```

与 CLI 的分工：**HTTP 端点适合在线管理**（需要网关运行中，走统一 Bearer 鉴权）；**CLI 适合离线运维**（无需启动网关，直接操作 SQLite）。CLI 用法见「CLI 运维 → 模板管理（CLI）」。

## 核心机制

### 智能路由

- 候选来自 `available_models`，按「成本 + 思考能力」评分：成本归一化后与能力缺口加权，再除以 `routing_weight`，分数越低越优先。
- 请求带 `thinking: true` 时提高能力权重（成本让位）。
- **按任务选路**：配置 `task_routing` 后，请求可用 `task_type` / `task_tags` 选择有序候选链（链内顺序即优先级，不再按评分重排）：
  - `task_type` 匹配 `task_routing.types.<name>`；`task_tags` 按请求顺序依次匹配 `task_routing.tags.<tag>` 并追加去重（`task_type` 链在前）。
  - 显式 `model` 始终最优先，传了 `model` 时不应用任务路由。
  - 未配置/未命中的任务类型或标签时，回退默认评分路由（不报错）。
  - **配置校验**：`task_routing` 链内模型必须已在 `available_models` 中声明；引用未声明模型时整份配置加载失败（热更新保留旧配置并告警，首次加载失败则拒绝启动），不会在运行时静默跳过。
  - 任务链与其余硬约束叠加生效（缺失 Key、熔断、上下文窗口、预算）。
- 硬过滤依次为：显式 `model` 匹配、缺失 Key、熔断 OPEN、上下文窗口（软过滤，全部超限时回退全量）、预算（按 `max_tokens` 预估最大成本）。
- 请求未指定 `model` 时，路由确定首选模型后会补检 per-model 限流层。
- 所有候选都被过滤：无可用模型返回 `503 model_unavailable`，预算不足返回 `402 budget_exhausted`。

```yaml
# config/gateway.yaml
task_routing:
  types:
    code: [deepseek-chat, glm-4-plus, gpt-4o]
    summarize: [glm-4-plus, qwen-max, deepseek-chat]
    reasoning: [deepseek-reasoner, claude-3-5-sonnet, gpt-5]
  tags:
    cheap: [deepseek-chat, glm-4-plus, qwen-max]
    long_context: [kimi-k2, gpt-4o, claude-3-5-sonnet]
```

#### 按任务选路用例

以下 4 个用例分别演示：按 `task_type` 选链、按 `task_tags` 选链、类型+标签合并去重、显式 `model` 覆盖任务路由。均省略 `model`（用例 4 除外），响应体 `model` 回显实际命中的模型；未配置对应 Provider Key 的候选会在路由阶段被跳过，沿链继续尝试下一候选。

**用例 1：按任务类型选链（`task_type: reasoning`）** —— 命中 `reasoning` 链 `[deepseek-reasoner, claude-3-5-sonnet, gpt-5]`，链首 `deepseek-reasoner` 优先（无需传 `thinking: true`）。

Windows（PowerShell）：

```powershell
$json = '{"messages":[{"role":"user","content":"用一句话解释快速排序"}],"task_type":"reasoning","max_tokens":256}'
[System.IO.File]::WriteAllText("$env:TEMP\req.json", $json, (New-Object System.Text.UTF8Encoding($false)))

curl.exe -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req.json"
```

Linux / macOS / Git Bash：

```bash
curl -sS -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"messages":[{"role":"user","content":"用一句话解释快速排序"}],"task_type":"reasoning","max_tokens":256}
JSON
```

**用例 2：按任务标签选链（`task_tags: ["long_context"]`）** —— 命中 `long_context` 链 `[kimi-k2, gpt-4o, claude-3-5-sonnet]`，链首 `kimi-k2` 优先；若 `KIMI_API_KEY` 未配置则自动沿链回退到 `gpt-4o` 等下一候选（fallback 沿任务链执行）。

Windows（PowerShell）：

```powershell
$json = '{"messages":[{"role":"user","content":"总结这份长文档的要点"}],"task_tags":["long_context"],"max_tokens":256}'
[System.IO.File]::WriteAllText("$env:TEMP\req.json", $json, (New-Object System.Text.UTF8Encoding($false)))

curl.exe -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req.json"
```

Linux / macOS / Git Bash：

```bash
curl -sS -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"messages":[{"role":"user","content":"总结这份长文档的要点"}],"task_tags":["long_context"],"max_tokens":256}
JSON
```

**用例 3：任务类型 + 任务标签组合（`task_type: summarize` + `task_tags: ["cheap"]`）** —— `summarize` 链 `[glm-4-plus, qwen-max, deepseek-chat]` 在前，`cheap` 链 `[deepseek-chat, glm-4-plus, qwen-max]` 依次追加去重，最终候选链为 `[glm-4-plus, qwen-max, deepseek-chat]`：链首 `glm-4-plus` 优先，重复模型不会二次尝试。

Windows（PowerShell）：

```powershell
$json = '{"messages":[{"role":"user","content":"把这段话压缩成三点"}],"task_type":"summarize","task_tags":["cheap"],"max_tokens":256}'
[System.IO.File]::WriteAllText("$env:TEMP\req.json", $json, (New-Object System.Text.UTF8Encoding($false)))

curl.exe -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req.json"
```

Linux / macOS / Git Bash：

```bash
curl -sS -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"messages":[{"role":"user","content":"把这段话压缩成三点"}],"task_type":"summarize","task_tags":["cheap"],"max_tokens":256}
JSON
```

**用例 4：显式 `model` 覆盖任务路由（`model: qwen-max` + `task_type: code`）** —— 显式 `model` 最优先，任务链不生效，响应 `model` 为 `qwen-max`（该 Provider 未配置 Key 时返回 `503 model_unavailable`；任务路由则不同，会沿链跳过无 Key 候选）。

Windows（PowerShell）：

```powershell
$json = '{"model":"qwen-max","messages":[{"role":"user","content":"写一个快排"}],"task_type":"code","max_tokens":256}'
[System.IO.File]::WriteAllText("$env:TEMP\req.json", $json, (New-Object System.Text.UTF8Encoding($false)))

curl.exe -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req.json"
```

Linux / macOS / Git Bash：

```bash
curl -sS -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"model":"qwen-max","messages":[{"role":"user","content":"写一个快排"}],"task_type":"code","max_tokens":256}
JSON
```

### 重试与降级

- 可重试：`408`、`425`、`429`、`500/502/503/504`、超时与常见网络错误；默认最多 3 次，指数退避（0.5s 起、上限 8s、20% 抖动）。
- 认证失败（上游 401/403）不重试，对外统一映射为 `502 upstream_error`，不泄漏上游鉴权细节。
- 上游 5xx（`500/502/503/504`）在重试/降级均失败后**对外统一映射为 `502 upstream_error`**（message 保留上游原始状态码与摘要，便于排障）；上游 `429` 保留 `429` 状态码与 `retry_after`、`code` 仍为 `upstream_error`；上游 `400/404/408/422/425` 保留原状态码（其中 `400` 会先用于 `response_format` 降级判断）。
- 缺少 Key 视为配置问题：跳过该候选、不重试、不计入熔断。
- 单候选重试耗尽后切换下一候选；流式请求一旦某候选成功即停止，避免多个供应商的内容拼接。
- **流式首字节后失败即终止**：已向客户端下发 delta/finish_reason 后不再 fallback，防止把下一候选的输出拼接到半截内容之后；未下发字节时仍正常重试/切换候选。
- 流式首 token 后断流会记录 `partial_failed` 并计入熔断失败；半程观测写入独立的 `stream_attempt_failures` 表，`traces` 只在请求终态写一次；客户端断连记录 `cancelled`，不计费。
- 非流式与流式共用 `RetryFallbackManager` 的候选链/重试/熔断状态机，重试策略只需改一处。
- **实现选择**：流式事件由 `RetryFallbackManager.stream()` 以 async generator 产出，而不是回调。原因：回调不能 `yield`，要实时下发必须额外引入 `asyncio.Queue` 桥接，并处理 producer 取消与背压；async generator 保持“manager 持有状态机、路由只消费事件”的同一目标，避免额外的队列生命周期。
- **边界**：Adapter 内部的 `stream_options` 400 兼容重试仍留在适配器（供应商协议细节，不参与候选链、不计熔断；它不消耗 `RetryFallbackManager` 的逻辑 attempt，但可能多一次上游请求）；`buffer_until_valid` 复用非流式 `execute()`，因为它在下发前完成校验，允许安全 fallback。

### 熔断

按 Provider 维护状态机 `CLOSED → OPEN → HALF_OPEN → CLOSED/OPEN`，状态持久化在 SQLite，跨 worker 一致。默认连续失败 5 次打开，30 秒后进入半开并最多放行 3 个探针请求。路由前与每个候选进入 attempt 循环前都会检查；同一候选内的 retry 不会重复走路由/熔断门禁。

### 分层限流

令牌桶按四层检查，**最严格者生效**：`per-model > per-endpoint > per-project > per-user`。请求被拒返回 `429 rate_limit_exceeded`（含 `retry_after`），且不消耗任何层的令牌；桶缓存有 LRU 上限，防止随机 key 造成内存增长。

### 预算与周期配额

请求预算由 `budget_usd`（金额上限，`0` 表示不限制）与 `budget_period`（统计周期）共同决定。`budget_period` 支持以下取值：

| 取值 | 统计窗口（网关本地时区） | 说明 |
|---|---|---|
| `all` | 不限起点 | 默认值；历史累计，行为与旧版一致 |
| `day` | 当日 00:00 起 | 跨日自动进入新窗口 |
| `week` | 本周一 00:00 起 | 周一为一周起点，跨周自动滚动 |
| `month` | 本月 1 日 00:00 起 | 自然月，跨月自动滚动 |

- 取值非法时请求返回 `400 invalid_request`；`budget_usd = 0` 时 `budget_period` 无实际作用。
- 周期窗口按**网关本地时区**实时计算，每次请求查询 `usage_metrics.created_at >= 窗口起点` 的累计花费，**无需定时重置任务**。
- 计费归属：请求完成写入 `usage_metrics` 时按写入时间归属窗口（跨零点 / 跨月的长流式请求记在完成时刻所在窗口）。

#### 配置示例：Key 绑定周期配额

在 `config/gateway.yaml` 的 `api_keys` 中使用对象写法，可用 `budget_period` 为不同租户配置不同周期（保存后原子热更新，无需重启）：

```yaml
# config/gateway.yaml
api_keys:
  - key: sk-gateway-test          # 本地 .env.example 默认准入的测试 Key，可直接用于本地验证
    user: team-day
    project: proj-day
    budget_usd: 2.0          # 每日预算 $2（网关本地时区自然日）
    budget_period: day
  - key: sk-team-week-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx  # 占位示例：需自行加入准入名单
    user: team-week
    project: proj-week
    budget_usd: 10.0         # 每周预算 $10（本周一 00:00 起）
    budget_period: week
  - key: sk-team-month-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
    user: team-month
    project: proj-month
    budget_usd: 30.0         # 每月预算 $30（本月 1 日 00:00 起）
    budget_period: month
  - key: sk-team-all-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
    project: proj-all
    budget_usd: 100.0        # 省略 budget_period 等价于 all（历史累计）
```

- 配置中的 `budget_period` 大小写不敏感（统一按小写解析）；请求体中的 `budget_period` 需使用小写取值（`all` / `day` / `week` / `month`）。非法取值会导致配置加载失败：热更新保留旧配置并输出错误日志，首次加载失败则网关拒绝启动；请求体传非法值则返回 `400 invalid_request`。
- **绑定 Key 的准入**：绑定信息只来自 YAML 的 `api_keys` 对象写法，`GATEWAY_API_KEYS` 只决定准入名单。若设置了 `GATEWAY_API_KEYS`（`.env.example` 默认为 `sk-gateway-dev,sk-gateway-test`），绑定 Key **也必须出现在该环境变量中**，否则请求会先被鉴权拒绝并返回 `401 invalid_auth`。新增自定义 Key 时需同时写入 `config/gateway.yaml` 的 `api_keys` 和 `GATEWAY_API_KEYS`（修改 `.env` 后需重启网关；仅修改 YAML 绑定可热更新）；也可以清空 `GATEWAY_API_KEYS`，让 YAML 的 `api_keys` 作为准入名单。
- 本地最小验证：把上面第一条 `sk-gateway-test` 的绑定写入 `config/gateway.yaml` 的 `api_keys`（保存后热更新），再用下文的 `Authorization: Bearer sk-gateway-test` 调用即可；未配置绑定但已在准入名单中的 Key 仍会按请求体的 `budget_usd` / `budget_period` 生效。

#### 调用说明：请求级预算与绑定覆盖

**1. 请求级预算（未绑定 Key，或绑定 Key 未配置 `budget_usd`）**

在请求体中同时传 `budget_usd` 与 `budget_period`；省略 `budget_period` 时按 `all` 处理：

```json
{
  "model": "deepseek-chat",
  "messages": [{"role": "user", "content": "你好"}],
  "budget_usd": 0.5,
  "budget_period": "day",
  "max_tokens": 256
}
```

Windows（PowerShell）：

```powershell
$json = '{"model":"deepseek-chat","messages":[{"role":"user","content":"你好"}],"budget_usd":0.5,"budget_period":"day","max_tokens":256}'
[System.IO.File]::WriteAllText("$env:TEMP\req.json", $json, (New-Object System.Text.UTF8Encoding($false)))

curl.exe -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req.json"
```

Linux / macOS / Git Bash：

```bash
curl -sS -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"model":"deepseek-chat","messages":[{"role":"user","content":"你好"}],"budget_usd":0.5,"budget_period":"day","max_tokens":256}
JSON
```

把 `budget_period` 换成 `week` 或 `month` 即可按周 / 月统计；`budget_usd` 按项目（`project`）在当前窗口内累计判定。

**2. 绑定 Key 的周期配额（服务端强制生效）**

若 Key 绑定为 `budget_usd: 2.0, budget_period: day`，客户端传更大的金额或更长的周期都不会放宽服务端配额：

- 实际生效金额 = `min(服务端 budget_usd, 请求 budget_usd)`（两者中忽略 `0`，都为 `0` 才不限制）；
- 实际生效周期 = 服务端 `budget_period`（缺省 `all`），请求体的 `budget_period` 被忽略。

> 前置条件：先按上方「配置示例」把 `sk-gateway-test` 的绑定写入 `config/gateway.yaml` 的 `api_keys`（保存后热更新）；`.env.example` 默认的 `GATEWAY_API_KEYS=sk-gateway-dev,sk-gateway-test` 已准入该 Key。直接使用未配置的占位 Key（如 `sk-team-day-xxxxxxxx...`）调用会返回 `401 invalid_auth`；如你的 `.env` 未包含 `sk-gateway-test`，请把下方请求头中的 Key 换成 `GATEWAY_API_KEYS` 中实际存在的值，并在 YAML 中为它配置绑定。

例如以下请求即使客户端传了 `budget_usd: 100`、`budget_period: month`，仍按 **每日 $2** 判定：

Windows（PowerShell）：

```powershell
$json = '{"model":"deepseek-chat","messages":[{"role":"user","content":"你好"}],"budget_usd":100,"budget_period":"month","max_tokens":256}'
[System.IO.File]::WriteAllText("$env:TEMP\req.json", $json, (New-Object System.Text.UTF8Encoding($false)))

curl.exe -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-test" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req.json"
```

Linux / macOS / Git Bash：

```bash
curl -sS -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-gateway-test" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"model":"deepseek-chat","messages":[{"role":"user","content":"你好"}],"budget_usd":100,"budget_period":"month","max_tokens":256}
JSON
```

#### 效果演示：all 与 day 的周期窗口对比

以下命令向本地 SQLite（`data/metrics.db`）注入一条 **40 天前** 的历史成功花费（项目 `period-demo`，$0.01），再以 `budget_usd: 0.001` 分别用 `all` 和 `day` 请求同一模型：

- `budget_period: "all"`：统计历史累计花费，`spent_usd = $0.01 > budget_usd` → 返回 `402 budget_exhausted`；
- `budget_period: "day"`：40 天前的记录不在今日窗口内，`spent_usd = 0` → 返回 `200 OK`；
- 把周期换成 `week` / `month` 同样会排除 40 天前的记录，返回 `200`。

> 前提：网关已按「快速开始」启动（`http://127.0.0.1:8000`、默认 SQLite `data/metrics.db`、网关 Key `sk-gateway-dev`），并已配置 `DEEPSEEK_API_KEY`（示例显式请求 `deepseek-chat`，也可替换为已配置 Key 的模型）。如修改过 `GATEWAY_DB_PATH` / `GATEWAY_API_KEYS`，请同步替换下方脚本中的数据库路径与请求 Key。Bash 命令按 Git Bash（Windows）的虚拟环境路径 `.venv/Scripts/python` 编写，Linux / macOS 请改为 `.venv/bin/python`。

**步骤 1：注入 40 天前的历史花费记录**

Windows（PowerShell）：

```powershell
@'
import sqlite3, time
now = time.time()
conn = sqlite3.connect("data/metrics.db")
cur = conn.execute(
    "INSERT OR REPLACE INTO usage_metrics (billing_id, trace_id, provider, model, user_id, project_id, endpoint, "
    "prompt_tokens, completion_tokens, total_tokens, complete, estimated, latency_ms, ttft_ms, "
    "cost_usd, attempts, fallback_used, stream, created_at) "
    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
    ("period-demo-seed", "period-demo-seed", "deepseek", "deepseek-chat", "anonymous", "period-demo",
     "chat/completions", 100, 100, 200, 1, 0, 1.0, 0.0, 0.01, 1, 0, 0, now - 40 * 86400),
)
conn.commit()
print(f"seeded: project=period-demo cost=$0.01 age_days=40 rows={cur.rowcount}")
conn.close()
'@ | .\.venv\Scripts\python.exe -
```

Linux / macOS / Git Bash：

```bash
.venv/bin/python - <<'PY'
import sqlite3, time
now = time.time()
conn = sqlite3.connect("data/metrics.db")
cur = conn.execute(
    "INSERT OR REPLACE INTO usage_metrics (billing_id, trace_id, provider, model, user_id, project_id, endpoint, "
    "prompt_tokens, completion_tokens, total_tokens, complete, estimated, latency_ms, ttft_ms, "
    "cost_usd, attempts, fallback_used, stream, created_at) "
    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
    ("period-demo-seed", "period-demo-seed", "deepseek", "deepseek-chat", "anonymous", "period-demo",
     "chat/completions", 100, 100, 200, 1, 0, 1.0, 0.0, 0.01, 1, 0, 0, now - 40 * 86400),
)
conn.commit()
print(f"seeded: project=period-demo cost=$0.01 age_days=40 rows={cur.rowcount}")
conn.close()
PY
```

执行成功会打印一行确认信息 `seeded: project=period-demo cost=$0.01 age_days=40 rows=1`。该脚本只做本地 SQLite 写入，除了这行确认信息外没有其他输出；随后步骤 2 返回 `402 budget_exhausted` 即证明历史花费已生效。

**步骤 2：`budget_period: all`（历史累计）→ 402 预算耗尽**

Windows（PowerShell）：

```powershell
$json = '{"model":"deepseek-chat","messages":[{"role":"user","content":"hi"}],"project":"period-demo","budget_usd":0.001,"budget_period":"all","max_tokens":32}'
[System.IO.File]::WriteAllText("$env:TEMP\req-all.json", $json, (New-Object System.Text.UTF8Encoding($false)))

curl.exe -sS -i -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req-all.json"
```

Linux / macOS / Git Bash：

```bash
curl -sS -i -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"model":"deepseek-chat","messages":[{"role":"user","content":"hi"}],"project":"period-demo","budget_usd":0.001,"budget_period":"all","max_tokens":32}
JSON
```

预期响应（状态行 `HTTP/1.1 402 Payment Required`，响应体摘录）：

```json
{"error":{"code":"budget_exhausted","message":"Budget exhausted: spent=$0.010000, budget=$0.001000, no candidate fits estimated max cost (prompt_est=1, completion_est=32)","type":"budget","trace_id":""}}
```

> 说明：这里的 `402` 是**预期结果**（证明 `all` 把 40 天前的 $0.01 计入了历史累计，`spent=$0.01 > budget=$0.001`），不是服务或代码故障，无需修复。若希望该请求成功，可继续执行步骤 3（`day` 窗口会排除 40 天前的记录），或把 `budget_usd` 提高到大于 `$0.01 + 本次预估最大成本`（如 `0.02`），或先执行步骤 4 清理演示数据。

**步骤 3：`budget_period: day`（仅今日）→ 200 成功**

Windows（PowerShell）：

```powershell
$json = '{"model":"deepseek-chat","messages":[{"role":"user","content":"hi"}],"project":"period-demo","budget_usd":0.001,"budget_period":"day","max_tokens":32}'
[System.IO.File]::WriteAllText("$env:TEMP\req-day.json", $json, (New-Object System.Text.UTF8Encoding($false)))

curl.exe -sS -i -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req-day.json"
```

Linux / macOS / Git Bash：

```bash
curl -sS -i -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"model":"deepseek-chat","messages":[{"role":"user","content":"hi"}],"project":"period-demo","budget_usd":0.001,"budget_period":"day","max_tokens":32}
JSON
```

预期响应：`HTTP/1.1 200 OK`，响应体为正常 `chat.completion`；本次请求的 trace 中同时固化 `"budget_period":"day"`（可通过 `GET /v1/admin/traces` 或 `cli.gateway_cli traces` 查看）。

**步骤 4（可选）：清理演示数据**

Windows（PowerShell）：

```powershell
@'
import sqlite3
conn = sqlite3.connect("data/metrics.db")
conn.execute("DELETE FROM usage_metrics WHERE project_id = 'period-demo'")
conn.execute("DELETE FROM traces WHERE project_id = 'period-demo'")
conn.execute("DELETE FROM error_log WHERE trace_id LIKE 'period-demo-%'")
conn.commit()
conn.close()
'@ | .\.venv\Scripts\python.exe -
```

Linux / macOS / Git Bash：

```bash
.venv/bin/python - <<'PY'
import sqlite3
conn = sqlite3.connect("data/metrics.db")
conn.execute("DELETE FROM usage_metrics WHERE project_id = 'period-demo'")
conn.execute("DELETE FROM traces WHERE project_id = 'period-demo'")
conn.execute("DELETE FROM error_log WHERE trace_id LIKE 'period-demo-%'")
conn.commit()
conn.close()
PY
```

> 说明：步骤 3 成功后会在当日 `usage_metrics` 留下项目 `period-demo` 的极小成本记录，并在按 provider/model 聚合的 `daily_aggregates` 中累加一次；清理脚本只删除 `period-demo` 的明细与 trace，不影响其他项目数据。

#### 判定流程与排查

- **路由前判定**：统计项目在当前周期窗口内的真实花费 `spent_usd`，再按 `max_tokens`（缺省 2048）预估候选最大成本；`spent_usd + 预估最大成本 > budget_usd` 的候选被剔除，全部不满足返回 `402 budget_exhausted`（无可用模型等可用性问题仍优先返回 `503 model_unavailable`）。
- **成本口径**：只统计成功且非估算的请求（`estimated` 行成本为 0）；失败请求的潜在花费只进入观察表，不参与预算累计，详见「成本口径：预算只统计成功请求」。
- **事后观测**：若单次实际成本超过生效的 `budget_usd`，请求仍成功返回，并在 trace 的 `budget_exceeded` 标记；`GET /v1/admin/traces` 返回的 `payload` 中同时包含 `budget_period` 供核对。
- **常见错误**：`budget_period` 传非法值（如 `"year"`）返回 `400 invalid_request`；窗口内预算不足返回 `402 budget_exhausted`；绑定配置的 `budget_period` 非法会导致配置加载失败（热更新保留旧配置，首次加载拒绝启动）。

### 结构化输出与 Prompt 注入防护

- 按 Provider 能力降级 `response_format`：`json_schema` 原样透传；`json_object` 追加 JSON 提示词并注入完整 schema；`none` 由适配器用提示约束兜底。
- 本地 validator 是唯一校验权威：先严格解析，失败后尝试提取平衡的 `{...}` / `[...]` 块自动修复；校验通过后非流式响应 `content`（含 `buffer_until_valid` 缓冲模式下发内容）均回写为重新序列化的规范 JSON；仍失败则重试 / fallback。
- 流式默认事后校验；请求设置 `buffer_until_valid: true` 时，改用非流式上游调用，校验/修复通过后才一次性下发 SSE。
- 上游对 `response_format` 返回 400 时，去掉该参数并补充 JSON 提示词重试一次；该降级**不消耗重试 attempt**，且每个候选最多降级一次（非流式/流式一致）。
- schema 校验器按 LRU 缓存（上限 256），防止恶意唯一 schema 撑爆内存。
- 消息中命中角色伪装、指令覆盖等启发式规则时返回 `400 prompt_injection_detected`；该机制是启发式防护，不是绝对安全边界。

### 计费与追踪

成功请求按实际 usage 与分价写入 `usage_metrics`，并同步累计 `daily_aggregates`；`billing_id` 由服务端按请求生成、不含 attempt 序号，因此同一请求内部的重试/重复记账不会重复计费。客户端重试是一次新请求，会生成新的 `billing_id`，成功时仍会正常计费。trace 记录请求快照、状态、provider/model、耗时、TTFT、尝试次数与成本；流式记录 TTFT 与半程状态。

失败请求的最终 provider/model 会同时写入 `traces`、`error_log`（含 model 列）与 `daily_aggregates.errors`。这里的“失败”指**进入候选链后的终态失败**（上游错误 / 部分输出后失败）；限流、参数校验等请求前置拒绝不会写入这三处，客户端取消也不计入。

#### 请求内阶段 span（轻量）

为定位单请求内部耗时，网关在请求内采集轻量阶段 span，随请求终态一次性写入 `traces.payload.runtime.spans`（仍复用现有 `traces` 表与单行终态模型：不新增表、不修改表结构、不逐阶段写库）：

- 字段：`span_id`、`parent_span_id`、`name`、`start_ms`（相对请求入口起点）、`duration_ms`、`status`（`ok` / `error` / `cancelled`）、`attributes`（仅 `provider` / `model` / `attempt` / `backoff_ms` / `valid` / `error_code` 等标量元数据）。
- 覆盖阶段：`auth`（鉴权 + Key 绑定）、`rate_limit`、`prompt_injection`、`template_render`、`budget_query`、`route`、`rate_limit_model`、`upstream_attempt`（每次上游尝试，含 `rf_degraded` / `stream`）、`retry_backoff`（退避等待及 `backoff_ms`）、`structured_validation`（非流式逐次校验 / 流式收尾校验；成功时记录 `valid` 与 `repaired`）、`persist_usage`。
- **观测旁路**：span 采集/快照异常不影响主请求；不参与计费、错误率统计、路由/重试/熔断/预算决策；不记录 prompt/response 原文、请求头、API Key 或异常 message（失败时只记录 `error_code`）。
- 与现有 trace 一致，span 只在请求终态 trace 落库时一并写入；未生成 trace 的前置拒绝（如鉴权/限流直接失败）不会产生 span 记录。
- 查看方式：`GET /v1/admin/traces` 返回的 `payload.spans` 或 `python -m cli.gateway_cli traces` 输出；单条示例：

```json
{
  "span_id": "s5",
  "parent_span_id": null,
  "name": "upstream_attempt",
  "start_ms": 12.4,
  "duration_ms": 321.8,
  "status": "ok",
  "attributes": {
    "provider": "deepseek",
    "model": "deepseek-chat",
    "attempt": 1,
    "rf_degraded": false,
    "stream": false
  }
}
```

##### 查看 `payload.spans`

`spans` 存在 `traces.payload` 这个 JSON 字符串里：`payload` 顶层是 runtime 字段（`status`、`provider`、`model`、`budget_period`、`latency_ms` 等），`spans` 是其中的数组（旧 trace 或无 span 时可能没有该键，应按空列表处理）。三种查看方式：

1. **管理 HTTP 端点**（需 Bearer 鉴权；返回的 `items[].payload` 仍是 JSON 字符串）：

Windows（PowerShell）：

```powershell
curl.exe -sS "http://127.0.0.1:8000/v1/admin/traces?limit=5" `
  -H "Authorization: Bearer sk-gateway-dev"
```

Linux / macOS / Git Bash：

```bash
curl -sS "http://localhost:8000/v1/admin/traces?limit=5" \
  -H "Authorization: Bearer sk-gateway-dev"
```

2. **运维 CLI**（直接读 SQLite，输出 JSON 行，`payload` 同样是字符串）：

Windows（PowerShell）：

```powershell
.\.venv\Scripts\python.exe -m cli.gateway_cli traces --limit 5
```

Linux / macOS / Git Bash：

```bash
.venv/bin/python -m cli.gateway_cli traces --limit 5
```

3. **直接查 SQLite**（`data/metrics.db` 的 `traces` 表，`payload` 列为 JSON 文本）。

> 解析要点：HTTP / CLI 返回的 `payload` 是**字符串**，需要先 `json.loads(item["payload"])` 得到 runtime 字典，再取 `payload.get("spans", [])`；单条 span 中的 `start_ms` 相对请求入口起点（不是 Unix 时间戳），`parent_span_id` 指向父 span（例如 `structured_validation` 嵌套在对应的 `upstream_attempt` 下），`status` 取 `ok` / `error` / `cancelled`，`attributes` 仅含标量元数据。相邻 span 之间可能存在未覆盖的微小间隙（如响应序列化），`start_ms` / `duration_ms` 数值随请求不同。

##### 解析示例：打印阶段时间线

下面的脚本读取 `data/metrics.db` 最近 5 条 trace，解析 `payload.spans` 并按 `start_ms` 打印阶段时间线（无 span 的旧 trace 会显示 `spans=0`；先发起一次成功的对话请求即可产生带 span 的记录）：

Windows（PowerShell）：

```powershell
@'
import json, sqlite3

conn = sqlite3.connect("data/metrics.db")
rows = conn.execute(
    "SELECT trace_id, status, payload FROM traces ORDER BY created_at DESC LIMIT 5"
).fetchall()
conn.close()

for trace_id, status, raw in rows:
    payload = json.loads(raw) if isinstance(raw, str) and raw else {}
    spans = payload.get("spans") or []
    print(f"trace={trace_id} status={payload.get('status', status)} spans={len(spans)}")
    for sp in sorted(spans, key=lambda s: s.get("start_ms", 0.0)):
        attrs = " ".join(f"{k}={v}" for k, v in (sp.get("attributes") or {}).items())
        parent = f" parent={sp['parent_span_id']}" if sp.get("parent_span_id") else ""
        line = (
            f"  [{sp.get('start_ms', 0.0):8.1f}ms +{sp.get('duration_ms', 0.0):7.1f}ms] "
            f"{sp.get('name', '-'):<22} {sp.get('status', '-'):<9} {attrs}{parent}"
        )
        print(line.rstrip())
'@ | .\.venv\Scripts\python.exe -
```

Linux / macOS / Git Bash：

```bash
.venv/bin/python - <<'PY'
import json, sqlite3

conn = sqlite3.connect("data/metrics.db")
rows = conn.execute(
    "SELECT trace_id, status, payload FROM traces ORDER BY created_at DESC LIMIT 5"
).fetchall()
conn.close()

for trace_id, status, raw in rows:
    payload = json.loads(raw) if isinstance(raw, str) and raw else {}
    spans = payload.get("spans") or []
    print(f"trace={trace_id} status={payload.get('status', status)} spans={len(spans)}")
    for sp in sorted(spans, key=lambda s: s.get("start_ms", 0.0)):
        attrs = " ".join(f"{k}={v}" for k, v in (sp.get("attributes") or {}).items())
        parent = f" parent={sp['parent_span_id']}" if sp.get("parent_span_id") else ""
        line = (
            f"  [{sp.get('start_ms', 0.0):8.1f}ms +{sp.get('duration_ms', 0.0):7.1f}ms] "
            f"{sp.get('name', '-'):<22} {sp.get('status', '-'):<9} {attrs}{parent}"
        )
        print(line.rstrip())
PY
```

输出示例（数值与阶段集合随请求不同）：

```text
trace=spans-demo status=success spans=6
  [     0.1ms +    0.1ms] auth                   ok
  [     0.2ms +    0.1ms] rate_limit             ok        allowed=True
  [     0.4ms +    0.1ms] prompt_injection       ok
  [     0.6ms +    0.1ms] route                  ok        candidate_count=1
  [     0.8ms +  312.4ms] upstream_attempt       ok        provider=deepseek model=deepseek-chat attempt=1 rf_degraded=False stream=False
  [   314.0ms +    0.8ms] persist_usage          ok        stream=False estimated=False
```

若数据来自 HTTP 接口或 CLI，解析方式相同，只是入口先解一层字符串：

```python
import json

# data 为 GET /v1/admin/traces 的响应 JSON（或逐行 json.loads 的 CLI 输出）
item = data["items"][0]
payload = json.loads(item["payload"]) if isinstance(item["payload"], str) else item["payload"]
spans = payload.get("spans", [])
for sp in sorted(spans, key=lambda s: s["start_ms"]):
    print(sp["name"], sp["start_ms"], sp["duration_ms"], sp["status"], sp["attributes"])
```

按阶段汇总平均/最慢耗时的解析片段（基于上面的 `spans`）：

```python
from collections import defaultdict

by_name = defaultdict(list)
for sp in spans:
    by_name[sp["name"]].append(sp["duration_ms"])

for name, durations in sorted(by_name.items(), key=lambda kv: -max(kv[1])):
    print(f"{name:<22} count={len(durations)} max={max(durations):.1f}ms avg={sum(durations)/len(durations):.1f}ms")
```

## 错误码

| HTTP | `code` | 场景 |
|---|---|---|
| 400 | `invalid_request` | 请求体校验失败、采样参数非法 |
| 400 | `prompt_missing_vars` | 模板变量缺失 |
| 400 | `prompt_injection_detected` | 命中注入启发式规则 |
| 401 | `invalid_auth` | 网关 Key 不在准入名单 |
| 402 | `budget_exhausted` | 预算不足，无候选可承接 |
| 404 | `not_found` | 模板不存在 |
| 429 | `rate_limit_exceeded` | 网关任一层限流触发 |
| 429 | `upstream_error` | 上游限流（429）且重试/降级均失败；保留上游 `retry_after` |
| 502 | `upstream_error` | 上游 5xx（500/502/503/504）或 401/403，且重试/降级均失败（统一映射 502） |
| 502 | `structured_output_failed` | 上游 200 但结构校验失败 |
| 503 | `model_unavailable` | 无可用候选（Key/熔断/显式模型不可用） |
| 504 | `upstream_timeout` | 上游超时（连接/读取超时，非上游返回的 504 状态码） |
| 500 | `internal_error` | 未预期异常 |

> **上游错误状态映射**：上游 5xx（500/502/503/504）与 401/403 对外统一为 `502 upstream_error`（message 保留原始上游状态与摘要；鉴权失败不泄漏上游细节）；上游 429 保留 `429` 与 `retry_after`（`code=upstream_error`，与网关自身限流的 `rate_limit_exceeded` 按 `code` 区分）；上游 400/404/408/422/425 保留原状态码且 `code=upstream_error`。

## 可观测性与健康检查

网关提供三个运维端点，均**无需鉴权、低成本**（`/metrics` 不进入 OpenAPI schema）：

| 端点 | 语义 | 返回 |
|---|---|---|
| `GET /healthz` | **存活**探针：只证明进程在运行，不访问任何依赖 | `200` + `config_version` / `providers` |
| `GET /readyz` | **就绪**探针：校验配置已加载、SQLite 可读写、连接池已初始化 | `200` / `503` + 逐项 `checks` |
| `GET /metrics` | Prometheus 文本格式指标 | `text/plain; version=0.0.4` |

两者分工：容器 `HEALTHCHECK` 用 `/healthz`（避免 SQLite 抖动误杀容器）；负载均衡 / 外部探针用 `/readyz`。Provider 缺 Key 只在 `providers.missing_key` 中降级提示，**不判定为 503**（属配置问题而非进程故障）。

```bash
curl -sS http://localhost:8000/readyz
# {"status":"ok","checks":{"config":{"ok":true,"version":1},"storage":{"ok":true},
#  "http_pool":{"ok":true},"providers":{"ok":false,"missing_key":["openai"]}}}

curl -sS http://localhost:8000/metrics
```

暴露的指标：

| 指标 | 类型 | 含义 |
|---|---|---|
| `llm_gateway_requests_total{endpoint,status}` | counter | 请求量；`status` 为 `success` 或错误码（如 `rate_limit_exceeded`） |
| `llm_gateway_request_duration_seconds_sum/_count{endpoint}` | summary | 处理耗时；流式请求记录「直到响应开始」的耗时（保留原有指标不变） |
| `llm_gateway_request_latency_seconds_bucket{endpoint,le}` / `_sum` / `_count` | histogram | 处理耗时直方图（独立指标名，避免与既有 summary 同名类型冲突）；供 Prometheus `histogram_quantile` 计算 P95；桶边界：0.005 / 0.01 / 0.025 / 0.05 / 0.1 / 0.25 / 0.5 / 1 / 2.5 / 5 / 10 / `+Inf` 秒 |
| `llm_gateway_rate_limit_rejected_total` | counter | 被限流拒绝的请求数 |
| `llm_gateway_upstream_attempts_total` | counter | 上游调用尝试次数（含重试与降级） |
| `llm_gateway_config_version` | gauge | 当前生效的配置版本号 |
| `llm_gateway_uptime_seconds` | gauge | 进程运行时长 |
| `llm_gateway_build_info{version}` | gauge | 构建版本（恒为 1） |

> 指标为**每进程视角**：多 worker 部署时各 worker 独立计数，`/metrics` 每次只命中单个 worker；跨进程的精确历史数据仍以 SQLite（`usage_metrics` / `daily_aggregates`）与 CLI 为准。

**延迟直方图（可选接入 Prometheus/Grafana）**：如需在 Prometheus 侧直接看 P95，可使用新增的 `llm_gateway_request_latency_seconds` histogram，而原有 `llm_gateway_request_duration_seconds` summary 保持原名与类型不变，避免同名指标冲突。示例 PromQL：

```promql
histogram_quantile(
  0.95,
  sum by (le) (rate(llm_gateway_request_latency_seconds_bucket{endpoint="chat/completions"}[5m]))
)
```

> 直方图与其它 `/metrics` 指标一样是**每进程视角**；多 worker 场景由 Prometheus 按 `le` 聚合各 worker 指标。需要跨进程精确 P95/运营结果时，使用 `/v1/admin/outcomes` 或 `cli.gateway_cli outcomes`（基于 SQLite `usage_metrics.latency_ms` 计算）。

### 指标只读查询端点（`/v1/admin`）

与 CLI 查询同一份 SQLite 数据，但可被脚本/看板直接调用。**需要 Bearer 鉴权**，纯只读，查询规模有硬上限，不提供任何写操作。

| 端点 | 说明 | 关键参数 |
|---|---|---|
| `GET /v1/admin/summary` | 累计概览（请求数 / token / 成本 / 平均时延 / 错误数）；支持按 provider/model 分组 | `group_by=provider\|model\|provider_model`、`days`(0~365，0=全量) |
| `GET /v1/admin/traces` | 最近追踪记录（不含 prompt/response 原文） | `limit`(1~200，默认 20)、`status`(success/error/partial_failed/cancelled)、`provider`、`model`、`days`(0~365) |
| `GET /v1/admin/daily` | 按天聚合的用量与成本 | `days`(1~90，默认 7)、`provider`、`model` |
| `GET /v1/admin/outcomes` | 上线运营结果指标：P95/P50/P99 延迟、流式 TTFT P95、fallback 汇总、日调用、成本均值与 provider/model 明细 | `days`(1~365，默认 30)、`provider`、`model` |

**为什么 traces 不做 group-by**：`traces` 是请求明细表，`group-by` 会丢失 `trace_id`/`status` 等行级信息，并与 summary 的聚合职责重复。因此 `traces` 只提供 `provider/model/status/days` 过滤；按 provider/model 的 token、成本、错误率聚合统一走 `summary`，按天的时间序列走 `daily`。

```bash
curl -sS http://localhost:8000/v1/admin/summary -H "Authorization: Bearer sk-gateway-dev"
curl -sS "http://localhost:8000/v1/admin/summary?group_by=provider_model&days=30" -H "Authorization: Bearer sk-gateway-dev"
curl -sS "http://localhost:8000/v1/admin/traces?limit=10&status=error&provider=ok&model=ok&days=7" -H "Authorization: Bearer sk-gateway-dev"
curl -sS "http://localhost:8000/v1/admin/daily?days=7&provider=ok&model=ok" -H "Authorization: Bearer sk-gateway-dev"
curl -sS "http://localhost:8000/v1/admin/outcomes?days=30" -H "Authorization: Bearer sk-gateway-dev"
```

`outcomes` 端点（只读，新增于 `app/storage/metrics_store.py::query_outcomes`，不新增表、不修改既有写入/接口）用于上线运营结果指标：

- `period`：`days`、`requests`（成功用量行数）、`errors`（`error_log` 终态失败数）、`total_requests = requests + errors`、`error_rate`。
- `traffic`：`avg_qps = requests / (days * 86400)`（窗口平均值，仅用于运行期参考；容量压测仍需单独脚本）；`daily_requests` 按网关本地自然日统计 `requests / errors / total_requests / fallback_requests / cost_usd`。
- `fallback`：`fallback_requests`（`usage_metrics.fallback_used=1` 的成功请求数）与 `fallback_rate = fallback_requests / requests`。
- `latency`：`avg_latency_ms`、`p50_latency_ms`、`p95_latency_ms`、`p99_latency_ms`（成功请求样本）；`avg_ttft_ms`、`p95_ttft_ms`（仅 `stream=1` 样本）。分位采用 nearest-rank（第 `ceil(n*p)` 个样本），无样本时 P 分位返回 `null`、均值为 `0.0`。
- `cost`：`total_cost_usd` 与 `avg_cost_per_request_usd = total_cost_usd / requests`（与 `summary` 一致，`estimated` 行成本为 0 但仍计入 `requests`）。
- `breakdown`：按 `provider/model` 合并成功用量与终态错误，含 `requests / errors / total_requests / error_rate / fallback_requests / fallback_rate / avg_latency_ms / cost_usd / avg_cost_per_request_usd`；仅有失败的组也会出现（`requests=0, errors>0`）。
- `days` 允许 1~365（默认 30），`provider` / `model` 可选过滤；非法参数返回 `400 invalid_request`，未鉴权返回 `401`。现有 `summary` / `traces` / `daily` 的返回结构与 CLI 默认输出保持不变。
- 成本基线对比（A% 降本）由 CLI 的 `outcomes --snapshot` / `outcomes --compare` 完成（只读查询、不新增表、不写库），见「CLI 运维 → 用量 / 追踪 / 熔断查询」。

`summary` 不传 `group_by` 时返回扁平 totals 结构（在原字段基础上新增 `days / total_requests / error_rate`）；传 `group_by` 时返回 `{group_by, days, totals, items}`，`items` 含 `requests / total_requests / errors / error_rate / prompt_tokens / completion_tokens / total_tokens / cost_usd / avg_latency_ms / avg_ttft_ms / estimated_requests / estimated_tokens / stream_requests / fallback_requests`。估算行的 `cost_usd` 为 0，核对成本时应结合 `estimated_*` 字段排除估算用量。

口径说明：

- `requests` = 成功计费用量；`errors` = 进入候选链后的终态失败；`total_requests = requests + errors`，`error_rate = errors / total_requests`。
- 只有失败、没有成功用量的组会以 `requests=0, errors>0` 出现在 `items` 中；其 `avg_latency_ms / avg_ttft_ms = 0` 表示“没有成功样本”，不是真实 0ms。
- `totals.errors` 是全局 `error_log` 计数；极少数没有 provider/model 归因的记录只出现在 totals 中，因此可能略大于各分组 `errors` 之和。
- `summary/traces` 的 `days` 是滚动 24h 窗口；`daily` 按自然日聚合，两者口径不同。
- `totals` 与 `items` 由多条 SQL 查询组成，admin 查询是最终一致视图，不保证严格同一快照。
- 历史数据中 provider/model 为空的行不会参与**按 provider/model 的分组/过滤**（未加过滤时仍会出现在 traces 明细中）；归因是后续修复才补齐的，无法从旧数据可靠反推。
- 缺 Key（`config_missing`）会计入 provider 终态错误率；如需把配置问题与 provider 故障分开，需要另加配置错误维度。

超出上限的参数（如 `limit=99999`）会直接返回 `400 invalid_request`，不做静默截断。

### 压测脚本（QPS / 并发 / P95）

`scripts/benchmark.py` 用于产出可复现的压测报告，补齐上线运营结果指标中“支撑 X QPS / P95”的证据。脚本独立运行，不进入网关运行路径、不作为默认 pytest 用例，不新增运行时依赖（仅使用已有 `httpx` / `uvicorn` / `fastapi` / `pyyaml`）。

**推荐：自包含 mock 模式**（无需提前启动网关、不消耗真实 Provider Key/费用）

脚本启动本地 mock 上游 + 临时网关（临时配置/SQLite、1 个 worker、自动调高 `rate_limit` 并提高熔断阈值，压测结束自动清理并恢复环境变量，不读写现有 `data/metrics.db`）：

Windows（PowerShell）：

```powershell
.\.venv\Scripts\python.exe scripts\benchmark.py --mock --concurrency 200 --duration 60 --rate 100 --output benchmark-report-mock.json
```

Linux / macOS / Git Bash：

```bash
.venv/bin/python scripts/benchmark.py --mock --concurrency 200 --duration 60 --rate 100 --output benchmark-report-mock.json
```

> 上例目标为 100 QPS / 200 并发 / 60s；`--rate` 为恒定目标 QPS，省略或为 `0` 时按 `--concurrency` 闭环不限速测最大吞吐。

**外部模式：压测已运行的真实网关**

Windows（PowerShell）：

```powershell
.\.venv\Scripts\python.exe scripts\benchmark.py --url http://127.0.0.1:8000 --api-key sk-gateway-dev --model deepseek-chat --concurrency 200 --duration 60 --rate 100 --gateway-workers 4 --output benchmark-report-dev.json
```

Linux / macOS / Git Bash：

```bash
.venv/bin/python scripts/benchmark.py --url http://127.0.0.1:8000 --api-key sk-gateway-dev --model deepseek-chat --concurrency 200 --duration 60 --rate 100 --gateway-workers 4 --output benchmark-report-dev.json
```

注意：
- 外部模式端到端延迟包含真实上游推理耗时，且会产生真实调用费用；如需测网关自身容量/开销，优先用 mock 模式，或选择低延迟/低成本模型。
- 网关默认 `rate_limit.per_model=10`、`per_endpoint=100` 会先触发 `429`；做容量压测前请调高被测实例的 `rate_limit`（mock 模式已自动调高）。报告中的 `429`、`error_rate` 可用来确认是否撞到限流。
- `--gateway-workers` 仅写入报告环境信息，不会修改网关配置。

**参数说明**

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--url` | `http://127.0.0.1:8000` | 外部模式网关地址 |
| `--api-key` | 外部：`sk-gateway-dev`；mock：内置本地 Key | 网关准入 Key |
| `--model` | mock：`bench-model`；外部：省略=自动选路 | 请求模型 |
| `--concurrency` | 200 | 并发 worker 数 / 最大在途请求数 |
| `--duration` | 60 | 压测持续时间（秒） |
| `--rate` | 0 | 目标恒定 QPS；`0`=闭环不限速、测最大吞吐 |
| `--timeout` | 30 | 单请求超时（秒） |
| `--max-tokens` | 32 | 请求 `max_tokens` |
| `--output` | 无 | JSON 报告输出路径；省略则打印到 stdout |
| `--mock` | 关 | 自包含模式：启动本地 mock 上游 + 网关（临时配置/SQLite） |
| `--mock-upstream-delay-ms` | 0 | mock 模式给上游注入的固定延迟毫秒（模拟慢供应商） |
| `--gateway-workers` | 无 | 外部模式部署 worker 数（仅写入报告元数据） |

**报告结构**（`--output` 写 JSON 并打印摘要；未指定 `--output` 则直接输出 JSON）：

```json
{
  "environment": {
    "generated_at": "2026-12-21T04:25:26+00:00",
    "python": "3.14.x", "platform": "Windows-...", "cpu_count": 16,
    "git_commit": "abc1234", "gateway_mode": "mock",
    "gateway_url": "http://127.0.0.1:62190",
    "gateway_workers": 1, "mock_upstream_delay_ms": 0.0
  },
  "config": {
    "url": "http://127.0.0.1:62190", "model": "bench-model",
    "concurrency": 200, "duration_s": 60.0, "target_rate_qps": 100.0,
    "timeout_s": 30.0, "max_tokens": 32
  },
  "summary": {
    "elapsed_s": 60.01, "total_requests": 6000, "success_requests": 6000,
    "errors": 0, "error_rate": 0.0, "achieved_qps": 99.98, "success_qps": 99.98
  },
  "latency_ms": {"avg": 12.3, "p50": 11.2, "p95": 20.5, "p99": 25.1, "max": 30.2},
  "status_counts": {"200": 6000},
  "errors_by_type": {}
}
```

统计口径：
- `achieved_qps = total_requests / elapsed_s`，`success_qps = success_requests / elapsed_s`；
- `latency_ms` 为成功请求（HTTP 200）的端到端延迟（客户端发出到收到完整响应），`p50/p95/p99` 采用 nearest-rank；无成功样本时为 `null`；
- 非 200 响应与超时/网络异常计入 `errors` 与 `error_rate`，细分在 `status_counts` / `errors_by_type`；`elapsed_s` 为实际压测耗时（含收尾中的在途请求）；
- mock 模式报告不含 API Key，不读写生产/本地 `data/metrics.db`；`--output` 报告用于留存“X QPS / 并发 / P95”的压测证据，运行期真实运营结果仍由 `/v1/admin/outcomes` 或 `cli.gateway_cli outcomes` 提供。

### 一键功能验收脚本（`scripts/verify.py` / `scripts/verify.sh`）

`scripts/verify.py` 用一条命令跑完 7 项功能检查并打印 `[PASS]/[FAIL]/[SKIP]` 与汇总，全部通过时退出码为 `0`（有 FAIL 为 `1`，外部模式网关不可达为 `2`）。不进入网关运行路径，不新增运行时依赖。

检查项：

| 检查项 | 验证内容 |
|---|---|
| `nonstream` | 非流式对话：200、`object=chat.completion`、`content` 非空 |
| `sse` | SSE 流式：收到 `delta.content` chunk 且以 `data: [DONE]` 结束 |
| `json_schema` | 结构化输出：`response_format=json_schema` 响应可 `json.loads` 且含必需字段（mock 用带前后缀的 `jsonprefix` 模型验证修复回写去除了前后缀） |
| `template_version` | 创建 v1/v2 两版模板，按 `template_version=1` 渲染与对话，确认命中 v1 而非最新 v2 |
| `admin_summary` | `/v1/admin/summary` 扁平结构与 `group_by=provider_model` 分组查询 |
| `rate_limit_429` | 连续请求触发 `429 rate_limit_exceeded`（mock 模型桶容量 5，先放行后限流） |
| `retry_fallback` | 故障注入：候选链首模型上游 500，经重试后 fallback 到成功候选（校验上游实际请求序列） |

**推荐：自包含 mock 模式（默认）** —— 无需提前启动网关，不消耗真实 Provider Key/费用。脚本启动本地 mock 上游 + 临时网关（临时配置/SQLite，独立限流/熔断参数，注入 `verify-fail → verify-ok` 任务链），结束时清理并恢复环境变量，不读写现有 `data/metrics.db`。

Windows（PowerShell）：

```powershell
.\.venv\Scripts\python.exe scripts\verify.py --mock
```

Git Bash / Linux / macOS：

```bash
bash scripts/verify.sh --mock          # 自动定位 .venv 解释器并转发参数
.venv/Scripts/python scripts/verify.py --mock   # Windows Git Bash
.venv/bin/python scripts/verify.py --mock       # Linux / macOS
```

预期输出（7 项全部 PASS）：

```text
LLM Gateway 验收（mode=mock, url=http://127.0.0.1:xxxxx）
[PASS] nonstream        model=verify-ok status=200 content='Hello world' (16ms)
[PASS] sse              chunks=3 events=5 以 [DONE] 结束 (7ms)
[PASS] json_schema      model=verify-json content 为合法 JSON，intent='greeting' (4ms)
[PASS] template_version 模板 verify-tpl-xxxxxxxx 保留 v1/v2 历史，chat 指定 template_version=1 命中 v1 渲染结果 (12ms)
[PASS] admin_summary    requests=4 total_requests=4 total_tokens=68 providers=1 grouped_items=2 (3ms)
[PASS] rate_limit_429   model=verify-limited 放行 5 次后第 6 次返回 429 rate_limit_exceeded (18ms)
[PASS] retry_fallback   故障候选重试 2 次后 fallback 成功，响应 model=verify-ok (27ms)
汇总: PASS=7 FAIL=0 SKIP=0（共 7 项）
```

**外部模式：验证已运行的网关**

```powershell
.\.venv\Scripts\python.exe scripts\verify.py --url http://127.0.0.1:8000 --api-key sk-gateway-dev --model deepseek-chat
```

```bash
.venv/Scripts/python scripts/verify.py --url http://127.0.0.1:8000 --api-key sk-gateway-dev --model deepseek-chat
```

- 前 5 项（`nonstream` / `sse` / `json_schema` / `template_version` / `admin_summary`）直接可用；`--model` 省略时由网关自动选路。
- `rate_limit_429` 需额外传 `--rate-limit-model <模型名>`，且该网关已配置足够低的 `rate_limit.per_model`；否则标记 `SKIP`。
- `retry_fallback` 需额外传 `--fault-task-type <任务类型>`，且该网关 `task_routing` 已配置“失败候选 → 成功候选”的有序链；否则标记 `SKIP`。
- 如需确定性覆盖全部 7 项（含 429 与故障注入），请使用默认的 mock 模式。

### 客户端 IP 与反向代理（X-Forwarded-For）

trace 中的 `client_ip` **默认取 TCP 对端地址，不采信 `X-Forwarded-For`**，避免调用方伪造审计来源。相关配置在 `gateway.yaml` 的 `server` 段（或用 `GATEWAY_TRUST_PROXY_HEADERS` / `GATEWAY_TRUSTED_PROXIES` 覆盖）：

```yaml
server:
  trust_proxy_headers: false   # 默认关闭
  trusted_proxies:             # 仅当直连对端命中此列表时才解析 XFF
    - "127.0.0.1"
    - "::1"
```

部署在 nginx / 负载均衡之后时**必须**开启并登记代理地址，否则所有请求的 `client_ip` 都会变成代理自身地址（如 `127.0.0.1`）。开启后从右向左跳过可信代理，取第一个非可信地址作为客户端 IP（左侧条目可被客户端任意伪造，因此不会被采用）；非法地址会被忽略并回落对端地址。

### 成本口径：预算只统计成功请求（观察表）

**预算判定与日报成本只统计成功请求。** 失败请求的上游花费可能已经产生（超时、200 但结构校验失败），但不进入 `usage_metrics`，因此 `query_spent_usd`（含 `budget_period` 周期窗口查询）与 `daily_aggregates` 的成本列会**系统性偏低**。为在不改变计费行为的前提下量化这一偏差，网关额外维护观察表。

| 数据源 | 统计范围 | 是否参与预算 |
|---|---|---|
| `usage_metrics` | 成功请求的实际 usage 与成本（`estimated` 行成本为 0） | 是 |
| `daily_aggregates` | 成功用量的 requests/token/cost + 终态失败计数 errors；失败-only 行 `requests=0` | 否（仅报表） |
| `unbilled_attempt_costs` | 失败但仍可能计费的尝试（估算值） | 否 |

> `stream_attempt_failures` 是流式半程失败观测表（provider/model/attempt/stream_chars），不参与成本/预算；它只做半程观测，终态失败仍由 `error_log` 记录。

观察表规则：

- `reason` 取失败的错误码。`upstream_timeout`、`structured_output_failed`、`upstream_error`（4xx 与 429 除外）会记录；400/401/403/404/422/429、缺少 Key、路由阶段即被拒的 `model_unavailable` / `budget_exhausted` / `rate_limit_exceeded` 不记录。
- 成本口径为 `prompt_tokens/1e6 × prompt单价`，completion 记为 0，`estimated` 恒为 1；该值是**下界估算**，不用于对账。
- 主键为 `billing_id:provider:model`（不含 attempt 序号），同候选重试只记一条；一次请求在多个候选上先后失败会产生多行。
- 保留期见 `storage.unbilled_retention_days`（env `GATEWAY_UNBILLED_RETENTION_DAYS`），默认 30 天，`<=0` 表示不清理；启动时清理一次，之后每 6 小时一次，只清理 `unbilled_attempt_costs` 与 `stream_attempt_failures`，不触碰 `usage_metrics` / `traces` / `error_log`。

表在启动时随 `executescript` 自动创建（老库无需迁移）。查询示例：

```powershell
@'
import asyncio, json
from app.storage.metrics_store import MetricsStore

async def main():
    s = MetricsStore("data/metrics.db")
    await s.initialize()
    print(json.dumps(await s.summarize_unbilled_attempt_costs(days=7), ensure_ascii=False, indent=2))
    await s.close()

asyncio.run(main())
'@ | .\.venv\Scripts\python.exe -
```

**确认采集在工作**：`error_log` 中 `upstream_timeout`、`structured_output_failed`、5xx 的 `upstream_error` 有量时，观察表也应有数据；4xx/429、缺少 Key 不会写入观察表。若上述失败有量但观察表为 0 行，说明采集未生效。交叉验证（列名是 `error_code`，不是 `code`）：

```sql
SELECT error_code, COUNT(*) FROM error_log GROUP BY error_code ORDER BY 2 DESC;
```

主动制造一条样本（端到端验证链路，验证完务必改回）：

1. 把 `http_pool.read_timeout` 临时改为 `0.001`（热生效，无需重启）；
2. 发请求，并用 `project` 字段打标记：

```powershell
curl.exe -sS -X POST http://127.0.0.1:8000/v1/chat/completions `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  -d '{\"model\":\"deepseek-chat\",\"project\":\"synthetic\",\"messages\":[{\"role\":\"user\",\"content\":\"hi\"}]}'
```

3. 期望响应 `upstream_timeout`，且观察表新增一行 `project_id='synthetic'`；
4. **把 `read_timeout` 改回 `60.0`**。

合成数据统一用 `project_id='synthetic'` 标记，统计时排除。

或直接 SQL（漏算率 = 漏算成本 / (已记成本 + 漏算成本)，排除合成样本与超出保留期的数据）：

```sql
-- 漏算率 = 漏算成本 / (已记成本 + 漏算成本)；排除合成样本与超出保留期的数据
SELECT
  (SELECT COALESCE(SUM(cost_usd),0) FROM usage_metrics
     WHERE created_at >= CAST(strftime('%s','now') AS INTEGER) - 14*86400)      AS billed,
  (SELECT COALESCE(SUM(cost_usd),0) FROM unbilled_attempt_costs
     WHERE created_at >= CAST(strftime('%s','now') AS INTEGER) - 14*86400
       AND COALESCE(project_id,'') <> 'synthetic')                             AS unbilled,
  (SELECT COUNT(*) FROM unbilled_attempt_costs
     WHERE created_at >= CAST(strftime('%s','now') AS INTEGER) - 14*86400
       AND COALESCE(project_id,'') <> 'synthetic')                             AS attempts;
```

> 统计窗口不要超过 `unbilled_retention_days`，否则老数据已被清理，比值会失真。判读建议：观察值是**下界**，实际漏算通常为 2~4 倍；校正后漏算率 < 1% 可忽略，1%~5% 视 `budget_usd` 是否对外承诺决定，> 5% 建议把失败成本纳入预算（届时需先让结构化校验失败携带真实 usage，而非估算）。

## CLI 运维

### 用量 / 追踪 / 熔断查询

**Windows（PowerShell）：**

```powershell
.\.venv\Scripts\python.exe -m cli.gateway_cli summary
.\.venv\Scripts\python.exe -m cli.gateway_cli summary --group-by provider_model --days 30
.\.venv\Scripts\python.exe -m cli.gateway_cli daily --days 7 --provider ok --model ok
.\.venv\Scripts\python.exe -m cli.gateway_cli traces --status error --provider ok --model ok --days 7
.\.venv\Scripts\python.exe -m cli.gateway_cli outcomes --days 30
.\.venv\Scripts\python.exe -m cli.gateway_cli outcomes --days 30 --json
.\.venv\Scripts\python.exe -m cli.gateway_cli circuit
```

**Linux / macOS（Bash）：**

```bash
.venv/bin/python -m cli.gateway_cli summary
.venv/bin/python -m cli.gateway_cli summary --group-by provider_model --days 30
.venv/bin/python -m cli.gateway_cli daily --days 7 --provider ok --model ok
.venv/bin/python -m cli.gateway_cli traces --status error --provider ok --model ok --days 7
.venv/bin/python -m cli.gateway_cli outcomes --days 30
.venv/bin/python -m cli.gateway_cli outcomes --days 30 --json
.venv/bin/python -m cli.gateway_cli circuit
```

CLI 还支持 `--db` 指定 SQLite 路径（默认 `data/metrics.db`）；`summary` 支持 `--group-by provider|model|provider_model` 与 `--days`，`traces` 支持 `--limit`、`--status`、`--provider`、`--model`、`--days`，`daily` 支持 `--days`、`--provider`、`--model`，`outcomes` 支持 `--days`(1~365，默认 30)、`--provider`、`--model`、`--json`，以及互斥的 `--snapshot PATH` / `--compare PATH`（基线快照与成本对比）。

#### 成本基线对比（`outcomes --snapshot` / `--compare`）

用于留存“模型调用成本下降 A%”的可复核证据。全程只读现有 SQLite，不新增表、不改变计费/预算/路由/错误口径；快照文件仅含聚合指标与查询元数据（`generated_at/days/provider/model/outcomes`），**不含 prompt/response 原文、请求头或 API Key**。

**步骤 1：基线时保存快照**

Windows（PowerShell）：

```powershell
.\.venv\Scripts\python.exe -m cli.gateway_cli outcomes --days 30 --snapshot baseline.json
```

Linux / macOS / Git Bash：

```bash
.venv/bin/python -m cli.gateway_cli outcomes --days 30 --snapshot baseline.json
```

**步骤 2：上线/优化后对比**

Windows（PowerShell）：

```powershell
.\.venv\Scripts\python.exe -m cli.gateway_cli outcomes --days 30 --compare baseline.json
.\.venv\Scripts\python.exe -m cli.gateway_cli outcomes --days 30 --compare baseline.json --json
```

Linux / macOS / Git Bash：

```bash
.venv/bin/python -m cli.gateway_cli outcomes --days 30 --compare baseline.json
.venv/bin/python -m cli.gateway_cli outcomes --days 30 --compare baseline.json --json
```

- `--snapshot` 与 `--compare` 互斥；`--snapshot` 保存当前窗口结果并照常输出 `outcomes` 报表（`--json` 时确认信息写到 stderr）；`--compare` 输出基线/当前/差异/降本百分比。
- **A% 降本公式**：
  `cost_reduction_pct = (baseline.avg_cost_per_request_usd - current.avg_cost_per_request_usd) / baseline.avg_cost_per_request_usd * 100`
  正数表示降本、负数表示成本上升；基线单请求成本为 `0`/缺失或当前缺失时返回 `null`。采用“单请求平均成本”而非总成本，避免调用量变化干扰；仍需结合 `requests`、`delta` 与 `breakdown` 确认流量结构是否变化。
- **对比 JSON 结构**：`baseline` / `current`（两期指标摘要）、`delta`（`current - baseline`）、`cost_reduction_pct`（A%）、`latency_reduction_pct`（按 P95 计算）、`breakdown`（按 `provider/model` 的请求数、成本、单请求成本与降本百分比）。

```json
{
  "baseline": {
    "path": "baseline.json", "generated_at": "2026-11-21T00:00:00+00:00",
    "days": 30, "provider": null, "model": null,
    "requests": 1000, "avg_cost_per_request_usd": 0.012,
    "total_cost_usd": 12.0, "p95_latency_ms": 800.0
  },
  "current": {
    "days": 30, "provider": null, "model": null,
    "requests": 1200, "avg_cost_per_request_usd": 0.008,
    "total_cost_usd": 9.6, "p95_latency_ms": 700.0
  },
  "delta": {
    "requests": 200, "avg_cost_per_request_usd": -0.004,
    "p95_latency_ms": -100.0
  },
  "cost_reduction_pct": 33.33,
  "latency_reduction_pct": 12.5,
  "breakdown": [
    {
      "provider": "deepseek", "model": "deepseek-chat",
      "baseline_requests": 1000, "current_requests": 1200,
      "baseline_cost_usd": 12.0, "current_cost_usd": 9.6,
      "delta_cost_usd": -2.4,
      "baseline_avg_cost_per_request_usd": 0.012,
      "current_avg_cost_per_request_usd": 0.008,
      "cost_reduction_pct": 33.33
    }
  ]
}
```

快照文件结构为 `{"schema_version": 1, "generated_at": "...", "days": 30, "provider": null, "model": null, "outcomes": { ...完整 query_outcomes 结果... }}`；`--compare` 同时兼容直接保存的 `query_outcomes` 原始 JSON。基线加载失败或格式非法时输出 `error: ...` 到 stderr，不产生任何数据库写入。

### 模板管理（CLI）

模板管理也可全部走 CLI（与「调用示例 → 模板管理 HTTP 端点」操作同一 SQLite 存储，无需启动网关服务、无需鉴权头，适合脚本化/离线运维）。子命令 `list / get / upsert / delete`，行为与 HTTP 端点一致：upsert 自增 version 保留历史，`--version` 缺省取最新或删除全部。

**Windows（PowerShell）：**

```powershell
# 列出所有模板（每个 template_id 的最新版本）
.\.venv\Scripts\python.exe -m cli.gateway_cli templates list

# 查询模板（--version 缺省取最新版本）
.\.venv\Scripts\python.exe -m cli.gateway_cli templates get tpl-greet
.\.venv\Scripts\python.exe -m cli.gateway_cli templates get tpl-greet --version 1

# 新增版本（自增 version、保留历史）
.\.venv\Scripts\python.exe -m cli.gateway_cli templates upsert --id tpl-greet --name greet --content "你是{{role}}助手"

# 删除（--version 删除指定版本；缺省删除全部版本）
.\.venv\Scripts\python.exe -m cli.gateway_cli templates delete tpl-greet --version 1
.\.venv\Scripts\python.exe -m cli.gateway_cli templates delete tpl-greet
```

**Linux / macOS（Bash）：**

```bash
.venv/bin/python -m cli.gateway_cli templates list
.venv/bin/python -m cli.gateway_cli templates get tpl-greet --version 1
.venv/bin/python -m cli.gateway_cli templates upsert --id tpl-greet --name greet --content "你是{{role}}助手"
.venv/bin/python -m cli.gateway_cli templates delete tpl-greet
```

对应 HTTP 端点见「模板管理 HTTP 端点」。

## 测试

`tests/` 内的测试均为 **E2E（全 mock）+ 单测**：通过 `conftest.py` 启动一个模拟的 LLM 上游服务（`tests/mock_upstream.py`），并为每个用例创建指向该 mock 的网关实例。**无需真实 Provider API Key，不访问外部网络。**

> 注意：请务必使用虚拟环境中的解释器（Windows 为 `.\.venv\Scripts\python.exe`，Linux/macOS 为 `.venv/bin/python`），不要用系统 `python`（系统解释器未安装 pytest，会报 `No module named pytest`）。

运行全部测试：

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

```bash
.venv/bin/python -m pytest tests -v
```

只运行某个文件 / 某个用例：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_api.py -v
.\.venv\Scripts\python.exe -m pytest tests/test_rate_limiter.py::test_token_bucket_capacity -v
```

```bash
.venv/bin/python -m pytest tests/test_api.py -v
.venv/bin/python -m pytest tests/test_rate_limiter.py::test_token_bucket_capacity -v
```

带覆盖率：

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v --cov=app --cov-report=term
```

```bash
.venv/bin/python -m pytest tests -v --cov=app --cov-report=term
```

### CI 与容器化测试

- **GitHub Actions**：仓库根 `.github/workflows/llm-gateway-tests.yml` 在 push/PR 命中 `ch1/llm-gateway/**` 时运行完整 `pytest tests`，并上传 JUnit 报告。workflow 使用 `permissions: contents: read` 与 `concurrency` 取消过期运行。
- **docker-compose**：`docker compose --profile test run --rm tests` 使用 `docker/Dockerfile.test` 在容器内跑同一套测试；`profiles: ["test"]` 保证 `docker compose up` 不会误跑测试。
- **分支保护**：`main` 已配置 required check `pytest`（UI 显示为 `llm-gateway-tests / pytest`），当前 `enforcement=non_admins`。当前规则主要约束 PR 合并，**没有启用 Require a pull request**，因此直接 push 仍取决于写权限；`non_admins` 表示管理员可 bypass 该检查。若要求 main 必须始终绿色，需把 enforcement 收紧到 everyone，并按需启用 Require a pull request（或使用 ruleset 限制直接推送）。
- **边界**：push 的 path filter 关注 `ch1/llm-gateway/**` 和 workflow 自身；PR 只关注 `ch1/llm-gateway/**`。修改其它章节不会触发该 workflow。如果要求“每次 push 必跑”，删除 `push.paths`。
- **验证结果**：GitHub Actions run 已通过；compose 容器内完整测试 **314 passed**。

## 常见问题

### 上游请求全部返回 502

若所有发往 mock 上游的用例（`test_chat_completion_nonstream` 等）都报 `Upstream error 502`，通常是 **Windows 系统代理**在作祟：httpx 默认 `trust_env=True` 会把对本地 `127.0.0.1` 端口的上游请求转发给系统代理，代理返回 502。

修复方式：网关上行的 HTTP 客户端禁用系统代理（`SharedHttpClientPool` 中已处理，见 `app/core/http_client_pool.py`）：

```python
httpx.AsyncClient(timeout=timeout, limits=limits, trust_env=False)
```

### `{"detail":"There was an error parsing the body"}`

该 400 由 FastAPI 解析 body 阶段抛出，说明服务端收到的**不是合法 UTF-8 JSON**，与鉴权、schema 无关（因此不会返回 `invalid_auth` / `invalid_request`）。最常见原因：在中文 Windows 的 Git Bash / PowerShell 里用 `curl -d '...中文...'`，命令行参数被按 ANSI 代码页（GBK/CP936）传给 curl，body 变成非法 UTF-8。

规避方式（任选其一）：

1. body 走 stdin：`curl ... --data-binary @- <<'JSON' ... JSON`（推荐，见上方示例）；
2. 先把 JSON 写成**无 BOM 的 UTF-8** 文件，再 `--data-binary @req.json`（PS 5.1 的 `-Encoding UTF8` 会带 BOM，推荐用 .NET `WriteAllText`）；
3. 控制台切 UTF-8 代码页（`chcp.com 65001`），或示例内容改用 ASCII。

### 401 invalid_auth

请求头中的网关 Key 不在 `GATEWAY_API_KEYS` / `gateway.yaml::api_keys` 名单内。确认 Key 与运行中的配置一致；修改环境变量后需重启服务。

> 文档绑定示例中的 `sk-team-week-xxx` / `sk-team-month-xxx` 等是占位 Key，直接调用会返回 `401 invalid_auth`。本地验证请改用 `.env.example` 默认准入的 `sk-gateway-test`，并在 `config/gateway.yaml` 的 `api_keys` 中配置对应绑定；若设置了 `GATEWAY_API_KEYS`，新增的绑定 Key 也必须出现在该环境变量列表中（环境变量优先于 YAML 的准入名单）。

### 流式结构化输出校验失败能自动修复吗？

不能。流式 delta 已逐块发给客户端，网关只能在 `[DONE]` 前追加 `validation` 事件；需要在非流式路径使用自动修复，或在业务侧丢弃/重试。

## 设计说明：协议选型（Chat Completions vs Responses API）

本项目上游统一走 **OpenAI Chat Completions 协议**（`POST /v1/chat/completions`），而非 OpenAI 的 **Responses API**（`POST /v1/responses`）。原因：

- **多供应商统一**：网关覆盖 OpenAI、DeepSeek、Kimi、Qwen、GLM、Ollama。Chat Completions 是事实上的兼容基线，上述供应商均实现该协议；Responses API 目前仅 OpenAI 官方支持，采用它会破坏「一个适配器通吃全部供应商」的架构对称性（路由/重试/熔断/计费都要分叉）。
- **成熟稳定**：工具调用、结构化输出（`response_format`）、SSE 流式在该协议上均有完善且一致的支持，候选切换时各供应商行为对齐。
- **生态工具链**：主流 SDK 与第三方网关均以 Chat Completions 为兼容目标。

代价是放弃了 Responses API 的服务端状态续接、内置工具（web search / file search / code interpreter）、推理摘要等新特性——这些能力需网关自行编排。若未来需要，可在 openai-compat 适配器内扩展：透传 `tools` / `tool_choice`、在 `StreamEvent` 中增加工具调用事件、为 Provider 标记能力并在路由层过滤，以及用「模型生成 tool_calls → 网关本地执行 → 结果注入下一轮」近似内置工具。如此新增能力只收敛在适配器与路由的少数几个点。

## 验收记录：真实双供应商模型 Fallback

演示环境配置：deepseek 的 `api_base_url` 临时指向不可达地址（用于强制触发重试→fallback），kimi 未配置 `KIMI_API_KEY`，qwen 配置真实 Key。请求未指定 `model`，触发完整候选链。

请求（网关鉴权 key 取环境变量 `GATEWAY_API_KEYS` 的任一值；本地开发按 `.env.example` 默认是 `sk-gateway-dev`，生产请替换为随机串）：

```powershell
# PowerShell
@'
{"messages":[{"role":"user","content":"1+1=?"}],"stream":false}
'@ | curl.exe -s -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@-"
```

```bash
# Git Bash
curl -s -X POST "http://127.0.0.1:8000/v1/chat/completions" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"messages":[{"role":"user","content":"1+1=?"}],"stream":false}
JSON
```

响应（摘录，供应商 Key 不出现于任何输出）：

```json
{
  "id": "chatcmpl-84180ab635874d3e962fcf34",
  "object": "chat.completion",
  "model": "qwen-max",
  "choices": [{"index": 0, "message": {"role": "assistant", "content": "1+1=2"},
               "finish_reason": "stop"}],
  "usage": {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17}
}
```

实际链路与旁证（`cli.gateway_cli` 查询）：

- **deepseek**：上游不可达，按重试策略消耗尝试后失败（`upstream_error`，已记录为 error trace）。
- **kimi**：未配置 Key，被路由阶段按 `has_api_key()` 剔除（不产生非法请求头、不重试、不计熔断失败）。
- **qwen**：200 OK 命中，trace 记录 `provider=qwen / model=qwen-max`，响应 id 为 24 位无连字符格式（`chatcmpl-<24 hex>`）。

```text
$ python -m cli.gateway_cli traces --status error
{ ... "status": "error", "error_code": "upstream_error", ... }   # deepseek 失败链路
$ python -m cli.gateway_cli traces --status success
{ ... "provider": "qwen", "model": "qwen-max", "status": "success", ... }
$ python -m cli.gateway_cli summary
days               0
requests           29
total_requests     45
errors             16
error_rate         0.3556
prompt_tokens      531
completion_tokens  510
total_tokens       1041
total_cost         $0.0011
avg_latency_ms     2710.6
avg_ttft_ms        677.3
providers          2
```

该记录同时验证：候选链评分/重试/熔断过滤、trace 状态列与 payload 一致性、CLI 状态过滤正确。

> **与下一节的关系（验收口径：两种协议 + 两个模型均可用）**：本节中的成功调用 `qwen-max` 走的是 **OpenAI 兼容协议**（`OpenAICompatAdapter`）；紧接着下一节补充 **Anthropic Messages 协议**（`AnthropicAdapter`）的真实调用成功记录 `claude-3-5-sonnet`（可经第三方中转站-非官方直连）。两节合起来直接对应作业验收要求“两种协议 + 两个模型均可用”：
>
> | 协议 | 适配器 | 真实调用模型 | 成功证据 | 记录位置 |
> |---|---|---|---|---|
> | OpenAI Chat Completions（`/v1/chat/completions`） | `OpenAICompatAdapter` | `qwen-max`（`provider=qwen`） | 200 响应 + trace `provider=qwen / status=success` | 本节 |
> | Anthropic Messages（`/v1/messages`） | `AnthropicAdapter` | `claude-3-5-sonnet`（`provider=anthropic`，中转站实际模型 `claude-fable-5-2`） | 非流式 200 + trace `provider=anthropic / status=success` | 下一节 |

## 验收记录：真实 Anthropic（Messages 协议）调用（经第三方中转站）

**背景与限制（如实说明）**：中国大陆无法直连/充值官方 Claude，本节记录使用兼容 **Anthropic Messages API** 的第三方中转站 `https://nextco.work` 完成真实调用。**这不是官方直连**，中转站可能路由到其上游渠道，不代表官方 SLA。中转站已不提供旧模型 `claude-3-5-sonnet-20241022`（调用返回 `404 model_not_found`）；对外模型名保持 `claude-3-5-sonnet`，映射到中转站已验证可用的 `claude-fable-5-2`。中转站 Key 仅存放在本地 `.env` 的 `ANTHROPIC_API_KEY`（已被 `.gitignore` 忽略），不写入配置、文档或任何响应输出。

**配置（`config/gateway.yaml`，热更新生效）**：`api_base_url: https://nextco.work`（适配器自动拼接 `/v1/messages`），`model_aliases.claude-3-5-sonnet: claude-fable-5-2`；`AnthropicAdapter` 使用 `x-api-key` + `anthropic-version: 2023-06-01` 并按标准 Anthropic 结构解析，无需改代码。

**真实调用（非流式，显式 `model: "claude-3-5-sonnet"`）**

Windows（PowerShell）：
```powershell
$body = '{"model":"claude-3-5-sonnet","messages":[{"role":"user","content":"1+1=? Answer with just the number."}],"max_tokens":32,"stream":false}'
[System.IO.File]::WriteAllText("$env:TEMP\req.json", $body, (New-Object System.Text.UTF8Encoding($false)))
curl.exe -sS -X POST "http://127.0.0.1:8000/v1/chat/completions" `
  -H "Authorization: Bearer sk-gateway-dev" `
  -H "Content-Type: application/json" `
  --data-binary "@$env:TEMP\req.json"
```

Git Bash：
```bash
curl -sS -X POST "http://127.0.0.1:8000/v1/chat/completions" \
  -H "Authorization: Bearer sk-gateway-dev" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON'
{"model":"claude-3-5-sonnet","messages":[{"role":"user","content":"1+1=? Answer with just the number."}],"max_tokens":32,"stream":false}
JSON
```

响应（HTTP 200，摘录）：

```json
{"id":"chatcmpl-567f09fb31e44557bf90d74f","object":"chat.completion","created":1797839743,
 "model":"claude-3-5-sonnet",
 "choices":[{"index":0,"message":{"role":"assistant","content":"2"},"finish_reason":"stop","logprobs":null}],
 "usage":{"prompt_tokens":8,"completion_tokens":6,"total_tokens":14,"complete":true,"estimated":false}}
```

**旁证**（`python -m cli.gateway_cli traces --model claude-3-5-sonnet --limit 1`）：

```text
{ ... "model": "claude-3-5-sonnet", "provider": "anthropic", "status": "success",
  "payload": "{... \"provider\": \"anthropic\", \"model\": \"claude-3-5-sonnet\", \"status\": \"success\", \"attempts\": 1, ...}" }
```

该记录验证：Anthropic Messages 协议适配器在真实上游可用，响应为真实计量（`complete=true, estimated=false`）；配合上一节 OpenAI 兼容协议的 `qwen-max` 成功记录，覆盖“两种协议 + 两个模型均可用”的验收口径。

## 目录结构

```text
app/
  api/chat.py           # /v1/chat/completions、/v1/models 管道
  api/templates.py      # /v1/templates 模板管理 HTTP 端点
  api/admin.py          # /v1/admin 指标只读查询端点（summary/traces/daily）
  static/templates.html # /ui/templates 单文件模板管理页
  core/                 # 鉴权/限流/路由/熔断/取消/连接池/渲染/校验/配置/指标
  core/retry_fallback.py # 候选链 + 重试 + 熔断记账统一状态机
  adapters/             # openai-compat / anthropic 适配器 + 注册表
  storage/              # MetricsStore（SQLite WAL + 幂等计费）
  main.py               # FastAPI 入口 + 生命周期 + 配置热更新 + /healthz /readyz /metrics
cli/gateway_cli.py      # 运维查询 CLI
scripts/benchmark.py    # 压测脚本（QPS/并发/P95，手动运行，支持 mock 模式）
scripts/verify.py       # 一键功能验收脚本（7 项检查，支持 mock/外部模式）
scripts/verify.sh       # 验收脚本 Bash 包装（自动定位虚拟环境解释器）
config/gateway.yaml     # 配置（支持热更新）
docker/                 # Dockerfile.gateway（运行时）/ Dockerfile.test（测试）
tests/                  # E2E（全 mock）+ 单测
```

> CI 位于仓库根 `.github/workflows/llm-gateway-tests.yml`（不在本目录内），因为它必须放在 Git 仓库根才能被 GitHub Actions 识别。
