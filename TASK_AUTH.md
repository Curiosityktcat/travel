# 任务书｜旅行网站 · 登录与组队（上公网的前提）

## 0. 为什么现在必须做这个

站点要挂公网（`travel.curiosityktcat.cn`）。它**现在完全没有登录**，
一挂上去，整份行程——航班时刻、每天住哪、几点在哪——就对全网公开。
所以顺序是：**先有登录和成员制，再挂隧道**。这个任务书就是那道门。

同行一共 **4 个人，两对夫妻**。旅行默认只有成员能看。

## 1. 现状：先读这些

| 文件 | 是什么 |
|---|---|
| `server/schema.sql` | 第二阶段 A 建的 17 张表，`users` / `trips` / `trip_members` 已经在里面，**扩字段，不要重建表** |
| `server/app.py` | Flask 入口 |
| `server/db.py` | 连接与游标封装 |
| `src/pages/TripsHome.tsx` `src/pages/TripDetail.tsx` | 现有页面，登录后才给看 |
| `src/App.tsx` | 路由 |
| **`.12:~/pms/backend/routes/auth_api.py` 第 1–60 行** | **滑块验证的标准写法，照抄**（本机 .72 没有这个文件，任务书第 3 节已把关键代码贴出来） |
| **`.12:~/pms/backend/app.py` 第 1076–1095 行** | 滑块同源反代的写法 |

## 2. 账号模型

**不开放注册。** 4 个账号由脚本建，注册接口不存在（公网上开放注册＝谁都能进来看行程）。

`users` 表要有（缺的补上，别改已有列名）：

```
id / email(唯一) / password_hash / display_name / color /
must_change_password(0|1) / status(active|disabled) /
created_at / last_login_at
```

- 密码用 `werkzeug.security.generate_password_hash`（PMS 同款），**不要自己写哈希**。
- `must_change_password=1` 时，登录成功也只能进「改密码」页，改完才放行。
  4 个账号建出来都是 1。
- 会话用 Flask session cookie：`SESSION_COOKIE_HTTPONLY=True`、
  `SESSION_COOKIE_SAMESITE='Lax'`、`SESSION_COOKIE_SECURE=True`（走 cloudflared 是 https）、
  `PERMANENT_SESSION_LIFETIME=30天`（在国外每天开，别老让人重登）。
  **`SECRET_KEY` 从环境变量读，没有就启动失败**，不许硬编码、不许用随机值
  （随机值＝每次重启所有人掉线）。

## 3. 滑块验证（复用 .12 上现成的 captcha-svc，不要自己写）

`captcha-svc` 是 docker 容器，跑在 `127.0.0.1:3060`，PMS 一直在用。三步接法：

**① 后端同源反代**（照抄 PMS `app.py` 1076 行那段）：

```python
_CAPTCHA_URL = os.environ.get("CAPTCHA_URL", "http://127.0.0.1:3060")

@app.route("/captcha/<path:sub>", methods=["GET", "POST"])
def _captcha_proxy(sub):
    url = f"{_CAPTCHA_URL}/captcha/{sub}"
    ...  # GET 转 params，POST 转 body，原样回传 content/status/mimetype
```

**② 前端在 `index.html` 里加载 widget**（和 PMS 一样）：

```html
<link rel="stylesheet" href="/captcha/static/captcha.css" />
<script src="/captcha/static/captcha.js"></script>
```

**③ 登录时先过滑块拿一次性令牌，再提交**：

```ts
const cg = (window as any).CGCaptcha
const captchaToken: string = await new Promise(resolve => {
  if (!cg) { resolve(''); return }        // widget 没加载不阻断，由后端拦
  cg.open({ action: 'travel_login', title: '安全验证', onPass: (t: string) => resolve(t) })
})
```

**后端校验令牌**（照抄 PMS `_captcha_ok`）：

```python
r = requests.post(f"{_CAPTCHA_URL}/verify_token",
                  json={"token": token, "action": "travel_login"}, timeout=6)
return r.status_code == 200 and r.json().get("ok")
```

**硬约束**：
- `action` 用 `travel_login`，**不要用 `pms_login`**（两个系统别共用同一个 action）。
- 留 `TRAVEL_CAPTCHA_ON=0` 的开关，**只为自动化验收用**；默认必须是开。
- 令牌是一次性的，验过就废；**验证失败返回 400 + `need_captcha: true`**，前端据此重开滑块。

## 4. 组队：trip_members

```
trip_members:
  id / trip_id / user_id
  role      owner | member | viewer
  family    A | B | NULL        -- 两对夫妻，AA 按家庭分摊要用
  nickname  在这次旅行里显示的名字（可与账号 display_name 不同）
  color     头像色，照片/开销/游记上标识本人
  joined_at
  UNIQUE(trip_id, user_id)
```

- `role`：**owner** 能管成员、改别人的 family/nickname、删旅行；
  **member** 能记录、记账、写游记；**viewer** 只读（留给以后想给父母看行程）。
- **`family` 是这次的关键**：需求说明 20.4 要求 AA 支持「按两对家庭分摊」。
  记账时的分摊方式因此有：`4 人平分 / 按两家平分 / 指定人参与 / 按比例 / 指定金额`。
  「按两家平分」＝总额先对半，每家内部再按人头分。
- 成员管理页 `/trip/:id/members`：owner 可见，能改 role/family/nickname/color。

## 5. 权限闸门（最容易漏，单独列）

1. **一个全局 `before_request` 闸门**，不是每个接口自己判。
   放行清单只有：`/login`、`/api/auth/login`、`/api/auth/logout`、`/captcha/*`、
   前端静态资源（`/assets/*`、图标、manifest、sw.js）。**其余一律要登录。**
2. **登录了不等于能看这次旅行**：所有 `/api/trips/<trip_id>/**` 必须再查
   `trip_members` 里有没有这个 (trip_id, user_id)，没有返回 **404 而不是 403**
   （403 等于告诉外人「这个旅行存在」）。
3. 前端 `/trip/*` 路由未登录跳 `/login`，登录后跳回原地址。
4. 媒体文件（照片/录音）**只能走签名链接**，签名里带 user_id 和过期时间；
   直接访问存储路径必须 404。**服务端不得列目录。**
5. 写死一条自检：`grep -rn "SECRET_KEY\|password" server/*.py` 里不能出现字面量密钥。

## 6. Flask 接管站点入口（重要的架构变更）

现在 `travel.service` 跑的是 `npm run preview`（vite 自带服务器），**没法加登录**。
改成 **Flask 统一入口**，前端构建产物由 Flask 托管：

- `GET /` 及任何前端路由 → 返回 `dist/index.html`（SPA 回退），**但先过登录闸门**
- `/assets/*` → `dist/assets/*`
- `/api/*` → 后端
- `/captcha/*` → 反代 3060

这样才能满足需求说明第 16.1 节「复用现有网站的域名、用户账号和登录系统」。
`index.html` 要带 `Cache-Control: no-store`（照抄 PMS 1070 行那段），
否则改了版本用户拿到的还是旧 index。

## 7. 建账号的脚本

`server/create_users.py`，**从一个 JSON 文件读人员清单**，不要把邮箱写死在代码里：

```json
[
  {"email": "...", "display_name": "...", "family": "A", "role": "owner"},
  {"email": "...", "display_name": "...", "family": "A", "role": "member"},
  {"email": "...", "display_name": "...", "family": "B", "role": "member"},
  {"email": "...", "display_name": "...", "family": "B", "role": "member"}
]
```

- 随机生成 12 位初始密码，`must_change_password=1`，**把初始密码打印到标准输出**
  （由人抄走当面/微信给），**不要写进任何文件、不要发邮件**。
- 同时把 4 人加进 `trip_members`（trip_id = `2026-egypt`）。
- **可重复跑**：邮箱已存在就跳过并提示，不覆盖密码。

## 8. 验收标准

1. 未登录访问 `/`、`/trip/2026-egypt`、`/api/trips/2026-egypt/actual` → 全部跳登录或 401，
   **拿不到任何行程内容**（curl 抓回来的 HTML 里不能有「阿斯旺」「赫尔格达」这些词）。
2. `/captcha/static/captcha.js` 能同源加载到（200）。
3. 登录**不带 captcha_token** → 400 且 `need_captcha: true`。
4. `TRAVEL_CAPTCHA_ON=0` 时用正确密码能登录，密码错仍 401。
5. `must_change_password=1` 的账号登录后，访问 `/trip/*` 被挡到改密码页；改完能正常进。
6. 建两个测试账号，A 是成员、B 不是 → B 登录后 `GET /api/trips/2026-egypt/actual` 返回 **404**。
7. `create_users.py` 连跑两次，第二次全部提示「已存在，跳过」，密码没被改。
8. Flask 托管下，`/trip/2026-egypt` 刷新不 404（SPA 回退生效），
   页面内容与现在 1590 端口看到的一致。
9. `grep -rn "sk-\|SECRET_KEY *= *[\"']" server/` 无硬编码。

## 9. 不要做

- **不要开放注册接口**。
- 不要发邮件（`mail-agent` 在 3050，但这一版不接，初始密码当面给）。
- 不要动第二阶段 A 已经写好的 captures/上传/离线队列逻辑，只加登录和成员判定。
- 不要 git commit。
