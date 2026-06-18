# RPA Platform Template

这是一个可共享的模块化 RPA 平台模板分支，包含平台框架、Chrome 插件桥、紫鸟/Chrome 浏览器启动能力、任务编排与导出工具，以及 AI 协作开发规范。

本分支刻意不包含具体业务模块、任务配置、导出子任务、运行日志、下载文件或页面样本。

## 快速开始

```powershell
cd starter_console_template
python -m venv venv
.\venv\Scripts\pip.exe install PySide6 DrissionPage pytest
.\venv\Scripts\python.exe .\main.py
```

## 开发入口

- 平台规范入口：`docs/DEVELOPMENT_INDEX.md`
- 模块开发规范：`starter_console_template/docs/MODULE_DEVELOPMENT_GUIDE.md`
- 任务开发规范：`starter_console_template/docs/TASK_AI_DEVELOPMENT_GUIDE.md`
- Chrome 插件桥：`starter_console_template/docs/CHROME_EXTENSION_BRIDGE_GUIDE.md`
- 业务模块目录：`starter_console_template/modules/`

## 验证

```powershell
.\venv\Scripts\python.exe -m pytest starter_console_template\tests -q
```
