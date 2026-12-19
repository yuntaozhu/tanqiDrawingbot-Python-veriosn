# TanQi Drawing Bot 优化开发计划

> 基于当前代码库现状（FastAPI + SQLAlchemy + 火山引擎/豆包/Replicate 多模型服务）制定的分阶段重构与优化计划。  
> 原则：**先止血（安全/稳定性）→ 再提速（并发/缓存）→ 后解耦（架构/工程化）**，确保每一步均可独立验证、向后兼容现有设备端协议。

---

## 总览与里程碑

| 阶段 | 核心目标 | 预计周期 | 关键产出 | 状态 |
| :--- | :--- | :--- | :--- | :--- |
| **Phase 0：安全与稳定性止血** | 修复鉴权漏洞、配置强依赖、异常透出与仓库卫生 | 1–2 天 | 管理端统一鉴权、懒加载校验、清理敏感/冗余文件 | ✅ 已完成 |
| **Phase 0.5：跨项目 API 对齐** | 补齐 `TQRobot` 与 `TQ-course-player` 缺失及不兼容接口 | 1–2 天 | `/api/device/v1/draw`、`audio/webm` 语音兼容、机器人动作指令 | ✅ 已完成 |
| **Phase 1：异步化与缓存收敛** | 消除事件循环阻塞，统一缓存并解决并发写竞态 | 2–3 天 | 非阻塞 DB/HTTP 调用、统一线程安全缓存、向量查询限流 | ✅ 已完成 |
| **Phase 2：架构解耦与状态外置** | 拆分超大模块，消除单进程内存状态依赖 | 3–5 天 | `core/intent_heuristics.py`、`tts_utils.py`、`audio_buffer.py`、`audio_format.py`、`image_providers.py` 抽离，`scroll_seq` Redis 原子化 | ✅ 核心完成 |
| **Phase 3：工程化、测试与部署优化** | 建立自动化测试、规范日志与精简容器镜像 | 2–3 天 | `tests/` 测试套件、全链路 `setup_logger`、`.gitignore`/`.dockerignore`、多阶段 `Dockerfile`、`README.md` | ✅ 核心完成 |

---

## Phase 0：安全与稳定性止血（P0）

### 0.1 管理端接口统一鉴权
- **涉及文件**：`src/routes/admin.py`、`src/config.py`
- **现状问题**：
  - `/api/admin/clear-cache` 在 `ADMIN_KEY` 未配置时跳过鉴权。
  - `/api/admin/settings/{device_token}` 与 `/api/admin/reports/{device_token}` 无任何鉴权校验。
- **改造内容**：
  1. 新增 FastAPI 依赖 `verify_admin_token`（校验 `Authorization: Bearer <ADMIN_KEY>`）。
  2. 当环境变量 `ADMIN_KEY` 未设置时，管理端接口默认返回 `503` 或 `403`（拒绝裸奔）。
  3. 为 `src/routes/admin.py` 全部路由挂载该依赖。
- **验收标准**：未携带有效 `Bearer` Token 请求任意 `/api/admin/*` 接口均返回 `401/403`。

### 0.2 收紧设备鉴权与 CORS 策略
- **涉及文件**：`src/routes/device.py`、`src/main.py`
- **现状问题**：
  - `handle_chat` 缺少 `x-device-token` 时回退为 `"anonymous_device"`，导致多用户共享同一对话上下文与画卷。
  - `src/main.py` 配置 `allow_origins=["*"]` 且 `allow_credentials=True`。
- **改造内容**：
  1. 从环境变量读取 `CORS_ALLOW_ORIGINS`（逗号分隔），生产环境禁止 `*` 与 `allow_credentials=True` 同时使用。
  2. 设备端接口统一校验 `x-device-token`（或通过开关控制是否允许匿名会话生成临时 UUID，禁止全局共享 `"anonymous_device"`）。
  3. 全局异常处理器脱敏：500 错误仅在服务端日志打印堆栈，客户端返回通用错误码与 `trace_id`。
- **验收标准**：无 token 请求不再读写共享上下文；500 响应体不泄露内部异常文本。

### 0.3 配置懒校验与启动期健壮性
- **涉及文件**：`src/config.py`、`src/main.py`、`src/database.py`
- **现状问题**：
  - `src/config.py` 在 import 时强制要求 `VOLC_REALTIME_API_KEY`，缺失即 `raise ValueError` 阻断整个应用和离线测试启动。
  - `src/main.py` 在 `startup_event` 中用 `asyncio.create_task` 异步初始化表结构，存在服务已就绪但表未建好的竞态窗口。
- **改造内容**：
  1. 移除模块导入期的 `raise ValueError`，改为在 `VolcRealtimeClient` / TTS 客户端实例化时校验必要凭证。
  2. 启动期同步完成轻量的数据库连通性检查与 Schema 初始化（后续在 Phase 3 替换为 Alembic）。
- **验收标准**：未配置 `VOLC_REALTIME_API_KEY` 时，FastAPI 应用及纯文本/测试模块可正常导入与启动。

### 0.4 密钥安全规范与 AI 引擎收敛（Ideogram + 豆包）
- **涉及文件**：`.env`、`.env.example`、`.gitignore`、`src/config.py`、`src/services.py`
- **安全规范**：
  - **严禁将任何真实 API Key / AK / SK 写入源码或文档**；所有凭证统一通过 `.env`（本地）与 Railway 环境变量（线上）注入，并确认 `.env` 已加入 `.gitignore`。
  - 需维护的环境变量清单：`IDEOGRAM_API_KEY`、`ARK_API_KEY`、`VOLC_REALTIME_API_KEY`、`VOLC_TTS_V3_APP_ID` / `VOLC_TTS_V3_ACCESS_KEY`（如部分火山引擎 OpenAPI 需使用 IAM `VOLC_ACCESS_KEY` / `VOLC_SECRET_KEY` 签名，需在配置层统一收口）。
- **引擎策略收敛**：
  1. **语音能力（STT / TTS / 实时语音）**：收敛至豆包 / 火山引擎体系（端到端音频、Seed-TTS 2.0 V3、Realtime S2S v3）。
  2. **图像与线稿生成**：收敛为 **Ideogram (`ideogram-v4`) + 豆包 (`doubao-seedream`)** 双引擎主备，支持通过配置（如 `IMAGE_ENGINE_ORDER=ideogram,doubao` 或 `doubao,ideogram`）控制优先级，逐步下线 `Replicate` 依赖。
  3. **Ideogram 临时 URL 处理**：由于 Ideogram 返回的图像 URL 具有时效性，在 `generate_image_with_fallback` 及 `/api/device/v1/draw` 中需及时抓取元数据、执行 1-bit 线稿二值化或持久化缓存，避免链接过期导致设备端/播放器端加载失败。
- **验收标准**：仅配置 Ideogram + 豆包环境变量即可跑通全部语音对话与线稿生成链路，且仓库中无任何明文密钥。

---

## Phase 0.5：跨项目 API 对齐（服务 `TQRobot` & `TQ-course-player`）

> 对照客户端源码（`TQ-course-player` 的 `AiDrawingApiService.kt` / `DoubaoImageApiService.kt` / `VolcengineRealtimeManager.kt`，以及 `TQRobot` 的 `app/bumi_app.py` / `pwa_app.py` / `web_app.py` / `flet_app.py` / `voice_robot.py` / `intent_parser.py`）梳理出的接口补齐与协议兼容项。

### 0.5.1 新增 `POST /api/device/v1/draw`（服务 `TQ-course-player`）
- **涉及文件**：`src/routes/device.py`、`src/schemas.py`、`src/services.py`
- **现状问题**：`TQ-course-player` 的 `DoubaoImageApiService.kt` 调用 `POST /api/device/v1/draw`（请求体 `{"prompt": "..."}`，期望返回 `{"success": true, "image_url": "..."}` 或 `"url"`），当前服务端无此路由（返回 `404`）。
- **改造内容**：
  1. 在 `src/schemas.py` 定义 `DeviceDrawRequest`（含 `prompt`、可选 `aspect_ratio`/`style`/`seed`）。
  2. 在 `src/routes/device.py` 新增 `POST /api/device/v1/draw`，兼容 `x-device-token` 与 `Authorization: Bearer <token>` 认证头。
  3. 异步调用生图服务（Ideogram + Doubao Seedream 双引擎主备，优先按 `IMAGE_ENGINE_ORDER` 调度），返回 `{"success": True, "image_url": ..., "url": ..., "engine": ...}`。
- **验收标准**：`DoubaoImageApiService.generateImage(prompt)` 可正常拿到有效图片 URL。

### 0.5.2 语音接口兼容 `audio/webm` 等多格式音频（服务 `TQRobot`）
- **涉及文件**：`src/routes/device.py`、`src/utils.py`、`src/services.py`、`src/business_logic.py`、`Dockerfile`
- **现状问题**：`TQRobot` 的 `bumi_app.py`、`pwa_app.py`、`web_app.py`、`flet_app.py` 以 `Content-Type: audio/webm` 向 `POST /api/device/v1/voice` 上传浏览器录音，而当前服务端 `is_silent_wav_audio` / `preprocess_audio` 仅支持 WAV，且 `transcribe_audio` 将文件硬编码命名为 `audio.wav` 上传给 STT。
- **改造内容**：
  1. 在 `src/routes/device.py` 读取请求头 `Content-Type` 并结合音频魔数（`RIFF` vs WebM EBML `0x1A45DFA3`）识别音频格式。
  2. 非 WAV 音频跳过 `is_silent_wav_audio` / `wavfile.read`；若容器安装 `ffmpeg`（或 `av`/`pydub`），统一转为 16kHz 单声道 WAV 后再执行降噪与 STT；未转码时按实际后缀（如 `audio.webm`）提交 STT。
  3. 对 `process_llm_interaction` 传入音频格式提示，避免误判为静音或格式错误。
- **验收标准**：分别上传 `audio/wav`（`TQ-course-player` / `voice_robot.py`）和 `audio/webm`（`TQRobot` Web/PWA）至 `/api/device/v1/voice`，均能正确转写并返回 `text_response` 与 `audio_base64`。

### 0.5.3 结构化机器人控制指令与双端协议兼容性校验
- **涉及文件**：`src/business_logic.py`、`src/routes/device.py`、`src/routes/realtime.py`
- **现状问题**：`TQRobot/app/intent_parser.py` 的 `parse_llm_response` 优先读取 `action.robot_command` 或 `action.type == "robot"`；双端部分请求同时携带 `x-device-token` 和 `Authorization: Bearer <token>`；`TQRobot` Web/PWA 前端存在跨域请求需求。
- **改造内容**：
  1. 在对话意图识别中支持识别机器人的基础动作指令（如前进、后退、左转、右转、跳舞、挥手、握手、停止），在非绘画/非打印轮次按需返回结构化 `action: {"type": "robot", "robot_command": {...}}`（不破坏原有 `draw` / `print` 协议）。
  2. 核验 `TQ-course-player` 依赖的 `/api/device/v1/chat?stream=true`（SSE）、`/api/device/v1/realtime-config`、`/api/device/v1/scrolls/*`、`/api/device/v1/print-jobs/*` 及 `/api/v3/duplex/realtime/dialogue`（WebSocket）返回字段与客户端解析逻辑完全对齐。
- **验收标准**：`TQRobot` 能直接通过 `action.robot_command` 触发动作；`TQ-course-player` 全链路（对话、SSE、生图、画卷打印、实时语音）回归通过。

---

## Phase 1：异步化与缓存收敛（P1）

### 1.1 消除 `async` 路由中的同步阻塞调用
- **涉及文件**：`src/routes/device.py`、`src/routes/general.py`、`src/business_logic.py`
- **现状问题**：
  - `get_ready_drawings`、`get_print_jobs`、`confirm_print_job`、`complete_print_job` 等 `async def` 路由直接同步执行 `SessionLocal()` 查询。
  - `process_llm_interaction` 内同步调用 `ConversationManager` 与 `get_device_settings`。
  - `generate_drawing` 串行同步调用多次 `replicate_api.generate_text`。
- **改造内容**：
  1. 短期：将纯同步数据库读写路由改为普通 `def`（由 FastAPI 线程池调度），或在 `async` 函数内统一使用 `await asyncio.to_thread(...)` 包裹 DB 与外部同步 SDK 调用。
  2. `src/routes/general.py` 中互不依赖的提示词翻译、主角提取、标题生成改为 `asyncio.gather` 并发执行。
  3. 逐步将 `DoubaoAPI` / `DeepSeekAPI` 的网络请求切换为 `httpx.AsyncClient` / `AsyncOpenAI`。
- **验收标准**：高并发压测 `/api/device/v1/print-jobs` 与 `/api/device/v1/chat` 时，事件循环无明显阻塞延迟。

### 1.2 统一缓存层并解决文件读写竞态
- **涉及文件**：`src/services.py`、`src/cache.py`、`src/routes/admin.py`
- **现状问题**：
  - `src/services.py` 的 `IMAGE_CACHE` / `STT_CACHE` / `TTS_CACHE` 与 `src/cache.py` 的各类 `*CacheManager` 两套机制并存。
  - `save_cache` 无锁全量序列化写文件（`tts_cache.json` 已达 ~465 KB），并发写入易损坏文件且无条数上限。
  - `src/cache.py` 每个 Manager 各自创建 Redis 连接，未复用连接池。
- **改造内容**：
  1. 废弃 `src/services.py` 中的全局字典与 `load_cache`/`save_cache`，统一接入 `src/cache.py`。
  2. 在 `src/cache.py` 中抽离共享的 `RedisConnectionPool` 与带 `threading.Lock` + LRU 容量限制（如最大 1000 条）的 `BaseCacheManager`。
  3. 对大体积音频/图片缓存设置合理的 TTL 与磁盘防抖落盘策略，避免每次命中或写入都阻塞全量写盘。
- **验收标准**：多协程并发读写缓存不出现 JSON 损坏或 `RuntimeError: dictionary changed size during iteration`。

### 1.3 优化心理向量查询与 DB 会话管理
- **涉及文件**：`src/crud.py`、`src/conversation_crud.py`、`src/database.py`
- **现状问题**：
  - `query_psych_vectors` 全量读取某设备全部历史向量并在 Python 中反序列化计算相似度。
  - 各个 CRUD 函数重复手写 `db = SessionLocal(); try ... finally: db.close()`。
- **改造内容**：
  1. 在 `src/database.py` 增加 `@contextmanager def get_db_session()`，统一事务提交、异常回滚与连接关闭。
  2. `query_psych_vectors` 增加分页/最近条数上限（如 `limit=200`）；若生产库为 PostgreSQL，规划后续接入 `pgvector`。
  3. 为 `VoiceInteractionService` 的音频缓冲区增加超时清理机制（TTL / 请求结束 `finally` 必清），防止异常断开造成内存泄漏。
- **验收标准**：`crud.py` 消除重复会话样板代码；长连接/异常断流后内存占用保持稳定。

---

## Phase 2：架构解耦与状态外置（P2）

### 2.1 拆分超大模块（消除上帝文件）
- **涉及文件**：`src/business_logic.py`（1360 行）、`src/services.py`（1166 行）
- **改造内容**：
  1. **服务层拆分（`src/services/`）**：
     - `llm_client.py`：DeepSeek / Doubao 对话与提示词请求封装
     - `image_gen.py`：Seedream / Replicate / Ideogram 生图与统一降级路由
     - `speech.py`：STT、TTS、音频预处理与文本分块
     - `embedding.py`：多模态与文本向量生成
  2. **领域与编排层拆分（`src/core/`）**：
     - `intent_heuristics.py`：绘画触发词、肯定/思考/打印意图识别
     - `drawing_queue.py`：后台画作队列与 `epoch` 控制
     - `psych_analysis.py`：向量检索与成长报告统计
     - `dialog_orchestrator.py`：`process_llm_interaction` 主编排流程
  3. 保留原模块入口的兼容导出（re-export），平滑过渡避免破坏现有引用。
- **验收标准**：单文件代码量控制在 300–400 行以内，职责边界清晰。

### 2.2 进程内状态外置（支持多 Worker 扩容）
- **涉及文件**：`src/business_logic.py`、`src/crud.py`、`src/services.py`
- **现状问题**：`_pending_drawings`、`_draw_epoch`、`_drawing_workers`、`_scroll_seq_cursor`、音频缓冲均存在单进程内存中。
- **改造内容**：
  1. `scroll_seq` 改为基于数据库原子更新或 Redis `INCR`。
  2. 若需要多 Worker / 多容器部署，将后台生图队列迁移至 Redis（如 `arq` / `rq`）或通过 Redis 分布式锁协调 `epoch` 状态。
- **验收标准**：在 `uvicorn --workers 2` 模式下，画卷序列号、打印状态与生图去重逻辑保持一致。

### 2.3 优化流式交互体验（降低首音延迟）
- **涉及文件**：`src/business_logic.py`、`src/routes/device.py`
- **现状问题**：`handle_chat` 的 SSE 模式是等完整响应完成后按固定字符切片推送；语音模式需等待 TTS 整段生成完毕才返回。
- **改造内容**：
  1. 文本流式接口直接透传 `stream_chat_llm` 产生的 token 流，并在流结束后下发结构化控制帧。
  2. 探索按句切分文本 + 流式 TTS 分片返回（或引导实时语音走已有的 `/api/v3/duplex/realtime/dialogue` WebSocket 通道）。

---

## Phase 3：工程化、测试与部署优化（P3）

### 3.1 统一日志规范
- **涉及文件**：`src/database.py`、`src/crud.py`、`src/conversation_crud.py`、`src/cache.py`、`src/services.py`
- **改造内容**：将所有裸 `print(...)` 替换为 `setup_logger(__name__)`，确保全链路日志携带 `trace_id` 并支持通过日志级别统一控制输出。

### 3.2 建立 `pytest` 自动化测试体系
- **涉及文件**：根目录散落 `test_*.py` → 迁移至 `tests/`
- **改造内容**：
  1. 清理或归档根目录一次性调试脚本（`find_interaction.py`、`find_routes.py`、`inspect_env.py`、`test_*.py`）。
  2. 在 `tests/` 下建立单元测试与 FastAPI `TestClient` 集成测试（Mock 外部 LLM/STT/TTS/生图接口）：
     - 意图识别与草稿合并规则测试
     - 缓存管理器读写与并发安全测试
     - 打印任务状态机（`ready -> queued -> printed`）与画卷 API 测试
     - `TQ-course-player` 契约测试（`/api/device/v1/draw`、SSE、`/realtime-config`）
     - `TQRobot` 契约测试（`audio/webm` 上传、`/api/device/v1/chat`、`robot_command` 解析）
     - 管理端鉴权测试

### 3.3 仓库清理与容器构建优化
- **涉及文件**：`.gitignore`、`.dockerignore`、`requirements.txt`、`Dockerfile`
- **改造内容**：
  1. 从仓库跟踪中移除运行时产物与无关大文件：`app_history.db`、`*_cache.json`、`get-pip.py`、`test_venv/`、`src/business_logic_enhancements.patch`，并在 `.gitignore` 与 `.dockerignore` 中屏蔽。
  2. 为 `requirements.txt` 锁定关键依赖版本，清理未实际使用的包。
  3. 将 `Dockerfile` 改为 **Multi-stage build**（`builder` 阶段安装 `build-essential` 并编译 venv，`runtime` 阶段仅拷贝 `.venv` 与运行所需系统库），减小镜像体积。

---

## 执行建议

- **防回归策略**：在开始 Phase 1 和 Phase 2 的重构前，建议先完成 **Phase 0** 与 **Phase 3.2 的核心接口冒烟测试**，确保每次重构都有可自动验证的安全网。
- **渐进式替换**：所有改动均需保持 `/api/device/v1/*` 与 `/api/v3/duplex/realtime/dialogue` 的请求/响应字段结构不变，确保硬件设备端无需同步升级即可平滑上线。
