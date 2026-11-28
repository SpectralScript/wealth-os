# 项目协作指令

## 语言规范

- 面向开发者和用户的内容默认使用中文，包括 commit message、PR 描述、代码注释、文档、日志消息、错误提示、界面文案、测试描述、脚本输出说明等。
- 必要的技术标识保持英文，包括 key、变量名、函数名、类名、文件名、目录名、枚举值、状态值、API 字段、环境变量、命令参数、数据库字段等。
- 遵循主流项目风格：代码结构、命名方式和格式化规则优先与仓库现有约定保持一致，不为中文化而破坏生态工具、框架或协议的常规写法。
- 新增用户可见文案时，应使用自然、清晰、专业的中文；避免中英文混杂，除非英文是产品、协议、库、命令或字段的正式名称。
- 新增注释时，仅在解释复杂业务逻辑、边界条件或设计取舍时使用中文注释，避免重复描述代码本身。

## 提交与协作

- commit message 使用中文描述变更意图，可保留英文 scope、ticket、模块名或约定式提交类型，例如 `feat(api): 增加持仓同步任务`。
- issue、PR、review 回复和变更说明默认使用中文；引用外部英文接口、错误码或日志时保留原文并补充中文说明。
- 如果用户在后续会话中没有另行说明，继续执行以上语言规范。

## 外部工程边界

- 开发阶段通过 editable 路径直接依赖相邻 `wealth-quant` 工作树，使用 `infra/quant-development` 的源码装配；不以 wheel、发布清单或外部发布授权作为开发前置。按实际源码 commit、工作树内容摘要和公共契约验证调用；生产发布另按不可变制品验收。
- WealthOS 可在自身 API/Worker 进程内导入独立 `wealth-quant` Python 公共 API，但不得把 WealthQuant 部署成 HTTP 后端，也不得复制其量化算法或技术 writer。
- WealthAgent 是基于成熟 Agent framework 的独立智能体服务进程。WealthOS 只通过版本化 HTTP/队列协议调用，禁止导入 `wealth_agent` 内部模块、源码路径或进程私有类型。
- WealthOS 唯一拥有 AIRequest、AICandidate、HumanDisposition、用户权限、预算/隐私政策、Task/ProgramRun 和业务审计；Agent 结果必须校验后成为候选，并始终经过人工处置。

## 前端组件规范

- 前端新增、重构或评审 UI 前，必须完整阅读并遵循 `docs/development/frontend-ui.md`；该文件是界面文案、组件选择、目录边界、表单、样式、可访问性和投资工作流交互的唯一权威规范。
- 规范要求默认复用 shadcn/ui 与 `apps/web/src/components/ui`，缺少通用能力时通过官方 CLI 引入；具体组件清单和检查命令不在本文件重复维护。
- 所有页面与共享界面均须遵循[界面文案](docs/development/frontend-ui.md#界面文案)要求。优先用布局和控件表达，在相关位置保留理解用途、完成操作和判断结果所需的说明。

## 前端图形化测试

- 按 [前端图形化测试](docs/development/testing.md#前端图形化测试) 执行。优先通过 Use Computer 或 Chrome 插件操作桌面 Chrome。遇到锁屏或桌面工具不可用时，直接切换到无需解锁的真实浏览器方式继续验收。

## 开发容器热更新

- development 的 Web 和 API 必须直接监听宿主机挂载的源码。修改前端或 API 代码后，应在原容器内自动生效。调整开发命令或挂载时，按 [本地开发](docs/development/local-development.md#热更新) 验证。
