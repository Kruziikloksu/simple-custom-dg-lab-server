# DG-LAB 中转服务 v2.0.0

独立服务的默认数据目录为 simple-custom-dg-lab-server。运行 `--wave-path` 查看实际位置，运行 `--import-waves 文件路径` 可将旧库导入到尚未创建的新库。波形工作台使用产品名称 Coyote、Opossum 和 Leoprage Wand。

[下载 Windows x64 发布包](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/tag/v2.0.0) · [对应源码](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/tree/v2.0.0) · [使用与构建说明](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/blob/v2.0.0/README.md)

- 一个进程同时支持 V3 和 V4，保留旧版 WebSocket 根路径与 HTTP 通道编号。V4 可按 App、槽位和绑定选择设备。
- 新增本地可视化波形编辑器，内置 64 个 SDK 波形，扩展项目、模板和事件通过 wave-projects.json 配置。保存后可在运行时读取。
- 支持郊狼、负鼠、豹走棒与灵猫压力数据。区分物理通道和 App 静音状态，同通道排队时按待播放时长等待回执。
- 默认 TCP 端口由 4503 调整为 24800。升级前备份 config.toml，保留旧配置时请核对实际端口。远程 HTTP 访问需设置 DGLAB_HTTP_TOKEN。

直接运行 simple-custom-dg-lab-server.exe，浏览器访问 http://127.0.0.1:24800/waves 。程序会在缺少配置时自动生成配置文件。Windows EXE 的 SHA-256 为 `26B48CD13B70CEEFE62B18A67EE978959455619D56685D083F0775A08310D875`。

本版本按 [GPL-3.0](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/blob/v2.0.0/LICENSE) 发布，历史版本及第三方组件保留原有许可。请先阅读[商用、隐私与设备安全说明](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/blob/v2.0.0/LICENSING.md)。第三方项目，已通过模拟 App 测试，未进行实机验证。
