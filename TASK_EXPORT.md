# 任务书｜导出单文件 HTML + 语音转写 + 照片归档 + 每日回顾

## 0. 这一轮四件事

1. **导出单文件 HTML**——把行程打成一个自包含文件下载走，**埃及没信号时能看**。
2. **语音转写接进来**——`/m` 录的音自动转成可编辑文字。
3. **照片按时间和 GPS 自动归到对应那一天**。
4. **每日回顾草稿**——每天晚上把当天的记录汇成一份草稿，人确认后进游记。

优先级就是这个顺序。**做不完就从后往前砍，别四件都做半截。**

## 1. 现状：先读这些

| 文件 | 是什么 |
|---|---|
| `server/app.py` | 接口都在这。`/api/trips/<id>/plan` 读 JSON；`locked_trip_files()` 是写 JSON 的锁 |
| `server/worker.py` | SQLite 任务队列的轮询骨架，**第二阶段 A 留的坑位，现在填它** |
| `server/storage.py` | 本地存储 + HMAC 签名链接 |
| `src/data/trips/2026-egypt/*.json` | 行程真源 |
| `src/pages/TripDetail.tsx` `src/components/DayCard.tsx` | 成员行程页，已支持 plan/actual/compare |
| `src/pages/MobileCapture.tsx` | 手机记录页，录音/拍照/文字/开销四个入口 |
| `schema.sql` | `captures` `media_assets` `voice_transcripts` `daily_summaries` `sync_jobs` 都已建好 |
| `TASK_PHASE2.md` 第 7 节 | 外部能力怎么接 |
| `TASK_PUBLIC.md` | 公开/私密边界，**硬约束仍然有效** |

## 2. 导出单文件 HTML（最重要，先做）

### 2.1 为什么

人在埃及，飞机上、沙漠里、锡瓦绿洲都没信号。手机里存一份自包含的 HTML，
双击就能看全部行程——这是这个功能唯一的目的。**所以「离线可用」是硬指标，
不是「导出个好看的文件」。**

### 2.2 接口

```
GET /api/trips/<id>/export.html?scope=itinerary   成员：完整行程（日期/航班/酒店）
GET /api/public/guide/<id>/export.html            任何人：公开攻略（不含日期航班酒店）
```

- 返回 `Content-Type: text/html`，带 `Content-Disposition: attachment; filename="..."`。
- **公开那个必须复用现有的白名单序列化器**，不能另写一套取数逻辑——
  否则两处会慢慢长歪，公开的那份迟早漏出住宿。

### 2.3 自包含的硬要求

生成的 HTML **断网双击打开必须完整可读**：

1. **CSS 全部内联**进 `<style>`，不许 `<link href="外部">`。
2. **不许有 `<script src="外部">`**（现在的页面用 CDN Leaflet，导出版**不能用**）。
3. **地图降级成静态**：离线加载不了瓦片，所以导出版里每张地图换成
   - 一行坐标文字（`31.2001, 29.9187`）
   - 一个 Google Maps / OSM 的外链（有网时点得开）
   - **长途路线额外画一张内联 SVG 折线图**：把 `routes.json` 里的 `geometry`
     按经纬度线性映射到 viewBox，标出起终点。这个纯 SVG、零依赖、离线可看，
     比一张打不开的地图强得多。
4. **照片**：默认**不内嵌**（35 张维基百科图会把文件撑到几十 MB）。
   给 `?photos=none|links|embed` 三档，默认 `links`（只留图注和来源链接）。
   `embed` 时抓图转 base64 data URI，**单文件超过 20MB 就中止并明确报错**，
   不要生成一个传不动的文件。
5. 页面顶部写明「导出于 YYYY-MM-DD HH:MM，此后行程若有改动不会同步」。

### 2.4 内容

行程版按天排：每天日期星期城市标题、时间卡、住宿、交通、当天景点（名称+坐标+外链）、
长途路线（公里数/建议预留/SVG 折线）。另附：预算表、物资清单（**带勾选框，
`localStorage` 存状态，离线也能勾**）、安全提示、四个人的联系方式留空位。

攻略版：景点按城市分组、路线、预算、物资、避坑。**不含任何日期。**

### 2.5 前端

`/trip/:id` 给成员一个「导出 HTML」按钮，弹窗选照片档位，点了直接下载。
公开攻略页给所有人一个「下载离线版」。

## 3. 语音转写

### 3.1 服务在哪

模型已经装好在 `.12`，**你在 .72 上没有它，按接口写就行**：

```
python:  /home/huangxb/travel-asr/.venv/bin/python      （环境变量 TRAVEL_ASR_PYTHON）
model :  /home/huangxb/travel-asr/models                 （环境变量 TRAVEL_ASR_MODEL）
用法  :  faster_whisper.WhisperModel(model, device="cuda", compute_type="float16")
实测  :  加载 3.5s，10 秒音频转写 0.73s
```

**写成 `server/asr.py`**，用 `subprocess` 调那个独立 venv 的 python
（**不要 `pip install faster-whisper` 进主 venv**——它拖一堆 CUDA 依赖，
会把主服务的环境搞脏，而且两个 venv 的 torch 版本会打架）。
子进程脚本 `server/asr_worker.py` 读音频路径、输出 JSON 到 stdout。

**模型不在或调用失败时**：`captures` 标 `transcribe_failed`，
**录音本身必须保住**，页面上显示「转写失败，可重试」。
**绝不能因为转写失败就丢录音。**

### 3.2 接进队列

`worker.py` 轮询 `sync_jobs`：`kind='transcribe'` 的任务 → 调 asr →
写 `voice_transcripts`（`raw_media_id` 指向原音频，`text` 是转写结果，
`status='draft'`）。**用户改的是 `text`，原始录音永远不动。**

模型加载要 3.5 秒，**worker 里做成常驻子进程或至少同一批任务复用一次加载**，
不要每条录音都重新起一次 python。

## 4. 照片按时间和 GPS 归档

- 读 EXIF：拍摄时间、GPS、相机型号、镜头（用 `piexif` 或 `Pillow` 的 `_getexif`，
  **加进 `server/requirements.txt`**）。
- 归档规则，**按这个优先级**：
  1. EXIF 拍摄时间落在某天的日期区间 → 归那天
  2. 没有 EXIF 时间 → 用上传时声明的 `takenAt`
  3. 都没有 → 挂在旅行下、`day_id=NULL`，在收件箱里标「待归档」
- **时区是个坑**：埃及是 UTC+2（11 月不夏令时），土耳其 UTC+3，手机可能记的是北京时间 UTC+8。
  `days.json` 的日期是**当地日期**。所以要按 `trip` 上配置的时区换算，
  在 `trips` 表加 `timezone` 字段（这次填 `Africa/Cairo`，伊斯坦布尔段特殊处理不做，
  差一小时不影响归到哪一天）。**换算逻辑写注释说清楚。**
- GPS 有的话，反查最近的景点（`places.json` 的坐标，**5 公里内**才算），
  写进 `media_assets.location_name`，作为建议不是断言。

## 5. 每日回顾草稿

`POST /api/trips/<id>/daily-summary` （入参 `{"date": "2026-11-17"}`）：

汇总当天的：实际到访景点（从照片 GPS 和 captures 推）、精选照片（前 6 张）、
开销小计、语音记录摘要、遇到的问题、**与计划的差异**（计划里有但没照片没记录的景点
列成「计划了但没记录」）。

交给 LLM 网关生成一段中文草稿：

```
POST http://127.0.0.1:8600/v1/chat/completions
{"model": "DeepSeek", "messages": [...]}
```

**`model` 填的是 provider 名不是模型名**（填 `deepseek-chat` 会报「未知 provider」）；
**不要用 `/chat` 端点，它不收 `messages`**。

写进 `daily_summaries`，`status='draft'`。
**AI 只产草稿，用户确认后才 `confirmed`，未确认的绝不进游记、绝不公开。**

## 6. 硬约束

1. **导出的 HTML 必须断网可读**：没有外部 `<link>`/`<script src>`。
2. **公开导出复用现有白名单序列化器**，不得另写取数逻辑。
3. **转写失败不许丢录音**；原始录音任何时候都不被覆盖。
4. **不要把 faster-whisper 装进主 venv**，用 subprocess 调独立 venv。
5. AI 产出一律 `draft`，人确认才生效。
6. 敏感媒体（`sensitive=1`）不进 AI、不进导出的公开版。
7. 不要 git commit、不要 npm install / npm run build。
8. 前一轮的行程编辑逻辑（平移/增删天/订单）不要动。

## 7. 验收标准

**导出**
1. `GET /api/trips/2026-egypt/export.html` 存成文件，**断开网络**用浏览器打开：
   25 天全在、时间卡齐、预算表在、物资能勾。
2. `grep -c '<script src="http' 导出.html` → **0**；`grep -c '<link.*href="http'` → **0**。
3. 7 条长途路线在导出版里各有一张内联 SVG 折线，`<svg` 出现次数 ≥ 7。
4. 公开版 `export.html` 里 grep 不到 `11/05`、任何 `\d{4}-\d{2}-\d{2}`、酒店名。
5. `?photos=embed` 且体积会超 20MB 时返回明确错误，不生成半成品。
6. 物资勾选在导出版里 `file://` 打开也能勾上并刷新保留。

**转写**
7. 传一段 10 秒音频进 `/m`，队列跑完后 `voice_transcripts` 有一条
   `status='draft'` 且 `text` 非空；`raw_media_id` 指向的音频文件还在。
8. 把 `TRAVEL_ASR_MODEL` 指到一个不存在的路径 → 任务标失败，
   **录音文件仍在，`media_assets.status` 仍是 `verified`**。

**照片归档**
9. 造一张 EXIF 拍摄时间是 `2026-11-17 09:30`（开罗时区）的图上传 →
   `media_assets.day_id` 指向 D13（11/17 那天）。
10. 造一张无 EXIF 的图 → `day_id` 为空且收件箱里标「待归档」。
11. 造一张 GPS 在帝王谷坐标附近（25.7402, 32.6014）的图 →
    `location_name` 建议为「帝王谷」。

**每日回顾**
12. 对有记录的那天调 `daily-summary` → 返回 `status='draft'` 的中文草稿，
    含「计划了但没记录」的景点清单。
13. 未确认的草稿不出现在任何公开接口。

**回归**
14. `accept_edit.py`(34) `accept_travel.py`(27) `accept_pubui.py`(17)
    `accept_auth.py`(12) `accept_p2a.py`(14) `accept_sandbox.py`(22)
    `test_collision.py`(8) **全部仍然通过**。

## 8. 交付时请输出

改了哪些文件、上述 14 条你各自怎么验的、
导出 HTML 的实际体积、没做到的地方直说。
