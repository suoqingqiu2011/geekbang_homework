# 08 安全设计

- 项目：Agent Trajectory Visualizer（系统代号 `agent-trajectory`）
- 版本：v1.0
- 生成时间：2026-12-16
- 生成角色：架构师
- 关联决策：TD-08（安全策略）、TD-12（配置方式）、TD-04（JSON 文件存储）、TD-05（统一错误体）、TD-09（部署运维）
- 关联文档：`02-system-architecture.md §6`、`04-api-design.md §7`、`07-deployment-design.md`、`05-frontend-design.md §9`

本系统是运行在本地单机、单用户使用的 Agent 对话轨迹可视化工具，安全设计围绕「本地运行、不上传网络、不暴露凭据、不信任外部输入」展开，控制措施与 `TD-08` 保持一致。

## 1. 安全目标与威胁模型

### 1.1 安全目标

| 编号 | 安全目标 | 说明 |
|------|----------|------|
| SG-01 | 保障数据完整性 | 导入失败不改动现有数据；写入使用进程内锁 + 临时文件 + 原子替换；内置示例数据只读，禁止删除或覆盖 |
| SG-02 | 防注入与 XSS | 所有轨迹内容（`summary`/`preview`/`raw`/`error` 等）以纯文本或格式化 JSON 渲染，禁止执行字符串中的脚本或 HTML |
| SG-03 | 防敏感信息泄漏 | 示例数据、文档、截图、日志、错误响应中不出现真实 API Key、Token、密码；错误响应不返回堆栈与内部路径 |
| SG-04 | 限制资源滥用 | 导入仅接受 JSON 且 ≤5MB；请求体大小在进入解析前受限；本地默认仅监听回环地址 |
| SG-05 | 隔离与最小暴露 | 默认绑定 `127.0.0.1`；CORS 白名单；静态托管仅暴露 `frontend/dist`；容器以非 root 用户运行 |

### 1.2 信任边界与部署定位

- **信任边界**：浏览器（本地前端 SPA） ↔ FastAPI 单体服务（本地回环地址） ↔ 本地 JSON 文件系统。系统无外部系统对接、无第三方 API 调用、无数据库中间件。
- **无登录鉴权是明确设计决策**：本工具定位为本地单用户桌面级软件，不提供账号体系、会话鉴权与多角色权限模型；内置示例会话只读、导入会话可读可删，权限差异通过业务规则（`source = "sample"` 返回 `READONLY_SESSION`）体现。
- **本地绑定是核心前提**：服务默认 `APP_HOST=127.0.0.1`，仅本机回环地址可访问；容器编排默认端口映射 `127.0.0.1:8000:8000`，宿主机侧同样仅本机可达。
- **对外暴露的部署注意事项**：若因演示或共享需要将服务暴露到非回环地址（如修改 `APP_HOST=0.0.0.0` 或将端口映射改为 `8000:8000`），必须先在前置反向代理/网关层增加访问控制（认证、授权、来源 IP 限制、TLS），并收紧 `CORS_ORIGINS` 与实际访问源一致。无鉴权前提下不得直接面向不可信网络开放。

### 1.3 威胁模型

| 威胁 | 攻击面 | 风险等级 | 控制措施 |
|------|--------|----------|----------|
| 恶意超大 JSON（资源耗尽 / 拒绝服务） | `POST /api/v1/sessions/import` 请求体 | 中 | 前端预检 ≤5MB（仅体验优化）；后端强制按 `MAX_IMPORT_BYTES`（默认 5MB）在解析前拦截，超限返回 `PAYLOAD_TOO_LARGE`(413)；不将请求体完整读入后再判断大小 |
| 畸形/非法数据（破坏页面或绕过业务规则） | 导入请求体、数据集字段 | 中 | 后端严格 JSON 解析（`INVALID_JSON` 400）+ 结构/类型/枚举/引用完整性校验（`VALIDATION_ERROR` 422）+ 重复 ID 检查（`DUPLICATE_SESSION_ID` 409）；前端 `validateTrajectory` 做业务层二次校验与容错展示；校验失败不改动现有数据 |
| XSS（`summary`/`preview`/`raw`/`error.message` 含脚本或 HTML） | 轨迹内容渲染、详情面板、复制内容 | 高 | Vue 统一文本插值 `{{ }}`，禁止 `v-html`/`innerHTML`/`eval`/`new Function`；`raw`/`preview` 以 `JSON.stringify` 格式化文本渲染；禁止引入 Markdown/富文本渲染；内容安全策略收口在组件规范审查中 |
| 路径穿越（利用 `session_id` 构造文件路径） | `DELETE /api/v1/sessions/{session_id}`、任何由 id 推导路径的逻辑 | 高 | `session_id` 仅用于数据集内会话标识匹配，绝不拼入文件路径；导入文件名由服务端生成 UUID（`imported/<uuid>.json`）；文件读写仅限定在 `DATA_DIR/samples` 与 `DATA_DIR/imported` 下 |
| 敏感信息泄漏（示例数据、日志、截图、文档） | `data/samples/dataset.json`、导入数据、日志、README/DESIGN、截图/录屏 | 高 | 示例数据全部虚构，凭据仅用占位符（`sk-****`、`Bearer <REDACTED>`）；日志不输出请求体/原始轨迹/Token；交付前执行敏感信息检索（仅允许占位符）；截图基于最终构建且页面无真实凭据 |
| CORS 滥用（任意站点读取本地 API） | 浏览器跨源请求 `/api/v1/*` | 中 | CORS 白名单由 `CORS_ORIGINS` 控制，默认仅 `http://127.0.0.1:5173`、`http://localhost:5173`；生产同源不需 CORS；不使用 `*` 与 credentials 组合 |
| 依赖漏洞（第三方包已知漏洞 / 供应链投毒） | 后端 pip 依赖、前端 npm 依赖、镜像基础镜像 | 中 | 依赖版本区间 + 锁定文件（`requirements` 精确锁定 / `package-lock.json`）；禁用运行时 CDN，资源本地内联；新依赖引入需评审；可选执行 `pip-audit`、`npm audit` |
| 错误信息泄漏堆栈（内部路径、异常细节） | 任意 4xx/5xx 错误响应 | 中 | 统一错误体 `{"error":{"code","message","details"}}`；未预期异常统一由兜底处理器转为 `INTERNAL_ERROR`(500)，响应不含堆栈与内部路径；校验类 `details` 仅含 `path` 与 `message` |
| 只读数据被篡改/删除 | `DELETE /sessions/{session_id}`、文件系统访问 | 中 | 内置示例会话删除返回 `READONLY_SESSION`(403)；示例文件随代码只读，进程不提供任何写入示例文件的接口；导入数据写入限定 `data/imported/` |
| 本地配置与凭据泄漏（误提交 `.env`、硬编码密钥） | 源码仓库、镜像构建上下文 | 中 | 无硬编码密钥；`.env` 不入库，提供 `.env.example`；`.dockerignore` 排除 `.env*` 与运行数据；镜像以非 root 用户运行 |

---

## 2. 数据安全与脱敏

### 2.1 数据分类与存储范围

| 数据类别 | 存储位置 | 敏感性 | 处理方式 |
|----------|----------|--------|----------|
| 内置示例数据集 | `deliverables/backend/data/samples/dataset.json`（只读） | 低（全部虚构） | 随代码提交；不含真实凭据；进程不写入 |
| 导入数据集 | `deliverables/backend/data/imported/<uuid>.json`（可写） | 中（用户本地数据） | 仅本地存储、本地处理；运行数据不入库；不发送到第三方 |
| 配置文件 | `deliverables/backend/.env`（本地，不入库） | 低（无密钥，仅运行参数） | 模板为 `.env.example`；禁止写入真实凭据 |
| 运行日志 | stdout/stderr | 低 | 不记录请求体、轨迹原始内容、Token |

### 2.2 示例数据脱敏规则

- 示例数据集中的所有工作区、会话、调用、工具名、模型名、摘要、错误信息均为虚构内容，不对应任何真实业务或真实账号。
- 凡涉及凭据的位置（例如工具调用 `raw` 中的请求头、参数中的 Key），一律使用占位符：
  - API Key：`sk-****`（或 `sk-xxxxxxxx` 形式的虚构占位，不含真实前缀长度特征）；
  - 认证头：`Bearer <REDACTED>`；
  - 其他敏感参数：`<REDACTED>`、`***`。
- 禁止任何真实 API Key、Token、密码、内部地址、个人身份信息进入示例数据、导入数据样例、文档、截图或录屏。
- 示例数据中的 `raw` 字段可以保留完整请求/响应结构以演示详情面板，但内容必须是脱敏后的虚构数据。

### 2.3 导入数据的本地化处理

- 导入数据仅持久化到本机 `data/imported/` 目录，仅在本地浏览器与本机服务之间传输；**不上传任何第三方服务**，运行时不发起外部网络请求。
- 导入数据的读取、合并、校验、删除全部在本地进程内完成。
- 删除导入会话时，后端同步清理对应会话；当某导入文件中的会话已全部被删除时，删除该导入文件（清理空导入文件），避免残留数据。
- 用户可在停止服务后直接清理 `data/imported/*.json` 以彻底移除本地导入数据。

### 2.4 敏感信息检查方法

交付前（WP-008）对示例数据、文档、代码、截图说明执行敏感信息检索：

| 检索目标 | 检索关键词 / 正则 | 允许的例外 |
|----------|-------------------|-----------|
| API Key 形态 | `sk-` | 仅允许 `sk-****` 等明显占位符 |
| 凭据字段 | `api_key`、`apiKey`、`secret`、`password`、`token`（检查其赋值是否为占位符） | 字段名本身可出现在 schema 设计中，但值必须为占位符 |
| 认证头 | `Authorization`、`Bearer` | 仅允许 `Bearer <REDACTED>` |
| 真实域名/内网地址 | 非 `127.0.0.1`/`localhost` 的 URL | 文档中的示例链接需明确为虚构 |
| 截图/录屏 | 人工复核界面与浏览器地址栏 | 无真实凭据、无无关个人信息 |

- 检索命令示例（在仓库根目录执行，结果逐条复核）：

```powershell
# 检索疑似 API Key（排除占位符后应为 0 命中）
git grep -n -I -E "sk-[A-Za-z0-9]{10,}"

# 检索 Authorization / Bearer 使用点，确认值均为 <REDACTED>
git grep -n -I -E "Authorization|Bearer"

# 检索凭据字段赋值，确认均为占位符
git grep -n -I -E "(api_key|apiKey|password|secret)\s*[:=]"
```

- 检查结果记录于交付文档（`deliverables/frontend/docs/DESIGN.md` 或 `check/` 说明），要求真实凭据 0 命中。

---

## 3. 输入校验与导入安全

### 3.1 前端预检与后端强制校验的关系

- 前端预检（文件选择/拖拽时）：仅接受 `.json` 扩展名、文件大小 ≤ `MAX_IMPORT_BYTES`（默认 5MB）；预检失败立即提示，不发起上传请求。前端预检仅用于提升交互体验，**不是安全边界**。
- 后端强制校验：所有导入请求必须独立完成后端边界校验，绝不信任前端预检结果（用户可直接调用 API、绕过前端，或篡改扩展名/大小）。校验在持久化之前完成，失败时现有数据保持不变。

### 3.2 后端边界校验清单

| 顺序 | 校验项 | 失败结果 | 说明 |
|------|--------|----------|------|
| 1 | 请求体大小 ≤ `MAX_IMPORT_BYTES` | `PAYLOAD_TOO_LARGE`(413) | 在读取/解析完整请求体前依据 `Content-Length` 与流式读取上限拦截，避免大体积内容占用内存 |
| 2 | 请求体为合法 JSON 且可解码为 UTF-8 | `INVALID_JSON`(400) | 空请求体、编码错误、语法错误均归入此码；不返回解析器原始报错中的原文片段 |
| 3 | 顶层结构合法：必须为 JSON 对象，包含 `schemaVersion`（固定 `"1.0"`）、`generatedAt`、`workspaces`（≥1）、`sessions`（≥1） | `VALIDATION_ERROR`(422) | 拒绝顶层为数组、字符串、数字、`null` 等非对象结构；拒绝非数组的 `workspaces`/`sessions` |
| 4 | 字段结构与类型：工作区与会话必填字段、枚举值、时间格式、`summary` 长度等 | `VALIDATION_ERROR`(422) | 字段路径使用 `sessions[i].calls[j].field` 形式定位 |
| 5 | 引用完整性：`session.workspaceId` 必须引用存在的 `workspace.id`；`call.parentId` 必须为同会话内合法调用或 `null` | `VALIDATION_ERROR`(422) | 跨文件/跨会话引用不合法同样拒绝 |
| 6 | 重复校验：导入的 `session.id` 与示例或已导入会话重复 | `DUPLICATE_SESSION_ID`(409) | 拒绝重复 ID 覆盖已有会话，保证导入不修改现有数据 |
| 7 | 只读保护：删除接口目标会话属于内置示例（`source = "sample"`） | `READONLY_SESSION`(403) | 删除前先判定来源；不存在返回 `SESSION_NOT_FOUND`(404) |
| 8 | 持久化：原子写入 `data/imported/<uuid>.json` | `STORAGE_ERROR`(500) | 进程内锁串行化；先写临时文件再 `os.replace`，任一步失败回滚并清理临时文件 |

### 3.3 错误明细约束

- `details` 数组每项仅包含 `path` 与 `message` 两个字段；`message` 描述约束（例如「startTime 必须为带时区的 ISO 8601 时间」「summary 长度不得超过 200 字符」），**不回显用户输入的原文内容**（避免将潜在恶意内容带入错误提示或日志）。
- 限制 `details` 条数（如最多保留 50 条），超出时截断并在 `message` 中说明总数；防止超大非法文件触发海量校验错误导致响应体膨胀。
- `error.message` 为人类可读摘要，不包含内部文件路径、Python 异常类名或堆栈。
- 对于 `PARSE` 类错误（`INVALID_JSON`），仅返回「JSON 解析失败」及位置提示（如行列号），不返回原始文本片段。

### 3.4 原子写入与失败回滚

- 导入流程：校验通过 → 生成服务端 UUID 文件名 → 序列化写入同目录临时文件 → 落盘后 `os.replace` 原子替换为目标文件 → 更新内存/接口返回。
- 若写入失败（磁盘满、权限不足、序列化异常等），删除临时文件、不修改任何已有导入文件，返回 `STORAGE_ERROR`(500)。
- 并发：本地单用户但仍使用进程内 `threading.Lock` 串行化导入/删除写操作，避免并发写导致文件损坏或 ID 冲突漏判。
- 删除流程：校验来源与存在性 → 从对应导入文件中移除会话；若文件剩余会话为空则删除该文件；失败同样不破坏其他文件。
- 写入前完成 JSON 序列化（`ensure_ascii=False` 等编码设置统一），避免半成品文件被读取。

### 3.5 文件路径与文件名安全

- 导入持久化文件名完全由服务端生成的 UUID 决定（`<uuid>.json`），**不使用用户提供的文件名、路径或任何输入拼接路径**。
- 请求中 `session_id` 仅作为数据集内的标识字段参与匹配，不得参与路径构造；不通过 `session_id` 直接定位文件。
- 读取/删除操作限定在 `DATA_DIR/samples/` 与 `DATA_DIR/imported/` 两个目录内，不遍历其他目录。

### 3.6 深嵌套与异常结构防护

- 请求体大小硬上限（默认 5MB）是抵御超大 JSON 与内存耗尽的主要控制手段。
- 导入数据结构为固定层级的业务对象（Dataset → Workspace/Session → Round/Call → Error/Token/Timing），校验按字段直接访问，不对任意未知深层结构做递归遍历，从根本上避免深度嵌套导致的递归栈溢出或 CPU 消耗。
- 未知的额外字段不参与业务计算与渲染，仅原样保留或忽略；前端允许附加派生字段（如 `source`），不因未知字段报错。
- 非对象/非数组结构（顶层数组、字符串、数字、`null`；`workspaces`/`sessions`/`calls`/`rounds` 非数组）一律在校验阶段拒绝（`VALIDATION_ERROR` 422）。

---

## 4. Web 安全（CORS / XSS / 路径穿越）

### 4.1 CORS 配置

- 允许源：由环境变量 `CORS_ORIGINS` 配置，逗号分隔，默认仅 `http://127.0.0.1:5173,http://localhost:5173`（本地 Vite 开发源）。
- 配置要求：
  - 使用白名单校验，仅响应来源在白名单中的跨源请求；
  - 不使用通配符 `*`，尤其**不将 `*` 与 `allow_credentials=True` 组合**；
  - 本项目无 Cookie/认证凭据，跨源请求不携带凭据（`allow_credentials=False` 或仅允许明确源且不使用凭据）；
  - 允许方法限定为实际使用的方法（`GET`、`POST`、`DELETE`、`OPTIONS`），允许头限定为 `Content-Type` 等必要头。
- 运行模式差异：开发态前端通过 Vite 代理访问 `/api`，浏览器看到的是同源请求；`CORS_ORIGINS` 白名单用于直连后端的调试场景。生产/演示态与容器形态前后端同源，无需跨域配置，保持白名单不为 `*` 即可。
- 如果修改了前端开发端口，需同步更新 `CORS_ORIGINS`，不得为省事改为 `*`。

### 4.2 XSS 防护

- 渲染原则：所有来自数据集/接口的动态文本（`title`、`agent`、`model`、`name`、`summary`、`error.code`、`error.message`、`preview`、`raw` 序列化结果等）一律使用 Vue 文本插值 `{{ }}` 或 DOM `textContent` 渲染，由框架自动转义。
- 明确禁止：
  - 在模板或脚本中使用 `v-html` 指令；
  - 使用 `innerHTML`、`outerHTML`、`insertAdjacentHTML`；
  - 使用 `eval`、`new Function`、`setTimeout(string)` 等动态代码执行；
  - 使用 `javascript:` 协议链接或未校验的 `href`/`src` 动态绑定。
- 原始内容与预览的展示：
  - `raw` 与 `preview` 通过 `JSON.stringify(value, null, 2)` 转为格式化字符串后作为文本展示（`<pre>` 内文本插值），保留纯文本形态；若 `raw` 本身为字符串，同样作为纯文本展示；
  - 错误信息（`error.message`、`error.detail`）作为文本展示，不解析 HTML；
  - 搜索关键词高亮如未来需要实现，必须基于文本节点拆分与安全 DOM 创建（`createTextNode`/`createElement`），不得采用拼接 HTML 字符串的方式。
- 富文本/Markdown：**当前明确禁止引入 Markdown 解析器或富文本渲染组件**。若未来确有需求，必须先引入成熟的 HTML 消毒库（如 DOMPurify，本地依赖，不使用 CDN）对输出消毒并限制允许标签/属性，再经过安全评审后启用。
- 复制功能：复制的是经过格式化后的纯文本字符串，不涉及 HTML 解析。
- 实践验证：ESLint 规则层面禁止使用 `v-html`/`innerHTML` 的审查（代码评审 + 定向检索），并在单元测试中覆盖含 `<script>`、`<img onerror=...>` 等载荷的字段，断言渲染结果以文本形式显示而非执行。

### 4.3 路径穿越防护

| 风险点 | 控制措施 |
|--------|----------|
| `DELETE /api/v1/sessions/{session_id}` | `session_id` 仅作为内存数据集的匹配键；不用于拼接或解析文件路径；匹配失败返回 `SESSION_NOT_FOUND`(404) |
| 读取数据集文件 | 示例文件路径固定为 `DATA_DIR/samples/dataset.json`；导入目录固定为 `DATA_DIR/imported/`，仅枚举该目录下的 `*.json` 文件 |
| 写入导入文件 | 文件名由服务端 `uuid4` 生成，扩展名固定 `.json`；不采用请求中的文件名、不采用 `session.id` 作为文件名 |
| 静态资源托管 | 仅挂载 `FRONTEND_DIST_DIR` 指向的目录；静态文件路径由框架规范化处理，禁止目录列表；回退到 `index.html` 的路径不得读取 dist 之外的文件 |
| 路径分隔符与 `..` | 任何来自外部的标识均不参与 `os.path.join`/路径拼接；不提供文件下载、文件读取类接口接受路径参数 |

- 验证方式：构造包含 `../`、`..\\`、绝对路径、`%2e%2e%2f` 编码的 `session_id` 进行接口测试，断言返回 404（`SESSION_NOT_FOUND`）或 422，且不会访问/删除 `data/` 之外或任何非目标文件。

### 4.4 其他 Web 安全措施

- **响应头建议**（可在后端中间件或反向代理层统一添加，作为纵深防御）：
  - `X-Content-Type-Options: nosniff`（防止 MIME 嗅探）；
  - `X-Frame-Options: DENY`（或 `frame-ancestors 'none'`，防点击劫持）；
  - `Referrer-Policy: no-referrer`；
  - 生产静态托管场景可添加 `Content-Security-Policy`（至少 `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'`），限制外部资源加载。
- **静态资源最小暴露**：生产模式只托管 `frontend/dist`（构建产物），不暴露源码目录、配置文件、`data/` 目录。`/data/**`、`/.env` 等路径不会通过静态托管访问到（示例数据仅通过 `/api/v1/dataset` 返回）。
- **CSRF 说明**：本系统无登录态、无 Cookie、无浏览器自动携带的认证凭据，服务默认仅监听本机回环地址；浏览器跨站请求无法自动附带任何用于鉴权的凭据，也受 CORS 预检与同源策略限制，因此 CSRF 在本地单用户、无认证的前提下不构成适用威胁。若未来对外暴露并引入会话认证，必须同步引入 CSRF Token / SameSite Cookie 机制并重新评审。
- **文件上传的浏览器侧安全**：前端读取文件使用浏览器 `FileReader`/`File.text()` 在本机完成，转成文本后仅发送至本机后端；不将文件内容写入 `localStorage`/`sessionStorage`（避免持久化残留），导入数据仅由后端持久化到 `data/imported/`。
- **离线运行**：不引用外部 CDN、字体、图标库或分析脚本；所有资源本地打包或内联，既满足离线运行要求，也减少外部脚本注入与供应链风险。

---

## 5. 配置与日志安全

### 5.1 配置安全

- **无硬编码凭据**：代码、配置文件、Dockerfile、docker-compose.yml 中不出现任何 API Key、Token、密码、私钥；本系统运行不需要任何密钥，`.env` 仅承载运行参数。
- **`.env` 不入库**：提供 `deliverables/backend/.env.example` 作为配置模板；`.env` 由 `.gitignore` 忽略；`.dockerignore` 排除 `.env` 与 `.env.*`，避免配置进入镜像。
- **默认安全值**：
  - `APP_HOST=127.0.0.1`：默认仅监听回环地址；容器内使用 `APP_HOST=0.0.0.0` 时由 compose 端口绑定 `127.0.0.1:8000:8000` 保持宿主机侧仅本机可达。
  - `MAX_IMPORT_BYTES=5242880`：默认限制导入大小为 5MB。
  - `CORS_ORIGINS` 默认仅为本地开发源，不允许 `*`。
  - `LOG_LEVEL=INFO`：默认不开启 `DEBUG` 详细日志，避免输出调试上下文。
- **配置读取校验**：`APP_PORT` 必须为 1~65535 整数，`MAX_IMPORT_BYTES` 必须为正整数；非法配置在启动时快速失败或回退默认值，不静默忽略。

### 5.2 日志安全

- 日志输出到 stdout/stderr（本地开发为终端，容器为 `docker logs`/`docker compose logs`）；不额外生成包含业务内容的日志文件。
- 日志级别由 `LOG_LEVEL` 控制，日志内容遵循最小必要原则：
  - **禁止记录**：HTTP 请求体原文、导入文件内容、`raw`/`preview`/`summary` 等轨迹原始内容、`Authorization` 请求头、Cookie、查询字符串中的敏感值、任何 Token/Key；
  - **允许记录**：请求方法、路径（不含敏感查询参数）、状态码、响应耗时、业务事件结果（导入成功/失败、错误码、导入会话数量、删除结果、健康检查结果）。
- 访问日志：Uvicorn access log 仅记录方法、路径、状态码等元信息，不记录请求体；路径参数中的 `session_id` 为普通标识，记录时仅保留标识本身。
- 错误日志：服务端可记录异常类型与必要上下文用于排查，但响应体不返回堆栈；`INTERNAL_ERROR` 统一兜底，响应仅含通用错误码与消息。
- 日志注入防护：不对用户输入做日志格式化插值拼接（使用日志库参数化占位符），避免换行符/控制字符伪造日志行。
- 日志中不输出绝对路径（尤其是用户目录路径），避免泄漏本机目录结构；如需输出数据目录，使用相对配置值或脱敏路径。

### 5.3 错误响应安全

- 所有错误统一为 `{"error":{"code","message","details"}}` 结构（见 `04-api-design.md §7`、`02-system-architecture.md §6`）。
- 错误码固定集合：`INVALID_JSON`(400)、`READONLY_SESSION`(403)、`SESSION_NOT_FOUND`(404)、`NOT_FOUND`(404)、`DUPLICATE_SESSION_ID`(409)、`PAYLOAD_TOO_LARGE`(413)、`VALIDATION_ERROR`(422)、`STORAGE_ERROR`(500)、`INTERNAL_ERROR`(500)。
- `STORAGE_ERROR` 等 5xx 错误的 `message` 使用通用中文描述（如「数据存储访问失败」），不暴露文件系统路径、权限细节或异常堆栈；详细原因仅记录到服务端日志（不含敏感内容）。
- 未知 API 路径返回 `NOT_FOUND`(404)，不返回框架默认 HTML 错误页或路由调试信息。

### 5.4 运行时与容器安全

- 容器内以非 root 用户 `appuser` 运行（`Dockerfile` 中 `USER appuser`）；仅 `/app/data/imported` 等必要目录具备写权限，`/app/app`、`/app/frontend/dist`、`/app/data/samples` 对运行用户保持只读。
- 容器内不安装编译工具链与开发依赖（使用 `requirements.txt` 的精确版本），减少攻击面。
- 镜像基础版本固定为 `node:22-alpine`（仅构建阶段）与 `python:3.12-slim`（运行阶段）；镜像中不包含 `.env`、测试代码与导入数据。
- 本地运行时不使用管理员权限；虚拟环境隔离后端依赖。

---

## 6. 依赖与供应链安全

### 6.1 依赖版本与锁定

| 范围 | 依赖声明 | 锁定方式 | 说明 |
|------|----------|----------|------|
| 后端运行依赖 | `deliverables/backend/requirements.txt` | 精确版本（`==`）锁定，或版本区间 + 锁定文件 | 仅包含 FastAPI、Uvicorn、Pydantic 等运行必需包；避免无约束的大范围版本区间 |
| 后端开发依赖 | `deliverables/backend/requirements-dev.txt` | 精确版本锁定 | pytest、httpx、ruff 等仅用于开发与测试，不进入容器运行镜像 |
| 前端依赖 | `deliverables/frontend/package.json` | `package-lock.json` 入库，容器构建使用 `npm ci` | 运行时依赖仅 Vue、Vue Router、Pinia；开发依赖 Vite、Vitest、ESLint 等 |
| 基础镜像 | `node:22-alpine`、`python:3.12-slim` | 显式指定次版本系列 | 避免使用 `latest` 标签 |

- 提交代码时同步提交锁定文件（`requirements` 精确版本与 `package-lock.json`），确保本地、CI 与容器构建得到一致的依赖树。
- 升级依赖需在变更说明中注明原因与影响范围，并重新执行单元测试与构建验证。

### 6.2 依赖审计

- 可选审计命令（在依赖更新或交付前执行）：

```powershell
# 后端依赖漏洞审计（建议在虚拟环境中）
cd deliverables/backend
pip install pip-audit
pip-audit -r requirements.txt

# 前端依赖漏洞审计（工作目录 deliverables/frontend）
cd ../frontend
npm audit
```

- 审计发现的高危/严重漏洞应优先通过升级到修复版本解决；无法立即升级的需评估可利用性并记录处理结论。本项目无运行时外部网络交互，降低依赖漏洞的实际暴露面，但不替代审计执行。

### 6.3 运行时资源与 CDN 风险

- **禁止运行时 CDN 资源**：前端不引用任何外部 CDN 提供的 JS、CSS、字体、图标或统计脚本；图标使用本地内联 SVG 组件，样式使用本地 CSS 与 CSS 变量。
- 收益：满足离线运行要求；避免第三方资源被篡改、不可用或泄漏访问者信息；减少供应链攻击面与 CSP 白名单复杂度。
- 字体使用系统字体栈，不加载远程字体文件。

### 6.4 新依赖引入评审

- 新增运行时依赖需经过评审，评估：是否必要（能否用现有依赖或标准 API 实现）、维护活跃度与许可证、已知漏洞、包体积与离线可用性。
- 禁止引入用途不明的间接依赖；禁止引入以远程脚本/动态下载方式加载代码的依赖；开发工具类依赖归入 `requirements-dev.txt` 或前端 `devDependencies`，不进入生产镜像。
- 前端禁止引入会绕过纯文本渲染约束的富文本/Markdown 渲染依赖（与 §4.2 一致）。

---

## 7. 安全检查清单

| 序号 | 检查项 | 验证方式 | 通过标准 |
|------|--------|----------|----------|
| 1 | 示例数据、文档、代码、截图不含真实 API Key / Token / 密码，仅使用占位符 `sk-****`、`Bearer <REDACTED>` | 检索扫描 + 人工复核 | 检索 `sk-`（排除占位符）、`api_key`、`Authorization`、`Bearer`、`password` 等，真实凭据 0 命中 |
| 2 | 导入仅接受 `.json` 且 ≤5MB（`MAX_IMPORT_BYTES`），前端预检 + 后端强制校验双保险 | 代码检查 + 测试用例 + 运行时验证 | 超过 5MB 返回 `PAYLOAD_TOO_LARGE`(413)；非 JSON 返回 `INVALID_JSON`(400)；绕过前端直接调用 API 仍被拦截 |
| 3 | 后端对导入数据结构做完整校验，拒绝非对象/非数组、缺失必填字段、非法枚举、引用不存在等 | 测试用例 + 代码检查 | 非法数据返回 `VALIDATION_ERROR`(422)，`details` 含字段路径；导入失败不修改现有数据 |
| 4 | 重复会话 ID 被拒绝，不覆盖示例或已有导入会话 | 测试用例 | 重复 ID 返回 `DUPLICATE_SESSION_ID`(409) |
| 5 | 内置示例会话只读，删除返回 `READONLY_SESSION`(403)；不存在的会话返回 `SESSION_NOT_FOUND`(404) | 测试用例 | 示例数据文件不被修改；删除后导入文件清理逻辑正确 |
| 6 | 前端无 `v-html`、`innerHTML`、`eval`、`new Function`；`raw`/`preview` 以格式化文本渲染 | 代码检查 + 检索 + 测试用例 | 检索无禁用用法命中；含 `<script>`、`<img onerror=...>` 载荷的字段渲染为纯文本不执行 |
| 7 | 不引入 Markdown/富文本渲染组件，未引用任何 CDN 或外部远程资源 | 检索 + 代码检查 | 前端无外部 URL 脚本/样式/字体引用，无 Markdown 解析依赖 |
| 8 | `session_id` 等外部标识不参与文件路径构造；导入文件名由服务端 UUID 生成 | 代码检查 + 测试用例 | 传入 `../`、绝对路径、编码路径的 `session_id` 仅返回 404/422，不产生文件访问或删除 |
| 9 | 文件读写限定在 `DATA_DIR/samples` 与 `DATA_DIR/imported`，静态托管仅暴露 `frontend/dist` | 代码检查 + 运行时验证 | 无法通过 HTTP 访问 `data/`、`.env` 或源码文件；不提供目录列表 |
| 10 | CORS 使用白名单，默认仅本地 Vite 源；不使用 `*`，不与 credentials 组合 | 代码检查 + 运行时验证 | 预检响应的 `Access-Control-Allow-Origin` 仅为白名单内源；伪造源请求不通过 |
| 11 | 默认仅监听 `127.0.0.1`；容器对外映射限定 `127.0.0.1:8000:8000` | 代码检查 + 运行时验证 | 默认配置下非本机地址无法访问；容器内监听 `0.0.0.0` 但宿主绑定回环 |
| 12 | 日志不输出请求体原文、轨迹原始内容、Token、Authorization 头；不拼接用户输入 | 代码检查 + 运行时验证 | 导入/删除操作后查看 stdout 日志，无上述内容出现 |
| 13 | 错误响应统一为 `{"error":{"code","message","details"}}`，无堆栈与内部路径；`details` 不回显原文且条数受限（如 ≤50 条） | 测试用例 + 代码检查 | 触发各类错误码检查响应结构；未预期异常返回 `INTERNAL_ERROR`(500) 且不含堆栈；超限 `details` 被截断 |
| 14 | 导入写入原子性与失败回滚：进程内锁 + 临时文件 + `os.replace`，失败不改动现有数据 | 代码检查 + 测试用例 | 模拟写入失败后原有导入文件内容不变、无残留临时文件，返回 `STORAGE_ERROR`(500) |
| 15 | 无硬编码密钥；`.env` 不入库，提供 `.env.example`；`.dockerignore` 排除 `.env*` 与 `data/imported/*.json` | 代码检查 + 检索 | 仓库无 `.env`；`.dockerignore` 含对应排除项；镜像中无 `.env` 与导入数据 |
| 16 | 容器以非 root 用户 `appuser` 运行，仅必要目录可写 | 代码检查 + 运行时验证 | `docker exec` 查看进程用户为 `appuser`；`/app/app` 等目录不可写 |
| 17 | 依赖版本锁定并具备锁定文件；按需执行 `pip-audit`、`npm audit` | 代码检查 + 命令行验证 | `requirements.txt` 精确锁定、`package-lock.json` 入库且 `npm ci` 可用；审计结果已评估 | 
| 18 | 导入数据仅本地存储与处理，不上传第三方；删除导入会话同步清理文件；无数据写入浏览器持久存储 | 代码检查 + 运行时验证 | 删除导入会话后对应 `<uuid>.json` 被清理或已移除该会话；无外部网络请求 |
| 19 | 健康检查接口与统一异常兜底可用，未知路径返回 `NOT_FOUND`(404) 而非框架默认页面 | 测试用例 + 运行时验证 | `GET /api/v1/health` 返回 200；未知 `/api/v1/*` 返回统一错误体 |
| 20 | 超出本地使用范围（对外暴露）时已具备前置网关认证与访问控制说明 | 文档检查 | `07-deployment-design.md §1` 与本文件 §1.2 明确部署注意事项；对外暴露前须完成认证与来源限制评审 |
