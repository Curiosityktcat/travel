# 任务书｜旅行攻略与游记网站 · 第二阶段：旅途实时记录

> 前置：第一阶段（数据抽取 + 攻略站点）已验收通过。本阶段在同一个仓库里加后端，
> **不要另起一套系统**——需求说明第 15 节原话：「用户已有服务器和网站，
> 不要再建立一套互不关联的系统」。

## 0. 目标

人在埃及路上，用手机做四件事，产生的东西全部落到 .12 的服务器上，
按日期/时间/地点自动归到对应旅行的对应那一天，回来能生成可编辑的实际游记：

1. **拍照备份** 2. **快速记录**（语音/文字/照片） 3. **开销与 AA** 4. **AI 景点讲解**

四个入口的产物统一进一张 `captures` 表（「旅行收件箱」），再由后台任务归类。

## 1. 现状：先读这些

| 文件/服务 | 是什么 |
|---|---|
| `src/types/trip.ts` | 第一阶段定的类型，`Day` 里 `actualTimeline/actualRoute/actualExpenses/journal/photos` 都已预留为可选，**照着填，不要改已有字段名** |
| `src/lib/loadTrip.ts` | 前端按 `import.meta.glob` 装配旅行数据。第二阶段起数据要能从接口来，见第 4 节 |
| `src/data/trips/2026-egypt/*.json` | 攻略数据，**只读**。实际数据进数据库，不回写这些 json |
| `source/Claude-Code_旅行攻略网站需求说明.md` | 第 15–26 节是本阶段的完整需求，逐节对照 |
| `~/pms/backend/services/storage.py`（在 .12） | PMS 的存储抽象层，本地/OSS 双模式 + 签名直传的现成写法，**照抄这个思路，别自己发明** |

## 2. 技术选型（已定，不要改）

- **后端**：Flask + SQLite（`~/travel/server/`），单文件库 `travel.db`。
  4 个人用，没有并发压力，**不要上 Postgres、不要上 Redis、不要上 Celery**。
- **任务队列**：SQLite 里一张 `sync_jobs` 表 + 后端起一个后台线程轮询。
  够用，且断电重启不丢任务。
- **对象存储**：先用 .12 本地目录 `~/travel-media/`（磁盘还有 974G），
  但**必须走存储抽象层**（`server/storage.py`），接口与 PMS 的 `storage.py` 对齐，
  以后换 S3/OSS 只改实现不改调用方。目录规范照需求说明 17.3：
  `trips/{tripId}/{date}/{person}/{device}/原文件名`
- **上传**：**分片 + 断点续传 + 校验**。手机在埃及弱网，一次传 20MB 大概率断。
  接口 `POST /api/uploads/init` → `PUT /api/uploads/{id}/part/{n}` → `POST /api/uploads/complete`，
  服务端按 sha256 校验后才标 `verified`。
- **前端**：同一个 Vite 项目里加 `/m` 开头的手机页面（PWA），
  和攻略页共用数据类型。**不要新建第二个前端工程**。

## 3. 硬约束

1. **写入接口必须支持幂等键。** 手机弱网重试是常态，每条记录由客户端生成
   `clientId`（uuid v4），服务端按 `clientId` 唯一索引，重复提交返回同一条，
   **不是报错，也不是插两条**。
2. **离线优先。** 手机页面断网时把记录写进 IndexedDB 队列，显示「待同步 N 条」，
   联网后自动补传，失败可手点重试。**不要用 localStorage 存录音**（有 5MB 上限，
   一段录音就爆）。
3. **原始录音不可覆盖。** 转写结果单独存一列，用户改的是转写文字，
   `voice_transcripts.raw_media_id` 指向的音频永远保留。
4. **AI 产出一律是草稿。** `status = draft`，用户确认后才 `confirmed`，
   **未确认的内容不进正式游记、不发布**。需求 19.4、25 都点名了这条。
5. **敏感图片不进 AI。** 护照、信用卡、订单截图打 `sensitive` 标记，
   讲解和 AI 整理跳过它们；博物馆禁拍区不提示拍摄。
6. **金额永远存原币 + 币种 + 录入时汇率**，人民币金额是算出来的派生列。
   信用卡账单出来后可改「真实入账人民币」，**改汇率要留修改历史**（`expense_rate_history`）。
   最终 AA 用实际人民币成本，不用实时市场汇率。
7. **服务端不得公开列目录**，媒体一律走短时签名链接（HMAC + 过期时间），
   照抄 PMS 的做法。
8. **不要 git commit**，写完就停。
9. **不要 npm install / npm run build**（.72 无网无依赖）。Python 用 `ast.parse` 自检，
   `.mjs` 用 `node --check`，真正的启动验证在 .12 做。

## 4. 前端数据来源的改造（关键，别做错）

第一阶段前端是纯静态 json。第二阶段要「攻略来自 json、实际来自接口」，
**但不能变成两套页面**（需求第 9 节明说）。做法：

```ts
// src/lib/loadTrip.ts 保持不变（攻略数据）
// 新增 src/lib/loadActual.ts：按 tripId 拉 /api/trips/{id}/actual
// 页面里：const actual = useActual(tripId)   // 拉不到就是 undefined
// DayCard 已有的 view: 'plan' | 'actual' | 'compare' 参数，现在真正用起来
```

`actual` 拉不到（后端没起、离线）时，页面**退回纯攻略模式照常显示**，
不能白屏——人在国外网不通的时候更需要看攻略。

## 5. 数据表（SQLite，需求第 22 节）

`users` / `trips` / `trip_members` / `days` / `places` / `planned_events` /
`actual_events` / `captures` / `media_assets` / `voice_transcripts` /
`expenses` / `expense_splits` / `guide_sessions` / `journal_entries` /
`daily_summaries` / `sync_jobs`

- `captures` 是统一入口，`kind` ∈ `voice|photo|text|expense|guide`，
  其余表用 `capture_id` 挂上来。
- `trips`/`days`/`places` 从第一阶段的 json **导入一份镜像**（写个 `server/seed_from_json.py`），
  这样实际记录能外键关联；**json 仍是攻略的唯一真源，镜像只读不回写**。
- 字段照需求说明 17.3（media）、20.2（expense）逐个来，别少字段。

## 6. 接口（需求第 23 节，照这个命名）

```
POST   /api/trips/{tripId}/captures        统一收件入口（幂等键 clientId）
GET    /api/trips/{tripId}/inbox           收件箱列表，可按日期/类型/是否确认筛
POST   /api/uploads/init | /part/{n} | /complete
POST   /api/captures/{id}/transcribe       语音转写
POST   /api/captures/{id}/organize         归类到某天
POST   /api/trips/{tripId}/expenses        记账
GET    /api/trips/{tripId}/settlement      AA 结算方案（最少转账次数）
POST   /api/trips/{tripId}/guide           AI 景点讲解
POST   /api/trips/{tripId}/daily-summary   每日回顾草稿
POST   /api/trips/{tripId}/journal/generate 游记草稿
GET    /api/trips/{tripId}/actual          前端拿「实际」数据
```

## 7. 外部能力怎么接（.12 上的现成服务）

| 用途 | 接哪里 | 备注 |
|---|---|---|
| OCR（收据、说明牌） | `http://127.0.0.1:8118`（PP-OCR / VL）、`8119` ocr-multi | **已有，直接调**。走 127.0.0.1，不要走公网 |
| 文本 LLM（信息抽取、游记草稿） | `http://172.1.14.12:8600` LLM 网关 | 已有 |
| 视觉 LLM（景点讲解认图） | 同网关的多模态模型 / Gemini | 讲解要「不确定就明说」，禁止编造 |
| **语音转写** | **.12 上目前没有装** | 见下 |

**语音转写是唯一的缺口**：.12 没有 whisper / funasr。两条路，
**先实现成可切换的 provider 接口 `server/asr.py`，默认走 A**：

- **A（推荐，先做）**：`faster-whisper` + `large-v3` 跑在 3070Ti 上（CUDA 已可用）。
  离线、不外传、埃及口音的英语和中文都还行。装在独立 venv `~/travel/server/.venv-asr`。
- **B（兜底）**：调外部 API。**但录音里可能有隐私**，走外部前必须在手机页面
  明确提示「这段会发给外部模型」（需求 24 节要求）。

**装 faster-whisper 由人来做（要下模型，约 3GB）**，你只写 `asr.py` 的接口和调用代码，
以及模型不在时返回「转写服务未就绪，录音已保存」——**不能因为转写没配好就丢录音**。

## 8. 分三步做，本任务书只做第一步

### 第二阶段 A（本次范围）：先解决数据采集
- 数据库建表 + `seed_from_json.py`
- 存储抽象层 + 分片断点续传上传
- `captures` 统一入口 + 收件箱列表页
- 手机页面 `/m`：底部固定「记录」按钮，1–2 次点击内开始录音/拍照/记账/写字
- 离线队列（IndexedDB）+ 待同步计数 + 自动补传
- **不做**：转写、OCR 解析、AI 讲解、游记生成（那是 B、C 两步）

### 第二阶段 B（下次）：结构化整理
语音转写、时间与 GPS 归档、照片 OCR、开销解析、每日回顾

### 第二阶段 C（再下次）：生成内容
AI 景点讲解、攻略与实际对比、完整游记、费用总结与 AA 结算

## 9. 本次验收标准

1. `python3 -m server.init_db` 建库，16 张表齐全，`seed_from_json.py` 能把
   1 次旅行 / 25 天 / 32 景点 镜像进库，重复跑不产生重复行。
2. 起后端，`POST /api/trips/2026-egypt/captures` 用**同一个 clientId 连发 3 次**，
   库里只有 1 条，3 次都返回同一个 id。
3. 传一个 20MB 文件，**中途 kill 掉再续传能成功**，`complete` 后 sha256 对得上，
   `media_assets.status = verified`。
4. 手机宽度 390px 打开 `/m`：底部记录按钮常驻，点一下出四个入口，
   点「说句话」立刻开始录音（**两次点击内**）。
5. 断网（DevTools offline）记 3 条，页面显示「待同步 3」；恢复网络后自动清零，
   库里正好 3 条不重不漏。
6. 攻略页在后端**没起**的情况下照常显示（退回纯攻略模式，不白屏）。
7. `grep -r "sk-\|password\|token" server/ --include=*.py` 里没有硬编码凭据，
   密钥读环境变量或 `.env`（`.env` 进 `.gitignore`）。

## 10. 交付时请输出

改了哪些文件、每张表干什么、上述 7 条验收你各自怎么验的、
没做到的地方直说。
