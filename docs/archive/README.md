# 历史档案

类型：历史导航
状态：只读为主
最后整理：2026-08-11

本分区保存已被取代的设计、完成的阶段方案、迁移证据和版本记录，用于追溯“当时为什么这样做”。档案中的路径、命令、接口、状态和测试结果可能失效，不能作为当前操作依据。

## 档案入口

- [WealthQuant 阶段档案](wealthquant/README.md)：旧产品/架构、路线、数据平台实施证据、券商与自动交易方案、设计图和旧参考。
- [V0/V1 里程碑](v0-v1-milestones.md)：早期版本和能力演进。
- [Compose 统一运行架构记录](2026-07-14-compose-runtime-architecture.md)：当时的运行架构决策与验收。

## 当前资料

- 产品定位和边界：[平台总览](../overview/wealth-os-platform.md)、[产品边界](../overview/product-boundaries.md)
- 当前架构：[系统架构](../overview/system-architecture.md)
- 当前代码状态：[当前状态](../project/status.md)
- 未来实施：[开发主计划](../project/wealth-os-development-plan.md)
- 当前操作：[运维手册](../operations/README.md)

## 使用规则

- 归档文件只修复严重事实错误或损坏，不随日常实现同步。
- 不从档案恢复已经被产品边界排除的能力。
- 复用历史实现前先核验当前代码，再创建新的实施任务和验收标准。
- 从当前目录移入档案时保留原文，并在档案导航说明归档原因和日期。
