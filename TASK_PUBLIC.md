# 任务书｜公开区：攻略公开 / 行程私密 / 评论 / 用户发帖 / HTML 沙箱

## 0. 这一版要改什么

上一版（TASK_AUTH.md）做的是「全站都要登录」。**现在方向变了**，站点分成两块：

- **攻略**——全公开，不登录就能看。这是给别人用的旅行攻略。
- **游记**——每篇可选公开 / 仅成员 / 私密。
- **行程**（具体日期、航班、酒店、每天几点在哪）——**仅成员可见**，
  旅行结束后 owner 可一键转公开。

再加：评论（可带图）、用户发帖（AI 生成草稿 或 上传 HTML）。

**为什么行程要单独藏起来**：11/05 之前公开逐日行程，等于告诉所有人
这四个人在 25 天里每天几点在什么位置、而且他们家空 25 天。攻略公开没问题，
行程不行。这是这一版最重要的边界，别做混。

## 1. 现状：先读这些

| 文件 | 是什么 |
|---|---|
| `server/app.py` | 有个 `before_request` 全局闸门（约 160–190 行），**现在是「除白名单外全要登录」，这一版要改成三层** |
| `server/schema.sql` | 17 张表；`users` `trips` `trip_members` `journal_entries` 已在 |
| `server/create_users.py` | 建号脚本，别动 |
| `src/lib/auth.tsx` `src/components/ProtectedRoute.tsx` | 上一版的登录态与路由守卫 |
| `src/pages/TripsHome.tsx` `src/pages/TripDetail.tsx` | 现有页面，要拆成公开攻略页 + 成员行程页 |
| `src/data/trips/2026-egypt/*.json` | 攻略数据源，**只读** |
| `TASK_AUTH.md` `TASK_PHASE2.md` | 前两版任务书，硬约束仍然有效 |

## 2. 可见性模型（先把这个想清楚再写代码）

### 2.1 内容怎么分

| 块 | 具体内容 | 默认可见性 |
|---|---|---|
| **攻略 guide** | 32 个景点（名称/介绍/坐标/门票/照片）、7 条路线（公里数/建议预留/导航外链）、整体路线图、37 项物资、10 行**计划**预算、避坑与安全提示 | **公开** |
| **行程 itinerary** | 25 天逐日（日期、84 张时间卡、每天在哪个城市）、航班、酒店名与地址、房号、确认号 | **仅成员** |
| **游记 journal** | 每篇独立 `visibility` | 逐篇选 |
| **实际消费** | 每笔开销、AA 结算 | **仅成员**，不随攻略公开 |

表上加：

```sql
ALTER TABLE trips ADD COLUMN guide_public      INTEGER NOT NULL DEFAULT 1;
ALTER TABLE trips ADD COLUMN itinerary_public  INTEGER NOT NULL DEFAULT 0;  -- 回国后 owner 可开
ALTER TABLE journal_entries ADD COLUMN visibility TEXT NOT NULL DEFAULT 'private'
    CHECK (visibility IN ('public','members','private'));
```

（用 `init_db.py` 里的幂等迁移做，别叫人手工 ALTER。）

### 2.2 **最重要的一条硬约束：公开接口用白名单序列化器**

公开数据必须走**单独的 `/api/public/*` 命名空间**，返回值由一个
**只挑明确列出字段**的序列化器产出：

```python
def public_guide_payload(trip: dict, places: list, routes: list) -> dict:
    """公开攻略序列化器。
    只输出这里明确列出的字段——以后给 place/route 加了新字段，
    默认是「不公开」，要公开得回来这里加一行。
    绝不能写成「拿成员那份数据再 del 掉几个 key」：
    那种写法每加一个字段就默认泄露一次，早晚出事。"""
```

**禁止**在公开接口里复用成员接口的返回再过滤。**禁止**把 `days.json` 整个吐给公开端。

### 2.3 攻略页里景点和路线怎么给日期脱敏

景点和路线本身不敏感，但「D01 11/05 在圣索菲亚」敏感。所以公开攻略里：

- 景点按**城市**分组，不按日期（「伊斯坦布尔的 12 个景点」而不是「第 2 天去这 4 个」）
- 路线只给起终点、公里数、建议预留时间，**不给哪天走**
- 建议游玩顺序可以给（「建议 4–5 天」），**不给具体日期**

## 3. 闸门改三层（现在是两层，改错就漏）

```
第一层 公开：无需登录
  /  /guide/*  /journal/<公开的>  /post/*  /login  /register
  /api/public/*   /captcha/*   /assets/* /icons/* manifest sw.js

第二层 要登录（任意注册用户）：
  POST /api/comments      发评论
  POST /api/posts         发帖
  POST /api/uploads/*     传图（评论配图、帖子封面）
  /me 个人页

第三层 要是这次旅行的成员：
  /api/trips/<id>/**      行程、收件箱、开销、AA、actual
  /trip/<id>              成员行程页
  /trip/<id>/members      成员管理（仅 owner 可写）
  /admin/moderation       待审队列
```

**硬约束**：
1. 第三层的判定不变——**非成员访问返回 404 不是 403**。
2. `itinerary_public=1` 之后，`/api/public/itinerary/<trip_id>` 才存在；
   为 0 时这个路径必须 **404**，不是 403。
3. 闸门是**一个** `before_request`，不要退化成每个接口自己判。
4. 加一条**自动化断言**：遍历 app.url_map，任何 `/api/` 下不在
   公开白名单里的规则，未登录访问都必须非 200。这条写进验收脚本，
   以后新增接口忘了挂闸门会被当场抓住。

## 4. 注册（现在要开放了）

- 邮箱 + 密码（≥10 位）+ **滑块**，滑块 action 用 `travel_register`
  （和 `travel_login` 分开，别混）。
- **邮箱验证**：注册后发一封带一次性 token 的信，token 24 小时过期。
  **未验证可以浏览，不能评论、不能发帖。**
  发信写在 `server/mailer.py`，**用标准库 `smtplib` + SSL**，配置已经放好在
  `~/travel/.env`（部署时由 systemd 注入，你在 .72 上看不到这个文件，按变量名写即可）：

  ```
  SMTP_HOST=smtpdm.aliyun.com   SMTP_PORT=465   （SSL，不是 STARTTLS）
  SMTP_USER=...  SMTP_PASS=...  SMTP_FROM=noreply@curiosityktcat.cn
  ```

  注意：**不要去接 `mail-agent`(3050)**，那是收信助手不是发信接口。
  `mailer.py` 要做成：配置缺失时把验证链接写进日志并返回失败，
  **不要因为发不了信就让注册直接通过**。
- **频率限制**（`server/ratelimit.py`，SQLite 计数即可，别上 Redis）：
  同 IP 注册 ≤3/小时；同 IP 评论 ≤5/分钟；同用户发帖 ≤10/天。
  超了返回 429 + 中文提示。

## 5. 评论

```sql
CREATE TABLE comments (
  id TEXT PRIMARY KEY,
  target_type TEXT NOT NULL CHECK (target_type IN ('guide','journal','post')),
  target_id   TEXT NOT NULL,
  parent_id   TEXT,                    -- 盖楼
  user_id     TEXT NOT NULL,
  body        TEXT NOT NULL,
  status      TEXT NOT NULL DEFAULT 'published'
              CHECK (status IN ('published','pending','hidden','deleted')),
  created_at  TEXT NOT NULL
);
CREATE TABLE comment_images (
  id TEXT PRIMARY KEY, comment_id TEXT NOT NULL, media_id TEXT NOT NULL, sort_order INTEGER
);
```

- 配图走**已有的分片上传接口**，不要另写一套。
- **正文一律当纯文本渲染**，不解析 HTML、不解析 Markdown 里的原始 HTML。
  评论区是最常见的 XSS 入口。链接可以做成自动识别后加 `rel="nofollow noreferrer"`。
- 成员（owner/member）能隐藏或删除任何评论；作者能删自己的。
- 删除是**软删**（`status='deleted'`），保留记录。

## 6. 用户发帖

```sql
CREATE TABLE posts (
  id TEXT PRIMARY KEY,
  author_id TEXT NOT NULL,
  title TEXT NOT NULL,
  kind  TEXT NOT NULL CHECK (kind IN ('markdown','html')),
  body_md TEXT,                 -- kind='markdown'
  html_asset_id TEXT,           -- kind='html'，指向 media_assets
  cover_media_id TEXT,
  status TEXT NOT NULL DEFAULT 'pending'
         CHECK (status IN ('draft','pending','published','rejected')),
  reject_reason TEXT,
  created_at TEXT NOT NULL, published_at TEXT
);
```

**审核规则**：作者**已发布**的帖子数 < 3 → 新帖 `status='pending'`；
≥3 → 直接 `published`。旅行成员永远直接 `published`。
`/admin/moderation` 给成员看待审队列，能「通过 / 驳回（填理由）」。

**Markdown 渲染**：服务端渲染成 HTML 并**剥掉所有原始 HTML 标签**，
或前端用一个不执行 HTML 的渲染器。**不要 `dangerouslySetInnerHTML` 用户内容。**

**AI 生成草稿**：编辑器上放一个「让 AI 帮我写」的按钮 →
调 `.12` 的 LLM 网关 `http://172.1.14.12:8600` → 把草稿填进编辑器。
**AI 只产草稿，必须人点发布**，不许自动发。生成的帖子要打
`ai_assisted=1` 标记并在页面上标注。

## 7. HTML 上传与沙箱（**这一节最关键，做错等于把访客账号交出去**）

用户可以直接传一个 `.html` 上来当帖子。**绝对不能把它渲染进主站页面**——
那是存储型 XSS：几行 JS 就能偷走正在浏览的人的登录 cookie、
弹假登录框骗密码、把页面改成任何样子。

### 正确做法：独立源 + 沙箱 iframe

1. **独立子域** `ugc.curiosityktcat.cn`，指向同一个 Flask，靠 `Host` 头分流。
   这个域**绝不设 cookie、不启用 session**（`before_request` 里直接
   判断 Host 是 ugc 域就跳过所有会话逻辑）。cookie 是按源隔离的，
   所以主站的登录态它根本拿不到。
2. **只有** `GET /ugc/<post_id>` 这一个路由在 ugc 域上可用，其余全 404。
3. 响应头必须带：

```
Content-Type: text/html; charset=utf-8
X-Content-Type-Options: nosniff
Content-Security-Policy:
  default-src 'none';
  script-src 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net https://unpkg.com;
  style-src  'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com https://fonts.googleapis.com;
  img-src * data: blob:;
  font-src https://fonts.gstatic.com data:;
  connect-src 'none';
  form-action 'none';
  frame-ancestors https://travel.curiosityktcat.cn;
  base-uri 'none';
```

   `connect-src 'none'` 和 `form-action 'none'` 是防外传的关键：
   页面能渲染、能跑脚本，但**发不出去数据**。
   放行 jsdelivr/unpkg 是因为你们现有的 HTML 用 CDN 版 Leaflet，
   `img-src *` 是因为要加载 OSM 瓦片和维基百科图片。

4. **主站嵌入**：

```html
<iframe src="https://ugc.curiosityktcat.cn/ugc/{postId}"
        sandbox="allow-scripts allow-popups"
        referrerpolicy="no-referrer" loading="lazy"></iframe>
```

   **绝对不要加 `allow-same-origin`**——加了沙箱就等于没有。
   iframe 上方要有一行提示：「以下内容由用户上传，运行在隔离环境中」。

5. **上传限制**：≤2MB，扩展名只收 `.html` / `.htm`，
   Content-Type 强制成 `text/html`，存储时**不解析、不改写**。

6. **不要做 HTML 清洗（sanitize）**。清洗给人虚假的安全感，
   而且会把你们那份 Leaflet 页面洗坏。安全性靠源隔离 + CSP + sandbox 三层保证，
   这是 CodePen、JSFiddle 这类站的标准做法。

## 8. 页面

| 路由 | 谁能看 | 内容 |
|---|---|---|
| `/` | 所有人 | 攻略卡片 + 公开游记 + 公开帖子，可按国家/年份筛 |
| `/guide/:tripId` | 所有人 | 公开攻略：路线总览图、按城市分组的 32 个景点、7 条路线、预算、物资、避坑。**不含日期** |
| `/journal/:id` | 按 visibility | 游记正文 + 图 + 评论 |
| `/post/:id` | 所有人（published） | 用户帖子；`kind=html` 时用沙箱 iframe |
| `/register` `/login` | 所有人 | 带滑块 |
| `/trip/:tripId` | **成员** | 完整行程：25 天逐日、时间卡、航班、酒店、路线图 |
| `/m` `/m/inbox` | 成员 | 手机记录、收件箱 |
| `/trip/:id/members` | 成员（owner 可写） | 成员与家庭分组 |
| `/admin/moderation` | 成员 | 待审帖子 |
| `/me` | 登录用户 | 我的评论、我的帖子、改密码 |

攻略页底部要有「这次旅行的完整行程仅成员可见」的说明和登录入口。
owner 在 `/trip/:id` 上要有一个**「把行程转为公开」**的开关（改 `itinerary_public`），
点的时候弹确认，说明「公开后任何人都能看到具体日期、航班和住宿」。

## 9. 验收标准（我会逐条跑）

**公开与私密的边界**
1. 未登录 `GET /` 和 `/guide/2026-egypt` → 200，且**能看到**「圣索菲亚」「帝王谷」这些景点名。
2. 未登录抓 `/guide/2026-egypt` 和 `/api/public/guide/2026-egypt`，
   返回内容里**不得出现**：`11/05`、`D01`、任何 `YYYY-MM-DD`、酒店名、航班号。
3. 未登录 `GET /api/trips/2026-egypt/plan`、`/actual`、`/inbox` → 全部 401/404。
4. `itinerary_public=0` 时 `GET /api/public/itinerary/2026-egypt` → **404**；
   owner 打开开关后 → 200。
5. **遍历 url_map 断言**：所有 `/api/` 下非公开白名单的规则，未登录访问无一返回 200。

**注册与限流**
6. 注册要滑块：不带 token → 400。
7. 未验证邮箱的账号发评论 → 403，浏览正常。
8. 同 IP 连注册 4 次 → 第 4 次 429。

**评论**
9. 评论正文写 `<img src=x onerror=alert(1)>`，页面上原样显示成文本，
   **`dist` 里 grep 不到 `dangerouslySetInnerHTML` 用在评论正文上**。
10. 成员能隐藏别人的评论；普通用户不能。

**发帖与审核**
11. 新账号连发 3 篇 → 全部 `pending`，公开页看不到；成员点通过后可见。
12. 第 4 篇（前 3 篇已通过后）→ 直接 `published`。

**HTML 沙箱（重点）**
13. 传一个含 `<script>document.cookie</script>` 的 HTML，发帖并通过审核。
    在主站 `/post/<id>` 打开：页面能渲染，**但**
    - iframe 的 `sandbox` 属性里**没有** `allow-same-origin`
    - 响应头有上面那份 CSP，且含 `connect-src 'none'`
    - 从 ugc 域返回的响应**没有 Set-Cookie**
14. 直接访问 `https://ugc.../` 或 `/api/health` → 404（该域只开放 `/ugc/<id>`）。
15. 传一个 3MB 的 HTML → 被拒。

**回归**
16. 之前三轮的验收脚本 `accept_travel.py`（27项）、`accept_p2a.py`（12项）、
    `accept_auth.py`（12项）**全部仍然通过**。

## 10. 不要做

- 不要为了省事让公开接口复用成员接口的返回值再过滤。
- 不要给 ugc 的 iframe 加 `allow-same-origin`。
- 不要用 `dangerouslySetInnerHTML` 渲染任何用户内容（评论、帖子正文、昵称）。
- 不要动 `src/data/` 下的攻略 JSON。
- 不要 git commit。
- 不要 npm install / npm run build。
