# TanQi Drawing Bot API 接口文档

- **Base URL（生产环境）**：`https://tanqibot.up.railway.app`
- **交互式文档**：`/docs`（Swagger UI）、`/redoc`（ReDoc）
- **通用响应头**：所有 HTTP 响应均包含 `X-Trace-ID`，用于链路日志排查。
- **适用客户端**：
  - **`TQRobot`**（Bumi 机器人控制端：`bumi_app.py`、`pwa_app.py`、`web_app.py`、`flet_app.py`、`voice_robot.py`）
  - **`TQ-course-player`**（Android 课程播放器：`AiDrawingApiService.kt`、`DoubaoImageApiService.kt`、`VolcengineRealtimeManager.kt`）
  - **管理端 / 家长端**（成长报告、音色设置、缓存管理）

---

## 一、 认证方式

| 接口分组 | 认证 Header | 说明 |
| :--- | :--- | :--- |
| **设备端 (`/api/device/v1/*`)** | `x-device-token: <token>` 或 `Authorization: Bearer <token>` | 标识独立设备与会话上下文；未传 Token 的 `/chat` 会分配临时匿名 ID，其余受保护接口返回 `401`。 |
| **管理端 (`/api/admin/*`)** | `Authorization: Bearer <ADMIN_KEY>` | 需服务端配置环境变量 `ADMIN_KEY`；未配置时返回 `503`，校验失败返回 `403`。 |
| **通用端 (`/api/generate`, `/health`)** | 无 | 公开健康检查与通用生图历史接口。 |

---

## 二、 系统健康检查

### 1. 服务根路径 / 健康检查
- `GET /` → `200 OK`：`{"status": "ok", "message": "Toddler Drawing Dreamer API is running"}`
- `GET /health` → `200 OK`：`{"status": "healthy"}`
- `GET /api/health` → `200 OK`：`{"status": "ok", "timestamp": 1700000000.0}`

---

## 三、 设备端对话与语音接口（`TQRobot` & `TQ-course-player`）

### 1. 文本对话（支持 JSON 与 SSE 流式）
- **URL**：`POST /api/device/v1/chat`（兼容别名：`POST /api/v1/chat`）
- **Query 参数**：
  - `stream`（`bool`，可选，默认 `false`）：为 `true` 或请求头 `Accept: text/event-stream` 时返回 SSE 流。
- **Request Body**：
  ```json
  {
    "text": "帮我画一只在草地上跑的小兔子"
  }
  ```
- **Response（`stream=false`，`200 OK`）**：
  ```json
  {
    "text_response": "好呀，小探宝这就给你画一只在草地上跑的小兔子！画好了看屏幕，点打印就能出纸。",
    "action": {
      "type": "draw",
      "status": "generating",
      "prompt": "一只在草地上跑的小兔子",
      "scroll_id": "uuid",
      "seed": 123456
    },
    "audio_base64": "<base64 mp3>",
    "stt_empty": false,
    "requires_drawing": true,
    "device_token": "device-001",
    "turn_count": 1,
    "draft_prompt": "一只在草地上跑的小兔子"
  }
  ```
- **Response（`stream=true`，`text/event-stream`）**：
  - 先按文本分片推送 `data: <text_chunk>\n\n`
  - 末尾推送控制帧：`data: {"action": ..., "draft_prompt": ..., "requires_drawing": ...}\n\n`
- **机器人动作指令（服务 `TQRobot`）**：当识别到控制意图（前进、后退、左转、右转、停止、跳舞、挥手、握手、起立、坐下、欢呼）且未触发绘画/打印时，`action` 返回：
  ```json
  {
    "type": "robot",
    "robot_command": { "command": "dance" },
    "command": "dance"
  }
  ```

### 2. 语音对话（支持 `WAV` 与 `WebM`）
- **URL**：`POST /api/device/v1/voice`
- **Headers**：
  - `x-device-token`: 必填
  - `Content-Type`: `audio/wav`（`TQ-course-player` / `voice_robot.py`）或 `audio/webm`（`TQRobot` Web/PWA/Flet）等（服务端同时结合文件头魔数自动识别 `wav`/`webm`/`ogg`/`mp3`/`m4a`）
- **Request Body**：原始音频二进制流（单次上限 `25 MB`，超限返回 `413`）
- **Response（`200 OK`）**：结构同 `POST /api/device/v1/chat`（含 `text_response`、`action`、`audio_base64`）。
- **错误码**：
  - `400`：空音频体
  - `401`：缺少 `x-device-token`
  - `413`：音频体积超过 25 MB
  - `422`：首次对话上传纯静音 WAV 录音

### 3. 云端 TTS 语音合成
- **POST 方式**：`POST /api/device/v1/tts`（兼容 `/api/v1/tts`）
  ```json
  {
    "text": "小朋友们大家好！",
    "voice": "default",
    "speed": 1.0
  }
  ```
- **GET 方式**：`GET /api/device/v1/tts?text=...&voice=default&speed=1.0`（兼容 `/api/v1/tts`，超长文本自动截断至 150 字）
- **Response（`200 OK`）**：`audio/mpeg` 二进制 MP3 音频流。

### 4. 对话历史与重置
- `GET /api/device/v1/conversation-history?limit=20`（兼容 `/api/v1/conversation-history`）：返回 `{"device_token", "scene_elements", "messages"}`
- `POST /api/device/v1/conversation-reset`（兼容 `/api/v1/conversation-reset`）：清空当前设备的对话上下文与草稿。

### 5. 实时双工语音配置与 WebSocket 代理
- **获取配置**：`GET /api/device/v1/realtime-config`（兼容 `/api/v1/realtime-config`）
  ```json
  {
    "success": true,
    "api_key": "<VOLC_REALTIME_API_KEY>",
    "realtime_api_v3_duplex": {
      "url": "wss://openspeech.bytedance.com/api/v3/duplex/realtime/dialogue",
      "api_key": "<VOLC_REALTIME_API_KEY>",
      "model": "1.2.6.1"
    }
  }
  ```
- **WebSocket 代理**：`WS /api/v3/duplex/realtime/dialogue`（兼容 `WS /ws/v3/duplex/realtime/dialogue`），透传火山引擎端到端 S2S v3 实时语音协议。

---

## 四、 线稿生成、预览与热敏打印接口（`TQ-course-player`）

> 图像与线稿生成统一使用 `IMAGE_ENGINE_ORDER`（默认 `ideogram,doubao`）双引擎主备调度。

### 1. 直接线稿生图（供 `DoubaoImageApiService.kt` 调用）
- **URL**：`POST /api/device/v1/draw`
- **Request Body**：
  ```json
  {
    "prompt": "一只可爱的小猫",
    "aspect_ratio": "1:1",
    "style": "default",
    "seed": null,
    "engine": null
  }
  ```
- **Response（`200 OK`）**：
  ```json
  {
    "success": true,
    "image_url": "https://...",
    "url": "https://...",
    "engine": "ideogram"
  }
  ```

### 2. 屏幕预览与打印队列流转（`ready` → `queued` → `complete`）
1. **查询待确认预览画作**：`GET /api/device/v1/drawings/ready`
   - 返回 `has_drawing`、`generating`、`count`、`drawings`、`latest`、`scroll_id`、`seed`。
2. **用户点击“打印”确认入队**：`POST /api/device/v1/print-jobs/{job_id}/print`
   - 将状态由 `ready` 置为 `queued`，返回打印任务详情（含 `bitmap_hex` 1-bit 位图编码）。
3. **设备轮询待打印任务**：`GET /api/device/v1/print-jobs`
   - 仅返回 `status=queued` 的任务（`{"has_job": true, ...}` 或 `{"has_job": false}`）。
4. **设备打印完成回执**：`POST /api/device/v1/print-jobs/{job_id}/complete`
   - 归档画作并从待打印队列移除。

### 3. 画卷（Scroll）多图连续打印
- `POST /api/device/v1/scrolls/new`：开启新画卷并生成新 `scroll_id` 与共享 `seed`。
- `GET /api/device/v1/scrolls/current`：获取当前画卷内所有画作列表（按 `seq` 排序）。
- `POST /api/device/v1/scrolls/{scroll_id}/print`：将画卷内所有 `ready` 画作按 `seq` 顺序全部入队打印。

---

## 五、 通用生图与历史接口

- `POST /api/generate`：接收 `GenerateRequest`（`prompt`、`engine`、`protagonist`、`aspect_ratio`、`style`、`apply_line_art`、`include_metadata`），返回 `generationId`、`imageUrl`、`imageUrls`、`bitmaps`、`protagonist`、`title`。
- `POST /api/feedback`：提交生成评分与反馈（`generation_id`、`rating`、`liked`、`comments`）。
- `GET /api/history?limit=50`：获取历史生成记录列表。

---

## 六、 管理端接口（需 `Authorization: Bearer <ADMIN_KEY>`）

- `POST /api/admin/clear-cache`：清理内存与本地磁盘图片/STT/TTS 缓存。
- `POST /api/admin/settings/{device_token}`：更新设备默认 TTS 音色（`{"voice_name": "..."}`）。
- `GET /api/admin/reports/{device_token}`：渲染并返回儿童早期心理成长与行为诊断 HTML 报告（含言语丰富度趋势 SVG、情绪标签分布与家庭共育建议）。
