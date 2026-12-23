# 需求级测试覆盖追踪 (Requirement-Test Mapping)

> 由阶段 6 测试角色根据需求追溯矩阵和测试执行结果生成。

- 生成时间：2026-12-17（2026-12-23 同步新增一键转换后的测试统计）
- 执行角色：测试
- 数据来源：`check/01-traceability-matrix.md`、`check/06-coverage.md`、自动化测试执行结果（后端 99、前端 310、阶段6集成 16、浏览器验收 2 组）
- 测试结果汇总：全部通过（失败 0、跳过 0）

## 需求-测试映射矩阵

| 需求ID | 需求名称 | 测试用例ID | 测试类型 | 测试结果 | 覆盖状态 |
|--------|---------|-----------|---------|---------|---------|
| REQ-001 | 对话总运行时长 | `tests/domain/metrics.spec.js`、`tests/components/TopStatsBar.spec.js`、TC-INT-02、T-ACC-01 | 单元/集成/验收 | 通过 | ✅ 已覆盖 |
| REQ-002 | 对话轮次 | `tests/domain/metrics.spec.js`、`tests/components/RoundGroup.spec.js`、`tests/components/TopStatsBar.spec.js`、TC-INT-02、T-ACC-01/T-ACC-02 | 单元/集成/验收 | 通过 | ✅ 已覆盖 |
| REQ-003 | 全局统计概览 | `tests/domain/metrics.spec.js`、`tests/components/TopStatsBar.spec.js`、`tests/components/FilterBar.spec.js`、T-ACC-01 | 单元/组件/验收 | 通过 | ✅ 已覆盖 |
| REQ-004 | 每次调用开始时间 | `tests/domain/format.spec.js`、`tests/domain/callViewModel.spec.js`、`tests/components/CallRow.spec.js`、`tests/components/OverviewTab.spec.js`、T-ACC-01 | 单元/组件/验收 | 通过 | ✅ 已覆盖 |
| REQ-005 | 每次调用持续时长 | `tests/domain/callViewModel.spec.js`、`tests/domain/format.spec.js`、`tests/components/CallRow.spec.js`、`tests/components/OverviewTab.spec.js` | 单元/组件 | 通过 | ✅ 已覆盖 |
| REQ-006 | 每次调用内容/摘要 | `tests/components/CallRow.spec.js`、`tests/components/PreviewTab.spec.js`、`tests/components/RawTab.spec.js`、`tests/components/CallDetailPanel.spec.js`、T-ACC-02 | 组件/验收 | 通过 | ✅ 已覆盖 |
| REQ-007 | 调用类型、状态与模型/工具名称 | `tests/components/TypeIcon.spec.js`、`tests/components/StatusBadge.spec.js`、`tests/components/CallRow.spec.js`、`tests/components/OverviewTab.spec.js`、T-ACC-01/T-ACC-02 | 组件/验收 | 通过 | ✅ 已覆盖 |
| REQ-008 | 父子调用关系 | `tests/domain/tree.spec.js`、`tests/domain/callViewModel.spec.js`、`tests/components/CallRow.spec.js`、`tests/components/OverviewTab.spec.js` | 单元/组件 | 通过 | ✅ 已覆盖 |
| REQ-009 | 错误信息展示 | `tests/components/OverviewTab.spec.js`、`tests/components/CallRow.spec.js`、`tests/domain/validation.spec.js`、`tests/test_validation.py` | 单元/组件/后端校验 | 通过 | ✅ 已覆盖 |
| REQ-010 | 轨迹时间轴与甘特瀑布主视图 | `tests/domain/callViewModel.spec.js`、`tests/components/TimelineOverview.spec.js`、`tests/components/CallRow.spec.js`、T-ACC-01 | 单元/组件/验收 | 通过 | ✅ 已覆盖 |
| REQ-011 | 轮次分组与时间刻度 | `tests/domain/filters.spec.js`、`tests/components/RoundGroup.spec.js`、T-ACC-01 | 单元/组件/验收 | 通过 | ✅ 已覆盖 |
| REQ-012 | 顶部时间概览条 | `tests/components/TimelineOverview.spec.js`、T-ACC-01 | 组件/验收 | 通过 | ✅ 已覆盖 |
| REQ-013 | 调用详情面板 | `tests/components/CallDetailPanel.spec.js`、`tests/components/DetailTabs.spec.js`、`tests/components/OverviewTab.spec.js`、`tests/components/PreviewTab.spec.js`、`tests/components/RawTab.spec.js`、T-ACC-02 | 组件/验收 | 通过 | ✅ 已覆盖 |
| REQ-014 | 调用搜索与筛选 | `tests/domain/filters.spec.js`、`tests/components/FilterBar.spec.js`、`tests/stores/trajectory.spec.js`、T-ACC-01 | 单元/组件/集成/验收 | 通过 | ✅ 已覆盖 |
| REQ-015 | 工作区/会话列表与切换 | `tests/components/SidebarPanel.spec.js`、`tests/components/WorkspaceGroup.spec.js`、`tests/components/SessionItem.spec.js`、`tests/stores/trajectory.spec.js`、TC-INT-02、T-ACC-02 | 组件/集成/验收 | 通过 | ✅ 已覆盖 |
| REQ-016 | 内置示例数据与演示入口 | `tests/test_sample_dataset.py`、`tests/test_dataset.py`、`tests/stores/trajectory.spec.js`、TC-INT-02、T-ACC-01 | 单元/API 集成/验收 | 通过 | ✅ 已覆盖 |
| REQ-017 | 自定义轨迹 JSON 导入 | `tests/test_import.py`、`tests/test_delete.py`、`tests/test_validation.py`、`tests/components/ImportDialog.spec.js`、`tests/api/trajectoryApi.spec.js`、`tests/stores/trajectory.spec.js`、TC-INT-06~TC-INT-15 | 单元/API 集成/组件/真实服务集成 | 通过 | ✅ 已覆盖 |
| REQ-018 | README 文档 | `agent_trajectory/README.md` 命令复跑：`pytest`、`npm test`、`npm run lint`、`npm run coverage`、`npm run build` | 验收（文档复现） | 通过 | ✅ 已覆盖 |
| REQ-019 | 运行截图或录屏 | `deliverables/frontend/docs/screenshots/01-main-workspace.png`、`02-error-call-detail.png`、`03-raw-content-tab.png`、`04-preview-tab.png`（4 张，基于最终构建） | 验收（交付物检查） | 通过 | ✅ 已覆盖 |
| REQ-020 | 简要说明文档 | `deliverables/frontend/docs/DESIGN.md`（333 行）、`docs/trajectory-schema.md`（426 行） | 验收（文档检查） | 通过 | ✅ 已覆盖 |
| REQ-021 | 敏感信息脱敏与安全 | `tests/test_sample_dataset.py`、`tests/components/RawTab.spec.js`、`tests/components/JsonViewer.spec.js`、全量敏感信息检索（`sk-`/`Bearer`/`api_key` 仅占位符）、ESLint `vue/no-v-html` | 单元/组件/安全验收 | 通过 | ✅ 已覆盖 |
| REQ-022 | 界面清晰可读、布局对齐参考图 | `tests/AppShell.spec.js`、`src/styles/tokens.css`、T-ACC-01/T-ACC-02、4 张运行截图 | 组件/验收 | 通过 | ✅ 已覆盖 |

## 测试用例分布

### 按测试层级分布

| 测试层级 | 用例数 | 通过 | 失败 | 覆盖需求ID |
|---------|--------|------|------|-----------|
| 单元测试（含组件/API 封装） | 295（后端 24 + 前端 271） | 295 | 0 | REQ-001~REQ-015、REQ-021、REQ-022 |
| 集成测试 | 130（研发自动化 114：后端 TestClient 75 + 前端 store/视图 39；阶段6真实服务 HTTP 16） | 130 | 0 | REQ-001~REQ-017、REQ-021、REQ-022 |
| E2E / 验收测试 | 2 组浏览器验收（7 检查项）+ 文档/安全/性能核验 | 全部通过 | 0 | REQ-001~REQ-022（全量） |

> 说明：研发阶段自动化用例共 409 个（后端 99 + 前端 310），按层级归类为单元 295 + 集成 114；阶段 6 额外执行真实 uvicorn 服务集成用例 16 个（TC-INT-01~TC-INT-16）与真实 Chromium 浏览器验收 2 组（T-ACC-01、T-ACC-02）。TC-INT / T-ACC 定义见 `check/06-coverage.md`。
>
> 2026-12-23 新增「一键转换会话日志」增强能力：后端 `tests/test_convert.py` 27 用例（API 集成，计入集成测试），前端 `ImportDialog.spec.js` 转换分支等用例计入组件测试；该能力无对应 REQ 编号，见下节「范围外增强功能测试映射」。同日优化会话最终状态推导：转换会话状态以时间顺序最后一个调用的状态为准（中途失败后重试恢复的成功会话记为 `success`，失败调用仍保留 `error`），并补充「恢复成功」与「末次失败」用例。

### 按需求优先级分布

| 优先级 | 需求数 | 已测试 | 未测试 | 覆盖率 |
|--------|--------|--------|--------|--------|
| P0 | 12 | 12 | 0 | 100% |
| P1 | 8 | 8 | 0 | 100% |
| P2 | 2 | 2 | 0 | 100% |
| **合计** | **22** | **22** | **0** | **100%** |

## 未覆盖需求

| 需求ID | 需求名称 | 优先级 | 未覆盖原因 | 建议 |
|--------|---------|--------|-----------|------|
| — | 无 | — | 22 条需求均有对应测试/验收证据 | — |

## 范围外增强功能测试映射

> 以下能力超出 `requirements/q5.md`（REQ-001~REQ-022）显式需求范围，依据 q5.md §二.5「Agent 实现方式不限」作为增强能力交付，无对应 REQ 编号，单独登记测试映射。

| 功能 | 入口 | 测试用例 | 测试结果 | 覆盖状态 |
|------|------|---------|---------|---------|
| 一键转换会话日志（DeepSeek Harness `.zip`/`.jsonl`/`.jsonl.zstd`、Pi v3、Qoder、Codex `.jsonl`） | `POST /api/v1/sessions/convert?filename=`（`app/api/v1/routes/trajectory.py`、`app/services/converters/`，兼容入口 `app/services/dsh_converter.py`）；前端 `ImportDialog.vue`「转换并导入」→ `store.convertLogFile` → `trajectoryApi.convertSessionLog` | `deliverables/backend/tests/test_convert.py`（27）、`tests/components/ImportDialog.spec.js`（转换分支）、`tests/api/trajectoryApi.spec.js`、`tests/stores/trajectory.spec.js` | 通过 | ✅ 已覆盖（增强项） |

## 覆盖率门禁

| 门禁 | 阈值 | 实际 | 结论 |
|------|------|------|------|
| P0需求测试覆盖率 | 100% | 100%（12/12） | ☑ 通过 ☐ 不通过 |
| P1需求测试覆盖率 | ≥95% | 100%（8/8） | ☑ 通过 ☐ 不通过 |
| 全量需求测试覆盖率 | ≥90% | 100%（22/22） | ☑ 通过 ☐ 不通过 |
