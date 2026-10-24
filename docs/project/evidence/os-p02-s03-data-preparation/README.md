# OS-P02-S03 原始验收证据

本目录属于有限离线数据准备的开发验收。主交付见 ../../wealth-os-data-preparation.md，输入与文件摘要见 ../../wealth-os-data-preparation-evidence.json。

- API 746、真实 PostgreSQL 71 个用例通过，均无失败/错误/跳过；Web 49 文件/231 用例、lint/typecheck/build 通过。
- PostgreSQL 迁移在独立临时数据库的 public schema 验证；保留 S02 引用，核验 0134 唯一约束及回退再升级。
- source-final.json 保留源码/开发锁/两份 wheel 身份与保护性输入核对；前置证据不改写。
- worker-preparation-final.json 是最后 Chrome 提交成功的运行，绑定当前操作 profile 和调用代码；cancel-retry-run.json 保留同轮取消/冻结输入重试事实；版本相同表示公共内容复用，未隐式重写历史环境。
- final-smoke.json 包含六行公共回读、10 个 HTTP/运行负向场景、实际退出回收审计与风险回归；isolation.json 为真实 Docker 配置验真，检查后容器已回收。
- browser-cases.json 记录 Chrome 交互。最终截图为 chrome-final-desktop.jpg、chrome-final-mobile.jpg；桌面回读图含六行数据，移动图覆盖错误和只读边界。实际移动视口 390×844，最终几何证明无页面横向溢出；Chrome 视口与会话已恢复。
- npm-audit-gate.txt 明确失败：已有 5 个风险及到期/未登记项没有解除，不能据此发布。开发依赖锁和政策不变。
- cleanup.json 证明四个临时端口关闭、带本轮标签的容器和私有账号目录已清理；不涉及用户持久数据库。

全部业务数据为合成线报文经真实 WealthQuant 公共接口生成；不证明真实供应商权限、采集完整性、PIT 或生产就绪。验收脚本和敏感临时环境仅保留在本轮私有临时目录，未纳入仓库。
