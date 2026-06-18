# 导出任务 UI 设计规范

## 目标

导出任务程序应呈现为安静、清晰、可长期使用的工作台。界面首先服务于配置、运行、观察和处理结果，不采用营销页、装饰性大卡片或高饱和配色。

## 维护边界

- 平台维护 AI 负责公共布局模板、公共控件和 `styles/exported_task.qss`。
- 任务 AI 负责字段的中文 `label`、`help_text`、字段类型、默认值和枚举选项。
- 任务 AI 不应为单个任务复制或维护独立 QSS。
- 样式调整应先通过预览器截图获得用户确认，再改导出器模板。

## 接入状态

导出器（`tools/export_task_package.py`）已接入本规范：导出时把 `styles/exported_task.qss` 复制进包内 `styles/`，`app.py` 启动时加载（文件缺失则降级 Qt 原生样式，不影响任务运行）；打包脚本会把 `styles/` 复制进 `dist/`。修改样式后无需改任务源码，重新导出即可生效。

必填项已按 `docs/DESIGN.md` 第 14 节接入：导出 schema 每个字段带 `required` 标记，界面上必填字段标签前显示红色 `*`，点击「启动任务」时按 schema 顺序逐项校验，空值弹窗中断、不启动任务。

导出参数采用“规则预填 + 人工审核 + 任务级持久化”：

- 基线来自模块 `module.json` 的 `requires_config`。
- 字段有非空 `default`，或 `placeholder` 去空白后以“留空”开头时，预填为非必填。
- 紫鸟 API 端口、公司名称、用户名、密码和目标店铺固定必填，审核时不可取消。
- 任务管理页点击「导出子任务」后会打开「导出参数定制」窗口；用户可以定制必填状态、默认值、占位提示和帮助说明。
- 字段名称 `label` 不开放任务级定制，仍由模块 `module.json` 维护。
- `password` 字段不开放默认值定制。
- 用户调整结果以 `export_field_overrides` 保存到源任务 JSON。
- UI 导出与 CLI 导出都读取同一个任务级 override，因此生成的 `schema.json` 和 `settings.json` 结果一致。
- 不得在导出包里手工修改 `schema.json`。

注意：不要给容器 widget 使用无选择器的 `setStyleSheet("background: ...")`，这种写法会级联覆盖所有子控件的背景色（曾导致主按钮黑底失效）。需要透明背景时给 widget 设置 objectName，在 QSS 中用 `QWidget#名称` 规则限定。

## 标准结构

```text
顶部栏：任务名称、说明、运行状态、版本
主体左侧：浏览器与店铺、任务参数、输出设置
主体右侧：运行概览、任务操作、运行日志
```

窄窗口允许改为上下排列，但字段顺序和操作语义不得改变。

## 视觉规则

- 主背景使用浅灰，内容面板使用白色。
- 面板圆角不超过 8px，不嵌套装饰性卡片。
- 黑色按钮用于主要动作；蓝色用于运行状态和进度；红色仅用于停止、错误等危险状态。
- 输入框和按钮高度保持一致，默认 34px。
- 正文默认 13px，页面标题 20px，分区标题 14px。
- 日志使用等宽字体，并与普通表单形成清晰区分。
- 不使用渐变、光晕、装饰性插画或大面积单色背景。

## 组件覆盖

标准主题至少支持：

- 文本、密码、数字和禁用输入框。
- 单选下拉框、多选搜索列表。
- 文件选择、目录选择。
- 复选框、高风险确认。
- 主按钮、次按钮、停止按钮、安静工具按钮。
- 标签页、进度条、状态徽标。
- 只读日志、成功/警告/错误状态。
- 滚动区域和长内容。

## 预览方式

直接启动：

```powershell
venv\Scripts\python.exe starter_console_template\tools\preview_exported_task_ui.py
```

生成两种尺寸截图：

```powershell
venv\Scripts\python.exe starter_console_template\tools\preview_exported_task_ui.py --screenshot-dir ui_preview
```

预览器不得连接浏览器、读取真实账号或执行任务。
