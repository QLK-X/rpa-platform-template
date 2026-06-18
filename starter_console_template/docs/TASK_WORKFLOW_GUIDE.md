# 任务流程开发规范

任务是由多个模块按顺序组成的可保存流程。任务用于让普通用户选择一个业务目标，而不是手动逐个运行模块。

每个任务步骤的模块加载、验证、运行、停止、风险授权、结果序列化和错误分类必须复用 `MODULE_EXECUTION_GUIDE.md` 定义的 `ModuleExecutor`。

## 任务目录

任务配置保存在：

```text
config_data/tasks/
```

每个任务一个 JSON 文件。

## 任务 JSON

```json
{
  "id": "publish_product_us",
  "name": "US 商品发布任务",
  "description": "打开店铺，切换 US 站点并执行商品发布。",
  "enabled": true,
  "export_field_overrides": {
    "optional_output_dir": {
      "required": false,
      "default": "",
      "placeholder": "留空则写入 outputs 目录",
      "help_text": "导出子任务中展示给最终用户的说明。"
    }
  },
  "steps": [
    {
      "id": "step_001",
      "module_id": "store_launch",
      "display_name": "打开 Xingzai 店铺",
      "enabled": true,
      "config": {
        "store_keyword": "Xingzai-US"
      },
      "on_failure": "stop"
    }
  ]
}
```

字段规则：

- `id`：任务稳定 ID，用于文件名和运行记录。
- `name`：用户可编辑显示名。
- `steps`：按顺序执行的模块步骤。
- `module_id`：必须对应模块管理中已注册模块。
- `display_name`：任务内步骤名称，可与模块默认名称不同。
- `config`：只保存该步骤的业务配置，不保存 selector。
- `on_failure`：步骤失败（且未被故障处理器恢复）后的处理策略，执行阶段已生效，见下方"失败策略"。
- `export_field_overrides`：可选的任务级导出字段覆盖，格式为 `{字段 key: {required, default, placeholder, help_text}}`；只保存与模块声明或平台自动推断不同的审核结果，旧任务缺失该字段时按空对象处理。

## 导出参数定制

导出 schema 的字段状态由平台统一计算，任务 AI 和模块 AI 不得手工维护导出包内的 `schema.json`：

1. 字段 key 位于模块 `requires_config` 时，基线为必填。
2. 字段存在非空 `default`，或 `placeholder` 去空白后以“留空”开头时，自动降级为非必填。
3. `ziniao_api_port`、`company`、`username`、`password`、`current_store_oauth` 固定必填，不接受任务级覆盖。
4. `password` 不开放默认值定制；其他字段可定制 `default`、`placeholder`、`help_text`。
5. 任务管理页点击「导出子任务」时必须先显示「导出参数定制」窗口，用户确认后再导出。
6. 审核结果中仅与模块声明或自动推断不同的项写入 `export_field_overrides`。
7. CLI 导出不弹交互窗口，直接读取任务 JSON 中已保存的 `export_field_overrides`，保证与 UI 导出一致。
8. 导出器必须让 `schema.json` 与 `settings.json` 使用同一份定制后的默认值。

字段 `label` 不开放任务级定制，仍由模块 `module.json` 维护。如果模块字段本身具有稳定的留空兜底语义，应从模块 `requires_config` 移除并保留在 `config_fields`；任务级 override 用于导出任务的最终用户体验，不替代模块声明修正。

## UI 编辑规则

- 添加模块步骤时，应支持按模块 ID、名称、显示名和描述搜索。
- 添加模块步骤时，应支持多选；批量添加的步骤顺序必须等于用户选择模块的顺序。
- 双击任务步骤应打开步骤配置窗口。
- 步骤配置窗口根据模块 `requires_config` 自动显示必填配置字段。
- 额外配置可以作为 JSON 对象保存到 `config`。
- 步骤名称、启用状态和失败策略都属于任务步骤配置。

## 步骤规则

- 禁用步骤运行时跳过。
- 模块不存在时，任务不可运行。
- 模块被停用时，任务不可运行或提示用户启用。
- 模块 `validate()` 不通过时，不执行该步骤。
- 任务执行器不得直接加载 runner 并调用 `run()`，应通过统一执行器执行每个步骤。
- 上一步输出合并到 runtime context，下一步从 context 读取。
- 步骤 `config` 可以使用 `${context_key}` 引用运行上下文中的值，例如 `${price_source_downloaded_file}`。任务执行前应把引用解析为当前 context 值。
- 模块 `run()` 返回的 dict 必须使用稳定、可读、可复用的 key，便于后续模块引用。

## 上下文

任务运行时共享上下文示例：

```json
{
  "browser_provider": "ziniao_api",
  "debugging_port": "23691",
  "current_store": "Xingzai-US",
  "current_site": "US",
  "current_home_url": "https://sellercentral.amazon.com/home",
  "current_business_url": ""
}
```

以上 key 是平台共享 key 白名单（实际还包含 `current_store_oauth`、`current_language`、`current_locale` 等，完整列表见根目录 `docs/CONTEXT_KEY_GLOSSARY.md`）。模块自定义的 `provides_context` 输出 key 不应与白名单重名，命名规则和例外情况同样见该文件。

## 失败策略

任务执行包含两层失败处理，均已在任务执行器中生效。

### 步骤级：on_failure

某个步骤失败、且未被下面的故障处理器恢复时，按该步骤的 `on_failure` 处理：

- `stop`：终止任务（默认）。
- `continue`：记录失败，继续执行下一步。
- `manual`：终止任务，并在错误信息中标注"失败策略为等待人工处理"。

### 任务级：failure_handlers（故障恢复）

`failure_handlers` 是任务级配置（与具体步骤无关），保存一组"故障处理模块"（`module.json` 中 `category: "failure_handler"`），按声明顺序应用于任意失败的步骤：

1. 步骤失败后，依次运行 `failure_handlers` 中的模块（不携带步骤 `config`）。
2. 模块 `run()` 返回 `recovery_applied: true` 才视为命中；返回 `false`、缺失该字段或运行异常都视为不适用，继续尝试下一个 handler。
3. 命中后，按该 handler 的 `max_retries` 重试原步骤；任意一次重试成功，该步骤视为完成，继续执行下一步。
4. 所有 handler 均未命中，或重试后仍失败，才进入上面的 `on_failure` 逻辑。

故障处理模块的契约（`category`、`run()` 返回 `recovery_applied`）见 `MODULE_DEVELOPMENT_GUIDE.md`。

## 运行记录

后续执行引擎应保存：

```text
logs/task_runs/YYYYMMDD_HHMMSS_task_id.json
logs/task_runs/YYYYMMDD_HHMMSS_task_id.log
```

记录内容：

- 任务 ID 和名称。
- 开始/结束时间。
- 每一步模块、配置、输出上下文。
- 状态、错误信息和最终结果。

任务日志可以保留任务级结构，但步骤状态、退出码和错误类型必须来自统一执行器。任务引擎不得把环境缺失、风险未授权或人工停止全部折叠成普通运行失败。

## AI 接入要求

- 新增任务必须复用已注册模块。
- 不允许在任务 JSON 写 selector。
- 不允许绕过 `ModuleExecutor` 或模块 `validate/run` 接口直接执行网页动作。
- 任务管理 UI 只负责创建、编辑、排序和保存任务。
- 任务执行引擎负责步骤编排和 context 合并，模块执行本身复用统一执行器，避免 UI 直接承载业务流程。

## 任务 AI 与导出适配

如果 AI 需要以完整业务任务为单位交付，包括开发模块、创建任务、验证运行和导出独立子任务包，必须先阅读 `TASK_AI_DEVELOPMENT_GUIDE.md`。本文件只定义任务 JSON 和任务运行规则，任务 AI 的职责、目录边界、导出兼容和交付要求见 `TASK_AI_DEVELOPMENT_GUIDE.md`。

任务 AI 创建或调整任务时，必须保证任务可以被导出为独立子任务包。导出包固定使用：

```text
config/settings.json
config/task.json
config/schema.json
logs/
outputs/
modules/
core/
page_elements/
```

任务 AI 必须遵守：

- 任务 ID 使用稳定英文 ID，不随中文显示名变化。
- 用户可配置字段必须来自模块 `requires_config` 和 `config_fields`。
- 导出 UI 默认只展示模块必填字段，以及任务步骤 `config` 中明确使用的可选字段；仅在模块中声明、但任务未使用的调试参数不得自动暴露给最终用户。
- 固定枚举值必须提供中文 `options`，不要要求普通用户手写 JSON。
- Excel 等输出文件参数使用 `type: "save_file"`；任务导出时不得保留开发电脑的绝对路径，空值由模块写入任务包自身的 `outputs/`。
- 模块需要自行生成时间戳文件名时，输出目录参数使用 `type: "select_directory"`；导出时同样不得携带开发电脑的绝对目录，留空默认写入任务包自身的 `outputs/`。
- 模块返回值必须是 JSON 可序列化 dict，并使用稳定 key。
- 后续步骤引用前序输出时使用 `${context_key}`。
- 业务输出默认写入 `outputs/` 或用户配置的目录。
- 日志通过 `reporter.log()` 输出，不直接依赖平台日志面板。
- 每个任务步骤应使用统一执行器，确保平台任务与 CLI 单模块测试的校验、停止、授权和错误语义一致。
- 模块不得硬编码 `starter_console_template/` 的绝对路径。
- 导出后必须检查独立 UI 能打开，`settings.json` 能覆盖任务步骤默认配置。
- 导出包必须包含一键打包脚本；生成的目录版 EXE 以 EXE 所在目录作为运行根目录，并在同级保留可写的 `config/`、`logs/`、`outputs/`。
- 包含 `store_launch` 的导出任务必须显示“目标店铺”下拉框和“刷新店铺列表”按钮。用户填写紫鸟登录信息后获取店铺列表，配置保存店铺名称与 `current_store_oauth`。
- 店铺启动优先按 OAuth 精确匹配；旧任务的 `store_keyword` 仅作为兼容回退，不应再要求独立程序用户手写店铺名称。
- 导出 UI 不得再次显示 `store_oauth` 或 `store_keyword` 输入框；它们属于店铺启动模块的内部兼容参数，由动态店铺选择器统一接管。

如果任务 AI 发现导出工具、任务管理 UI 或平台运行器缺少能力，应先说明平台缺口，获得用户授权后再由平台维护 AI 修改公共代码。

## 源任务与导出产物边界

- `starter_console_template/config_data/tasks/<task_id>.json` 和任务相关模块是业务源代码，由任务 AI 维护。
- `exported_tasks/<task_id>/` 是平台导出器生成的产物，不作为独立业务源代码维护。
- 平台 AI 可以读取任务和导出包进行诊断，但不得修改任务 JSON、任务相关模块或导出包。
- 导出包故障优先由平台 AI 修复导出器和公共运行能力，然后重新导出。
- 如果平台修复不足以解决，平台 AI 应向用户说明任务兼容缺口，由用户决定调用任务 AI 修改源任务。
- 禁止在旧导出包中持续打补丁后再反向同步到源任务。
