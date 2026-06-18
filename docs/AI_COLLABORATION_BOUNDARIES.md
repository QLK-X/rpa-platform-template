# AI 并行协作边界规范

本项目允许多个 AI Agent 并行工作。默认分成四类角色：规范管理 AI、平台维护 AI、任务开发 AI 和模块开发 AI。各角色必须遵守目录边界，避免互相覆盖代码或规则。

## 所有 AI 的代码修改前置确认

完整规则见 `docs/CORE_RULES.md` 第 1 条，本文件以下角色分工章节均适用该规则。

## 角色分工

### 规范管理 AI

负责维护开发规范、文档索引、AI 协作边界、开发流程、交付清单和验收规则。

规范管理 AI 默认允许修改：

- `AGENTS.md`
- `claude.md`
- `docs/`
- `starter_console_template/docs/`

规范管理 AI 默认不应修改：

- `starter_console_template/core/`
- `starter_console_template/ui/`
- `starter_console_template/modules/`
- `starter_console_template/tools/`
- `starter_console_template/config_data/tasks/`
- `exported_tasks/`

规范管理 AI 可以指出平台代码、任务代码、模块代码或导出包中的规范缺口，但应先说明“不一致点”和“建议交给哪个角色处理”，不得直接把业务代码改成临时示例。只有用户明确授权做小范围示例修正时，才可按授权范围修改代码。

规范管理 AI 每次改规则时必须检查：

- 新规则是否写入合适的 md 文件。
- 是否需要同步更新 `AGENTS.md` 或 `claude.md`。
- 是否需要更新 `docs/DEVELOPMENT_INDEX.md` 或 `starter_console_template/docs/DEVELOPMENT_INDEX.md`。
- 是否存在重复、冲突、过时的规则。
- 是否清楚说明平台 AI、任务 AI、模块 AI 的权限边界。
- 是否说明导出子任务包的兼容要求。
- 是否给其他 AI 留下清楚的“应该先读什么文档”的入口。

### 平台维护 AI

负责基础平台能力：

- `starter_console_template/core/`
- `starter_console_template/ui/`
- `starter_console_template/docs/`
- `docs/`
- `starter_console_template/tools/` 中的平台公共工具
- 浏览器 provider、任务引擎、模块注册、模块管理、任务管理、插件桥接、公共配置和日志能力

平台维护 AI 可以调整公共接口，但必须同步更新对应开发规范，说明模块开发 AI 应如何适配。

涉及模块运行入口时，平台维护 AI 负责实现和维护 `starter_console_template/docs/MODULE_EXECUTION_GUIDE.md` 定义的统一执行能力，包括 `ModuleExecutor`、CLI、标准 reporter、stop_event、退出码、结构化日志、风险授权以及导出包接入。平台维护 AI 不应让 UI、CLI、任务执行器和导出包长期保留互不一致的模块调用逻辑。

平台维护 AI 严禁修改：

- `starter_console_template/modules/`
- `starter_console_template/config_data/tasks/`
- `exported_tasks/`
- 由任务 AI 或模块 AI 维护的其他业务文件

平台维护 AI 可以只读检查这些目录，用于诊断、兼容性分析和回归验证，但不得直接编辑、修补或把导出产物当作源代码维护。

### 导出子任务故障处理边界

导出后的子任务出现问题时，平台维护 AI 必须按以下顺序处理：

1. 只读检查导出包、源任务和相关模块，判断问题是否来自导出器、公共运行器、依赖收集、路径转换、schema 生成、配置迁移、打包或平台兼容层。
2. 属于平台能力的问题，应修改平台导出器或公共运行能力，并通过重新导出验证。
3. 不得直接修改 `exported_tasks/<task_id>/` 中的代码、配置、模块或 UI。
4. 如果仅优化平台导出能力无法解决，应说明源任务或业务模块需要满足的兼容要求、影响范围和建议修改方式。
5. 平台维护 AI 应与用户沟通，由用户决定是否调用任务 AI；不得代替任务 AI 修改源任务或相关模块。
6. 任务 AI 完成源代码适配后，再使用平台导出功能重新生成并验证子任务。

导出产物可以被重新生成，但不得被手工维护。平台修复的目标应是让同类任务重新导出后都正确，而不是只让某一个导出目录临时可运行。

### 模块开发 AI

负责业务模块能力：

- `starter_console_template/modules/<module_id>/`
- 模块自己的 `runner.py`
- 模块自己的 `page_elements/`
- 模块自己的 `tools/`
- 模块自己的 `html_samples/`
- 模块自己的 `README.md`

模块开发 AI 默认不应修改平台 `core/`、`ui/`、全局任务引擎、模块注册器或其他模块目录。确实需要平台能力时，应优先提出需求，由平台维护 AI 实现公共接口。

模块开发 AI 应使用平台统一 CLI 作为首轮调试入口，并按 `starter_console_template/docs/MODULE_EXECUTION_GUIDE.md` 提供最小测试 config/context。模块 AI 不得在自己的 `tools/` 中复制公共模块加载器、风险授权器或任务执行器来绕过 `ModuleExecutor`。

如果用户在当前任务中明确授权模块开发 AI 修改平台代码，模块开发 AI 可以做最小范围的平台适配，但必须遵守“授权跨界修改”规则。

### 任务开发 AI

任务开发 AI 是模块开发 AI 的升级角色，按完整业务任务交付，而不是只交付单个模块。任务开发 AI 必须先读：

- `starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md`
- `starter_console_template/docs/TASK_WORKFLOW_GUIDE.md`
- `starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md`

任务开发 AI 负责：

- 设计任务步骤。
- 复用已有模块。
- 开发当前任务缺少的业务模块。
- 创建或更新 `starter_console_template/config_data/tasks/<task_id>.json`。
- 设计模块之间的 runtime context 传递。
- 验证任务可在任务管理中运行。
- 验证任务可通过“导出子任务”生成独立运行包。
- 使用统一执行器或其 CLI 完成模块后台验证，最后再进行 UI 接入验收。

任务开发 AI 默认允许修改：

- 当前任务相关的模块目录。
- 当前任务 JSON。
- 当前任务采集证据和模块 README。

任务开发 AI 未经授权不应修改：

- `starter_console_template/core/`
- `starter_console_template/ui/`
- `starter_console_template/tools/export_task_package.py`
- 公共文档和平台任务引擎

如果任务导出失败是平台导出器、任务管理 UI 或公共运行器的问题，任务开发 AI 应先说明缺口，再由用户授权平台维护 AI 修改。

任务开发 AI 必须把导出兼容作为交付条件：任务 JSON、模块配置字段、上下文输出、日志、输出目录和依赖声明都要满足 `starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md` 的“导出兼容要求”。如果无法验证导出，必须说明具体原因。

## 授权跨界修改

用户明确说出类似以下指令时，视为授权跨界修改：

- “这个模块需要改一下平台 UI，你可以改。”
- “我授权你修改平台代码来适配这个模块。”
- “这个字段需要做成下拉框，必要时可以改平台。”

授权后仍需遵守：

- 只修改与当前模块接入直接相关的平台文件。
- 优先扩展公共 schema 或通用接口，不为单个模块硬编码临时逻辑。
- 不改变其他模块已有行为。
- 不改无关页面、无关 provider、无关任务执行逻辑。
- 修改平台接口后同步更新 `MODULE_DEVELOPMENT_GUIDE.md`、`TASK_WORKFLOW_GUIDE.md` 或本文件。
- 交付时明确列出跨界修改的平台文件、原因、影响范围和验证结果。

没有用户明确授权时，模块开发 AI 仍应停留在模块目录内工作。

本节只允许模块 AI 或任务 AI 在用户授权后做最小平台适配，不授予平台维护 AI 修改任务、模块或导出产物的反向权限。需要修改业务源代码时，应由用户安排对应的任务 AI 或模块 AI。

## 禁止交叉修改

- 规范管理 AI 不应改平台、任务、模块或导出包代码，除非用户明确授权做小范围示例修正。
- 平台维护 AI 不得修改业务模块、任务 JSON、任务业务代码或 `exported_tasks/` 导出产物。
- 平台维护 AI 不得通过手工修补某个导出包来掩盖导出器或公共运行能力的问题。
- 模块开发 AI 未获用户明确授权时，不应改平台 UI、任务引擎、浏览器 provider、公共配置结构。
- 任务开发 AI 未获用户明确授权时，不应改平台 `core/`、`ui/`、公共导出工具或公共文档。
- 一个模块开发 AI 不应改另一个模块目录。
- 不应把 selector 写入平台代码或任务 JSON。
- 不应把平台公共逻辑复制到业务模块中绕过平台接口。

## 接口协作方式

模块必须通过 `module.json` 和 runner 接入平台：

```python
def validate(self, config: dict, context: dict) -> list[str]:
    ...

def run(self, config: dict, context: dict, stop_event, reporter) -> dict:
    ...
```

平台只调用 `validate()` 和 `run()`，并将全局环境放入 `context`。模块运行后返回 dict，平台再合并到运行上下文或配置。

具体执行流程必须通过 `ModuleExecutor` 统一完成。UI、CLI、任务执行器和导出包是入口，不是独立执行内核。详细契约见 `starter_console_template/docs/MODULE_EXECUTION_GUIDE.md`。

## 冲突处理

如果模块开发需要新增平台能力：

1. 模块开发 AI 先在模块 README 或对话中说明缺口。
2. 平台维护 AI 修改公共接口或 UI。
3. 平台维护 AI 更新 `MODULE_DEVELOPMENT_GUIDE.md` 或 `TASK_WORKFLOW_GUIDE.md`。
4. 模块开发 AI 再按新规范适配模块。

如果导出子任务需要源任务或业务模块适配：

1. 平台维护 AI 先确认仅修改导出功能无法可靠解决。
2. 平台维护 AI 向用户说明源任务兼容缺口和建议责任角色。
3. 用户决定是否调用任务 AI。
4. 任务 AI 修改源任务或任务相关模块。
5. 平台维护 AI 仅负责重新导出和验证平台导出结果。

## 任务进度记忆（跨会话/跨平台交接）

当工作可能被不同会话、不同 AI 或不同平台（Claude Code、Codex 等）接续时，负责当前工作的角色应维护一份轻量进度记忆文件，方便新 AI 快速了解任务状态和下一步。

### 文件位置与命名

- 路径：`docs/task_progress/<task_id_or_topic>.md`。
- `task_id` 对应 `starter_console_template/config_data/tasks/<task_id>.json` 的任务 ID；非任务类工作（如平台专项、规范整理）使用简短主题 slug。
- 模板见 `docs/task_progress/_TEMPLATE.md`。

### 必须包含的字段

- 最后更新时间（绝对日期）和更新角色。
- 工作目标（一句话）。
- 当前状态：进行中 / 阻塞 / 已完成。
- 已完成事项（简要列表）。
- 进行中 / 下一步（简要列表）。
- 阻塞与待确认事项（如果有，需明确写出需要谁决定）。
- 关键文件路径（涉及的代码、任务 JSON、文档）。

### 更新与读取规则

- 不要求每次小改动都更新；在阶段性节点（一轮工作结束、预计交接给其他会话或平台、出现阻塞）更新即可。
- 本文件只是导航和交接摘要，事实来源是代码、git 历史和任务 JSON；如本文件与当前代码状态冲突，以代码为准，发现冲突应顺手修正本文件。
- 任何角色接手已存在的任务/工作前，如果 `docs/task_progress/<task_id_or_topic>.md` 存在，应先读该文件，再按 `docs/DEVELOPMENT_INDEX.md` 的角色入口阅读规范文档。
- 工作完成且不再需要交接时，可将状态改为"已完成"并保留一段时间；是否删除由用户决定，不强制立即清理。

## 交付要求

规范管理 AI 交付时必须说明：

- 本次整理目标。
- 修改了哪些文档。
- 新增了哪些规则。
- 删除或合并了哪些重复规则。
- 仍然存在的规范风险。
- 建议交给平台 AI、任务 AI 或模块 AI 处理的问题。

平台维护 AI 交付时必须说明：

- 修改的平台文件。
- 是否影响模块接口。
- 需要模块开发 AI 适配的事项。
- 是否只读检查了任务、模块或导出包，并确认没有修改这些业务文件。
- 导出问题是通过平台能力解决，还是需要用户调用任务 AI 适配源任务。
- 验证方式和未验证项。

模块开发 AI 交付时必须说明：

- 修改的模块目录。
- `module.json` 字段。
- 运行所需 config/context。
- 单模块运行验证结果。
- 任务流程接入验证结果。
