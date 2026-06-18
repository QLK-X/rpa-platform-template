# Context Key 命名与共享白名单

本文件定义任务运行 context 中的"平台共享 key 白名单"，以及模块 `provides_context` 的命名规则，避免不同模块的输出 key 互相覆盖或语义混淆。

## 1. 平台共享 key 白名单

以下 key 由 `task_manager_page._base_context()` 统一维护，代表当前平台/浏览器/店铺的运行状态。任意模块都可以在 `requires_context` 中读取它们；只有明确以"更新平台状态"为目的的模块，才允许在 `provides_context` 中声明并输出它们。

| key | 含义 | 典型写入者 |
|---|---|---|
| `runtime_root` | 当前运行根目录 | 平台启动时固定写入 |
| `debugging_port` | 当前店铺浏览器调试端口 | `browser_launch`、`store_launch`、`browser_close` |
| `browser_provider` | 浏览器提供方（如 `ziniao_api`） | `browser_launch`、配置项 |
| `ziniao_api_port` | 紫鸟 API 端口 | 配置项 |
| `current_store` | 当前店铺名称 | `store_launch`、`browser_close` |
| `current_store_oauth` | 当前店铺 OAuth 标识 | `store_launch` |
| `current_site` | 当前 Amazon 站点（如 `US`） | `site_language_switch`、站点切换类模块 |
| `current_home_url` | 当前 Seller Central 首页 URL | 站点切换类模块 |
| `current_business_url` | 当前业务页面 URL | 导航/恢复类模块（如 `login_expiry_handler`、`price_source_data_download`） |
| `current_language` | 当前界面语言 | `site_language_switch` |
| `current_locale` | 当前 locale | `site_language_switch` |
| `chrome_bridge_port` | Chrome 插件桥接端口 | 配置项 |
| `chrome_bridge_last_client_id` | 最近一次桥接 client_id | Chrome 插件桥接模块 |

## 2. 模块自定义 key 命名规则

模块在 `provides_context` 中声明的、不属于上表的 key，必须加模块语义前缀，确保跨模块不冲突、可读。已有的良好示例：

- `log_cleanup_dir` / `log_cleanup_total` / `log_cleanup_deleted`（`log_cleanup` 模块）
- `price_source_processed_dir` / `price_source_upload_template_files` / `price_source_processed_count`（`price_source_data_process` 模块）
- `appeal_home_url` / `appeal_target_marketplaces` / `appeal_marketplace_status_rows`（`account_health_appeal_entry` 模块）
- `appeal_submit_result_file` / `appeal_submit_submitted_count`（`restricted_product_appeal_submit` 模块）

不带前缀的输出 key（如 `inventory_reports_url`、`login_recovery_url`）应限定为模块自身明确用途、不与其他模块复用的中间结果；如果该 key 可能被多个模块输出（容易撞名），必须加前缀。

## 3. 例外：模块更新共享状态

部分模块的职责本身就是"更新平台共享状态"，可以在 `provides_context` 中声明白名单 key，例如：

- `site_language_switch` 切换语言后输出 `current_language`、`current_locale`。
- `price_source_data_download` 切站点后输出 `current_site`、`current_store`、`current_business_url`，供后续步骤继续使用同一份店铺/站点上下文。
- `login_expiry_handler`（`category: "failure_handler"`）恢复登录后输出 `current_business_url` 和恢复结果约定的 `recovery_applied`。

新增模块如果不属于"更新共享状态"这类职责，不应在 `provides_context` 中声明白名单 key。

## 4. 故障处理模块（failure_handler）契约

`category: "failure_handler"` 的模块必须在 `provides_context` 中声明 `recovery_applied`，并在 `run()` 返回结果中给出该 key（`true`/`false`），供任务执行器判断是否命中恢复、是否重试原步骤。详见 `starter_console_template/docs/TASK_WORKFLOW_GUIDE.md` "失败策略"一节和 `MODULE_DEVELOPMENT_GUIDE.md`。

## 5. 新增/修改 provides_context 时的检查

新增模块或修改已有模块的 `provides_context` 前，应：

1. 检查输出 key 是否已在上表"平台共享 key 白名单"中——若是且本模块不属于"更新共享状态"职责，应改用带前缀的自定义 key。
2. 检查输出 key 是否与其他模块已声明的 `provides_context` 重名——可在 `starter_console_template/modules/*/module.json` 中搜索确认。
3. 故障处理模块必须声明并返回 `recovery_applied`。
