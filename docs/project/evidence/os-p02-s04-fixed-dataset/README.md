# S04 固定 Dataset 补全原始证据

本目录记录固定输入、跨目录恢复、宿主授权与真实 Worker/Chrome 消费。源码开发直接加载相邻 WealthQuant；旧 wheel 只核对历史 hash，不进行发布切换。前序 S04/S05/S06 机器记录和原始制品不改写。

- `baseline.json`：开工 HEAD、88 个已有变更、相邻 21 个已有研究变更和前序完整证据。
- `source-development.json`、`candidate-precheck.json`：实际 editable 源码、开发锁与旧 wheel 静态差异。
- `quant-final.xml/txt`、`quant-mypy.txt`、`quant-ruff.txt`：库侧固定版本、历史、搬移与 Dataset 公共契约。
- `api-verified.json/xml` 与三个 `api-shard-*`：最终完整 API 回归按文件不重叠分片，原始失败与断言迁移记录单列保留。
- `postgres-final.xml/txt`、`postgres-migration.json/txt`：真实 PostgreSQL 的 Worker/权限/恢复及 0135/0136 往返。
- `web-final-*`、`web-build.txt`、`openapi.txt`、`policy-final.txt`：完整前端、生成契约及门禁。
- `real-input-group.json`、`direct-preparation.json`、`preparation-run.json`：真实四类归档、直接公共调用和 Worker 发布；原始获取与当前源码离线重放的版本各自保留。
- `independent-dataset.json`：同一固定镜像、普通 WealthQuant Python 公共 API 的独立 Dataset 创建/选择/恢复，与 Worker 的身份、三行输入和三行标签核对；不挂入凭证/研究目录。
- `dataset-run*.json`、`final-runtime-*.json`：首次文件上限失败、环境规格不同拒绝、修复后成功及最终代码在全新目录的成功；旧终态未重写。
- `dataset-diagnostic-limited.txt`：32 KiB 文件上限无法保存约 99 KiB Dataset 说明的可复现原因；8 MiB 文件预算与 32 KiB 输出预算随后分别固定。
- `concurrency*.json`、`http-permissions.json`、`old-run-preservation.json`：并发唯一作业、只读 403/跨主体 404、旧输入和终态保持。
- `chrome/`：真实 Chrome 桌面/移动截图、重开、缺失结果/恢复、只读和键盘记录；最终页面捕获无控制台错误。API 重启期间临时代理错误未当作通过。
- `persistent-archives.json`、`persistent-public-reopen.json`：Git 忽略的完整真实目录位置、逐文件摘要与关闭 QA 后仍可复用的公共读取入口；没有凭证值。
- `preservation.json`、`cleanup.json`：原研究变更、历史制品、七项受保护依赖/政策及旧真实 A/B 保持；本轮端口、进程、容器、账号和私有凭证目录已清理。

测试目的为固定来源可复现、禁止回退和历史升级，以及宿主生命周期与权限。失败时先修复责任方并复验，不改写旧版本或放宽发布政策。具体命令与范围见 `validation-commands.json`。制品摘要在上层 `wealth-os-fixed-dataset-completion-evidence.json` 登记，本目录不保存自引用 hash。

原始失败日志和 Next 构建输出含有终端回车或行尾空白，以 `.gz` 无损保存，`raw-byte-preservation.json` 登记原始字节摘要。使用 Python `gzip.decompress(path.read_bytes())` 或 `gzip -dc <文件>` 恢复原字节；没有清洗原始输出，也没有增加 Git 空白规则豁免。
