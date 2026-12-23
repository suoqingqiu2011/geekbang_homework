# 测试覆盖率报告 (Test Coverage Report)

> 由阶段 6 测试角色执行单元测试复核、集成测试、验收测试后生成；覆盖全部功能模块。
>
> 更新说明（2026-12-23）：新增「一键转换会话日志」（Pi v3 / Qoder / Codex / DSH）、优化转换会话最终状态推导（以时间顺序最后一个调用状态为准，中途失败后恢复的成功会话记为 `success`），并完成转换器拆包（`services/converters/`）与前端大组件拆分后已复测，最新实测为后端 99 用例（行覆盖率 89.80% / 分支 76.24%）、前端 310 用例（语句/行 98.57%、分支 86.69%、函数 98.25%）；本报告下方保留 2026-12-17 阶段 6 原始记录作为历史快照，最新统计以 `README.md` §6.2 为准。

- 执行时间：2026-12-17
- 执行角色：测试
- 当前轮次：第 1 轮（最大 3 轮）
- 测试对象：`deliverables/` 全部功能（后端 FastAPI + 前端 Vue 3 + 静态托管）
- 构建命令：
  - 后端：`.venv\Scripts\python.exe -m pytest --cov=app --cov-branch --cov-report=term`、`.venv\Scripts\python.exe -c "from app.main import app; print(app.title, app.version)"`、`.venv\Scripts\python.exe -m ruff check app tests`
  - 前端：`npm run lint`、`npm test`、`npm run coverage`、`npm run build`
- 报告来源：后端 coverage.py（`--cov=app --cov-branch`，JSON + 终端输出）；前端 Vitest v8（`deliverables/frontend/coverage/`）
- 测试框架：后端 pytest + pytest-cov + FastAPI TestClient + uvicorn + urllib/curl；前端 Vitest 3 + @vue/test-utils + jsdom + @vitest/coverage-v8；验收使用真实 Chromium 浏览器自动化

## 质量门禁

| 端 | 指标 | 阈值 | 实际 | 结论 |
|----|------|------|------|------|
| 后端 | 行覆盖率 (Line) | ≥ 80% | 94.1%（763/811） | ☑ 通过 ☐ 不通过 |
| 后端 | 分支覆盖率 (Branch) | ≥ 70% | 88.8%（247/278） | ☑ 通过 ☐ 不通过 |
| 前端 | 行覆盖率 (Line) | ≥ 80% | 98.48% | ☑ 通过 ☐ 不通过 |
| 前端 | 分支覆盖率 (Branch) | ≥ 70% | 87.34% | ☑ 通过 ☐ 不通过 |
| 移动端 | 行覆盖率 (Line) | ≥ 80% | N/A | ☐ 通过 ☐ 不通过 ☑ N/A |
| 移动端 | 分支覆盖率 (Branch) | ≥ 70% | N/A | ☐ 通过 ☐ 不通过 ☑ N/A |

> 说明：后端含分支合并覆盖率 92.7%（终端显示 93%）；前端函数覆盖率 100%。所有软门禁首轮达标，无需用户确认放行。

## 单元测试执行结果

- 后端用例：总数 72 ｜ 通过 72 ｜ 失败 0 ｜ 跳过 0
- 前端用例：总数 296 ｜ 通过 296 ｜ 失败 0 ｜ 跳过 0
- 移动端用例：N/A

后端按测试模块分布（pytest 3.14.7，1 条 `fastapi.testclient` 依赖库 DeprecationWarning，非本项目代码问题）：

| 测试模块 | 用例数 | 通过 | 类型 |
|---------|--------|------|------|
| `tests/test_import.py` | 21 | 21 | API 集成（导入成功/400/409/413/422/500/并发/保真） |
| `tests/test_validation.py` | 15 | 15 | 单元（校验服务各分支） |
| `tests/test_dataset.py` | 10 | 10 | API 集成（合并读取/损坏文件/source 派生） |
| `tests/test_delete.py` | 10 | 10 | API 集成（403/404/200/孤立工作区/空文件/路径穿越） |
| `tests/test_sample_dataset.py` | 6 | 6 | 单元（示例数据自检/脱敏） |
| `tests/test_main.py` | 5 | 5 | 集成（统一异常/日志/413/CORS） |
| `tests/test_scaffold.py` | 3 | 3 | 单元（脚手架健康检查/路由） |
| `tests/test_health.py` | 2 | 2 | API 集成（健康检查） |
| **合计** | **72** | **72** | 单元 24 + API 集成 48 |

前端按目录分布（Vitest 3，31 个测试文件）：

| 目录/分组 | 测试文件数 | 用例数 | 通过 | 类型 |
|----------|-----------|--------|------|------|
| `tests/domain/` | 6 | 70 | 70 | 单元（validation 20、format 16、filters 10、tree 10、callViewModel 7、metrics 7） |
| `tests/api/` | 2 | 15 | 15 | 单元（http 10、trajectoryApi 5） |
| `tests/components/` | 19 | 175 | 175 | 组件测试（ImportDialog 20、CallRow 14、SessionItem 12、StatusBadge 12、TopStatsBar 11、BaseModal 10、OverviewTab 10、RawTab 10、TimelineOverview 10、其余 9 个组件 66） |
| `tests/stores/` | 1 | 23 | 23 | 集成（Pinia store 状态/动作/导入删除联动） |
| `tests/views/` + `tests/App.spec.js` + `tests/AppShell.spec.js` | 3 | 13 | 13 | 集成（主视图编排 7、App 错误边界 1、AppShell 四态/响应式 5） |
| **合计** | **31** | **296** | **296** | 单元/组件 260 + 集成 36 |

## 集成测试执行结果

- 集成测试用例（阶段 6 补充，真实 uvicorn 服务 + 真实 HTTP 客户端）：总数 16 ｜ 通过 16 ｜ 失败 0 ｜ 跳过 0
- 已有自动化套件内的集成用例：后端 TestClient API 集成 48 个、前端 store/视图/应用集成 36 个，全部通过
- E2E / 浏览器验收：2 组（7 个检查项）｜ 通过 2 组 ｜ 失败 0
- 测试框架：pytest + FastAPI TestClient + uvicorn + urllib/curl；Vitest + @vue/test-utils + jsdom；Chromium 浏览器自动化

阶段 6 集成测试场景（隔离临时 `DATA_DIR`（复制真实示例数据）+ 真实 `frontend/dist` 静态托管，端口随机）：

| 编号 | 场景 | 预期 | 实际结果 | 结论 |
|------|------|------|---------|------|
| TC-INT-01 | `GET /api/v1/health` | 200 且 `{status:"ok", service:"agent-trajectory-api", version:"1.0.0"}` | status=200，响应体完全一致 | ✅ 通过 |
| TC-INT-02 | `GET /api/v1/dataset` 初始合并 | 200；2 工作区 / 3 会话；`source=sample`；`sess-main` 22 调用、3 轮 | workspaces=2 sessions=3 main_calls=22 rounds=[1,2,3] | ✅ 通过 |
| TC-INT-03 | `GET /` 静态首页托管 | 200 且返回含 `<div id="app">` 的 HTML | status=200 bytes=412 | ✅ 通过 |
| TC-INT-04 | `GET /some/spa/route` SPA 回退 | 200 返回 `index.html` | status=200 | ✅ 通过 |
| TC-INT-05 | `GET /api/v1/not-exist` | 404 统一错误体 `NOT_FOUND` | status=404 code=NOT_FOUND | ✅ 通过 |
| TC-INT-06 | `POST /sessions/import` 非法 JSON | 400 `INVALID_JSON` | status=400 code=INVALID_JSON | ✅ 通过 |
| TC-INT-07 | `POST /sessions/import` `workspaceId` 未定义 | 422 `VALIDATION_ERROR`，details 为 `{path,message}` | status=422 details=1 | ✅ 通过 |
| TC-INT-08 | `POST /sessions/import` 请求体 >5MB（curl 真实文件） | 413 `PAYLOAD_TOO_LARGE` 且不落盘 | status=413 code=PAYLOAD_TOO_LARGE imported_files=0 | ✅ 通过 |
| TC-INT-09 | `POST /sessions/import` 合法数据集 | 201；`importId` 为 uuid；`importedCount=1`；`importedSessionIds/WorkspaceIds` 正确；落盘 1 个 `<uuid>.json` | status=201 importId=36e76663-… files=1 | ✅ 通过 |
| TC-INT-10 | 导入后 `GET /dataset` | 4 会话 / 3 工作区；导入会话 `source=imported`；可选字段保真（tokenUsage.total=30） | status=200 sessions=4 source=imported | ✅ 通过 |
| TC-INT-11 | 重复导入同一会话 | 409 `DUPLICATE_SESSION_ID` | status=409 code=DUPLICATE_SESSION_ID | ✅ 通过 |
| TC-INT-12 | `DELETE /sessions/sess-main`（示例会话） | 403 `READONLY_SESSION` | status=403 code=READONLY_SESSION | ✅ 通过 |
| TC-INT-13 | `DELETE /sessions/sess-it-1`（导入会话） | 200 `{deleted:true, sessionId:"sess-it-1"}` 且清理空导入文件 | status=200 body 一致 files=0 | ✅ 通过 |
| TC-INT-14 | 再次 `DELETE` 同一会话 | 404 `SESSION_NOT_FOUND` | status=404 code=SESSION_NOT_FOUND | ✅ 通过 |
| TC-INT-15 | 删除后 `GET /dataset` | 恢复 3 个示例会话且 `source=sample` | status=200 sessions=3 | ✅ 通过 |
| TC-INT-16 | 携带 `Origin: http://127.0.0.1:5173` 请求 | 返回 CORS 白名单响应头 | status=200 ACAO=http://127.0.0.1:5173 | ✅ 通过 |

浏览器验收测试（真实 Chromium 访问 `http://127.0.0.1:8013/`，后端托管最终构建产物）：

| 编号 | 验收场景 | 检查项 | 结果 |
|------|---------|--------|------|
| T-ACC-01 | 主工作台加载 + 搜索过滤 | ① 统计胶囊显示「时长 1 分 52 秒 / 轮次 3 轮 / 调用 22 次」且 22 条调用行；② 搜索「生成修复」显示「匹配 2 / 共 22 条」；③ 清除搜索恢复「匹配 22 / 共 22 条」且控制台无错误 | ✅ 3/3 通过 |
| T-ACC-02 | 详情面板标签 + 会话切换 | ① 选中调用后详情面板含「概述 / 预览 / 原始内容」三标签；② 切到「原始内容」展示格式化 JSON 且有复制按钮；③ 切换会话后统计更新为「时长 18.00 秒 / 轮次 2 轮 / 调用 10 次 / 成功 8 · 失败 2」；④ 控制台无错误 | ✅ 4/4 通过 |

> 说明：TC-INT-08 使用 curl 发送 5MB+ 真实文件验证 413 响应体；urllib 在服务端提前返回 413 并关闭连接时可能抛 `ConnectionResetError`（客户端一次性写入行为，浏览器/curl 均可正常读取 413 响应）。

## 后端覆盖率明细（coverage.py）

| 包/类 | 行覆盖率 | 分支覆盖率 | 是否达标 | 备注 |
|-------|---------|-----------|---------|------|
| `app/api/v1/router.py` | 100% | N/A | ☑ | 路由聚合 |
| `app/api/v1/routes/health.py` | 100% | N/A | ☑ | 健康检查 |
| `app/api/v1/routes/trajectory.py` | 100% | N/A | ☑ | 3 个轨迹端点 |
| `app/core/config.py` | 100% | N/A | ☑ | 7 项配置与 CORS 解析 |
| `app/core/errors.py` | 100% | 100% | ☑ | 7 类领域异常与统一错误体 |
| `app/schemas/common.py` | 100% | N/A | ☑ | 通用响应模型 |
| `app/schemas/trajectory.py` | 100% | N/A | ☑ | 轨迹数据模型与枚举 |
| `app/services/validation_service.py` | 97.4% | 94.7% | ☑ | 导入边界校验（313 语句） |
| `app/services/dataset_service.py` | 95.7% | 96.2% | ☑ | 合并读取/导入编排/删除 |
| `app/services/storage_service.py` | 90.4% | 87.5% | ☑ | JSON 读写/锁/原子替换 |
| `app/main.py` | 77.6% | 47.1% | ⚠️ 单项低于 80/70（总体达标） | 未覆盖集中在静态托管/SPA 回退与中间件部分分支；阶段5已登记可选优化 S-01 |
| **合计** | **94.1%** | **88.8%** | ☑ | 763/811 行、247/278 分支；含分支合并 92.7% |

> `app/__init__.py` 及各级 `__init__.py`（0~1 语句）均为 100%，未在上表重复列出。

## 前端覆盖率明细（Vitest）

| 目录/文件 | 行覆盖率 | 分支覆盖率 | 是否达标 | 备注 |
|----------|---------|-----------|---------|------|
| `src/domain` | 98.74% | 94.16% | ☑ | metrics 100%/90.19%、format 100%/100%、filters 100%/89.83%、validation 98.62%/98.56%、callViewModel 98.88%/88.37%、tree 95.65%/90% |
| `src/stores` | 100% | 86.84% | ☑ | `trajectory.js` 状态/动作/导入删除联动 |
| `src/components/common` | 97.45% | 83.33% | ☑ | BaseModal/JsonViewer/StatusBadge/TypeIcon |
| `src/components/detail` | 97.79% | 80% | ☑ | CallDetailPanel/DetailTabs/OverviewTab/PreviewTab/RawTab |
| `src/components/main` | 100% | 82.29% | ☑ | TopStatsBar/TimelineOverview/FilterBar/RoundGroup/CallRow/EmptyState |
| `src/components/sidebar` | 97.15% | 78.44% | ☑ | SidebarPanel/WorkspaceGroup/SessionItem/ImportDialog |
| `src/api` | 94.83% | 88.88% | ☑ | `http.js` 93.65%/88.09%、`trajectoryApi.js` 100%/100% |
| **合计（All files）** | **98.48%** | **87.34%** | ☑ | 函数覆盖率 100%（阈值 lines/functions/statements 80、branches 70） |

> 说明：`vite.config.js:32-40` 的覆盖率统计范围（include）为 `src/domain`、`src/stores`、`src/components`、`src/api`；`src/views/`、`src/layouts/`、`src/App.vue` 未纳入统计（已有 13 个集成用例覆盖），不影响门禁；建议后续可纳入统计范围。

## 移动端覆盖率明细

> 技术栈：N/A（本项目无移动端需求）

| 目录/文件 | 行覆盖率 | 分支覆盖率 | 是否达标 | 备注 |
|----------|---------|-----------|---------|------|
| — | N/A | N/A | ☑ N/A | 无移动端 |

## 未达标项补充测试记录

| 包/类 | 原覆盖率 | 补充用例 | 补充后覆盖率 | 结论 |
|-------|---------|---------|------------|------|
| — | — | 首轮全部达标，无需补充测试 | — | 通过 |

> 说明：`app/main.py` 单项行覆盖率 77.6% / 分支 47.1% 低于单项 80%/70%，但软门禁按端总体判定（后端总体 94.1%/88.8%），不触发补充测试轮次；该单项已作为可选优化 S-01 记录（`check/05-quality.md`）。

## 验收测试结果

验收标准检查：

| 验收标准 | 证据 | 结论 |
|---------|------|------|
| 硬门禁通过（设计符合性 100%、代码规范 0 Blocker/Critical） | `check/04-review.md`（41/41 符合）、`check/05-quality.md`（各端 0/0/0/0） | ✅ 通过 |
| 软门禁通过或用户确认放行 | 后端 94.1%/88.8%、前端 98.48%/87.34%，首轮达标无需放行 | ✅ 通过 |
| 核心业务流程可正常执行 | T-ACC-01/02 真实浏览器验收 7/7 检查项通过；TC-INT-01~16 全部通过；前端 296 + 后端 72 用例通过 | ✅ 通过 |
| 无阻塞性 Bug | 全部测试 0 失败、0 跳过；浏览器控制台 0 error | ✅ 通过 |

- 需求覆盖：REQ-001~REQ-022 共 22 条，已覆盖 22 条（100%，P0 12/12、P1 8/8、P2 2/2），详见 `check/06-requirement-test-mapping.md`
- 规则验证：RULE-001~RULE-021 共 21 条，已验证 21 条（100%），详见 `check/06-requirements-coverage.md`
- 性能基准（RULE-019）：120 调用会话，`buildCallViewModels` 平均 0.153 ms、`computeSessionSummary` 平均 0.009 ms、`filterCalls` 平均 0.024 ms（200 次均值），比例与摘要计算均在领域层纯函数/computed 中复用
- **验收结论：通过**
- 遗留问题清单：无
- 建议改进项（非阻断）：
  1. `app/main.py` 覆盖率 77.6%/47.1%：可补静态托管/SPA 回退与中间件分支用例（S-01）
  2. 前端覆盖率 include 范围可纳入 `src/views/`、`src/layouts/`、`src/App.vue`
  3. 可将 TC-INT-01~TC-INT-16 固化为仓库内集成测试脚本，便于回归
  4. 413 大请求：如需兼容一次性写入整包请求体的客户端，可在返回 413 前按上限读取并丢弃请求体（当前浏览器/curl 正常）
  5. ≥100 调用浏览器长任务耗时未单独度量（纯函数基准已通过）

## 闭环说明

- 行/分支覆盖率首轮全部达标（后端 94.1%/88.8%，前端 98.48%/87.34%），无需补充测试轮次，无需用户确认放行。
- 单元测试、集成测试、验收测试全部通过，无阻塞性 Bug；验收结论「通过」。
- 阶段 6 完成，可进入阶段 7（交付汇总，由运维角色负责）。
