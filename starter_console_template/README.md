# Starter Console Template

这是一个轻量级模块化 RPA 控制台模板，用于新项目快速启动。本模板不携带具体业务模块、任务配置、导出包或运行数据。

它内置四件核心能力：

1. 通过 browser provider 启动浏览器。
2. 在浏览器启动页连接已打开的浏览器调试端口并读取状态。
3. 读取浏览器状态并做简单 PASS / FAIL 验收。

## 当前 Provider

- Google Chrome
- Microsoft Edge
- Custom Chromium
- ZiNiao API

## Provider 默认配置

- Chrome：自动查找常见 Chrome 安装路径，默认调试端口 `9222`。
- Edge：自动查找常见 Edge 安装路径，默认调试端口 `9223`。
- Custom Chromium：保留可执行文件为空，由用户填写。
- ZiNiao API：优先查找 `D:\app\ziniao\ziniao.exe`，默认 API 端口 `16851`。

切换【浏览器类型】时，控制台会自动填充对应 provider 的默认路径、端口、用户数据目录和启动 URL，并立即保存到 `config_data/settings.json`。
控制台不再提供独立配置页，浏览器相关配置集中在【浏览器启动】页面，并按 provider 动态显示必要字段。
程序启动时会自动切换工作目录到当前项目目录，避免配置和日志写入外层目录。

## 启动方式

```powershell
cd starter_console_template
python -m venv venv
.\venv\Scripts\pip.exe install PySide6 DrissionPage
.\venv\Scripts\python.exe .\main.py
```

如果你已经在外层项目中有虚拟环境，也可以直接使用现有 Python 启动。

## 页面说明

- 总控制台
  - 展示当前配置和已注册模块。

- 模块管理
  - 扫描内置模块和 `modules/*/module.json` 扩展模块。
  - 显示模块版本、入口、依赖上下文、输出上下文和所需配置。
  - 支持启用 / 停用模块，状态保存到 `config_data/settings.json` 的 `module_enabled`。
  - 支持编辑模块显示名称，状态保存到 `module_display_names`。
  - 支持按业务模块、内置模块、开发工具、模板模块、加载异常过滤。

- 任务管理
  - 任务以多个模块步骤组成，保存到 `config_data/tasks/*.json`。
  - 支持新建、删除、重命名和保存任务。
  - 支持按模块名称、ID、描述搜索后添加步骤。
  - 支持步骤移除、上移和下移。
  - 支持双击步骤配置模块参数，参数会保存到任务 JSON 的 `steps[].config`。
  - 第一版只做任务编排管理，不执行任务。

- 浏览器启动
  - 启动 Chrome / Edge / 自定义 Chromium。
  - 支持设置 `--remote-debugging-port`。
  - 支持“自动检测浏览器路径”，会依次尝试运行中进程、注册表 App Paths、注册表卸载信息、系统 PATH / `where` 命令和常见安装目录。
  - 按浏览器类型动态显示字段，Chrome / Edge 不显示紫鸟 API 配置。
  - 选择 ZiNiao API 时，只显示紫鸟 API 需要的端口字段，不显示 Chrome 用户数据目录等配置。
  - ZiNiao API 客户端启动只要求客户端路径和 API 端口；获取店铺列表、打开店铺时必须填写公司名称、用户名和密码。
  - Chrome / Edge / Custom Chromium 与 ZiNiao 店铺浏览器的调试端口分开保存，避免不同浏览器采集互相覆盖。
  - 工作目录、用户数据目录、启动 URL、额外参数收纳在折叠的高级配置中。
  - 支持启动紫鸟 API 客户端，但店铺打开仍建议在后续模块中单独实现。
  - 内置“连接并读取状态”，可读取当前调试端口对应浏览器的 URL / Title。


- 模块测试
  - 输入期望 URL 片段。
  - 读取当前浏览器状态并输出 PASS / FAIL。

## 命令行探测

```powershell
.\venv\Scripts\python.exe .\tools\browser_probe.py --port 19954
```

## 后续扩展

建议按以下顺序扩展：

1. 从 `modules/_template/` 复制新业务模块目录，并修改 `module.json`。
2. 把具体业务模块放进 `modules/`，由模块管理页自动发现。
3. 把 `tools/browser_probe.py` 扩展成完整元素采集器。
4. 增加 `tools/browser_verify.py`。
5. 基于任务管理页增加 WorkflowEngine。
6. 增加更多 browser provider，例如 AdsPower、普通 Chrome CDP、Playwright CDP。
7. 把 selector 固化到 `page_elements/`。

## 模块声明

每个扩展模块通过 `module.json` 声明：

```json
{
  "id": "site_switch",
  "name": "站点切换",
  "version": "0.1.0",
  "description": "复用当前店铺浏览器并切换到目标站点。",
  "entry": "modules.site_switch.runner.SiteSwitchModule",
  "can_run_independently": true,
  "requires_context": ["debugging_port"],
  "provides_context": ["current_site", "current_language"],
  "requires_config": ["target_site"]
}
```

模块管理页只负责发现、展示和启用状态保存；模块执行和流程编排会在后续阶段接入。

任务开发规范见 `docs/TASK_WORKFLOW_GUIDE.md`。
模块开发规范见 `docs/MODULE_DEVELOPMENT_GUIDE.md`。

## 重要规则

- Runner 不写 selector。
- UI 不直接操作网页元素。
- selector 放在 page object。
- 可自动验证的动作，应读取浏览器状态验收。
- 高风险动作必须先由用户确认。



