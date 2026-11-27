# fixture-page-state-catalog-v1 核心页面代表性状态清单

本目录冻结 WealthOS 十一个一级入口与全局 AI 抽屉的响应式页面状态契约。它是完全合成、
`CC0-1.0`、不包含个人数据或真实投资信息的设计/测试 fixture，不代表计划 route 已上线。

每个核心表面都覆盖 `LOADING`、`EMPTY`、`READY`、`WAITING_HUMAN`、`BLOCKED`、`FAILED`、
`RECOVERY` 七类正式状态，并分别声明桌面 `1440×900` 与窄屏 `390×844` 的内容顺序、导航、
主动作位置和密度。页面必须先回答“现在先看什么、下一步做什么、从哪里恢复”。

桌面承担完整查看、编辑和高影响确认；窄屏优先摘要、提醒、收件与低风险确认。
窄屏不得通过隐藏关键证据来缩短流程，高影响批准仍需完整证据、确认与审计。表格在窄屏转为摘要列表或可访问详情，
不得依靠不可见的横向滚动承载唯一信息。

状态组件只使用仓库既有 shadcn/ui 组合：`LoadingState`、`EmptyState`、`Alert`、`StatusPill`、
`Card`、`Table`、`Dialog`、`Button`、`Skeleton` 和 `sonner`。本制品不新增生产页面，因此不需要
浏览器图形化测试；后续页面实现必须以本清单为验收输入并按测试指南通过 Chrome 图形化测试。

Task 完成不等于业务批准；`WAITING_HUMAN` 不是程序运行，`BLOCKED` 不是业务拒绝，`FAILED` 必须提供可重试或诊断路径；
任何状态都不得自动批准 Decision、自动采用策略、自动确认外部事实或创建券商订单。
