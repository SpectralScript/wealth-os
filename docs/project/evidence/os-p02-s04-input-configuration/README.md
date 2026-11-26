# OS-P02-S04 输入配置证据

宿主配置选择、冻结与授权回读已交付；固定 Dataset 的 INPUT-G01/02 未解除，整轮未标为完成。范围、精确接口和后续输入见[交付说明](../../wealth-os-input-configuration.md)，总绑定见[机器记录](../../wealth-os-input-configuration-evidence.json)。

- 开工 S03 的 78 项输入、57 项制品全部匹配；183 个前序历史文档与制品保持原样，保留 300 个开工变更文件。
- API 全量 781 个用例通过，零失败/错误/跳过；真实 PostgreSQL 106 个独立定向用例通过（另有 1 次公共探针重验），0135 空库、精确回填与回退演练通过。
- Web 50 个文件、239 个用例通过，最终文案后复验 14 个；Ruff/mypy（252 文件）、源码开发门禁、policy、lint/typecheck/build 均通过。
- `npm-audit-gate.txt` 是明确的发布失败：既有 5 项风险、风险登记过期及未登记包/advisory；本轮未更改依赖或风险政策。候选 wheel 静态检查仍受缺模块/动态导出限制，不阻断 editable 源码开发，也不代表发布准入。
- `public-dataset-probe.json` 是独立合成直接 Python 探针，验证 create/load/select 并证明配置的 data_versions 没有约束自动装配。它不代表平台已产出可执行 Dataset。
- `worker-preparation.json` 是 Chrome 触发的真实 Redis→既有平台 Worker→无网络 Docker→公共准备/发布；13 个 HTTP 负向场景、配置幂等回放及原版本 6 行回读分别留证。
- Chrome 使用 Use Computer/Chrome 扩展，最终本地构建在 127.0.0.1:3114 验收。桌面 1440×900、移动 390×844，页面身份/非空/覆盖层/console/交互通过；最终 console error/warn 为 0。正文记录加载、empty、非法输入、历史要求拒绝后修正、公共定义/单位、原版本回读、键盘/焦点、viewer 与未支持产品状态。
- `chrome-final-*` 为最终构建回读同一配置的截图；`browser-mobile-keyboard.json` 和 geometry/focus 记录布局与可访问性证据。图中证券及价格来自合成线报文，不能作为真实市场证据。
- 临时 API/Web/Worker/Beat、两容器、账号数据和私有目录均已清理，Chrome 已退出验收账号并恢复视口；未修改用户持久数据库。

复验按[测试指南](../../../development/testing.md)，使用当前源码开发装配及本轮 fixture；机器记录绑定全部当前审阅文件和归档制品。没有发布依赖切换、非开发部署或 commit。
