# S05 无头 Chrome 续验

在专用回环端口启动 development API、Web、PostgreSQL、Redis 和平台 Worker。使用源码开发解释器依次运行本目录记录的 qa-start、qa-prepare、qa-flow、qa-permissions 和 seed-pagination，重建已授权的离线样本与测试账号。脚本存档使用 .txt 后缀，复验时复制到私有临时目录并恢复原后缀。

设置 S05_PLAYWRIGHT 为本机 Playwright 模块路径，再用 Node.js 执行 browser.cjs。脚本以 Chrome channel 启动无头浏览器。加载与提交禁用态通过暂缓并继续真实请求验收，响应由实际 API 生成。验收应得到 9 个通过项、一条预期的归档故障 409 和零其他浏览器错误。

desktop-before-fix.png 记录真实 409 缺少手动恢复入口。desktop-unavailable.png 记录修复后的入口。标准策略、严格历史阻断、移动布局和 Worker 回执另有截图。

API 定向命令在 apps/api 运行开发解释器的 pytest，目标为 tests/test_dataset_readiness.py 和 tests/test_input_inspection.py。Web 从仓库根运行 workspace 的 test、lint、typecheck 和 build。暂存目录故障演练后恢复并逐文件校验。结束后核对专用容器标签与进程身份并回收；证据中的清单记录保留归档。
