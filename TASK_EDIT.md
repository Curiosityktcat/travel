# 任务书｜行程编辑与订单录入

## 0. 要解决的三件事

1. **行程能改**——尤其「整体往后延一周」这种整体平移，以及单天的增删改。
2. **已订的酒店/机票能录进去**——传订单截图或 PDF，OCR + 大模型抽字段，
   出草稿，人确认后落到对应那一天。
3. **改动有据可查**——四个人一起改行程，谁什么时候改了什么必须留痕。

## 1. 现状：先读这些

| 文件 | 是什么 |
|---|---|
| `src/data/trips/2026-egypt/days.json` | **行程真源**。25 条，字段：`dayNumber date(ISO) weekday city title summary badge tip plannedTimeline[] places[]` |
| `src/data/trips/2026-egypt/trip.json` | `startDate` `endDate` 也要跟着平移 |
| `src/lib/loadTrip.ts` | **问题在这**：用 `import.meta.glob` 把 JSON 打进前端 bundle，改了 JSON 不重新 build 就不生效 |
| `server/app.py` `/api/trips/<id>/plan`（478 行附近） | 已经是从磁盘读 JSON，方向对 |
| `server/app.py` `/api/public/guide/<id>` | 公开攻略白名单序列化器，**改数据源时别把它改漏了** |
| `server/storage.py` | 分片上传与本地存储 |
| `scripts/verify-data.mjs` | 14 项数量断言，**编辑后仍要能跑通** |
| `TASK_PUBLIC.md` | 公开/私密边界，硬约束仍然有效 |

## 2. 架构决定（已定，照做）

**JSON 继续当行程真源，但改由服务端读写，前端一律从接口拿。**

- 不要把行程搬进 SQLite。行程是文档型的（天里嵌时间卡、引用景点 key），
  拆成表反而笨重，而且现有的 extract/verify/公开序列化器全基于 JSON。
- **前端 `loadTrip.ts` 改成从 `/api/trips/<id>/plan` 拉**（成员）
  和 `/api/public/guide/<id>` 拉（公开），**不再 `import.meta.glob`**。
  这样改完刷新即生效，不用 `npm run build`。
- 写 JSON 必须**原子替换**：写临时文件 → `os.replace()`。
  加**文件锁**（`fcntl.flock`）防两个人同时改互相覆盖。

### 2.1 每次编辑自动 git 提交（这是改动历史的来源）

写完 JSON 后，在 `~/travel` 里执行提交：

```
git -c core.quotepath=false add src/data/trips/<id>/
git -c core.quotepath=false -c user.name="<改动人昵称>" -c user.email="<改动人邮箱>" \
    commit -m "行程编辑：<一句话说明改了什么>"
```

- **不要 push**（推送由人来做，避免自动推出去）。
- 提交失败（比如没有改动）**不能让接口报错**——记日志，正常返回。
- **不要在这里跑提交前钩子以外的东西**；钩子会扫敏感信息，被拦下就把错误原样返回给前端。
- 另外在 `trip_edits` 表里记一份结构化的（谁、什么时候、哪个接口、改了几天），
  这样前端不用解析 git log 就能显示「最近改动」。

```sql
CREATE TABLE trip_edits (
  id TEXT PRIMARY KEY, trip_id TEXT NOT NULL, user_id TEXT NOT NULL,
  action TEXT NOT NULL,          -- shift_dates / update_day / add_day / delete_day / set_booking
  summary TEXT NOT NULL,         -- 中文一句话
  detail_json TEXT,              -- 改动前后的关键值
  git_commit TEXT,               -- 对应的提交号，可能为空
  created_at TEXT NOT NULL
);
```

## 3. 接口

全部要求**是本次旅行的成员**（owner 或 member；viewer 只读）。

```
GET   /api/trips/<id>/plan                     现有，保持
POST  /api/trips/<id>/shift-dates              整体平移
PATCH /api/trips/<id>/days/<dayNumber>         改某一天
POST  /api/trips/<id>/days                     插入一天
DELETE /api/trips/<id>/days/<dayNumber>        删除一天
GET   /api/trips/<id>/edits                    改动历史（分页）
POST  /api/trips/<id>/bookings/parse           传订单文件 → 抽取草稿（不入库）
POST  /api/trips/<id>/bookings                 确认草稿 → 落到某天
GET   /api/trips/<id>/bookings                 已录订单列表
DELETE /api/trips/<id>/bookings/<bookingId>
```

## 4. 整体平移日期（重点）

`POST /api/trips/<id>/shift-dates`，两种入参二选一：

```json
{ "days": 7 }                      // 相对平移，可为负
{ "newStartDate": "2026-11-12" }   // 指定新出发日，服务端算出差值
```

行为：
1. 每天的 `date` 加上差值；**`weekday` 必须按新日期重算**，不是照搬。
   星期用中文「周一…周日」，和现有数据一致。
2. `trip.json` 的 `startDate` / `endDate` 跟着改。
3. **`plannedTimeline` 里的时刻（`01:10–12:20` 这种）不动**——那是每天的钟点，与日期无关。
4. **返回冲突清单**（见 4.1），但**平移照常执行**，不要因为有冲突就整个拒绝。
5. 写 `trip_edits`，git 提交信息形如
   `行程编辑：整体平移 +7 天（11/05→11/12）`。

### 4.1 已订订单的冲突检查（**做不好就是把用户的订单搞乱**）

**已经录入的酒店和机票，日期绝不跟着平移。** 订单是外部事实，
行程可以改，订单不会自己改。所以平移后必须返回：

```json
{
  "shifted": 25,
  "newStart": "2026-11-12", "newEnd": "2026-12-06",
  "conflicts": [
    {"bookingId": "...", "type": "hotel", "name": "赫尔格达某酒店",
     "bookedDate": "2026-11-10", "nowMatchesDay": null,
     "message": "这家酒店订的是 11/10，平移后行程里没有这一天了"},
    {"bookingId": "...", "type": "flight", "name": "CA1234",
     "bookedDate": "2026-11-18", "nowMatchesDay": 7,
     "message": "这趟航班订的是 11/18，平移后落在第 7 天（原本是第 14 天）"}
  ]
}
```

前端在平移**之前**要先弹一个确认框，把冲突预览出来
（`POST .../shift-dates?dryRun=1` 只算不改），让人看清楚再点确认。

**非 7 的倍数要额外提示**：平移 7 的倍数时星期不变；否则星期全变，
返回里带 `weekdayChanged: true`，前端提示「星期已变化，周末闭馆的景点请复核」。

## 5. 单天编辑

`PATCH /api/trips/<id>/days/<dayNumber>`，可改：
`city title summary badge tip plannedTimeline places accommodation transport`

- `plannedTimeline` 整体替换，服务端**重排 `order` 为 1..n**。
- `places` 里的 key **必须在 `places.json` 里存在**，否则 400 并指出哪个不存在。
- **不允许直接改 `date` / `weekday` / `dayNumber`**——日期只能通过平移或增删天改变，
  否则很容易出现两天同一个日期。

`POST /api/trips/<id>/days`（插入一天，用于延长行程）：
入参 `{"afterDayNumber": 13, "city": "...", "title": "..."}`。
插入后**其后所有天的 `dayNumber` 和 `date` 顺延一天**，`weekday` 重算，
`trip.endDate` 加一天。删除天反之。这两个操作同样要返回订单冲突清单。

## 6. 订单录入

### 6.1 抽取 `POST /api/trips/<id>/bookings/parse`

`multipart/form-data`，字段 `file`，接受 **jpg/png/webp/pdf**，≤10MB。

流程：
1. 存进现有的存储层（走 `storage.save`，路径 `bookings/<tripId>/<assetId>/<文件名>`），
   `media_assets` 里标 `sensitive=1`（订单上常有证件号、卡尾号）。
2. **OCR**：图片走 `http://127.0.0.1:8118`；PDF 先尝试抽文字层
   （`pdftotext` 有就用，没有则整页转图再 OCR）。
3. **抽字段**：把 OCR 文本交给 LLM 网关，要求返回严格 JSON。
   **Prompt 里必须写明：读不出来的字段填 null，不许猜。**

   **网关的调法（我实测过，别照 OpenAI 文档想当然）**：

   ```
   POST http://127.0.0.1:8600/v1/chat/completions
   {"model": "DeepSeek", "messages": [...], "max_tokens": ...}
   ```

   **`model` 字段填的是 provider 名，不是模型名**——填 `deepseek-chat`
   会返回「未知 provider（body.model 填 provider 名/id）」。
   可用的 provider 在 `GET http://127.0.0.1:8600/providers`：
   `DeepSeek`（默认用这个）、`agnesai 账号1/2`、`Gemini`、本地 Qwen。
   返回结构是标准的 `choices[0].message.content`。
   **不要用 `/chat` 那个端点，它不收 `messages`。**

   OCR 端点（也实测过）：
   - 图片：`POST http://127.0.0.1:8118/ocr`（传统 PP-OCR，快，0.1~0.3s/页）
   - 复杂版面/需要结构：`POST http://127.0.0.1:8119/ocr?method=vl_all&want=html`
     （VL1.6，~10s/页，订单截图用 8118 就够，别默认走这个）
   - PDF：先 `pdftotext`（`/usr/bin/pdftotext` 已装），抽不出文字层再转图走 OCR
4. 返回草稿，**不写进行程**：

```json
{"draftId": "...", "kind": "hotel",
 "fields": {"name": "...", "address": "...", "checkIn": "2026-11-12", "checkOut": "2026-11-14",
            "roomType": "...", "rooms": 2, "confirmationNo": "...",
            "amount": 2380, "currency": "CNY", "breakfast": true,
            "cancelPolicy": "...", "phone": "...", "guestNames": [...]},
 "confidence": {"name": 0.95, "checkIn": 0.9, "...": 0.4},
 "ocrText": "...", "warnings": ["入住日期只识别到月日，年份是按行程推的"]}
```

`kind` ∈ `hotel | flight | train | car | ticket | other`。
航班的字段是 `flightNo departAirport arriveAirport departAt arriveAt pnr passengers`。

### 6.2 敏感信息（硬约束）

**送 LLM 之前**必须先在 OCR 文本上做一遍打码：
身份证号（18 位）、护照号、银行卡号（13–19 位连续数字）、
手机号。打码成 `****`。原始 OCR 文本存库时也存打码版，
**原图仍然保留**（成员可看，签名链接），但 `sensitive=1` 的媒体
**不进公开区、不进任何 AI 请求**。

### 6.3 确认入行程 `POST /api/trips/<id>/bookings`

入参是人改过的 `fields` + `draftId`。落库到新表：

```sql
CREATE TABLE bookings (
  id TEXT PRIMARY KEY, trip_id TEXT NOT NULL, kind TEXT NOT NULL,
  title TEXT NOT NULL, start_date TEXT, end_date TEXT,
  fields_json TEXT NOT NULL, media_id TEXT,
  created_by TEXT NOT NULL, created_at TEXT NOT NULL
);
```

同时把摘要写进对应那些天的 `days.json`：
酒店 → 从 `checkIn` 到 `checkOut` 前一天的每一天，写 `accommodation`；
航班 → 出发那天写 `transport`。**按日期匹配天，匹配不到就只入 `bookings` 表
并在返回里说明「行程里没有 11/10 这一天，订单已保存但未挂到行程」。**

`accommodation` / `transport` 是**行程**内容，
**绝不能进 `/api/public/guide/` 的白名单序列化器**。这条要写进验收。

## 7. 前端

- `/trip/:id` 页面顶部给成员一个**「编辑行程」**开关，打开后：
  - 头部出现「整体平移」按钮 → 弹窗填天数或新出发日 → **先显示冲突预览** → 确认
  - 每天卡片右上出现「编辑」，可改标题/摘要/提示/时间卡（增删拖序）/景点/住宿/交通
  - 每天卡片底部出现「加一天 / 删这天」
- `/trip/:id/bookings` 订单页：拖文件进来 → 显示抽取结果表单
  （**置信度低的字段用橙色标出来提示复核**）→ 确认入行程
- `/trip/:id/history` 改动历史：谁、什么时候、改了什么，倒序
- viewer 角色只读，不显示这些入口

## 8. 硬约束

1. **前端不再 `import.meta.glob` 行程 JSON**，改走接口；
   公开攻略页也走 `/api/public/guide/<id>`。
2. **写 JSON 必须原子替换 + 文件锁。**
3. **平移不动订单日期**，只报冲突。
4. **`accommodation` / `transport` 不得出现在公开接口**。
5. 送 LLM 前打码证件号/卡号/手机号。
6. LLM 抽不出来的字段填 `null`，**不许编**；置信度要返回。
7. 编辑后 `npm run verify` 的**结构断言仍要通过**（数量断言里与日期相关的那几条
   要改成「与 trip.json 的起止日期一致」而不是写死 25 天——
   因为现在可以增删天了。**改脚本时把这个意图写进注释。**）
8. 不要 git push，不要 npm install / npm run build，不要 git commit 你自己的代码改动
   （行程数据的自动提交是产品功能，不是你提交代码）。

## 9. 验收标准

**平移**
1. `dryRun` 平移 +7：返回 25 天新日期，`newStart=2026-11-12`，`weekdayChanged=false`，
   **文件未被修改**（比对 md5）。
2. 真平移 +7：`days.json` 里 D01 变 `2026-11-12` 且 `weekday` 仍是 `周四`；
   D25 变 `2026-12-06`；`trip.json` 起止日期同步。
3. 平移 +3：`weekdayChanged=true`，D01 的 `weekday` 变成 `周日`。
4. 平移 -7 能还原回 `2026-11-05`。
5. 平移后 `plannedTimeline` 的时刻文本一个字没变。
6. `git log -1` 能看到「行程编辑：整体平移」的提交，作者是操作者的昵称。

**订单与冲突**
7. 录一个 11/10 入住的酒店 → `days.json` 里 11/10、11/11、11/12 的 `accommodation` 被写上
   （按 checkIn/checkOut 展开）。
8. 再平移 +7 → 返回 `conflicts` 里含这个酒店，且**它的 `start_date` 仍是 11/10**（没被改）。
9. `GET /api/public/guide/2026-egypt` 的返回里 **grep 不到酒店名、地址、confirmationNo**。
10. 传一张含 18 位身份证号的图 → `bookings/parse` 返回的 `ocrText` 里是 `****`；
    检查发给 LLM 网关的请求体（打日志或加开关）里也没有原号。

**增删天**
11. 在第 13 天后插一天 → 总数 26，第 14 天起 `dayNumber` 和 `date` 都顺延，`endDate` +1。
12. 删掉刚插的那天 → 完全还原（与操作前 `days.json` 逐字节一致）。

**数据源切换**
13. 直接改 `days.json` 里某天的 `title`，**不重新 build**，刷新 `/trip/2026-egypt`
    页面上就是新标题（证明前端确实走接口了）。
14. 前一轮的验收脚本 `accept_travel.py` `accept_pubui.py` `accept_auth.py`
    `accept_p2a.py` `accept_sandbox.py` **全部仍然通过**。

## 10. 交付时请输出

改了哪些文件、上述 14 条你各自怎么验的、
LLM 抽取的 prompt 原文、没做到的地方直说。
