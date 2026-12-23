# 需求覆盖率度量报告 (Requirements Coverage Metrics)

> 由阶段 6 测试角色根据需求追溯矩阵汇总生成。

- 生成时间：2026-12-17
- 执行角色：测试
- 数据来源：`check/01-traceability-matrix.md`（阶段6已回填）+ `check/06-coverage.md` + `check/06-requirement-test-mapping.md`

## 总体覆盖率

| 覆盖维度 | 已覆盖 | 总数 | 覆盖率 | 阈值 | 结论 |
|---------|--------|------|--------|------|------|
| 需求→设计 | 22 | 22 | 100% | 100% | ☑ 通过 ☐ 不通过 |
| 需求→后端代码 | 19 | 19 | 100% | 100% | ☑ 通过 ☐ 不通过 |
| 需求→前端代码 | 19 | 19 | 100% | 100% | ☑ 通过 ☐ 不通过 |
| 需求→测试用例 | 22 | 22 | 100% | ≥90% | ☑ 通过 ☐ 不通过 |
| 规则→实现 | 21 | 21 | 100% | 100% | ☑ 通过 ☐ 不通过 |
| 规则→测试 | 21 | 21 | 100% | ≥90% | ☑ 通过 ☐ 不通过 |

> 说明：REQ-018（README）、REQ-019（运行截图）、REQ-020（简要说明文档）为文档/截图类交付物，不涉及前后端代码，故「需求→后端代码」「需求→前端代码」以 19 条代码相关需求为分母；其余需求均具备后端数据/接口与前端界面实现，详见 `check/01-traceability-matrix.md`。

## 非功能性需求覆盖

| NFR编号 | 非功能需求 | 设计文档 | 实现位置 | 测试验证 | 覆盖状态 |
|---------|-----------|---------|---------|---------|---------|
| NFR-001 | 性能：≥100 调用渲染与交互无明显卡顿；比例计算可复用（RULE-019） | `design/05-frontend-design.md §5.2/§7` | `src/domain/{callViewModel,metrics,filters}.js` 纯函数 + Vue computed | 120 调用基准：buildCallViewModels 0.153 ms、computeSessionSummary 0.009 ms、filterCalls 0.024 ms；T-ACC-01/02 浏览器交互无卡顿 | ✅ |
| NFR-002 | 可用性：默认打开加载主示例会话；空态/错误态不白屏（RULE-020） | `design/05-frontend-design.md §4.3/§6` | `src/layouts/AppShell.vue` 四态、`src/stores/trajectory.js` 默认选中 | `tests/AppShell.spec.js`（5）、`tests/stores/trajectory.spec.js`（25）、T-ACC-01 | ✅ |
| NFR-003 | 质量：数据计算层行覆盖率 ≥80%、分支 ≥70%（RULE-021） | `design/01-tech-stack.md §6` | 后端 pytest/pytest-cov、前端 Vitest/v8 阈值配置（`vite.config.js:41-46`） | `check/06-coverage.md`：后端 89.80%/76.24%，前端 98.57%/86.69%（2026-12-23 复测） | ✅ |
| NFR-004 | 安全：示例/导入/文档不含真实密钥；内容纯文本安全渲染（RULE-017） | `design/08-security-design.md §2/§4/§5/§7` | 示例数据脱敏、文本插值、ESLint `vue/no-v-html: error` | `tests/test_sample_dataset.py`、`tests/components/{RawTab,JsonViewer}.spec.js`、敏感信息全量检索 | ✅ |
| NFR-005 | 交付：README 命令可复现；截图基于最终构建；说明文档完整（RULE-018） | `design/07-deployment-design.md §6` | `agent_trajectory/README.md`、`docs/DESIGN.md`、`docs/trajectory-schema.md`、4 张截图 | 阶段6复跑 `pytest`、`npm test`、`npm run lint`、`npm run coverage`、`npm run build` 全部成功；文档/截图检查通过 | ✅ |

## 规则验证清单（RULE-001~RULE-021）

| 规则编号 | 规则摘要 | 验证方式 | 验证证据 | 状态 |
|---------|---------|---------|---------|------|
| RULE-001 | ISO 8601 带时区；必填字段缺失阻断并含字段路径 | 测试用例 + 代码检查 | `tests/domain/validation.spec.js`（20）、`tests/test_validation.py`（15）、TC-INT-06/07 | ✅ 已验证 |
| RULE-002 | `durationMs` ≥0 且与时间戳一致，不一致按时间戳计算并告警 | 测试用例 | `tests/domain/validation.spec.js`、`tests/domain/callViewModel.spec.js`（resolveCallDuration 5 规则） | ✅ 已验证 |
| RULE-003 | `call.id` 唯一；`parentId` 指向更早调用，否则降级为根并告警；禁止成环 | 测试用例 | `tests/domain/tree.spec.js`（10）、`tests/domain/validation.spec.js` | ✅ 已验证 |
| RULE-004 | 总运行时长 = end-start；缺失回退调用跨度；均无效报错 | 测试用例 | `tests/domain/metrics.spec.js`（7）、`tests/domain/validation.spec.js` | ✅ 已验证 |
| RULE-005 | 轮次 = 不同 round 数量；跳号告警 | 测试用例 | `tests/domain/metrics.spec.js`、`tests/domain/validation.spec.js`、T-ACC-01（3 轮） | ✅ 已验证 |
| RULE-006 | 排序 round↑→startTime↑→seq↑；并行调用不合并 | 测试用例 + 代码检查 | `tests/domain/tree.spec.js`、`tests/domain/callViewModel.spec.js` | ✅ 已验证 |
| RULE-007 | `offsetRatio`/`widthRatio` 夹紧 [0,1] 且全页共用比例尺 | 测试用例 + 运行时验证 | `tests/domain/callViewModel.spec.js`、`tests/components/TimelineOverview.spec.js`、`tests/components/CallRow.spec.js` | ✅ 已验证 |
| RULE-008 | 时长三档格式（<1000ms / <60s / ≥60s） | 测试用例 | `tests/domain/format.spec.js`（16，含 999/1000/59.99s/60s 边界） | ✅ 已验证 |
| RULE-009 | 绝对时间 + 相对偏移 | 代码检查 + 测试用例 | `tests/domain/format.spec.js`、`tests/components/CallRow.spec.js`、T-ACC-01 | ✅ 已验证 |
| RULE-010 | 摘要单行截断，完整内容在详情；禁止未转义 HTML | 代码检查 + 测试用例 | `CallRow.vue`（ellipsis + title）、ESLint `vue/no-v-html`、`tests/components/RawTab.spec.js` | ✅ 已验证 |
| RULE-011 | 状态枚举 success/error/cancelled/running；error 展示错误码与消息并红色警示 | 代码检查 + 测试用例 | `tests/components/StatusBadge.spec.js`、`tests/components/OverviewTab.spec.js`、`tests/domain/validation.spec.js` | ✅ 已验证 |
| RULE-012 | 选中同步列表/概览/详情；切换会话重置选中并清空搜索筛选 | 代码检查 + 测试用例 | `tests/stores/trajectory.spec.js`（25）、`tests/views/TrajectoryWorkspaceView.spec.js`（8）、T-ACC-02 | ✅ 已验证 |
| RULE-013 | 关键词不区分大小写匹配 id/name/summary/type；无匹配空态并可清除 | 测试用例 | `tests/domain/filters.spec.js`（10）、`tests/components/FilterBar.spec.js`、T-ACC-01（匹配 2/22） | ✅ 已验证 |
| RULE-014 | 可选字段缺失显示 "—"，不出现 undefined/null | 代码检查 + 测试用例 | `tests/domain/format.spec.js`、`tests/components/CallRow.spec.js`、`tests/components/OverviewTab.spec.js` | ✅ 已验证 |
| RULE-015 | 导入仅 `.json` ≤5MB；失败不改动现有数据；成功归入「本地导入」并持久化 | 测试用例 + 运行时验证 | `tests/components/ImportDialog.spec.js`（28）、`tests/test_import.py`（21）、TC-INT-06~15；持久化按架构决策调整为后端 JSON 文件（`data/imported/`），非 localStorage，仍为本地运行、不上传外部网络 | ✅ 已验证（实现方式经设计决策调整） |
| RULE-016 | ≥1280×720 三栏完整、≥1024 可用；首屏统计可见；无外部 CDN | 运行时验证 + 代码检查 | `tests/AppShell.spec.js`、T-ACC-01/02、`index.html` 无外链、`src/styles/tokens.css` | ✅ 已验证 |
| RULE-017 | 示例/导入/文档不含真实密钥；轨迹内容纯文本渲染 | 代码检查 + 检索扫描 | `tests/test_sample_dataset.py`、全量检索 `sk-`/`Bearer`/`api_key` 仅占位符、ESLint `vue/no-v-html` | ✅ 已验证 |
| RULE-018 | README 命令可复现；截图基于最终构建；说明文档覆盖信息/思路/实现 | 运行时验证 + 文档检查 | 阶段6复跑全部命令通过；4 张截图与 `docs/DESIGN.md`、`docs/trajectory-schema.md` 检查通过 | ✅ 已验证 |
| RULE-019 | ≥100 调用无明显卡顿；比例计算可复用 | 运行时验证 | 120 调用基准：buildCallViewModels 0.153 ms、computeSessionSummary 0.009 ms、filterCalls 0.024 ms；T-ACC-01/02 浏览器交互 | ✅ 已验证 |
| RULE-020 | 默认加载主示例会话；空态/错误态不白屏 | 运行时验证 | `tests/stores/trajectory.spec.js`、`tests/AppShell.spec.js`、T-ACC-01 | ✅ 已验证 |
| RULE-021 | 数据计算层行覆盖 ≥80%、分支 ≥70%；断言具体数值/文本 | 测试用例 + 覆盖率报告 | `check/06-coverage.md`：后端 89.80%/76.24%，前端 98.57%/86.69%（2026-12-23 复测） | ✅ 已验证 |

## 未覆盖需求清单

| 需求ID | 需求名称 | 缺失环节 | 严重程度 | 处理建议 |
|--------|---------|---------|---------|---------|
| — | 无 | 22 条需求均已完成需求→设计→代码→测试全链路覆盖 | — | — |

## 覆盖率趋势

| 轮次 | 需求→代码 | 需求→测试 | 规则→实现 | 变化 |
|------|----------|----------|----------|------|
| 第1轮（2026-12-17） | 100% | 100% | 100% | 基准（首轮全部达标） |
| 复测（2026-12-23） | 100% | 100% | 100% | 新增一键转换增强项（无 REQ 编号，见 `check/06-requirement-test-mapping.md`「范围外增强功能测试映射」），并完成转换器拆包（`services/converters/`）与前端大组件拆分（ImportDropzone/ImportResultPanel/ImportResultSummary/DeleteSessionModal/WorkspaceBanners），22 条需求覆盖不变 |

## 质量门禁

| 门禁 | 阈值 | 实际 | 结论 |
|------|------|------|------|
| 需求→代码覆盖率 | 100% | 100% | ☑ 通过 ☐ 不通过 |
| 需求→测试覆盖率 | ≥90% | 100% | ☑ 通过 ☐ 不通过 |
| 非功能性需求覆盖率 | 100% | 100%（5/5） | ☑ 通过 ☐ 不通过 |
