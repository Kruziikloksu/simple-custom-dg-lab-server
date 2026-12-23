# DG-LAB 中转服务的许可与分发

Copyright © 2025–2026 Kruziikloksu

本次发行将原有中转程序改为同时支持 V3/V4，增加设备状态管理、波形编辑器和 SDK 波形数据。自 v2.0.0 起，项目整体按 [GNU GPL 第 3 版](LICENSE)（GPL-3.0-only）发布，不提供任何明示或默示担保，具体以许可证为准。此前已按 MIT 许可发布的代码继续适用[原始 MIT 声明](LICENSE-MIT-legacy.txt)。历史许可不覆盖新加入的 SDK 数据。

| 组件 | 来源、改动和许可 |
| --- | --- |
| 服务端与编辑器 | [v2.0.0 对应源码](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/tree/v2.0.0)、[Windows 构建脚本](build.ps1) 和 [Linux 与 macOS 打包脚本](.github/scripts/package_unix.py)，GPL-3.0-only |
| 64 个 SDK 波形 | [dungeonlab-open/dglab-kit 1.0.8](https://www.npmjs.com/package/dglab-kit/v/1.0.8)，[GPL-3.0](src/editor/SDK-LICENSE.txt)。调整分组、排序和 ID，保留标签和原始波形帧。生成脚本见 tests/pulse_sdk.mjs 与 src/export_waves.py |
| 运行时 | 各平台发布包使用 CPython、PyInstaller 及 requirements.txt 所列依赖。Windows 的许可声明见 Release 附件 LICENSES.txt，Linux 与 macOS 的声明见各压缩包内的 LICENSES.txt |

下载同一标签的源码可重建 Windows EXE。Linux 与 macOS 使用同一标签的服务源码和[独立构建工作流](.github/workflows/unix-release.yml)，包内 BUILD.txt 列出对应的源码与打包脚本提交。依赖安装、打包和测试步骤见 [README](README.md)。使用官方 Python 和 TypeScript SDK 的联调脚本位于 tests/。服务独立实现 WebSocket 中转逻辑。

## 商用、署名与安全

本项目由 Kruziikloksu 独立维护。设备名称只用于说明兼容性。DG-LAB 没有开发、运营、认证或推荐本项目，也未授予使用其商标、Logo 或其他品牌素材的权利。

根据 [DG-LAB 开放协议与开源项目商用及安全说明](https://github.com/dungeonlab-open/.github/blob/main/DG-LAB_LICENSE_CN.md)，在遵守适用法律和各项许可证的前提下，可以用于免费或收费产品及服务。使用该说明覆盖的公开资料与代码，无需另向 DG-LAB 申请商用许可、支付授权费或分成。再分发时请保留适用的署名、许可证及修改声明，按相应许可证提供完整对应源码与构建方法。第三方素材和依赖库仍受各自条款约束。

协议参考自 [DG-LAB 蓝牙协议文档](https://github.com/dungeonlab-open/dglab-bluetooth-protocol)，作者为 DG-LAB / dungeonlab-open，许可为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本项目以自己的代码和说明实现通道映射、波形编辑和格式转换。SDK 和官方 WebSocket 服务端另按 GPL-3.0 分发。

### 使用前阅读

- 请先查阅适用设备的官方安全须知，包括禁用人群、禁用部位、配件和停止方法。[郊狼](https://github.com/dungeonlab-open/dglab-bluetooth-protocol/blob/main/safety-notices/coyote.md) · [负鼠](https://github.com/dungeonlab-open/dglab-bluetooth-protocol/blob/main/safety-notices/opossum.md) · [豹走棒](https://github.com/dungeonlab-open/dglab-bluetooth-protocol/blob/main/safety-notices/leoprage-wand.md) · [灵猫](https://github.com/dungeonlab-open/dglab-bluetooth-protocol/blob/main/safety-notices/civet.md)
- 仅供符合当地年龄要求的成年人在清醒且明确自愿的情况下使用。由佩戴者决定上限、保留随时撤回同意和停止的能力。先在未佩戴时验证绑定、通道与停止操作。出现异常或不适，立即在 App 或设备上停止。断网时远程停止可能无法送达。
- 配对地址、二维码、控制令牌和设备状态属于敏感信息。仅在可信网络使用，避免公开转发或录屏泄露。反馈问题请先移除凭据与设备标识，安全问题请私下报告给维护者。

### 本地数据

运行时在内存中处理绑定、设备状态、控制指令和回执。用户保存的波形与配置写入本机，启用文件日志时还会保存运行日志。远程 HTTP 请求和 WebSocket 消息会经配置的主机传输。请自行管理文件访问权限与留存期限。
