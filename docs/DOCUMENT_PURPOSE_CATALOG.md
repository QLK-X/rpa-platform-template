# 文档用途清单

本文档主要给项目维护者查看，用于快速判断“哪个文档解决什么问题”。新 AI 接手项目时，仍应先读 `docs/DEVELOPMENT_INDEX.md` 判断入口；只有不确定某个 md 是否相关，或用户要求解释文档用途时，再查本文档。

本文档只记录文档用途，不替代具体规范，也不作为开发 AI 的默认必读清单。发现用途描述和文档内容不一致时，由规范管理 AI 同步更新。

## 顶层入口文件

| 文档 | 作用 | 什么时候读 | 最后核对日期 |
|---|---|---|---|
| `AGENTS.md` | 项目级 AI 行为入口，说明不同任务场景下应该先读哪些规范。 | 每次新 AI 接手项目、角色变化、开始模块/任务/规范整理前。 | 2026-06-15 |
| `claude.md` | Claude/Codex 使用的同类入口文件，内容应与 `AGENTS.md` 的关键规则保持同步。 | Claude/Codex 接手项目时。 | 2026-06-15 |

## 根目录当前有效规范

| 文档 | 作用 | 什么时候读 | 最后核对日期 |
|---|---|---|---|
| `docs/CORE_RULES.md` | 所有角色通用的核心规则速查（修改前确认、ModuleExecutor 唯一入口、selector 隔离、风险授权、数据写入安全、导出产物边界、仓库提交纪律）。 | **任何角色开始任务前先读**，其他文档中的同类规则均引用本文件。 | 2026-06-15 |
| `docs/DEVELOPMENT_INDEX.md` | 当前唯一维护的开发规范总索引和按角色先读入口。 | 不确定该读哪个规范时先读。 | 2026-06-15 |
| `docs/DOCUMENT_PURPOSE_CATALOG.md` | 每个文档用途说明和最后核对记录，主要给项目维护者查看。 | 需要快速判断某个 md 是做什么的，或做文档点名时。 | 2026-06-15 |
| `docs/AI_COLLABORATION_BOUNDARIES.md` | 规范管理 AI、平台维护 AI、任务开发 AI、模块开发 AI 的权限边界。 | 多 AI 并行、跨目录修改、角色切换、发现代码/规范冲突时。 | 2026-06-15 |
| `docs/CONTEXT_KEY_GLOSSARY.md` | 任务运行 context 的平台共享 key 白名单和模块 `provides_context` 命名规则。 | 新增或修改模块 `provides_context`、设计任务 context 传递、排查 context key 冲突时。 | 2026-06-15 |
| `docs/ZINIAO_AMAZON_DEV_EXPERIENCE.md` | 紫鸟浏览器和 Amazon Seller Central 后台开发经验手册。 | 开发紫鸟店铺浏览器、Amazon 后台、站点切换、调试端口、Seller Central 相关模块/任务前。 | 2026-06-15 |
| `docs/INTERACTIVE_ELEMENT_CAPTURE_WORKFLOW.md` | 交互式元素采集工作流，说明如何连接浏览器、探测元素、执行一步、记录一步，以及普通 Chrome 插件桥的 find/highlight/验收/固化闭环。 | 用户打开页面并让 AI 边操作边采集元素时。 | 2026-06-15 |
| `docs/BROWSER_STATE_VERIFICATION_RULES.md` | 浏览器状态验收规则，说明动作后如何用 URL、标题、DOM、状态文本验证是否成功。 | 写完代码、执行单步动作、运行模块后需要验证页面状态时。 | 2026-06-15 |
| `docs/HTML_SAMPLE_GUIDE.md` | HTML 样本和元素证据整理规范，强调最小充分证据。 | 保存 selector 依据、整理元素库、处理 shadow root/iframe/多语言证据时。 | 2026-06-15 |
| `docs/RPA_WORKFLOW_RULES.md` | RPA 流程、等待、重试、停止、动态上下文和运行状态规则。 | 写 runner、处理长循环、停止事件、模块间状态传递时。 | 2026-06-15 |
| `docs/DATA_CRUD_RULES.md` | Excel/CSV/JSON/配置写入安全规则。 | 任何数据、结果、配置写入前。 | 2026-06-15 |
| `docs/DESIGN.md` | PySide6 UI 设计规范。 | 修改平台 UI、页面布局、控件样式、日志/状态展示前。 | 2026-06-15 |
| `docs/EXPORTED_TASK_UI_GUIDE.md` | 导出任务程序的标准布局、样式、组件覆盖和预览验收规范。 | 调整导出任务包 UI、验收导出包界面效果前。 | 2026-06-15 |

## 任务进度记忆目录

| 文档或目录 | 作用 | 什么时候读 | 最后核对日期 |
|---|---|---|---|
| `docs/task_progress/` | 跨会话/跨平台交接用的轻量进度记忆目录，不是规范文档。 | 接手已有任务/工作前，如该目录下存在对应文件应先读。 | 2026-06-15 |
| `docs/task_progress/_TEMPLATE.md` | 任务进度记忆模板。 | 新增任务进度记录时参考。 | 2026-06-15 |

## 平台模板侧规范

| 文档 | 作用 | 什么时候读 | 最后核对日期 |
|---|---|---|---|
| `starter_console_template/docs/DEVELOPMENT_INDEX.md` | 模板侧索引重定向文件，不再维护独立索引内容；统一指向 `docs/DEVELOPMENT_INDEX.md`。 | 旧入口跳转时查看；实际索引以根目录 `docs/DEVELOPMENT_INDEX.md` 为准。 | 2026-06-15 |
| `starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md` | 模块开发规范，定义目录结构、`module.json`、runner 接口、元素证据和单模块运行规则。 | 新建或修改业务模块前。 | 2026-06-15 |
| `starter_console_template/docs/MODULE_EXECUTION_GUIDE.md` | 统一模块执行与无 UI 调试规范，定义 `ModuleExecutor`、CLI、config/context、退出码、结构化日志、停止、高风险授权和导出包执行一致性。 | 开发或维护模块执行器、后台调试 CLI、任务执行器、模块运行 UI、导出包运行器，或让 AI 无 UI 测试模块时。 | 2026-06-15 |
| `starter_console_template/docs/TASK_WORKFLOW_GUIDE.md` | 任务 JSON、任务步骤、上下文引用和任务流程运行规则。 | 创建、调整、运行任务流程前。 | 2026-06-15 |
| `starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md` | 任务 AI 开发规范，定义完整任务交付、模块组合、导出子任务包兼容和交付清单。 | 用户要求以任务为维度交付、组合多个模块或导出独立子任务包时。 | 2026-06-15 |
| `starter_console_template/docs/CHROME_EXTENSION_BRIDGE_GUIDE.md` | 普通 Chrome 插件桥接规范，包含 find、selector 唯一性、元素确认闭环、已有动作和机制限制。 | 操作普通 Chrome 已登录页面、`chrome_extension_bridge`、`find_elements`、`matchCount`、`client_id`、端口 `16880` 相关能力时。 | 2026-06-15 |

## 历史与只读参考

历史归档和只读参考文档不作为默认必读规范。只有需要回看平台来源、迁移背景或旧方案时再读。

| 文档或目录 | 作用 | 什么时候读 | 最后核对日期 |
|---|---|---|---|
| `archive_docs/MODULAR_AUTOMATION_PLATFORM_BLUEPRINT.md` | 早期模块化 RPA 平台蓝图。 | 需要理解平台起源、旧架构设想或迁移背景时。 | 2026-06-15 |
| `archive_docs/ZINIAO_BROWSER_AUTOMATION_DEV.md` | 早期紫鸟浏览器自动化开发说明。 | 需要回看旧版紫鸟自动化经验时；当前有效经验以 `docs/ZINIAO_AMAZON_DEV_EXPERIENCE.md` 为准。 | 2026-06-15 |
| `archive_docs/README_迁移说明.md` | 迁移包说明。 | 需要理解历史迁移文件和归档来源时。 | 2026-06-15 |
| `archive_docs/CLAUDE.md` | 旧 Claude Code 项目规范。 | 只在排查旧规则来源时参考。 | 2026-06-15 |
| `reusable_code/docs/` | 历史只读参考，不再维护，不作为当前规范来源。 | 只有需要回看早期可复用代码迁移说明或旧接入步骤时参考。 | 2026-06-15 |

## 维护规则

- 新增规范文档时，应同步更新本文档和 `docs/DEVELOPMENT_INDEX.md`。
- 新增模板侧规范时，应同步更新本文档和根目录 `docs/DEVELOPMENT_INDEX.md`；`starter_console_template/docs/DEVELOPMENT_INDEX.md` 只保留重定向，不再维护独立索引。
- 每交付 3~5 个模块后，规范管理 AI 应做一轮“文档点名”：对照当前代码、任务配置、模块结构和导出包规则，核实相关规范是否仍成立；发现过时内容时，应标注、更新或建议归档。
- 文档过期但仍有历史价值时，移动到 `archive_docs/`，并在本文档“历史与只读参考”中说明用途。
- `reusable_code/docs/` 已归类为历史只读参考，不再维护；不得把其中内容当作当前强制规范引用。
- 不要把临时想法写入本文档；只有已经确认的文档职责和维护规则才记录。
