# 需求追溯矩阵 (Requirements Traceability Matrix)

- 生成时间：2026-12-16（阶段1 初版）；2026-12-17 阶段6 回填设计/代码/测试与覆盖状态
- 生成角色：PM（阶段1）；架构师（阶段3 设计/代码映射）；测试（阶段6 测试用例与覆盖状态）
- 需求文档来源：`requirements/q5.md`（原文件 `docs/q5.md`）

## 矩阵定义

| 需求ID | 需求名称 | 功能描述 | 优先级 | WP编号 | TASK编号 | 设计文档 | 后端代码 | 前端代码 | 移动端代码 | 测试用例 | 覆盖状态 |
|--------|---------|---------|--------|--------|----------|---------|---------|---------|-----------|---------|---------|
| REQ-001 | 对话总运行时长 | 展示一次完整对话的总运行时长，首屏可见 | P0 | WP-002, WP-003, WP-005 | TASK-001 | 05-frontend §5.2/§7；03-db §5 | `app/services/dataset_service.py` | `src/domain/metrics.js`；`src/components/main/TopStatsBar.vue` | N/A | `tests/domain/metrics.spec.js`、`TopStatsBar.spec.js`、TC-INT-02、T-ACC-01 | ✅ 已覆盖 |
| REQ-002 | 对话轮次 | 展示本次对话的轮次数量 | P0 | WP-002, WP-003, WP-005 | TASK-001 | 05-frontend §5.2/§4.8 | `app/services/dataset_service.py` | `src/domain/metrics.js`；`TopStatsBar.vue`；`RoundGroup.vue` | N/A | `metrics.spec.js`、`RoundGroup.spec.js`、`TopStatsBar.spec.js`、TC-INT-02、T-ACC-01/02 | ✅ 已覆盖 |
| REQ-003 | 全局统计概览 | 展示调用数、状态计数、Token 合计等全局统计 | P1 | WP-002, WP-003 | TASK-001 | 05-frontend §5.2/§4.5 | `app/services/dataset_service.py` | `src/domain/metrics.js`；`TopStatsBar.vue`；`FilterBar.vue` | N/A | `metrics.spec.js`、`TopStatsBar.spec.js`、`FilterBar.spec.js`、T-ACC-01 | ✅ 已覆盖 |
| REQ-004 | 每次调用开始时间 | 展示每次调用的绝对开始时间与相对会话起始偏移 | P0 | WP-002, WP-005, WP-006 | TASK-001 | 05-frontend §5.2/§4.9 | `app/services/dataset_service.py` | `src/domain/format.js`；`callViewModel.js`；`CallRow.vue`；`OverviewTab.vue` | N/A | `format.spec.js`、`callViewModel.spec.js`、`CallRow.spec.js`、`OverviewTab.spec.js`、T-ACC-01 | ✅ 已覆盖 |
| REQ-005 | 每次调用持续时长 | 展示每次调用持续时长，毫秒精度并统一格式化 | P0 | WP-002, WP-005, WP-006 | TASK-001 | 05-frontend §5.2/§5.3 | `app/services/dataset_service.py` | `src/domain/callViewModel.js`；`format.js`；`CallRow.vue` | N/A | `callViewModel.spec.js`、`format.spec.js`、`CallRow.spec.js`、`OverviewTab.spec.js` | ✅ 已覆盖 |
| REQ-006 | 每次调用内容/摘要 | 列表展示单行摘要，详情展示预览与原始内容 | P0 | WP-001, WP-005, WP-006 | TASK-001 | 05-frontend §4.9/§4.11 | `app/services/dataset_service.py` | `CallRow.vue`；`CallDetailPanel.vue`；`PreviewTab.vue`；`RawTab.vue` | N/A | `CallRow.spec.js`、`PreviewTab.spec.js`、`RawTab.spec.js`、`CallDetailPanel.spec.js`、T-ACC-02 | ✅ 已覆盖 |
| REQ-007 | 调用类型、状态与模型/工具名称 | 展示调用类型、状态及模型名或工具名 | P1 | WP-001, WP-005, WP-006 | TASK-001 | 05-frontend §4.9/§4.11 | `app/schemas/trajectory.py` | `TypeIcon.vue`；`StatusBadge.vue`；`CallRow.vue`；`OverviewTab.vue` | N/A | `TypeIcon.spec.js`、`StatusBadge.spec.js`、`CallRow.spec.js`、`OverviewTab.spec.js`、T-ACC-01/02 | ✅ 已覆盖 |
| REQ-008 | 父子调用关系 | 展示嵌套/并行调用的父子层级与归属 | P1 | WP-002, WP-005, WP-006 | TASK-001 | 05-frontend §5.2/§4.10 | `app/schemas/trajectory.py` | `src/domain/tree.js`；`callViewModel.js`；`CallRow.vue`；`OverviewTab.vue` | N/A | `tree.spec.js`、`callViewModel.spec.js`、`CallRow.spec.js`、`OverviewTab.spec.js` | ✅ 已覆盖 |
| REQ-009 | 错误信息展示 | 失败调用展示错误码、消息与警示样式 | P1 | WP-001, WP-005, WP-006 | TASK-001 | 05-frontend §4.11；03-db §3 | `app/schemas/trajectory.py`；`app/services/validation_service.py` | `OverviewTab.vue`；`CallRow.vue` | N/A | `OverviewTab.spec.js`、`CallRow.spec.js`、`validation.spec.js`、`tests/test_validation.py` | ✅ 已覆盖 |
| REQ-010 | 轨迹时间轴与甘特瀑布主视图 | 按时间比例正确展示调用及时间先后/并行关系 | P0 | WP-005 | TASK-001 | 05-frontend §5.2/§7.5 | `app/services/dataset_service.py` | `callViewModel.js`；`TimelineOverview.vue`；`CallRow.vue` | N/A | `callViewModel.spec.js`、`TimelineOverview.spec.js`、`CallRow.spec.js`、T-ACC-01 | ✅ 已覆盖 |
| REQ-011 | 轮次分组与时间刻度 | 按轮次分组并共享时间轴刻度 | P1 | WP-005 | TASK-001 | 05-frontend §4.8 | `app/services/dataset_service.py` | `src/domain/filters.js`；`RoundGroup.vue` | N/A | `filters.spec.js`、`RoundGroup.spec.js`、T-ACC-01 | ✅ 已覆盖 |
| REQ-012 | 顶部时间概览条 | 按调用类型分行的全对话时间概览条 | P1 | WP-003, WP-005 | TASK-001 | 05-frontend §4.6 | `app/services/dataset_service.py` | `src/components/main/TimelineOverview.vue` | N/A | `TimelineOverview.spec.js`、T-ACC-01 | ✅ 已覆盖 |
| REQ-013 | 调用详情面板 | 右侧详情面板，含概述/预览/原始内容标签页 | P1 | WP-006 | TASK-001 | 05-frontend §4.11 | `app/services/dataset_service.py` | `CallDetailPanel.vue`；`DetailTabs.vue`；`OverviewTab.vue`；`PreviewTab.vue`；`RawTab.vue` | N/A | `CallDetailPanel.spec.js`、`DetailTabs.spec.js`、`OverviewTab.spec.js`、`PreviewTab.spec.js`、`RawTab.spec.js`、T-ACC-02 | ✅ 已覆盖 |
| REQ-014 | 调用搜索与筛选 | 关键词搜索与类型/状态筛选及匹配计数 | P2 | WP-002, WP-005 | TASK-001 | 05-frontend §4.7/§5.2 | `app/services/dataset_service.py` | `filters.js`；`FilterBar.vue`；`src/stores/trajectory.js` | N/A | `filters.spec.js`、`FilterBar.spec.js`、`tests/stores/trajectory.spec.js`、T-ACC-01 | ✅ 已覆盖 |
| REQ-015 | 工作区/会话列表与切换 | 左栏工作区分组与会话切换 | P1 | WP-004 | TASK-001 | 05-frontend §4.4；04-api §4 | `app/services/dataset_service.py` | `SidebarPanel.vue`；`WorkspaceGroup.vue`；`SessionItem.vue`；`stores/trajectory.js` | N/A | `SidebarPanel.spec.js`、`WorkspaceGroup.spec.js`、`SessionItem.spec.js`、`stores/trajectory.spec.js`、TC-INT-02、T-ACC-02 | ✅ 已覆盖 |
| REQ-016 | 内置示例数据与演示入口 | 内置多工作区多会话示例数据，默认打开即看 | P0 | WP-001, WP-004 | TASK-001 | 03-db §2/§3；04-api §4 | `data/samples/dataset.json`；`app/services/dataset_service.py` | `stores/trajectory.js`；`src/layouts/AppShell.vue` | N/A | `tests/test_sample_dataset.py`、`tests/test_dataset.py`、`stores/trajectory.spec.js`、TC-INT-02、T-ACC-01 | ✅ 已覆盖 |
| REQ-017 | 自定义轨迹 JSON 导入 | 本地导入 JSON 并持久化、可删除 | P2 | WP-007 | TASK-002 | 04-api §5/§6；03-db §7 | `app/api/v1/routes/trajectory.py`；`app/services/{dataset,validation,storage}_service.py` | `ImportDialog.vue`；`src/api/trajectoryApi.js`；`stores/trajectory.js` | N/A | `tests/test_import.py`、`tests/test_delete.py`、`tests/test_validation.py`、`ImportDialog.spec.js`、`trajectoryApi.spec.js`、`stores/trajectory.spec.js`、TC-INT-06~15 | ✅ 已覆盖 |
| REQ-018 | README 文档 | 运行方式、依赖说明、使用说明 | P0 | WP-008 | TASK-002 | 07-deployment §6 | — | `deliverables/frontend/README.md`（401 行） | N/A | 命令复跑：`pytest`、`npm test`、`npm run lint`、`npm run coverage`、`npm run build` 全部成功 | ✅ 已覆盖 |
| REQ-019 | 运行截图或录屏 | 至少 2 张截图或 1 段录屏，基于最终构建 | P0 | WP-008 | TASK-002 | 07-deployment §6 | — | `docs/screenshots/01~04*.png`（4 张） | N/A | 截图检查（基于最终构建，内容与界面一致） | ✅ 已覆盖 |
| REQ-020 | 简要说明文档 | 轨迹图包含的信息、设计思路、实现方式 | P0 | WP-008 | TASK-002 | 07-deployment §6 | — | `docs/DESIGN.md`（333 行）；`docs/trajectory-schema.md`（426 行） | N/A | 文档检查（信息清单/设计思路/实现方式/需求追溯/敏感检查） | ✅ 已覆盖 |
| REQ-021 | 敏感信息脱敏与安全 | 示例/导入/文档不含真实密钥，内容纯文本安全渲染 | P0 | WP-001, WP-007, WP-008 | TASK-001, TASK-002 | 08-sec §2/§4/§5/§7 | `data/samples/dataset.json`（脱敏）；`app/main.py`（日志不输出请求体） | `RawTab.vue`；`JsonViewer.vue`；`eslint.config.js`（no-v-html） | N/A | `test_sample_dataset.py`、`RawTab.spec.js`、`JsonViewer.spec.js`、敏感信息全量检索 | ✅ 已覆盖 |
| REQ-022 | 界面清晰可读、布局对齐参考图 | 三栏布局、首屏可见、对比度、离线资源 | P0 | WP-003, WP-004, WP-005, WP-006 | TASK-001 | 05-frontend §4.3/§7/§8；08-sec §4 | `app/main.py`（静态托管/SPA 回退） | `layouts/AppShell.vue`；`styles/tokens.css`；`TopStatsBar.vue` | N/A | `AppShell.spec.js`、T-ACC-01/02、4 张截图 | ✅ 已覆盖 |

## 覆盖状态定义

| 状态 | 含义 |
|------|------|
| ✅ 已覆盖 | 需求→设计→代码→测试全链路完整 |
| ⚠️ 部分覆盖 | 设计或代码或测试有缺失 |
| ❌ 未覆盖 | 需求未被实现或未测试 |
| ⏳ 待实现 | 阶段1 已完成需求→WP→TASK 映射，尚未进入编码实现 |
| 🔄 变更中 | 需求变更后正在同步 |

## 覆盖率汇总

- 总需求数：22
- 已映射工作包：22 (100%)
- 已映射开发任务：22 (100%)
- 已覆盖（实现+测试）：22 (100%) — 阶段6（2026-12-17）更新
- 待实现：0 (0%)
- 需求→设计：22/22（100%）；需求→测试：22/22（100%）；规则→实现/测试：21/21（100%）
- 质量门禁：需求→设计 100%（阈值 100%）、需求→代码 100%（阈值 100%）、需求→测试 ≥90%（实际 100%）均通过；详见 `check/06-requirements-coverage.md`、`check/06-requirement-test-mapping.md`

## 追溯维度说明

1. **需求→工作包**：每个需求至少映射到 1 个工作包（阶段1 已完成）
2. **工作包→开发任务**：每个工作包归属到 1 个 TASK（阶段1 已完成）
3. **需求→设计文档**：每个需求对应的设计文档章节（阶段3 已补全）
4. **设计→代码**：每个设计项的实现位置（阶段3/4 已补全）
5. **需求→测试**：每个需求对应的测试用例（阶段6 已补全）

## 使用说明

1. **阶段1（PM）**：填充需求ID、名称、描述、优先级、WP编号、TASK编号 ✅
2. **阶段2/3（架构师）**：填充设计文档列 ✅
3. **阶段3（研发）**：填充后端代码、前端代码、移动端代码列 ✅
4. **阶段6（测试）**：填充测试用例列，更新覆盖状态 ✅（2026-12-17）
5. **阶段6（测试）**：生成需求覆盖率度量报告 ✅（`check/06-requirements-coverage.md`）

## 质量门禁

| 门禁 | 阈值 | 不达标处理 |
|------|------|-----------|
| 需求→设计覆盖率 | 100% | 回阶段3补全设计文档 |
| 需求→代码覆盖率 | 100% | 回阶段3补全代码实现 |
| 需求→测试覆盖率 | ≥90% | 回阶段6补测，3轮后用户确认 |
