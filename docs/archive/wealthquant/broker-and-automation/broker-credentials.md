# 券商凭证运行手册

类型：安全运行手册
状态：维护中
最后核验：2026-07-21
权威范围：券商登录/交易凭证的录入、主密钥轮换、吊销、恢复和生产准入

## 安全边界

真实交易凭证只允许用于 QMT（miniQMT）或 PTrade 连接。不得为 IBKR、富途或其它
非白名单供应商录入、轮换或启用 production 交易凭证；供应商范围与准入前置条件见
[QMT（miniQMT）与 PTrade 真实交易接入边界](qmt-ptrade-connectors.md)。

券商凭证只允许通过“设置 → 交易接入 → 券商连接 → 管理凭证”或对应受认证 API 写入。系统不提供查看明文端点，也不在响应、审计详情、日志或前端状态中保存明文和密文。列表只返回 `key_name`、末四位掩码、状态、凭证版本、主密钥版本和时间元数据。

每条本地凭证使用 AES-256-GCM 信封加密：

1. 为凭证明文生成随机 256-bit 数据密钥和 96-bit nonce。
2. 使用 `connection_id + key_name` 作为附加认证数据加密明文。
3. 使用当前版本主密钥和独立 nonce 包裹数据密钥。
4. 数据库只保存版本化 envelope；主密钥只存在于 secret manager 和 API/Broker Worker 运行环境。

该设计基于 `cryptography` 的 [AESGCM 官方接口](https://cryptography.io/en/stable/hazmat/primitives/aead/)。nonce 唯一性、附加认证数据和完整性失败均由服务强制处理。

## 日常录入与凭证值轮换

只有 `admin` / `trader` 可以新增、轮换、重包裹或吊销，`viewer` 只能查看元数据。

1. 先在券商或 connector 侧创建最小权限凭证；只读快照与交易提交应使用不同权限。
2. 在目标连接中填写稳定的 `key_name` 和新凭证值。
3. 保存成功后页面立即清空输入。确认列表显示正确末四位和 `第 1 版`。
4. 轮换凭证值时选择同一 `key_name` 的“轮换”，先在系统保存新值，再切换 connector。
5. 验证新凭证完成只读快照或 sandbox 操作后，在券商侧撤销旧值。
6. 检查 `last_used_at`、账户快照、订单回报和对账结果；不要仅凭保存成功判断接入正常。

同名写入递增 `secret_version` 并记录 `rotated_at`，但不会保留可恢复的旧明文。业务凭证轮换与主密钥轮换是两类动作，不能互相替代。

## 主密钥无中断轮换

主密钥最多保留三个版本，只用于短暂轮换和恢复窗口。以 `2026-07` 轮换到 `2026-10` 为例：

1. 在 secret manager 生成新的独立 32 字节 URL-safe Base64 密钥。
2. 同时配置旧/新两版，并把 current 指向新版本：

   ```dotenv
   BROKER_CREDENTIAL_MASTER_KEYS='{"2026-07":"<old>","2026-10":"<new>"}'
   BROKER_CREDENTIAL_CURRENT_KEY_ID=2026-10
   ```

3. 先部署 API 与 Broker Worker，确认健康检查、凭证元数据读取和既有 connector 均正常。
4. 对每个连接执行“应用当前主密钥”，或调用：

   ```text
   POST /api/v1/brokers/connections/{connection_id}/credentials/rewrap
   ```

5. 查询各连接凭证，确认所有 `active` 本地加密凭证的 `key_version` 均为 `2026-10`。`rewrapped_at` 应更新，`secret_version` 不应变化。
6. 完成数据库备份和一次受控 connector 验证后，从 secret manager 配置中删除旧版本并再次部署。
7. 再次读取并使用凭证；若任何连接仍引用旧 key ID，立即回滚密钥环配置，不要重新输入猜测值。

重包裹只解开并重新加密随机数据密钥，不解密凭证 payload，也不改变券商侧凭证。审计记录只包含连接、key ID 和计数。

## 吊销与失钥处置

“吊销”会把状态改为 `revoked`，立即清除数据库 envelope 和末四位掩码，只保留非秘密版本元数据。该动作不可恢复；完成后还必须在券商侧撤销对应凭证。

若主密钥疑似泄露：

1. 立即启用全局或相应组合的紧急停止，暂停 connector 与新订单。
2. 保留受影响旧密钥，加入新密钥并完成所有连接重包裹。
3. 在券商侧轮换实际登录/交易凭证，而不仅是重包裹数据库数据密钥。
4. 对连接、订单、成交、账户快照和审计记录执行时间窗调查。
5. 复核通过后移除旧主密钥，再解除交易阻断。

若主密钥永久丢失且无受控备份，系统无法解密对应 envelope。应吊销/清除记录，在券商侧生成新凭证并重新录入；不得绕过完整性校验或从日志恢复。

## 生产准入检查

- production 实盘启动校验同时要求连接级 Webhook 密钥和凭证主密钥环。
- API 与 Broker Worker 持有密钥；Research Worker/Scheduler、Broker Scheduler 和 Web 不持有。
- 本地 envelope 必须为 `envelope-aes256-gcm-v1`，活动凭证必须引用当前或受控上一版本 key ID。
- UI/API 响应不得包含 `secret_value`、`encrypted_secret_ref` 或完整凭证。
- 审计详情不得包含明文、密文、主密钥或可逆引用。
- 先通过 sandbox、账户只读同步、对账和影子运行，再申请有限交易权限。
- `BROKER_LIVE_TRADING_ENABLED=true` 不是单独准入依据。
