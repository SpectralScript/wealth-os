# WealthOS 源码基线

- 基线日期：2026-08-20
- 仓库：`git@github.com:SpectralScript/wealth-os.git`
- 基线分支：`codex/r01-data`
- 平台版本：`0.1.0`
- WealthQuant 依赖：精确绑定 `wealth-quant==0.1.0a6`
- 依赖方向：`wealth-os -> wealth-quant`
- SSH 签名公钥：`/Users/dengcy/.ssh/id_rsa.pub`
- SSH 公钥指纹：`SHA256:ma/ObSg9eFJE+fv33NSLseQrSX0r8pTah1up/C8y9Ok`

本基线以迁移关闭门禁、Python 导入/测试、前端类型检查和受控 WealthQuant wheel 校验为准。
当前本地签名功能提交为 WealthOS `54beb5faeb4e048d2519062ec3449bc45a232af3` 与 WealthQuant
`8f0d8756deaa7f74ecb0580f7c5ba8d56f53d099`；后续 WealthOS 证据提交只收口基线文档，不改变运行时代码。
远程推送不属于本地源码基线建立动作。
