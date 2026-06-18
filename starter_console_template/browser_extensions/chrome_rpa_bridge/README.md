# RPA Chrome Bridge

这是平台用于操作普通 Chrome 已登录页面的扩展。它不依赖 `--remote-debugging-port`，适合已有用户数据、已有登录态的 Chrome。

完整平台规范见：

```text
starter_console_template/docs/CHROME_EXTENSION_BRIDGE_GUIDE.md
```

## 安装

1. 打开 Chrome。
2. 访问 `chrome://extensions/`。
3. 开启“开发者模式”。
4. 点击“加载已解压的扩展程序”。
5. 选择本目录：

```text
starter_console_template/browser_extensions/chrome_rpa_bridge
```

修改扩展代码后，不需要卸载重装，但必须在扩展页点击“重新加载”，并刷新目标网页。

## 使用

平台中选择：

```text
浏览器启动 -> Google Chrome（插件桥接）
```

然后点击：

```text
启动浏览器 -> 连接并读取状态
```

成功时平台会保存当前页面的 `client_id`，后续扫描、输入、点击会定向到这个页面。

## 本地服务

默认服务地址：

```text
http://127.0.0.1:16880
```

平台会通过 `core.chrome_bridge.ensure_bridge_server()` 在进程内启动服务。通常不需要手动执行命令。

调试时可以手动运行：

```powershell
cd D:\workspace\0_claude_code\auto_amazon
venv\Scripts\python.exe starter_console_template\tools\chrome_rpa_bridge_server.py
```

命令行支持：

```text
state
scan
status
quit
```

## 支持动作

- `get_state`: 读取 URL、标题、加载状态。
- `scan_elements`: 扫描可见元素。
- `input_selector`: 向 CSS selector 输入文本。
- `click_selector`: 点击 CSS selector。
- `highlight_selector`: 高亮 CSS selector。

## 限制

- 不能操作 `chrome://` 内部页面。
- 不能控制浏览器进程、下载、网络拦截。
- 多页面同时在线时必须使用 `client_id` 定向。
- 高风险真实动作必须先由用户确认。
