# simple-custom-dg-lab-server

[下载 v2.0.0](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/tag/v2.0.0) · [更新与升级说明](RELEASE_NOTES.md) · [许可与安全](LICENSING.md)

> 从 v0.0.5 升级请先备份 config.toml。新安装默认 TCP 24800，已有配置优先。客户端端口须与服务一致。各平台发布包均可独立运行，无需安装 Python。

基于 FastAPI 和 Uvicorn 的第三方 DG-LAB 中转服务。一个进程同时服务 V3 和 V4。WebSocket 面向自定义控制端，HTTP 面向应用集成和自动化脚本。保留原有的通道编号与 HTTP 路径，允许旧客户端继续访问 WebSocket 根路径。

## 快速开始

| 系统 | x64 | ARM64 |
| --- | --- | --- |
| Windows | [EXE](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/simple-custom-dg-lab-server.exe) | — |
| Linux | [Intel / AMD](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/simple-custom-dg-lab-server-v2.0.0-linux-x64.tar.gz) | [ARM64](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/simple-custom-dg-lab-server-v2.0.0-linux-arm64.tar.gz) |
| macOS | [Intel](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/simple-custom-dg-lab-server-v2.0.0-macos-x64.tar.gz) | [Apple Silicon](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/simple-custom-dg-lab-server-v2.0.0-macos-arm64.tar.gz) |

[Windows 校验值](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/SHA256SUMS.txt) · [Linux 和 macOS 校验值](https://github.com/Kruziikloksu/simple-custom-dg-lab-server/releases/download/v2.0.0/SHA256SUMS-unix.txt)

Linux 包在 Ubuntu 22.04 上构建并测试，未测试 Alpine 等使用 musl 的系统。macOS 包在 macOS 15 上构建并测试，未使用 Apple Developer ID 签名，也未经过 Apple 公证，系统可能拦截首次启动。

Windows 直接运行 `simple-custom-dg-lab-server.exe`。Linux 和 macOS 请解压到可写目录，在解压后的文件夹内打开终端，运行 `./simple-custom-dg-lab-server`。

以 Linux x64 为例，在下载目录执行

```sh
tar -xzf simple-custom-dg-lab-server-v2.0.0-linux-x64.tar.gz
cd simple-custom-dg-lab-server-v2.0.0-linux-x64
./simple-custom-dg-lab-server
```

也可以用 Python 3.11+ 从源码启动。以下命令适用于 Windows PowerShell。

```shell
python -m venv .venv
# Windows PowerShell
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python src/main.py
```

Linux 和 macOS 从源码启动时使用 `.venv/bin/python`。

启动后访问 [波形工作台](http://127.0.0.1:24800/waves)。默认监听 `0.0.0.0:24800`。首次启动会在可执行文件旁创建 `config.toml`，源码方式则在 `src` 下创建。使用单个服务进程，绑定和设备状态仅在内存中保存。

1. 手机与电脑连接同一可信局域网。在电脑打开 [V4 配对码](http://127.0.0.1:24800/dungeon_lab_temp_client_qr.png?protocol=v4) 或 [V3 配对码](http://127.0.0.1:24800/dungeon_lab_temp_client_qr.png?protocol=v3)，使用对应 App 的 Socket 控制扫码。
2. 查看 [在线 App 和设备](http://127.0.0.1:24800/dungeon_lab_devices)。V4 扫码成功后还需要 App 报告已连接的设备。HTTP 控制只针对内置控制端下选中的输出设备，不会向其他连接广播。
3. [本地 API 文档](http://127.0.0.1:24800/docs) 可查看各端点的参数。先在未佩戴状态确认通道、上限、停止和断线流程。重启服务后需重新扫码。

本项目与 DG-LAB 官方无隶属关系。仅限符合当地年龄要求的成年人在明确同意下使用。请阅读[官方安全说明](https://github.com/dungeonlab-open/.github/blob/main/DG-LAB_LICENSE_CN.md)和[设备须知](https://github.com/dungeonlab-open/dglab-bluetooth-protocol/blob/main/safety-notices/coyote.md)，由佩戴者设置上限并保留随时停止的能力。网络断开或设备异常时不能保证远程停止指令送达，请直接在 App 或设备上停止。请勿公开二维码、令牌或配对地址。

## 设备与通道

V4 根据 [官方 SDK 的设备定义](https://github.com/dungeonlab-open/dglab-kit/blob/main/README_CN.md) 选择设备。V3 继续使用旧版 A/B 接口，没有 V4 的槽位类型和传感器状态。

| 设备 | V4 类型 | 输出 | 官方库 ID |
| --- | --- | --- | --- |
| 郊狼 · Coyote | COYOTE_020、COYOTE_030 | A、B | preset-0 到 preset-23 |
| 负鼠 · Opossum | OVC_1 | A、B，跳过明确上报未接入配件的通道 | ovc-0 到 ovc-19 |
| 豹走棒 · Leoprage Wand | PANTHER_1 | 仅 A，相对强度以 10 为步长 | panther-0 到 panther-19 |
| 灵猫 · Civet | BMTR_1 | 只读传感器，可读取压力和原始状态，不计入输出设备 | 无 |

`GET /dungeon_lab_temp_client_info` 增加 deviceType、channelMask、mutedMask 和可选的 sensorPressure。channelMask 以位表示可用物理通道，1 是 A、2 是 B、3 是双通道。mutedMask 同样按位标记 App 静音的通道。只向 channelMask 中未静音的通道发送波形。对静音通道发送波形或调高强度会收到 HTTP 409 和响应头 `X-DGLAB-Error: channel_muted`，仍可清除任务和归零。只读压力取所选 App 的首个在线灵猫，多台传感器请用 `GET /dungeon_lab_devices` 查询完整列表。App 未上报上限时禁止向上调节强度，请在 App 内设置。

## 波形工作台

启动服务后在本机浏览器打开 [波形工作台](http://127.0.0.1:24800/waves)，无需连接设备。使用 HTTP 令牌时，在本机地址后加 `#` 和经过 URL 编码的令牌，避免分享含令牌的网址。工作台只做编辑和预览，保存不会向设备发指令。

1. 默认提供 64 个官方设备波形。可直接修改、恢复原版、创建副本，或导入官方 SDK 波形、旧版 `Dungeonlab+pulse:` 文本、工作台 JSON、十六进制帧数组。
2. 拖动设置强度，右键释放锚点，未锁定点自动插值。可按编号选点、修改频率、调整 1–3 个小节和末尾休息。下方绿线显示强度，橙线显示频率趋势。播放按钮只移动预览时间线。
3. 点击 **保存并应用** 或 Ctrl+S。服务在下次按 ID 调用时读取新内容。默认导出 SDK 波形，选择工作台项目格式可以额外保留锚点和小节，也可以只导出十六进制帧数组。
4. 复制调用参数后，向 `POST /dungeon_lab_saved_pulse_message?bindingId=<当前绑定>` 提交 JSON。实际发送前核对设备和通道。旧的原始帧和预设字符串接口继续按请求内容解析，只有按 ID 调用才使用对应的本地覆盖版本。

按[官方波形说明](https://www.dungeon-lab.cn/instructions-cn.html)，小节向上取整到完整脉冲元。支持固定、整节变化、元内变化、元间变化，也可按点编辑。普通点为 100 ms。导入的[郊狼帧](https://github.com/dungeonlab-open/dglab-bluetooth-protocol/blob/main/coyote/v3/README_CN.md)保留四组 25 ms 采样，前四字节编码频率，后四字节是 0–100 强度。频率参数并非 Hz，按设备区间量化。休息向下取整到 25 ms，末帧空位用零强度填充。高低频平衡由 App 管理。

### 可选的工作台扩展

工作台默认只加载设备预设和用户保存的波形。接入其他应用时，可以在 `waves.json` 同一目录放置 `wave-projects.json`，也可以通过 `DGLAB_WAVE_PROJECTS` 指定独立的 JSON 配置文件。仅加载数据，不执行扩展脚本。调整项目配置后重启服务，修改用户波形仍然即时生效。

```json
{
  "version": 1,
  "projects": [{
    "id": "studio",
    "name": "工作室",
    "events": {"Intro": "开始", "Outro": "结束"},
    "items": {
      "studio-quiet": {
        "label": {"cn": "静默", "en": "Silence"},
        "raw": ["0A0A0A0A00000000"]
      }
    }
  }]
}
```

- 每个项目需要唯一的 `id` 和显示名称 `name`。ID 使用小写字母开头，后接小写字母、数字或下划线，最多 32 位。`preset`、`ovc`、`panther`、`user` 为保留 ID。可参考[多项目配置](example/wave-projects.json)。
- `items` 为可选的模板字典，键以项目 ID 加短横线开头。模板使用 SDK 波形格式，可用同名的 `sources` 项附加编辑参数。保存修改只写入用户库，恢复默认值会移除本地覆盖。
- `events` 为可选的事件键到显示名的映射。键必须跨项目唯一，建议带应用前缀。工作台只在有事件时显示项目与通道选择器。使用 A、B 或 A+B 分配后保存，接入方从 `GET /api/waves` 的 `library.bindings` 读取，例如 `{"Intro.A":"studio-quiet","Intro.B":"preset-0"}`。无通道后缀的旧键作为两路默认值。服务不会因写入绑定自动发送指令。
- `GET /api/waves` 的 `projects` 列出项目元数据，模板已经合并到 `base` 和 `sources`。每份配置最多 4 MiB、32 个项目、256 个事件。若数据文件引用扩展模板或事件，请同时加载对应配置。切换项目集时建议通过 `DGLAB_WAVE_FILE` 分开保存各库。

### 波形库位置与升级

独立服务使用自己的数据目录，首次保存时自动创建。启动前可设置 `DGLAB_WAVE_FILE` 指定另一个文件。仅当需要与其他程序共享时，才为双方指定同一个绝对路径。

| 平台 | 默认路径 |
| --- | --- |
| Windows | `%LOCALAPPDATA%/simple-custom-dg-lab-server/waves.json` |
| Linux、macOS | `$XDG_DATA_HOME/simple-custom-dg-lab-server/waves.json`，未设置时为 `~/.local/share/simple-custom-dg-lab-server/waves.json` |

运行 `simple-custom-dg-lab-server.exe --wave-path` 查看实际路径。升级时如需沿用旧数据，请先备份旧文件，再运行 `simple-custom-dg-lab-server.exe --import-waves "旧文件的完整路径"`。导入会验证内容并创建独立副本，不会改动原文件，也不会覆盖已有库。两个命令均不会启动网络服务。Linux 和 macOS 可用 `./simple-custom-dg-lab-server` 加相同参数，源码版用 `python src/main.py`。

每个文件最多 128 个自定义或覆盖条目，总计不超过 4 MiB，每条最多 3000 帧。有编辑数据时会重新编译并核对 raw。

波形使用[官方 dglab-kit 的 Pulse 结构](https://github.com/dungeonlab-open/dglab-kit/blob/main/README_CN.md)。读取 `GET /api/waves/preset-0` 可取得单个 SDK 对象，也可把该格式直接提交给 `POST /dungeon_lab_pulse_message?channel=1&bindingId=<当前绑定>`。下面是一帧零强度的示例。

```json
{"label":{"cn":"静默","en":"Silence"},"raw":["0A0A0A0A00000000"]}
```

`GET /api/waves` 返回内置条目 base、编辑参数 sources 和本地 library。library.items 的每个值都是独立的 SDK 波形，library.sources 按相同 ID 记录可选编辑参数。纯 SDK 条目不需要 sources，工作台按 25 ms 逐点还原。写入时必须把完整的 library 对象作为 JSON 传给 `PUT /api/waves`，带上 `X-Wave-Edit: 1` 和读取时的 revision。发生版本冲突会返回 409，先导出当前修改再刷新页面。文件写入使用临时文件和原子替换。若进程在保存中崩溃并遗留 waves.json.lock，确认所有写入者已退出、备份文件后再移除该锁。

## 使用 HTTP

默认仅接受本机回环地址上的请求。可通过环境变量 `DGLAB_HTTP_TOKEN` 开启 Bearer 认证，设置后除本机的工作台静态页面外，HTTP 请求都须带 `Authorization: Bearer <token>`。WebSocket 分开处理，手机无需令牌。不要把未保护的服务暴露到公网。远程部署要在前置网关处理 TLS、鉴权和访问限制。

查询及控制使用以下约定。

- `GET /dungeon_lab_temp_client_info?protocol=v4&index=0` 返回配对码文本、绑定状态、可选设备数和当前选择。默认 V4，V3 使用 `protocol=v3`。兼容字段 clientId 为内置控制端 ID，targetId 为 App ID，slotId 为设备槽位。bound 只表示有 App，非空 bindingId 才表示当前目标可选。
- `GET /dungeon_lab_devices` 返回各 App 的设备、最新反馈与最近错误。多目标时将 `?bindingId=...` 附在控制路径上，或传 `?protocol=v4&targetId=...&slotId=...`。无匹配或多个匹配均返回 409。自动控制应始终使用 bindingId，断线、重新同步或停止后原标识失效。重新核对设备后再启用。
- `GET /dungeon_lab_temp_strength_info` 返回 strengthA、strengthB、strengthLimitA、strengthLimitB，未上报的值为 null。
- `POST /dungeon_lab_devices/refresh?targetId=...` 和 `POST /dungeon_lab_ping?targetId=...` 分别请求 V4 设备列表和 App 时间戳。

| POST 路径 | JSON 示例 | 语义 |
| --- | --- | --- |
| /dungeon_lab_strength_message | `{"channel":1,"mode":2,"value":0}` | 0 降低，1 增加，2 固定。V4 固定仅允许归零，其他固定值返回 422 |
| /dungeon_lab_clear_message | `{"channel":2}` | 清理 B 通道任务 |
| /dungeon_lab_pulse_message | `{"channel":1,"pulse":["0A0A0A0A00000000"]}` | 支持十六进制帧数组和旧版 JSON 数组字符串，每帧 100 ms |
| /dungeon_lab_saved_pulse_message | `{"id":"preset-0","channel":1,"scale":50,"immediate":false}` | 读取最新保存的波形，scale 只缩放帧内强度 |
| /dungeon_lab_preset_pulse_message | `{"channel":1,"preset":"Dungeonlab+pulse:0,1,8=0,20,0,1,1/0.00-1,0.00-1"}` | 解析旧版导出的 .pulse 字符串，可选 scale 为 0 到 100 |
| /dungeon_lab_message | `{"type":"msg","message":"clear-1"}` | 兼容 strength、pulse、clear 与 custom 的 preset-A / preset-B 命令 |
| /dungeon_lab_stop | `{}` | 使当前 bindingId 失效，尝试清两通道任务并将两通道归零 |

HTTP 通道 1、2 分别对应 A、B。V4 内部映射到 0、1。各波形请求均可指定 `"immediate":true` 替换旧波形。sent 仅表示已写出。V4 可追加 `wait=true` 等待实际任务响应，检查 result.reason 区分完成、清除、替换和取消。远端错误返回 502，超时返回 504。超时后请先确认设备状态，勿直接重试增量命令。V3 无任务回执。V4 正向调整要求收到当前强度和上限。

## 自定义 WebSocket 控制端

| 版本 | 控制端 | 手机扫码时使用的 WebSocket 地址 |
| --- | --- | --- |
| V4 | `ws://电脑IP:24800/v4` | `ws://电脑IP:24800/v4?tid=<hello.clientId>` |
| V3 | `ws://电脑IP:24800/v3` 或根路径 | `ws://电脑IP:24800/v3/<bind.clientId>`，旧路径 `/<bind.clientId>` 也可用 |

二维码封装见[官方服务说明](https://github.com/dungeonlab-open/dglab-websocket-server/blob/main/README_CN.md)。外部控制端自行生成其二维码。HTTP 的配对码只对应内置控制端。

- V4 允许一个控制端连接多个 App。按 client_attached 得到的 App ID 发送 `{"type":"message","clientId":"<App ID>","data":{"t":"req","reqId":"1","m":"devices.get"}}`。服务按连接关系路由，不解析外部控制端的 data。设备操作格式参考[TypeScript SDK](https://github.com/dungeonlab-open/dglab-kit/blob/main/README_CN.md)和[Python SDK](https://github.com/dungeonlab-open/dglab-kit-python/blob/main/README_CN.md)。
- V3 为一对一配对，支持路径挂接与显式 bind、数字命令 1–4、标准 clientMsg 定时波形、原项目 msg 和 custom 预设。绑定成功值为 200。对断线返回 break，需重新连接。无法解析的任意自定义波形不会被循环转发。
- [Unity 示例](example/DungeonLabExample) 中 HTTP 走本机回环接口，WebSocket 示例演示 V3，pairingUrl 可交给二维码组件。V4 自定义控制端可参考 [SDK 联调测试](tests/sdk_smoke.py)。

## 配置与开发

Linux 和 macOS 使用 [GitHub Actions 工作流](.github/workflows/unix-release.yml) 构建。在 Actions 中选择 **Build Linux and macOS release archives**，点击 **Run workflow**，填写已有的发布标签。工作流从该标签取服务源码，分别在四种原生环境中[打包](.github/scripts/package_unix.py)、解压并启动验证，通过测试后将压缩包保存为工作流附件。发布到 Release 需要单独上传。包内的 `BUILD.txt` 记录源码、构建脚本提交和依赖版本。

[Misc] 保留 PORT、RUN_TEMP_CLIENT、HEARTBEAT_INTERVAL、LOG_TO_FILE。RUN_TEMP_CLIENT=false 时两套内置控制端一起关闭，外部连接不会被当作 HTTP 目标。旧 TEMP_CLIENT_HOST 已无需设置。SHOW_QR 控制终端 V4 配对码，V3_LEGACY_QR=true 适用于需要未编码旧地址的扫描器。自动选址优先选择 192.168.x.x，其次选择 10.x.x.x 和 172.16–31.x.x，避免直接使用 VPN 默认路由。多网卡时请核对手机可达地址，可用 DGLAB_PAIR_HOST 指定本机 IPv4，或设置优先级更高的 `PUBLIC_WS_URL = "ws://192.168.1.10:24800/v4"`，V3 自动使用同主机的 /v3。IDLE_TIMEOUT 与 RPC_TIMEOUT 均以秒计。V4 波形回执单独采用 PULSE_ACK_TIMEOUT（默认 8 秒）加上本次和同一通道排在前面尚未完成的波形总时长的 110%。替换和清除会重置对应通道的排队计时，不会重发波形。每个通道最多同时等待 128 个波形回执，满时追加请求会返回 429 和 `X-DGLAB-Error: queue_full`，仍可替换、清除和归零。配置改动后重启。

```powershell
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest -q
.venv/Scripts/ruff check src tests
./build.ps1
# 可选，独立环境运行官方 SDK 对 Windows 成品的联调
py -3.13 -m venv .venv/sdk
.venv/sdk/Scripts/python -m pip install dglab-kit-python==0.1.2
.venv/sdk/Scripts/python tests/sdk_smoke.py
```

修改内置预设后，执行 `.venv/Scripts/python src/export_waves.py` 更新 defaults.json。浏览器测试需要本机 Edge，安装 `npm install --prefix .venv/editor playwright-core` 后在 PowerShell 设置 `$env:NODE_PATH="$PWD/.venv/editor/node_modules"`，运行 `node tests/editor.cjs` 验证 Windows EXE 的编辑、保存、重载和导入。

## 兼容范围

官方库包含 24 个郊狼、20 个负鼠和 20 个豹走棒条目，共 1,653 帧。保留 0–15 的编号，新增的 8 个郊狼条目依次为挤压、气泡、律动、电波、舞步、攀登、树荫、脉冲。16 个历史预设经转换后与 dglab-kit 1.0.8 的同名郊狼波形逐帧一致，共 693 帧。强度取整时舍去小数，整节渐变在相邻脉冲元间共用边界频率，每个点内的频率保持一致。旧库中“快速按捏”重复了“按捏渐强”的记录，现根据 SDK 的帧结果重建。已保存的旧重复字符串没有名称，仍会按其实际数据解析。可用以下命令复查标签和每帧数据。

```powershell
npm install --prefix .venv/sdk dglab-kit@1.0.8
Copy-Item tests/pulse_sdk.mjs .venv/sdk/pulse_sdk.mjs
node .venv/sdk/pulse_sdk.mjs
```

旧版 `Dungeonlab+pulse:` 仅作为兼容输入。公开文档没有给出完整文件语法，头部第三个数值只做格式校验，不用它调整设备。非锚点数值与插值结果冲突时保留导出的强度并固定该小节的采样点。倍速、休息单位和未覆盖的滑条档位仍依赖原项目推算。

更新 SDK 波形时先运行 `node .venv/sdk/pulse_sdk.mjs --update`，再运行 `.venv/Scripts/python src/export_waves.py` 并复查。SDK 数据来自 [dglab-kit 1.0.8](https://www.npmjs.com/package/dglab-kit/v/1.0.8)，单独保留[上游许可证](src/editor/SDK-LICENSE.txt)。测试使用模拟 App，无法替代真实 App、固件及设备上的验证。旧导出字符串按原项目推算的滑条映射转换，参考 [转换函数](src/pulse.py) 与 [16 份预设](src/presets.py)。不保证还原 App 编辑器的播放效果或兼容其他导出格式。


## 许可与商业使用

v2.0.0 整体采用 [GPL-3.0-only](LICENSE)。旧版已授予的 [MIT 许可](LICENSE-MIT-legacy.txt) 继续有效。遵守各组件许可与适用法律时可用于收费或免费产品。再分发请保留声明并按许可提供完整对应源码。请在使用前阅读[许可范围、商用条件、隐私和四种设备的安全须知](LICENSING.md)及 [DG-LAB 官方说明](https://github.com/dungeonlab-open/.github/blob/main/DG-LAB_LICENSE_CN.md)。
