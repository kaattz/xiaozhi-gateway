# xiaozhi-gateway

内网小智前置网关，负责唤醒仲裁和当前房间上下文。

## HAOS Add-on 部署

推荐把 `xiaozhi-gateway` 放在 HAOS `192.168.166.68` 上：

```text
HAOS 192.168.166.68
  ├─ Home Assistant
  └─ xiaozhi-gateway add-on: 8125
```

### GitHub 仓库安装

先把当前代码提交并推送到 GitHub：

```bash
git add .
git commit -m "feat: add xiaozhi gateway haos addon"
git push
```

然后在 Home Assistant 里添加仓库：

```text
设置 -> 加载项 -> 加载项商店 -> 右上角三个点 -> 仓库
```

填入：

```text
https://github.com/kaattz/xiaozhi-gateway
```

刷新加载项商店后安装 `Xiaozhi Gateway`。

### 依赖说明

| 依赖 | 安装位置 |
|---|---|
| `libopus` | `xiaozhi-gateway` add-on 容器内 |
| `opuslib` | `xiaozhi-gateway` Python 环境 |

不要在 HAOS 主系统里装 `libopus`，add-on 容器会自己带运行依赖。

### Add-on 配置

`xiaozhi-gateway` add-on 配置页里填写播报和设备信息：

```yaml
addon_version: "0.1.18"
announcement_enabled: true
announcement_provider: doubao
doubao_app_id: "你的火山语音合成服务 AppID"
doubao_access_key: "你的火山语音合成服务 Access Token"
doubao_resource_id: seed-tts-2.0
doubao_voice: zh_female_xiaohe_uranus_bigtts
doubao_sample_rate: 16000
doubao_speech_speed: 正常
ha_base_url: "http://homeassistant.local:8123"
ha_access_token: "你的 Home Assistant 长期访问令牌"
public_stream_base_url: "http://192.168.166.68:8125"
ha_playback_request_timeout_seconds: 5
devices:
  - key: living_room_xiaozhi
    device_id: "你的ESP32_WIFI_MAC"
    client_id: livingroom_xiaozhi
    room_id: living_room
    room_name: 客厅
    ha_area_id: living_room
    ha_device_id: ""
    wake_group: public_area
    priority: 10
    mic_gain_offset_db: 0.0
```

保存配置并重启 add-on 后，启动脚本会自动生成 `/config/devices.yaml`。不要再手工改 add-on 配置目录里的 `devices.yaml`，下次重启会被配置页内容覆盖。

请在 HA 加载项信息页确认已安装 0.1.18 或更高版本，再使用 Voice PE 固件下载功能。若商店仍显示旧版本，先刷新仓库并检查更新。

`announcement` 播报模式默认配置：

```yaml
announcement:
  enabled: true
  provider: "doubao"
  frame_format: "opus"
  frame_duration_ms: 60
  doubao:
    app_id: "你的火山语音合成服务 AppID"
    access_key: "你的火山语音合成服务 Access Token"
    resource_id: "seed-tts-2.0"
    voice: "zh_female_xiaohe_uranus_bigtts"
    sample_rate: 16000
    speech_speed: "正常"
```

`playback` 是 Voice PE 把小智 TTS 原始 Opus 音频转给 HA `media_player` 播放时使用的配置：

```yaml
playback:
  ha_base_url: "http://homeassistant.local:8123"
  ha_access_token: "你的 Home Assistant 长期访问令牌"
  public_stream_base_url: "http://192.168.166.68:8125"
  request_timeout_seconds: 5.0
```

`public_stream_base_url` 必须是 Home Assistant 和实际播放器能访问到的 gateway 地址，不能填 `127.0.0.1` 或 `localhost`。

ESP32 端网关地址配置为：

```text
http://192.168.166.68:8125
```

## Docker 部署

1. 在要运行 Docker 的机器上克隆项目：

```bash
git clone https://github.com/kaattz/xiaozhi-gateway.git
cd xiaozhi-gateway
```

2. 创建并修改设备配置：

```bash
cp config/devices.example.yaml config/devices.yaml
```

```yaml
devices:
  living_room_speaker:
    device_id: "aa:bb:cc:dd:ee:ff"
    client_id: "xiaozhi-living-room"
    room_id: "living_room"
    room_name: "客厅"
    ha_area_id: "living_room"
    ha_device_id: ""
    wake_group: "public_area"
    priority: 10
    mic_gain_offset_db: 0.0
```

3. 启动服务：

```bash
docker compose up -d --build
```

4. 检查健康状态：

```bash
curl http://127.0.0.1:8125/health
```

5. ESP32 端网关地址配置为：

```text
http://NAS_IP:8125
```

6. Home Assistant MCP 集成里的 gateway URL 配置为：

```text
http://NAS_IP:8125
```

## Voice PE 固件升级

网关只向内网提供当前版本的公开升级包。设备从原网关地址取包，小智云激活和语音连接仍使用原配置。升级由用户在 HA 中选中单台设备后发起，网关没有上传或安装接口。

1. 确认设备使用 v2 双槽分区，引导程序支持回滚，且已安装带发布公钥和 HA 更新实体的固件。首次安装可通过可信的用户级 MCP 入口或 USB 完成。配置 HA MQTT，限制安装主题只允许 HA 发布。
2. 在发布机用小智固件仓库的 `scripts/package_voice_pe_ota.py` 生成 Voice PE 应用镜像和签名清单。签名私钥留在发布机。整机镜像和 ZIP 不能直接用于 OTA。
3. 在 `devices.yaml` 同级目录下创建 `firmware/home-assistant-voice-pe/`。HAOS 加载项内对应 `/config/firmware/home-assistant-voice-pe/`，Docker Compose 宿主机对应 `./config/firmware/home-assistant-voice-pe/`。
4. 先放入按摘要命名的 `<sha256>.bin`，再在同一目录用临时文件原子替换 `manifest.json`。无需重启网关。仅当前清单对应的镜像可下载。
5. 在 HA 的设备页核对目标版本，设备空闲时选择安装。进度达到 100% 表示写入完成，重启后核对实际运行版本。若回到旧版，先检查设备启动日志和升级包，再手动重试。

清单上限为 4 KiB，镜像上限为 `0x3f0000` 字节。网关检查清单格式、板型、长度和 SHA-256，设备用内置公钥验证签名。出现 404 时检查目录、文件和当前摘要，出现 503 时检查网关读取权限、清单格式和镜像完整性。

## Wake Arbitration

ESP32 开启 Wake Arbitration 后，会在唤醒词命中时向 gateway 上报结构化字段，不上传唤醒音频：

```json
{
  "device_id": "aa:bb:cc:dd:ee:ff",
  "client_id": "xiaozhi-living-room",
  "wake_word": "你好小智",
  "wake_rms_dbfs": -18.5
}
```

设备配置字段：

| 字段 | 默认 | 说明 |
|---|---:|---|
| `wake_group` | 设备 key | 容易串音的设备填同一个组；不同组互不抢占。 |
| `priority` | `0` | 响度差小于阈值时，数值大的优先。 |
| `mic_gain_offset_db` | `0.0` | 麦克风增益校准，参与 `wake_rms_dbfs + mic_gain_offset_db` 比较。 |

同一 `wake_group` 内多个设备在短窗口内唤醒时，只允许校准后响度更高的设备进入会话；单设备组直接允许。不同组可以同时 active。

`GET /active-context` 在多个会话同时 active 时返回：

```json
{"active": false, "status": "multiple_active_contexts"}
```

这时 `ha-mcp-for-xiaozhi` 不会猜默认房间；用户明确说了房间/区域的 HA 工具调用仍可继续。

## 常用接口

| 接口 | 用途 |
|---|---|
| `GET /health` | 健康检查 |
| `GET /devices` | 查看设备和房间配置 |
| `GET /firmware/home-assistant-voice-pe/manifest.json` | 下载当前 Voice PE 签名清单 |
| `GET /firmware/home-assistant-voice-pe/<sha256>.bin` | 下载清单对应的应用镜像 |
| `POST /wake-detected` | 设备上报唤醒 |
| `POST /session/end` | 设备结束会话 |
| `GET /active-context` | HA MCP 获取当前房间上下文；多 active 时返回 `multiple_active_contexts` |
| `GET /announcement/status` | 查看播报 TTS 是否启用、provider、voice 和凭据是否已加载，不返回密钥 |
| `POST /announcement/jobs` | 把播报文本生成本地播放音频任务 |
| `GET /announcement/jobs/{job_id}/frames` | 分页获取播报任务的 base64 Opus 帧 |
| `POST /playback/sessions` | 创建 HA 播放会话，返回 WebSocket 上传地址和 Ogg Opus 流地址 |
| `WS /playback/sessions/{session_id}/upload` | Voice PE 上传裸 Opus 帧并接收 `ha_playback_*` 状态 |
| `GET /playback/sessions/{session_id}/stream.ogg` | HA `media_player` 拉取 Ogg Opus 音频流 |
| `DELETE /playback/sessions/{session_id}` | 取消指定播放会话 |

## Announcement Audio

这个功能用于播报固定文字。HA 写入 `text.<client_id>_announcement` 后，ESP32 从 gateway 拉取音频并本地播放，不上传到小智云，也不让小智云改写内容。

`text.<client_id>_zhi_ling` 入口已移除，避免把文本误当作小智云对话输入。现在 HA 侧只有普通播报入口：

| 实体 | 行为 |
|---|---|
| `text.<client_id>_announcement` | 普通播报，只本地播放，不开麦。 |

调用示例：

```yaml
action: text.set_value
target:
  entity_id: text.livingroom_xiaozhi_announcement
data:
  value: 晚饭好了。
```

`doubao` provider 使用火山 TTS2 V3 双向流式 WebSocket 正式接口。`doubao_voice` 填音色列表里的 voice_type，例如 `zh_female_xiaohe_uranus_bigtts`；这个 2.0 音色要配 `doubao_resource_id: seed-tts-2.0`。`doubao_speech_speed` 可选 `正常`、`慢速`、`快速`，分别映射到 TTS2 的 `speech_rate` 0、-20、20。如果要试 S2S-Omni 小何，可填 `zh_female_xiaohe_jupiter_bigtts`，但要同步确认该音色对应的 resource ID。`bailian`、`piper` 名称预留，不做自动降级。

排查 TTS：

```bash
curl http://GATEWAY_IP:8125/announcement/status
```

如果 `/announcement/jobs` 失败，add-on 日志会输出 `announcement tts unavailable`，并带上 `reason`。常见值：`missing_credentials`、`authentication_failed`、`timeout`、`empty_audio`、`provider_error`。

普通播报必须继续使用 `text.<client_id>_announcement`，不会自动开麦。
