# DG-LAB 中转服务 v2.0.0

独立服务的默认数据目录为 simple-custom-dg-lab-server。运行 `--wave-path` 查看实际位置，运行 `--import-waves 文件路径` 可将旧库导入到尚未创建的新库。波形工作台使用产品名称 Coyote、Opossum 和 Leoprage Wand。

[对应源码](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/tree/v2.0.0) · [使用与构建说明](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/blob/main/README.md) · [Linux 和 macOS 构建记录](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/actions/runs/51454172163)

| 系统 | x64 | ARM64 |
| --- | --- | --- |
| Windows | [EXE](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/simple-custom-dg-lab-server.exe) | — |
| Linux | [Intel / AMD](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/simple-custom-dg-lab-server-v2.0.0-linux-x64.tar.gz) | [ARM64](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/simple-custom-dg-lab-server-v2.0.0-linux-arm64.tar.gz) |
| macOS | [Intel](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/simple-custom-dg-lab-server-v2.0.0-macos-x64.tar.gz) | [Apple Silicon](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/simple-custom-dg-lab-server-v2.0.0-macos-arm64.tar.gz) |

[Windows 校验值](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/SHA256SUMS.txt) · [Linux 和 macOS 校验值](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/SHA256SUMS-unix.txt)

Linux 包在 Ubuntu 22.04 上构建并测试，未测试 Alpine 等使用 musl 的系统。macOS 包在 macOS 15 上构建并测试，未使用 Apple Developer ID 签名，也未经过 Apple 公证，系统可能拦截首次启动。

Windows 直接运行 `simple-custom-dg-lab-server.exe`。Linux 和 macOS 请解压到可写目录，在解压后的文件夹内打开终端，运行 `./simple-custom-dg-lab-server`。 启动后访问 [波形工作台](http://127.0.0.1:24800/waves)。首次启动会在程序旁创建 `config.toml`。

## 版本变化

- 一个进程同时支持 V3 和 V4，保留旧版 WebSocket 根路径与 HTTP 通道编号。V4 可按 App、槽位和绑定选择设备。
- 新增本地可视化波形编辑器，内置 64 个 SDK 波形，扩展项目、模板和事件通过 wave-projects.json 配置。保存后可在运行时读取。
- 支持郊狼、负鼠、豹走棒与灵猫压力数据。区分物理通道和 App 静音状态，同通道排队时按待播放时长等待回执。
- 默认 TCP 端口由 4503 调整为 24800。升级前备份 config.toml，保留旧配置时请核对实际端口。远程 HTTP 访问需设置 DGLAB_HTTP_TOKEN。

Windows EXE 的 SHA-256 为 `26B48CD13B70CEEFE62B18A67EE978959455619D56685D083F0775A08310D875`。

本版本按 [GPL-3.0](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/blob/v2.0.0/LICENSE) 发布，历史版本及第三方组件保留原有许可。请先阅读[商用、隐私与设备安全说明](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/blob/v2.0.0/LICENSING.md)。第三方项目，已通过模拟 App 测试，未进行实机验证。
