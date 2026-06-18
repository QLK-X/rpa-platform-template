# 文档索引

本文件是项目唯一维护的开发规范索引。`starter_console_template/docs/DEVELOPMENT_INDEX.md` 只保留重定向说明，不再维护重复索引内容。

历史迁移资料放在 `archive_docs/`；`reusable_code/docs/` 是历史只读参考，不再维护。

## 当前有效文档

### 根目录规范

- `docs/CORE_RULES.md`：所有角色通用核心规则速查。**任何角色开始任务前先读本文件**。
- `docs/DEVELOPMENT_INDEX.md`：唯一开发规范索引，也就是本文档。
- `docs/DOCUMENT_PURPOSE_CATALOG.md`：给项目维护者查看的文档用途说明。
- `docs/AI_COLLABORATION_BOUNDARIES.md`：规范管理 AI、平台维护 AI、任务开发 AI、模块开发 AI 的并行协作边界。
- `docs/CONTEXT_KEY_GLOSSARY.md`：任务运行 context 的平台共享 key 白名单和模块 `provides_context` 命名规则。
- `docs/ZINIAO_AMAZON_DEV_EXPERIENCE.md`：紫鸟浏览器、Amazon Seller Central 后台、站点 URL、运行上下文和常见开发经验。
- `docs/INTERACTIVE_ELEMENT_CAPTURE_WORKFLOW.md`：交互式元素采集工作流。
- `docs/BROWSER_STATE_VERIFICATION_RULES.md`：浏览器状态验收规则。
- `docs/HTML_SAMPLE_GUIDE.md`：HTML 样本和元素证据整理规则。
- `docs/RPA_WORKFLOW_RULES.md`：RPA 流程、等待、重试、停止和状态处理规则。
- `docs/DATA_CRUD_RULES.md`：Excel/CSV/JSON/配置写入安全规则。
- `docs/DESIGN.md`：PySide6 UI 设计规范。
- `docs/EXPORTED_TASK_UI_GUIDE.md`：导出任务程序的标准布局、样式、组件覆盖和预览验收规范。

### 平台模板规范

- `starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md`：业务模块开发规范。
- `starter_console_template/docs/MODULE_EXECUTION_GUIDE.md`：统一 `ModuleExecutor`、无 UI CLI 调试、config/context、退出码、日志、停止和高风险授权规范。
- `starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md`：任务 AI 开发、任务导出兼容、模块上下文传递和交付规范。
- `starter_console_template/docs/TASK_WORKFLOW_GUIDE.md`：任务 JSON、任务步骤、上下文引用和任务流程运行规则。
- `starter_console_template/docs/CHROME_EXTENSION_BRIDGE_GUIDE.md`：普通 Chrome 插件桥接操作规范，记录 `state`、`scan`、`find`、`input`、`click`、`hover`、`hover_text`、`highlight` 等现有能力、selector 唯一性验证、元素确认闭环及 hover 合成事件限制。
- `starter_console_template/docs/DEVELOPMENT_INDEX.md`：重定向到本文件；不再维护独立索引内容。

## 按角色先读

所有角色都先读 `docs/CORE_RULES.md`。如果当前任务/工作存在 `docs/task_progress/<task_id_or_topic>.md`，先读该文件了解已有进度和待办，再按角色读取以下文档：

- 规范管理 AI：`docs/DEVELOPMENT_INDEX.md`、`docs/AI_COLLABORATION_BOUNDARIES.md`，再按需读取相关规范。只改文档和索引，不改平台、任务、模块或导出包代码。
- 平台维护 AI：`docs/DEVELOPMENT_INDEX.md` 和 `docs/AI_COLLABORATION_BOUNDARIES.md`；涉及模块运行入口、CLI、任务引擎或导出执行能力时，读 `starter_console_template/docs/MODULE_EXECUTION_GUIDE.md`。只维护平台能力，不修改任务、模块或导出子任务产物。
- 任务开发 AI：`starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md`、`starter_console_template/docs/TASK_WORKFLOW_GUIDE.md`、`starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md`、`starter_console_template/docs/MODULE_EXECUTION_GUIDE.md` 和 `docs/AI_COLLABORATION_BOUNDARIES.md`；涉及紫鸟或 Amazon 后台时读 `docs/ZINIAO_AMAZON_DEV_EXPERIENCE.md`。
- 模块开发 AI：`starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md`、`starter_console_template/docs/MODULE_EXECUTION_GUIDE.md` 和 `docs/AI_COLLABORATION_BOUNDARIES.md`；涉及页面动作时读采集和浏览器状态验收规范；涉及紫鸟或 Amazon 后台时读 `docs/ZINIAO_AMAZON_DEV_EXPERIENCE.md`。

## 按场景先读

| 场景 | 先读 |
|---|---|
| 任何任务开始前 | `docs/CORE_RULES.md` |
| 接手已有任务/工作 | `docs/task_progress/<task_id_or_topic>.md`（如存在） |
| 不确定某文档用途 | `docs/DOCUMENT_PURPOSE_CATALOG.md` |
| 多 AI 并行开发 / 确认角色边界 | `docs/AI_COLLABORATION_BOUNDARIES.md` |
| 开发业务模块 | `starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md` |
| 后台运行 / CLI / 统一执行器 / 风险授权 | `starter_console_template/docs/MODULE_EXECUTION_GUIDE.md` |
| 以任务维度开发 / 导出子任务 | `starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md` |
| 创建或调整任务流程 | `starter_console_template/docs/TASK_WORKFLOW_GUIDE.md` |
| 操作普通 Chrome 已登录页面 | `starter_console_template/docs/CHROME_EXTENSION_BRIDGE_GUIDE.md` |
| 操作紫鸟或 Amazon 后台 | `docs/ZINIAO_AMAZON_DEV_EXPERIENCE.md` |
| 采集网页元素 / 写 selector | `docs/HTML_SAMPLE_GUIDE.md`、`docs/INTERACTIVE_ELEMENT_CAPTURE_WORKFLOW.md` |
| 浏览器状态验收 | `docs/BROWSER_STATE_VERIFICATION_RULES.md` |
| 设计模块 context 传递 / 排查 key 冲突 | `docs/CONTEXT_KEY_GLOSSARY.md` |
| Excel / CSV / JSON 写入 | `docs/DATA_CRUD_RULES.md` |
| 修改 PySide6 界面 | `docs/DESIGN.md` |
| 调整导出任务 UI | `docs/EXPORTED_TASK_UI_GUIDE.md` |

## 重要边界

- 代码修改前确认、ModuleExecutor 唯一入口、selector 隔离、高风险授权、数据写入安全、导出产物边界和仓库提交纪律见 `docs/CORE_RULES.md`。
- 平台 AI 不得修改 `starter_console_template/modules/`、`starter_console_template/config_data/tasks/` 或 `exported_tasks/` 中的业务代码和配置。
- 平台 AI 可以只读检查任务、模块和导出包，也可以通过平台导出器重新生成导出包，但不得手工修补导出产物。
- 子任务故障优先修复导出器和公共运行能力；无法仅靠平台能力解决时，由平台 AI 向用户说明兼容缺口，用户再决定是否调用任务 AI。

## 历史与只读参考

- `archive_docs/`：历史迁移和旧方案归档，需要回看平台起源或旧规则来源时再读。
- `reusable_code/docs/`：历史只读参考，不再维护，不作为当前规范来源。
