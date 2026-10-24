# OS-P02-S06 前置与公共契约证据

范围见[验收卡](../../wealth-os-real-data-acceptance.md)，当前结果与摘要绑定见[机器证据](../../wealth-os-real-data-acceptance-evidence.json)。本目录不包含已验收的真实行情或 Chrome 截图。

- `starting-worktree.json`：开工分支、HEAD、425 个既有变更、S05 的 112 项输入/47 项制品及历史保护摘要。
- `source-initial.json` / `source-final.json`：实际 editable 源码、事实契约、开发锁、环境和保留 wheel 身份。
- `fixed-a-revision-b-probe.json`：合成公共 A/B 探针；A 查询与 Gateway 相同，自动 Dataset 却采用 B；该探针通过是缺口证据，不是 Dataset 准入。
- `api-targeted.xml` / `.log`：本轮相关 API、权限、固定输入、准备、血缘、源码和架构测试及零跳过核对。
- `a-b-probe-initial.xml` / `a-b-probe-second.xml` / `a-b-probe-third.xml` / `a-b-probe-final.xml`：探针开发过程及最终单例结果；初次投影不一致和对派生版本身份的错误预期均保留，最终改为核对公共采集记录与回读值，没有改库或宿主算法。
- `candidate-wheel-preflight.json`：保留 wheel 的静态负向检查，状态 blocked、退出 1；未用于开发依赖。
- `source-development.log`、`static-checks.json`、`policy.log`：当前源码装配、静态和项目门禁结果。
- `inventory-review.json`：仅新增测试的输入摘要登记；36 方法、58 处命名调用、4 条旧派发和准入范围不变。
- `chrome-validation.json`：本轮 Use Computer 实际返回锁屏；无成功浏览器断言，没有终端浏览器替代。
- `preservation.json`：既有文件差异、前序历史保护及依赖/政策不变核对；本轮没有临时服务、容器或用户数据库需要清理。

真实归档、授权范围、修订观察及 Dataset 桥接未就绪。后续不得借此把 S04/S05/S06 或 P02 标为全部完成；正常、修订、失败恢复及 Chrome 要按验收卡重新执行。
