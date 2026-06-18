# 任务 AI 开发规范

任务 AI 是从“模块 AI”升级后的角色。它不再只负责写一个独立模块，而是以一个完整业务任务为交付单位：理解用户目标，设计任务流程，开发或接入所需模块，配置任务步骤，验证平台运行，并确保该任务可以导出为独立子任务包。

## 修改前确认

完整规则见根目录 `docs/CORE_RULES.md` 第 1 条。任务 AI 的方案还应包括：任务步骤设计、模块复用或新增情况、上下文（context）设计、导出影响。

## 适用场景

当用户说“开发一个任务”“把这个业务流程做出来”“这个任务后续要导出成子程序”“基于已有模块组合一个流程”“让别的 AI 以任务维度开发”时，应按本规范工作。

任务 AI 必须同时阅读：

- `starter_console_template/docs/TASK_WORKFLOW_GUIDE.md`
- `starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md`
- `starter_console_template/docs/MODULE_EXECUTION_GUIDE.md`
- `starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md`
- 根目录 `docs/AI_COLLABORATION_BOUNDARIES.md`

如果任务要操作紫鸟或普通 Chrome 页面，还必须按场景阅读浏览器和采集规范。

## 任务 AI 的职责

任务 AI 负责：

- 把用户目标拆成可执行任务步骤。
- 复用已有模块，必要时开发新的业务模块。
- 为每个模块声明清晰的 `requires_config`、`config_fields`、`requires_context`、`provides_context`。
- 在 `config_data/tasks/` 中创建或更新任务 JSON。
- 在任务管理 UI 中验证任务可以运行。
- 先通过统一 CLI 完成相关模块的无 UI validate/run 调试，再进行任务管理 UI 接入验收。
- 验证任务可以被导出为独立子任务包。
- 确保导出包里的 UI、配置、日志、输出目录命名符合规范。

任务 AI 默认不负责：

- 修改平台核心架构。
- 修改浏览器 provider。
- 修改任务导出器、任务管理 UI、模块注册器等平台公共代码。

如果任务开发确实需要平台能力变更，必须先向用户说明原因，并获得明确授权。

平台 AI 不负责修改任务源代码、任务相关模块或导出后的子任务产物。任务 AI 应把源任务及其相关模块视为唯一业务来源；导出包不得作为独立分支持续手工维护。

## 允许修改范围

默认允许：

```text
starter_console_template/modules/<task_related_module>/
starter_console_template/config_data/tasks/<task_id>.json
html_samples/interactive_runs/
starter_console_template/page_elements/        # 仅当该任务采用公共页面对象，并且项目已有此约定
```

`html_samples/interactive_runs/` 只用于任务开发期间的临时元素采集流水。任务交付前，任务 AI 应把当前任务仍有价值的页面证据合并到相关模块的 `html_samples/<flow>.md` 或任务说明中，避免导出包和后续上下文携带大量重复 HTML。

需要用户明确授权后才允许：

```text
starter_console_template/core/
starter_console_template/ui/
starter_console_template/tools/export_task_package.py
starter_console_template/docs/
docs/
AGENTS.md
```

禁止：

- 未授权修改其他任务无关模块。
- 未授权修改平台 UI 或任务引擎。
- 在任务 JSON 中写 selector。
- 把本机绝对路径硬编码进模块代码。
- 把平台 `config_data/settings.json` 当作导出包运行时的唯一配置来源。
- 为纯数据处理、日志清理、文件整理等无网页元素步骤强行生成元素采集 Markdown。

## 推荐工作流程

### 1. 任务定义

先用简短文本确认：

- 任务名称。
- 任务目标。
- 输入参数。
- 输出结果。
- 需要打开的浏览器类型。
- 是否需要导出独立子任务。
- 是否涉及真实提交、删除、发布、价格、库存、广告预算等高风险动作。

高风险动作必须先获得用户确认。

### 2. 流程设计

将任务拆成步骤，每一步必须对应一个已注册模块或待开发模块。

示例：

```text
1. 日志自动清理
2. 浏览器启动
3. 店铺启动
4. 改价源数据自动下载
5. 下载结果处理
6. 浏览器关闭
```

任务步骤只描述业务流程，不保存网页 selector。

### 3. 模块接入

每个模块必须满足平台接口：

```python
def validate(self, config: dict, context: dict) -> list[str]:
    ...

def run(self, config: dict, context: dict, stop_event, reporter) -> dict:
    ...
```

模块的实际加载、校验和运行应通过 `ModuleExecutor` 完成。任务 AI 不得为了测试方便在任务目录中复制公共执行逻辑。

模块必须通过 `module.json` 暴露普通用户可配置字段，避免让用户写 JSON。

```json
{
  "requires_config": ["download_dir", "target_sites"],
  "config_fields": {
    "download_dir": {
      "label": "下载目录",
      "placeholder": "例如：D:\\downloads\\amazon_price_source",
      "help_text": "下载文件保存目录"
    },
    "target_sites": {
      "type": "multi_select",
      "label": "目标站点",
      "default": "US",
      "options": [
        {"value": "", "label": "仅当前站点"},
        {"value": "US", "label": "美国 US"}
      ]
    }
  }
}
```

字段要求：

- `label` 用中文。
- 有固定选项时必须用 `options`，不要让用户手写枚举值。
- 需要多选时使用 `type: "multi_select"`，平台会显示搜索框、全选和清空按钮；默认值用英文逗号分隔字符串，保存值仍为英文逗号分隔字符串。
- `value` 是程序使用的稳定值。
- `label` 是普通用户看到的中文文案。

### 4. 上下文设计

任务 AI 必须设计模块之间的数据传递。

模块返回的 dict 会进入 runtime context，后续步骤可以用 `${context_key}` 引用。

命名规则：

- key 使用英文小写加下划线。
- 与模块强相关的输出建议加模块前缀。
- 输出路径必须返回实际文件或目录路径。
- 多文件输出建议返回 JSON 可序列化列表，或返回 manifest 文件路径。

示例：

```python
return {
    "price_source_download_dir": str(download_dir),
    "price_source_downloaded_file": str(latest_file),
    "price_source_sites": ",".join(sites),
}
```

后续步骤配置示例：

```json
{
  "input_file": "${price_source_downloaded_file}",
  "output_dir": "${price_source_download_dir}"
}
```

## 导出兼容要求

任务 AI 开发的任务必须能被导出为独立子任务包。

导出包是由源任务、相关模块和平台导出器共同生成的产物，不是新的业务源代码。导出包出现问题时：

1. 先由平台 AI 检查并优化导出器、公共运行器、依赖收集、路径转换、配置/schema 生成和打包能力。
2. 平台 AI 不得直接修改 `exported_tasks/` 中的产物。
3. 如果平台能力无法单独解决，平台 AI 应向用户说明源任务或模块需要满足的兼容要求。
4. 用户决定调用任务 AI 后，由任务 AI 修改源任务或任务相关模块。
5. 修改完成后重新导出，不在旧导出包上继续打补丁。

当前导出包目录规范：

```text
exported_tasks/<task_id>/
├─ app.py
├─ task_runner.py
├─ build.py
├─ 一键打包.bat
├─ requirements.txt
├─ README.md
├─ config/
│  ├─ settings.json
│  ├─ task.json
│  └─ schema.json
├─ logs/
├─ outputs/
├─ core/
├─ modules/
└─ page_elements/
```

导出兼容规则：

- 模块代码不得依赖 `starter_console_template/` 的绝对路径。
- 运行时目录必须以 `Path.cwd()` 或模块收到的配置为基础。
- 日志写入只能通过 `reporter.log()` 或导出包自己的 `logs/`。
- 输出文件默认写入用户配置目录；没有配置时可写入导出包 `outputs/`。
- 由模块自动生成固定规则文件名时，任务参数应使用输出目录字段，并在 `module.json` 声明 `type: "select_directory"`；不要让用户选择或修改最终文件名。
- 配置字段必须能进入 `config/schema.json`，由独立 UI 渲染。
- 模块 `run()` 返回值必须 JSON 可序列化。
- 导出包应携带或复用统一执行器能力，保持与平台 CLI 相同的 validate、退出码、停止和高风险授权语义。
- 不要在模块导入阶段启动浏览器、读取大文件或连接网络。
- 需要依赖的第三方库必须写入模块 README，并提醒平台维护 AI 更新导出依赖策略。
- 导出包不应依赖 `interactive_runs/` 历史流水；如需要随包保留页面证据，应保留精简 `html_samples/<flow>.md`。
- 每个导出包必须携带 `build.py` 和 `一键打包.bat`。`build.py` 负责检查依赖、收集动态模块入口、调用 PyInstaller，并生成目录版 EXE。
- EXE 必须以自身所在目录作为运行根目录。可写的 `config/`、`logs/` 和 `outputs/` 不得写入 PyInstaller 内部临时目录。
- 打包结束后，任务配置、模块清单和页面对象应复制到 EXE 同级目录，便于配置、日志、输出和模块发现正常工作。
- PyInstaller `onedir` 产物中的业务模块固定放在 EXE 同级 `modules/`；运行器必须显式扫描该目录并把初始化得到的固定模块列表传给 `ModuleExecutor`，不得依赖当前工作目录或 `_internal/core/module_registry.py` 的位置。
- 独立任务启动前必须完成模块预检。缺少任务步骤模块、模块未启用或 entry 无法加载时，应在执行任何业务动作前停止，并记录扫描目录、缺失模块 ID、已发现模块 ID 和入口错误。
- 业务模块不得为了规避 onedir 模块发现问题被硬编码进平台 built-in 清单。
- 任务包含紫鸟 `store_launch` 时，导出 UI 自动提供动态店铺列表。任务 AI 不得把某台电脑上的 `browserOauth` 固化到任务 JSON；用户选择结果只保存在独立程序自己的 `config/settings.json`。

## 命名规范

任务 ID：

- 使用英文小写、数字、下划线或短横线。
- 稳定，不随显示名称变化。
- 示例：`amazon_price_source_download`

任务名称：

- 使用中文业务名称。
- 示例：`自动批量下载亚马逊改价源数据`

模块 ID：

- 使用英文小写加下划线。
- 示例：`price_source_data_download`

配置文件：

- 平台任务保存在 `starter_console_template/config_data/tasks/<task_id>.json`。
- 导出任务保存在 `exported_tasks/<task_id>/config/task.json`。
- 导出运行配置保存在 `exported_tasks/<task_id>/config/settings.json`。
- 导出 UI schema 保存在 `exported_tasks/<task_id>/config/schema.json`。

日志和输出：

- 平台运行日志由平台任务引擎管理。
- 导出包运行日志写入 `exported_tasks/<task_id>/logs/`。
- 导出包业务输出优先写入 `exported_tasks/<task_id>/outputs/` 或用户配置的输出目录。

## 验证清单

任务 AI 交付前必须尽量完成：

- `module.json` 可被模块管理识别。
- `tests/min_config.json` 和 `tests/min_context.json` 已提供，或明确说明模块不可独立运行。
- 统一 CLI 的 `describe --json`、`validate` 和 `run` 验证已完成，或说明平台能力尚未落地。
- 任务 JSON 可被任务管理加载。
- 任务步骤顺序正确。
- 任务 JSON 改动后运行 `python tools/validate_task_context.py config_data/tasks/<task_id>.json`，确认无 unresolved context key、未注册模块或 failure_handler 契约问题。
- 每个需要配置的模块都有中文字段 UI。
- 任务管理中可以保存任务。
- 任务管理中可以启动任务，或说明无法真实运行的原因。
- 可以点击“导出子任务”生成导出包。
- 导出包包含可直接运行的 `build.py`，且 `python build.py --skip-install` 可以完成打包。
- 导出包 `py_compile` 通过。
- 导出包 UI 能打开，能读取 `config/settings.json`。
- 导出包运行配置能覆盖任务步骤默认配置。
- 浏览器动作完成后按浏览器状态验收规则验证结果。
- 涉及网页元素的模块已合并精简元素证据；无网页元素的步骤已说明不需要采集 Markdown。

如果无法做真实浏览器验证，必须说明缺少的环境，例如未登录、未打开店铺、缺少调试端口、用户未确认高风险动作。

如果平台 AI 反馈源任务存在导出兼容缺口，任务 AI 应只修改源任务 JSON、任务相关模块和相关业务证据，再交由平台重新导出。任务 AI 也不应直接维护旧的 `exported_tasks/` 产物。

## 交付说明模板

任务 AI 完成后应报告：

```text
任务名称：
任务 ID：
新增/修改模块：
任务步骤：
用户可配置字段：
模块上下文输出：
导出兼容性：
验证结果：
未验证项：
是否需要平台 AI 支持：
```

## 给任务 AI 的提示词模板

当用户让另一个 AI 接手任务开发时，可以这样说：

```text
你现在是本项目的任务 AI，不是单模块 AI。请先阅读：
1. starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md
2. starter_console_template/docs/TASK_WORKFLOW_GUIDE.md
3. starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md
4. starter_console_template/docs/MODULE_EXECUTION_GUIDE.md
5. docs/AI_COLLABORATION_BOUNDARIES.md

你的目标是以“任务”为单位交付：开发或接入所需模块，创建任务 JSON，保证任务能在任务管理中运行，并能通过“导出子任务”生成独立运行包。

未经我明确授权，不要修改 starter_console_template/core、starter_console_template/ui 和导出工具。需要平台能力时先说明缺口。
```
