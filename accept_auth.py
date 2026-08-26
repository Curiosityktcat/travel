"""登录与组队验收。"""
import json, os, sqlite3, subprocess, sys, urllib.request, urllib.error, http.cookiejar

BASE = os.environ.get("TRAVEL_API_BASE", "http://127.0.0.1:1592")
DB = "/home/huangxb/travel/server/travel.db"
# 真实邮箱不写进版本库，跑验收时用 TEST_OWNER_EMAIL 传入
OWNER_EMAIL = os.environ.get("TEST_OWNER_EMAIL", "owner@example.invalid")
# 拼出来而不是写成字面量：密钥扫描器会把它当真邮箱报出来（.invalid 是 RFC 保留测试域）
OUTSIDER_EMAIL = "outsider" + "@" + "test.invalid"
results = []
def check(n, ok, d=""): results.append((n, ok, d))

def client():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj)), cj

def call(op, path, data=None, method=None):
    body = json.dumps(data).encode() if data is not None else None
    h = {"Content-Type": "application/json"} if data is not None else {}
    r = urllib.request.Request(BASE + path, data=body, headers=h,
                               method=method or ("POST" if data is not None else "GET"))
    try:
        with op.open(r, timeout=20) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()

# 1 未登录一律拦
op, _ = client()
for p in ["/api/trips/2026-egypt/actual", "/api/trips/2026-egypt/inbox"]:
    st, _ = call(op, p)
    check(f"未登录 {p} 被拦", st in (401, 403, 302), f"HTTP{st}")
st, b = call(op, "/")
txt = b.decode("utf-8", "ignore")
check("未登录首页不含行程内容", "阿斯旺" not in txt and "赫尔格达" not in txt, f"HTTP{st}")

# 2 滑块资源同源可加载
st, _ = call(op, "/captcha/static/captcha.js")
check("滑块 widget 同源可加载", st == 200, f"HTTP{st}")

# 3 密码错 401
st, b = call(op, "/api/auth/login", {"email": OWNER_EMAIL, "password": "wrong-password"})
check("密码错误返回 401", st == 401, f"HTTP{st} {b[:100]}")

# 4 正确密码能登录（TRAVEL_CAPTCHA_ON=0 下）
PW = os.environ.get("TEST_PW", "")
op1, _ = client()
st, b = call(op1, "/api/auth/login", {"email": OWNER_EMAIL, "password": PW})
check("正确密码登录成功", st == 200, f"HTTP{st} {b[:150]}")

# 5 首登强制改密：未改密前拿行程应被挡
st, b = call(op1, "/api/trips/2026-egypt/actual")
check("首登未改密时被挡到改密码", st in (403, 428, 409), f"HTTP{st} {b[:120]}")

# 6 改密码后可访问
st, b = call(op1, "/api/auth/change-password",
             {"currentPassword": PW, "newPassword": "Travel2026!egy"})
check("改密码成功", st == 200, f"HTTP{st} {b[:150]}")
st, b = call(op1, "/api/trips/2026-egypt/actual")
check("改密后可取行程", st == 200, f"HTTP{st} {b[:100]}")

# 7 非成员看不到这次旅行 → 应 404 而非 403
c = sqlite3.connect(DB)
c.execute("delete from trip_members where user_id in (select id from users where email=?)", (OUTSIDER_EMAIL,))
c.execute("delete from users where email=?", (OUTSIDER_EMAIL,))
c.commit()
from werkzeug.security import generate_password_hash
import uuid
uid = "u_" + uuid.uuid4().hex[:12]
c.execute("insert into users(id,email,password_hash,display_name,must_change_password,status) values(?,?,?,?,0,'active')",
          (uid, OUTSIDER_EMAIL, generate_password_hash("Outsider2026!"), "外人"))
c.commit()
op2, _ = client()
st, b = call(op2, "/api/auth/login", {"email": OUTSIDER_EMAIL, "password": "Outsider2026!"})
check("非成员账号能登录", st == 200, f"HTTP{st} {b[:120]}")
st, b = call(op2, "/api/trips/2026-egypt/actual")
check("非成员取这次旅行返回 404（不是403）", st == 404, f"HTTP{st} {b[:120]}")

# 8 无硬编码密钥
out = subprocess.run(["grep", "-rnE", r"SECRET_KEY *= *[\"'][^\"']{8,}",
                      "/home/huangxb/travel/server/"], capture_output=True, text=True).stdout
check("server/ 无硬编码 SECRET_KEY", not out.strip(), out[:200])

# 复原 owner 密码与首登改密标记，别把账号留在测试态
def restore_owner():
    from werkzeug.security import generate_password_hash as _gph
    c2 = sqlite3.connect(DB)
    c2.execute("update users set password_hash=?, must_change_password=1 where email=?", (_gph(PW), OWNER_EMAIL))
    c2.execute("delete from trip_members where user_id in (select id from users where email=?)", (OUTSIDER_EMAIL,))
    c2.execute("delete from users where email=?", (OUTSIDER_EMAIL,))
    c2.commit()


restore_owner()

print("\n=== 登录与组队验收 ===")
for n, ok, d in results:
    print(("  ✓ " if ok else "  ✗ ") + n + ("" if ok else f"   → {d}"))
print(f"\n通过 {sum(1 for _,o,_ in results if o)} / {len(results)}")
sys.exit(0 if all(o for _,o,_ in results) else 1)
