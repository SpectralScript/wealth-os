# P02-S02 固定数据浏览验收附件

这些附件属于独立合成数据与临时账号，使用相邻 WealthQuant editable 源码。
最终源码、轮次前置和全部附件的 SHA-256 见上级 `wealth-os-fixed-data-browser-evidence.json`。

- `api-tests.xml/txt`、`junit-gate.txt`：724 项、无失败/错误/跳过。
- `web-tests.txt`：48 个文件、224 项；lint、类型检查和最终构建另列。
- `http-fixed-data.json`：真实 PostgreSQL/API 的固定版本详情与 20+4 分页。
- `http-negative-summary.json`：匿名、越权、游标、范围、limit、客户端路径、PIT、空态与损坏引用的状态断言。
- `worker-risk-regression.json`：既有平台 Worker 的最终代码身份与风险保存/回读回归。
- `browser-cases.json`：真实 Chrome 插件操作、权限、修订、错误恢复和双视口验收；最后两张截图来自最终构建产物。
- `browser-final-console.json`：最终产物双视口分页核验窗口内零错误/警告；预期负向请求错误不计为该成功窗口。
- `npm-audit*.json/txt`：既有 5 项风险、登记到期及未登记项使发布门禁失败，没有放宽政策。
- `candidate-wheel-preflight.json`：静态 27 项声明、1 项动态符号未确定；不是源码运行失败，也不是 wheel 发布准入。
- `starting-worktree.json`：保留原有 152 项未提交文件；`cleanup.json` 记录临时资源全部清理。

没有提交私有环境文件、认证 Token 或真实来源凭证；没有修改 S01/S10 原始附件。
