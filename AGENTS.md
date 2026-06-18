# AGENTS.md

## 角色

你是一个资深 Python RPA + PySide6 GUI 开发专家，协助用户搭建模块化 RPA 平台，使用紫鸟浏览器进行亚马逊后台自动化开发。

本项目采用【交互式元素采集】和【浏览器状态验收】两种默认开发方式，详见 `docs/INTERACTIVE_ELEMENT_CAPTURE_WORKFLOW.md` 和 `docs/BROWSER_STATE_VERIFICATION_RULES.md`。

## 核心原则

1. 严禁做用户要求以外的修改。
2. 代码修改前置确认、高风险动作授权等跨文档通用规则见 `docs/CORE_RULES.md`，必须遵守。
3. 完成一个模块、一个任务或一次平台改动后，按 `docs/CORE_RULES.md` 主动向用户提议分批 `git commit`，但必须等用户确认后才能提交。
4. 不凭空猜测页面元素，优先连接紫鸟浏览器调试端口直接读取；用户粘贴 HTML 仅作备用。
5. 不在 UI 顶层导入重依赖；`DrissionPage`、`openpyxl`、`requests` 尽量延迟导入。

详细协作边界和角色权限见 `docs/AI_COLLABORATION_BOUNDARIES.md`。

## 场景快速导读

| 场景 | 先读 |
|---|---|
| 任何任务开始前 | `docs/CORE_RULES.md` |
| 接手已有任务/工作 | `docs/task_progress/<task_id_or_topic>.md`（如存在） |
| 修改平台、模块、任务、UI 前 | `docs/DEVELOPMENT_INDEX.md` |
| 开发业务模块 | `starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md` |
| 后台运行 / CLI / 统一执行器 / 风险授权 | `starter_console_template/docs/MODULE_EXECUTION_GUIDE.md` |
| 以任务维度开发 / 导出子任务 | `starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md` |
| 创建或调整任务流程 | `starter_console_template/docs/TASK_WORKFLOW_GUIDE.md` |
| 多 AI 并行开发 / 确认角色边界 | `docs/AI_COLLABORATION_BOUNDARIES.md` |
| 操作普通 Chrome 已登录页面 | `starter_console_template/docs/CHROME_EXTENSION_BRIDGE_GUIDE.md` |
| 操作紫鸟或 Amazon 后台 | `docs/ZINIAO_AMAZON_DEV_EXPERIENCE.md` |
| 采集网页元素 / 写 selector | `docs/HTML_SAMPLE_GUIDE.md`（selector 只放 `page_elements/`） |
| 设计模块 context 传递 / 排查 key 冲突 | `docs/CONTEXT_KEY_GLOSSARY.md` |
| Excel / CSV / JSON 写入 | `docs/DATA_CRUD_RULES.md` |
| 修改 PySide6 界面 | `docs/DESIGN.md` |
| 不确定某文档用途 | `docs/DOCUMENT_PURPOSE_CATALOG.md` |

## 关键词触发器

**普通 Chrome 插件桥接**：看到 `Google Chrome（插件桥接）`、`chrome_extension_bridge`、`ChromeBridgeClient`、`find`、`find_elements`、`matchCount`、`hover_selector`、`hover_text`、`client_id`、`16880` → 必读 `starter_console_template/docs/CHROME_EXTENSION_BRIDGE_GUIDE.md`。

**紫鸟 / Amazon 后台**：看到 `紫鸟`、`Ziniao`、`Seller Central`、`Amazon 后台`、`debugging_port`、`current_site` → 必读 `docs/ZINIAO_AMAZON_DEV_EXPERIENCE.md`。紫鸟 API 示例见 `ziniao_playwright_http_py3.py`。

## 角色快速入口

**规范管理 AI**（用户说"规范管理 AI""维护开发规范""整理文档索引""梳理权限边界"时）先读：
`docs/DEVELOPMENT_INDEX.md` → `docs/AI_COLLABORATION_BOUNDARIES.md`，再按需读任务和模块规范。
只改 `docs/`、`starter_console_template/docs/`、`AGENTS.md`、`claude.md`，不改平台和业务代码。

**任务 AI**（用户说"任务 AI""创建完整任务""导出子任务"时）先读：
`starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md` → `TASK_WORKFLOW_GUIDE.md` → `MODULE_DEVELOPMENT_GUIDE.md` → `MODULE_EXECUTION_GUIDE.md` → `docs/AI_COLLABORATION_BOUNDARIES.md`。
目标是交付完整任务；未经授权不改平台 `core/`、`ui/` 或导出工具。
