# 切换与运行时验收

> S10 源码迁移已完成开发范围验收。本页保留原轮次/旧装配说明，当前调用、读取和启用方式见[源码运行时验收](wealth-os-source-runtime.md)；不沿用本页旧 wheel 身份证明源码兼容。


类型：OS-P01-S10 历史 wheel 预检与后续源码迁移输入
核验日期：2026-10-24
状态：阻断，未完成切换，不构成 OS-P01 阶段出口

用户于 2026-10-24 明确更正：开发直接依赖 WealthQuant 源码，不要求发布包。
因此撤销“G01 缺发布包阻断 development/S10 开发”的前置；G01 只在首次非开发发布前解除。
当前装配和验证见[本地开发](../development/local-development.md)与[源码开发证据](wealth-os-source-development-evidence.json)。
下文保留此前 wheel 样本、测试与制品检查的历史身份；其机器证据不覆写，也不改称源码运行验收。

## 本轮实际交付

开工完整核对 S09 的 69 个源码 hash、5 个固定样本、5 份前置证据、两个 wheel 和一张截图，全部一致。
保留 `feat/wealth-quant-integration`、HEAD `f723bade2607c464e4944a7b5c11e0b829c1db8c` 及 S01—S09 未提交工作树，
未重置前序实现，未改动相邻 WealthQuant 源码。机器结果见[本轮证据](wealth-os-runtime-cutover-evidence.json)。

| 固定输入 | 核对结果 |
| --- | --- |
| 默认安装 | `wealth-quant==0.1.0a6` |
| vendor a6 wheel | SHA-256 `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb` |
| 候选 0.2.0 wheel | SHA-256 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1` |
| 候选事实契约 | wheel 内 `wealth-quant.fact-ownership/v2`；SHA-256 `c2e0a0dc6b5a2955ee5b201f68d4947ed13463573ca90240cfc1d392e5786306` |
| profile/environment | 沿用 S09 的 `8695e7c9…82dcede` / `f0c93671…cf381f`；完整值见机器证据 |
| 候选镜像 | 沿用固定 Linux arm64 镜像 `sha256:081cdd7966cfb22cb1bfc9820617f8180ef734783f5d651a6e75beb64de6385e` |
| 迁移目标 | `20261024_0132`；只在本轮隔离测试环境重验 |

本轮新增独立 `release/v2` 发布包核验工具，并在现有主版本范围修补 Web 依赖。
默认 vendor、Python lock、Gateway、执行目录和部署启用配置均未切换；未发布混合依赖版本的目标环境。

## 发布包消费校验

库侧当前 `scripts/release.py` 的发布包使用 `wealth-quant.release/v2`，不再是旧 vendor 的 release/v1 + fact-ownership/v1。
宿主新增只读工具：

```bash
apps/api/.venv/bin/python scripts/verify_wealth_quant_release_bundle.py \
  --bundle /absolute/path/to/wealth-quant-release \
  --version 0.2.0 \
  --wheel-sha256 b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1
```

该工具独立使用标准库读取交付物，不导入相邻工程或执行包内脚本，不装包、不切换配置，核对：

- 八种发布成员的唯一性、文件名边界、非符号链接、字节数与 SHA-256；
- 消费方预先固定的 wheel hash、METADATA 包名/版本、禁止宿主模块和反向依赖；
- 六种公共契约记录，以及 wheel 内 fact-ownership/v2、strategy-host-contract/v3 的原始字节；
- conformance 包内消费契约、独立 SHA256SUMS，以及重建记录对当前 wheel/sdist 的绑定。

退出 0 仅表示 `bundle_integrity_verified`，输出仍固定 `runtime_admission=false`、`dependency_switched=false`。
这不能证明发布方身份、重新执行库侧 conformance 或代替宿主运行时验收；不能直接作为部署开关。
15 项测试覆盖正常只读验证、旧 Schema、混合版本、错误 hash、路径越界、符号链接、契约漂移、
重建记录漂移、平台/Agent 反向依赖、夹带 Agent 模块和只有 wheel 没有发布清单的情况。

对当前 `../wealth-quant/dist` 运行时，工具返回非零：目录只有候选 wheel，没有 `wealth-quant-release.json` 和完整 sidecar。
没有生成替代的“库侧发布清单”，也没有把合成测试包作为真实发布证据。

## Web 依赖复审

取得本轮有效 npm audit：修补前 12 项（moderate 4、high 7、critical 1）。
先检查 `npm audit fix --dry-run`，再按现有 package.json 范围执行非强制修复；主要固定结果为
Next `15.5.23→15.5.28`、Vitest `4.1.10→4.1.12`、Vite `8.2.1→8.3.5`、sharp `0.34.5→0.35.5`，以及相关传递依赖。
未升级到 Next 16 或 Tailwind 4。补丁依据包括[Next.js 15.5.28](https://github.com/vercel/next.js/releases/tag/v15.5.28)、
[SVG 图像优化公告](https://github.com/advisories/GHSA-2464-fhr4-w9xw)与[Vitest 4.1.12](https://github.com/vitest-dev/vitest/releases/tag/v4.1.12)。

修补后实际 audit 为 5 项（moderate 4、high 1、critical 0），尚未解除发布阻断：

| 依赖链 | 当前根因与后续验证 |
| --- | --- |
| Next 15.5.28 → PostCSS 8.4.31 | Next 固定旧 PostCSS；仍有四个已存在的 PostCSS 根公告，当前 npm 自动方案要求 Next 主版本升级。需评估受支持升级或经过验证的最小依赖修复 |
| Tailwind 3.4.19 / postcss-nested 6.2.0 → postcss-selector-parser 6.1.5 | 新公告 `GHSA-rj75-hqrm-r3gf`；当前 npm 自动方案要求 Tailwind 主版本升级。需验证 CSS 生成、组件和 Chrome 布局后处置 |

统计中的 Next、Tailwind 与 postcss-nested 是依赖传播项，不能把 5 个包误报为 5 个独立根漏洞。
未通过跨主版本 override 隐藏问题，未提高 `.github/ci-policy.json` 风险上限或延长 2026-09-15 的过期复审日期。
新版 lock 的完整前端自动回归和下述 Chrome 候选链路验收已通过。
剩余风险登记仍未通过，不以图形回归成功代替依赖风险处置。

## 未解除的阻断

| 编号 | 证据与 owner | 阻断范围及解除条件 |
| --- | --- | --- |
| G01（仅发布） | WealthQuant 发布；当时 `release-dist` 不存在 | 不阻断 development。P08-S07 或更早首次非开发发布前交付绑定目标源码的完整 release/v2 包并重验；不以源码开发证据代替发布准入 |
| M6.15 历史断言迁移 | WealthOS CI；旧门禁仍拿 a6 冻结源清单与相邻当前源码比较 | 不等待新发布包，按源码消费门禁与不可变历史证据分离迁移；旧 hash 不重写，当前源码不能被要求匹配 a6 |
| OS-AUDIT-REGISTRATION | WealthOS Web 依赖维护；有效 audit 仍有 5 项且旧登记过期 | 阻断 S10 发布。处置上述两条根依赖链，重跑当前 audit 和完整 Web/Chrome 回归，再依据实际残余项完成复审 |

归档授权绑定的旧 0.2.0 wheel 为 `97fe5b4e…f7847`，与当前 `b9b1f422…f941e1` 不同，不能借用。
库侧内部发布包不要求先上传 PyPI 或 GitHub Release；缺少的是绑定本次字节的交付和消费证据，不以外部发布授权作为额外前置。

M6.15 的 46 个 Python 源文件清单可由原 a6 wheel 重建并匹配冻结 hash
`b1a8aa0055bcfc259f5fa70092793879e66982391acee9fbb6b503f5fa0dd69e`；
这只证明历史制品的对应关系，不能证明丢失的历史源码 commit 已恢复，也不能代替新版发布准入。

## Chrome 验收与 S09 补验

用户确认解锁后，通过 Use Computer 操作真实 Chrome，连接本轮独立 API `8110`、Web `3110`、
PostgreSQL `55490`、Redis `56390`、同一平台 Worker 和固定候选容器；Web 使用本轮依赖锁的生产构建。
账户、数据库和结果目录均为临时验收环境，不使用现有 development 业务数据。

| 检查 | 真实观察 |
| --- | --- |
| 表单、空态与键盘 | 本人空列表可见；非法 JSON 阻止提交；标签、Tab 焦点、提交中禁用态正常；键盘提交默认两资产并申请保存 |
| 成功与读取 | `a7f2d03b…6f8b` 从排队到成功；日方差 `0.000336`；读取出现“正在验真”禁用态，随后显示内容与引用一致；公共制品内容 hash 与 S07 相同 |
| 投影修复 | 点击“验真并修复投影”，出现提交中禁用态和成功提示；终态、attempt 和原始引用保持不变 |
| 有界列表与筛选 | 21 个同 owner 的真实取消记录加一条成功记录，第一页 20 条、第二页 2 条，边界按钮正确；成功筛选同步 URL，返回一条成功记录。准备记录通过同一 application 提交/取消并在单事务内完成，不 mock 浏览器响应 |
| 权限与深链 | 刷新本人深链保留运行身份；其他 owner 的 `fd3405a9…8a20` 显示 `404/resource_not_found`，不残留原输入、结果或事件；再选择本人运行可恢复 |
| 新建重试 | `e7811854…8843` 保持取消终态，新建 `eb9b9d07…b353` 成功；原输入、fingerprint 相同，父子关联可见 |
| 取消与冲突 | 对已完成重试的过期状态发起取消，正确显示版本冲突并保留成功终态；停止本轮独立 Beat 后新建 `3c87e64c…6a10`，从排队取消到确认终态并显示取消事件 |
| 响应式 | `1440×900`、`390×844` 的控件与结果可读；窄屏长表保留局部横向滚动，操作按钮换行，长 hash 不撑宽页面；[桌面截图](evidence/os-p01-s10/console-desktop.png)、[移动截图](evidence/os-p01-s10/console-mobile.png) |
| 浏览器诊断 | 原始结果读取和窄屏投影修复期间无未预期控制台错误/警告；越权 `404` 与过期取消 `409` 是本轮故意触发的业务错误，未宣称全程 HTTP 零错误 |
| 旧页面当前基线 | `/data/assets` 可显示 27 项标准目录；`/quant/projects`、`/settings/system` 为明确标注的页面框架/空态。这里只验证当前 a6，不代表切换后能力可用 |

S09 原始证据及截图保持原字节；本节补齐其分页、筛选、其他 owner 深链和指定视口的后续证据。
上述结果验证候选链路及本轮 Web 补丁，正式切换后的整条流程仍需同一正式发布制品重验。

## 运行回归与旧入口处置

本轮重跑现有 ProgramRun/Gateway/隔离/结果/恢复/架构前置测试，并复用原脚本重验 S07 原字节的真实 Worker 恢复链。
使用本轮独立 PostgreSQL/Redis、同一平台 Worker、受限 Docker 镜像，未触及现有业务库和 development 服务。
详细命令、数量、结果及清理状态见机器证据；候选回归通过不等于默认依赖已切换。

| 验证 | 结果 |
| --- | --- |
| release/v2 独立校验测试 | 15 通过；当前真实 dist 缺少 manifest，校验按预期返回非零 |
| 最终 API 全量 | 638 项，637 通过、1 失败、0 skip；唯一失败为既有 M6.15 关闭审计的 8 项相邻源码漂移 |
| PostgreSQL 运行专项 | 74 通过，覆盖控制台、登记、派发、结果、恢复与取消 |
| Web | 48 文件、218 测试通过；ESLint、TypeScript 与 Next.js 生产构建通过 |
| 静态与契约 | Ruff、mypy 234 文件、OpenAPI/TypeScript 一致性、消费映射、单向依赖/旧 a6 发布、执行边界、事实/状态/URL/页面/能力清单通过 |
| 脚本负例 | CI policy、前端 API、CLI、Compose 和 PostgreSQL 备份恢复脚本测试通过 |
| 真实 Worker 恢复 | S07 原始字节在 1 次 attempt 内恢复，保存后计算次数为 0；内存结果中断用 2 次 attempt 重跑；重复投递审计各 1 次；修复不改终态 |
| 发布阻断门禁 | policy 在 M6.15 失败；audit 在过期登记及未登记剩余项失败，均保留非零退出 |

校验工具回归命令：在 `apps/api` 下运行 `.venv/bin/python -m pytest tests/test_quant_release_bundle.py -q`，
预期 15 项通过；失败时先核对完整交付及固定输入，不更新预期 hash 或绕过断言。全量命令和机器结果保存在本轮证据中。
本轮 API/Web/Worker/Beat、两个临时数据库/队列容器、浏览器验收标签和临时令牌已清理，候选固定镜像保留供后续核验。

29 个 Gateway 方法、45 处调用及 4 条旧 Worker 派发仍由[S01 机器清单](wealth-quant-consumption-inventory.json)逐项维护 owner 和去向：

- `calculate_risk/save_risk_result/read_risk_result` 已有隔离验收，正式激活仍等待上述准入；
- `compatibility/require_compatible` 在切换时迁到已交付操作的可用性，不沿用旧全能力绿灯；
- 其余旧方法按清单在目标版本明确禁用，分别等待 P02/P04/P05/P07 公共能力验收；旧四类量化作业在提交和派发前阻断，不能先接受后才发现 import 不存在；
- 历史页面和平台业务事实保留只读能力；旧技术制品的回读/离线迁移必须有明确证据，不使用旧执行器继续生成新结果。

此前 wheel 预检时尚未应用上述处置。更正后 development 装配直接使用源码，旧调用不自动获得兼容性；
完整源码环境的操作可用性、提交/派发阻断及受限 Worker 闭环仍在 S10 验收，不以装配成功冒充完成。

## 下一可执行工作

下一轮仍为 **OS-P01-S10**，不能开始依赖其出口的 OS-P02-S01。
继续执行的精确输入：当前源码路径、commit/工作树摘要、开发依赖锁、S01 消费清单、S02—S09 历史样本及当前源码开发证据。
将仍固定 wheel 身份的运行目录/子进程/隔离校验迁到同一源码摘要，验证漂移、重试、原引用恢复和旧调用处置，
再执行源码环境→提交→执行→读取→取消/恢复的完整 Chrome 验收。无须再次等待或索取发布包路径。
当前五项 audit 与历史 CI 断言仍需按实际风险和职责处置；正式发布及发布回滚单独验收。

未验证：正式切换、生产/现有 development 迁移、切换回滚、切换后完整 Chrome 主流程与旧页面、Linux amd64、
跨主机共享存储/多 daemon、整机断电以及容量。所有前序证据保留原字节；不能因为本轮已有测试和工具便将 S10 标记完成。
