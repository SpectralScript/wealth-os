# WealthOS 核心页面代表性状态清单

类型：响应式产品契约与测试 fixture
状态：当前测试契约
最后核验：2026-08-14
计划引用更新：2026-09-12
权威范围：十一个一级入口、全局 AI、正式页面状态、桌面/窄屏布局和跨模块恢复旅程

## 交付结论

[状态清单目录](../../apps/web/src/test/fixtures/wealth-os/page-state-catalog/README.md)把最终信息架构转成
可机器校验的响应式验收契约：

- 精确覆盖工作台、数据管理、投资研究、量化分析、组合管理、风险管理、投资决策、复盘、任务管理、
  设置和行情分析十一个一级入口，以及不占一级导航的全局 AI 抽屉。
- 十个模块表面均标为 `EXISTING`，其中只有 `/home` 是一级页面；其余模块的 canonical entry 指向具体子页面。AI 标为 `GLOBAL_ACTION`，不把目标 URL 或 fixture 冒充当前产品能力。
- 当前已上线 `/settings/connections` 信息架构壳层和全局 AI 按钮/抽屉；连接列表、授权健康、AI Gateway、上下文和候选动作仍保持后续阶段边界，当前 UI 不伪造这些能力。
- 十一个一级入口已直接驱动桌面侧栏与窄屏 Sheet；十个容器入口保持可聚焦且无 href，点击只展开或收起二级菜单，`/learning` 已删除。
- 量化与决策仍登记可用的过渡业务入口；任务管理不再登记 `/workflows`，因为旧 Workflow
  前端不会进入最终架构且已经物理删除。
- 每个表面按统一顺序覆盖 `LOADING`、`EMPTY`、`READY`、`WAITING_HUMAN`、`BLOCKED`、
  `FAILED`、`RECOVERY` 七种正式状态，共 77 个页面状态。除加载态外，每个状态都有中文标题、
  稳定主动作、代表性 fixture 和用户可验证预期。
- 每个表面分别声明桌面 `1440×900` 与窄屏 `390×844` 的内容顺序、导航模式、主动作位置和高影响
  行为。两种 viewport 保留相同事实与必需证据，只允许重新排序；窄屏不以隐藏证据或仅靠横向滚动
  缩短流程。
- 桌面承担完整工作流；窄屏优先摘要、提醒、收件和低风险确认。策略采用、Decision 批准、历史修正、
  风险例外和敏感授权仍需完整证据及显式确认。
- 五条跨模块旅程覆盖：空系统到可信组合、研究连接降级、量化失败恢复与比较、风险到人工
  决策/手工执行/复盘、平台失败诊断与恢复。每条同时包含桌面和窄屏步骤及完成条件。

## 组件与交互边界

[组件契约](../../apps/web/src/test/fixtures/wealth-os/page-state-catalog/component-contract.json)只允许组合
仓库 `apps/web/src/components/ui` 中的 shadcn/ui 能力，包括 `Alert`、`Button`、`Card`、`Dialog`、
`EmptyState`、`LoadingState`、`Skeleton`、`StatusPill` 和 `Table`。状态 pattern 同时固定 live region、
主动作要求和以下语义：

- 加载态保留稳定骨架，不显示伪造旧数据。
- 空态说明原因并提供真实初始化/巡检动作；空队列不等于无需工作。
- 等待人工展示对象、证据、影响和唯一下一步，不冒充程序正在运行。
- 阻断展示原因、owner 与解除条件，不静默降级。
- 失败区分可重试性并保留日志、诊断和关联对象。
- 恢复说明已恢复范围、仍待事项和返回原任务的入口。

可访问性要求包括 44 CSS px 触控目标、完整键盘可达、可见焦点、状态不只靠颜色、表单 label 关联、
Dialog 焦点归还和 reduced motion。业务页面仍不得使用原生控件替代已有 UI 组件，也不得在前端计算
权威金额、风险或业务状态。

fixture 的 `REFERENCE_PRODUCT_CONTRACT` 表示产品参考契约；`implementation_stages` 只关联当前开发计划，不改变页面可用性或成熟度。

## 当前实现边界

OS-P01-S09 已在现有 `/tasks/runs` 接通风险运行的真实提交、本人列表/详情、失败、取消和结果恢复；
其运行时验收见[基本运行控制台](wealth-os-run-console.md)。本目录的 Task 人工等待、跨领域运行、通知和七视图仍是产品参考契约，不能把该风险控制台解释为 84 个状态全部上线。

本清单本身仍是代表性状态契约，不承诺 84 个状态已经可在浏览器中访问。后续按唯一[开发计划](wealth-os-development-plan.md)在现有 Next.js
项目中按轮次实施；当前已经上线 `/home`、`/decisions/proposals`、连接入口与 AI 抽屉外壳，
其余目标状态仍必须由对应切片实现并单独验收。

生产页面实现必须以本清单为输入，按 `docs/development/frontend-ui.md` 复用组件，并按测试指南在 Chrome
中覆盖对应状态、键盘、焦点和两个冻结 viewport；连接入口与 AI 抽屉据此执行桌面/窄屏验收。

## 验证

```bash
python3 scripts/verify_wealth_os_page_state_catalog.py
npm --workspace apps/web run test -- src/test/page-state-catalog.test.ts
npm --workspace apps/web run typecheck
```

校验器验证文件 hash、最终 IA、当前可用性、需求 ID、事实 owner、七类状态、动作、fixture 引用、
响应式内容等价、组件 allowlist、可访问性、五条旅程和永久产品边界。十四项 Vitest 覆盖相同契约并
直接核对 manifest SHA-256；状态目录已接入统一 `./scripts/wealth-os test verify` 前置门禁。
