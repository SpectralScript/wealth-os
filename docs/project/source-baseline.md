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
当前 commit 锚点为 WealthOS `fda028c966597866e6efd3ab561845030a4e4746` 与 WealthQuant
`8f0d8756deaa7f74ecb0580f7c5ba8d56f53d099`；WealthQuant a6 已形成签名提交，WealthOS a6/R01
仍待本地固化。
远程推送不属于本地源码基线建立动作。
