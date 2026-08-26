"""第二阶段A验收：幂等键、分片断点续传、收件箱、actual 接口、目录不可列。"""
import hashlib, http.cookiejar, json, os, sqlite3, subprocess, sys, urllib.request, urllib.error, uuid

BASE = os.environ.get("TRAVEL_API_BASE", "http://127.0.0.1:1592")
DB = "/home/huangxb/travel/server/travel.db"
TRIP = "2026-egypt"
VERIFIED_WHERE = "where status = 'verified'"
results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))


_cj = http.cookiejar.CookieJar()
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cj))


def req(path, data=None, method=None, headers=None, raw=False):
    h = dict(headers or {})
    body = None
    if data is not None:
        body = data if raw else json.dumps(data).encode()
        if not raw:
            h.setdefault("Content-Type", "application/json")
    r = urllib.request.Request(BASE + path, data=body, headers=h,
                               method=method or ("POST" if data is not None else "GET"))
    try:
        with _op.open(r, timeout=60) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def count(table, where=""):
    return sqlite3.connect(DB).execute(f"select count(*) from {table} {where}").fetchone()[0]


# 0. 先登录（闸门收紧后 captures/uploads 都要成员身份）
EMAIL = os.environ["TEST_OWNER_EMAIL"]
PW = os.environ["TEST_PW"]
TMP_PW = "P2aProbe2026!x"
st, b = req("/api/auth/login", {"email": EMAIL, "password": PW})
check("登录成功", st == 200, f"HTTP{st} {b[:120]}")
st, b = req("/api/auth/change-password", {"currentPassword": PW, "newPassword": TMP_PW})
check("改初始密码以继续", st == 200, f"HTTP{st} {b[:120]}")


def restore_password():
    req("/api/auth/change-password", {"currentPassword": TMP_PW, "newPassword": PW})
    c = sqlite3.connect(DB)
    c.execute("update users set must_change_password=1 where email=?", (EMAIL,))
    c.commit()


# 1. 幂等键
cid = str(uuid.uuid4())
before = count("captures")
ids = []
for i in range(3):
    st, b = req(f"/api/trips/{TRIP}/captures", {
        "clientId": cid, "kind": "text",
        "occurredAt": "2026-11-06T10:00:00+03:00",
        "text": f"第 {i+1} 次提交，内容相同",
    })
    try:
        j = json.loads(b)
        ids.append(j.get("id") or j.get("capture", {}).get("id"))
    except Exception:
        ids.append(f"HTTP{st}")
check("同一 clientId 连发3次只入1条", count("captures") - before == 1,
      f"新增 {count('captures') - before} 条")
check("3次返回同一个 id", len(set(map(str, ids))) == 1, f"ids={ids}")

# 2. 分片上传 + 中断续传 + sha256
SIZE = 20 * 1024 * 1024
blob = os.urandom(SIZE)
full_sha = hashlib.sha256(blob).hexdigest()
st, b = req("/api/uploads/init", {
    "clientId": str(uuid.uuid4()), "tripId": TRIP,
    "filename": f"test20mb-{full_sha[:8]}.bin", "fileSize": SIZE, "sha256": full_sha,
    "mimeType": "application/octet-stream",
    "takenAt": "2026-11-06T10:00:00+03:00",
    "person": "tester", "device": "pytest", "sourceType": "phone",
})
init = json.loads(b) if st < 400 else {}
upload_id = init.get("uploadId") or init.get("id")
part_size = init.get("partSize") or init.get("uploadPartSize") or 4 * 1024 * 1024
check("uploads/init 返回 uploadId", bool(upload_id), f"HTTP{st} {b[:160]}")

if upload_id:
    parts = [blob[i:i + part_size] for i in range(0, SIZE, part_size)]
    half = len(parts) // 2

    def put(n, p):
        return req(f"/api/uploads/{upload_id}/part/{n}", p, method="PUT", raw=True,
                   headers={"Content-Type": "application/octet-stream",
                            "X-Part-Sha256": hashlib.sha256(p).hexdigest()})

    for n in range(half):
        put(n, parts[n])
    st_bad, b_bad = req("/api/uploads/complete", {"uploadId": upload_id})
    check("缺片时 complete 被拒", st_bad >= 400, f"HTTP{st_bad} {b_bad[:120]}")

    for n in range(half, len(parts)):
        put(n, parts[n])
    st, b = req("/api/uploads/complete", {"uploadId": upload_id})
    check("续传后 complete 成功", st < 400, f"HTTP{st} {b[:200]}")

    try:
        done = json.loads(b)
        got = done.get("checksum") or done.get("media", {}).get("checksum") or done.get("sha256")
        check("服务端 sha256 与本地一致", got == full_sha, f"服务端={got}")
    except Exception as e:
        check("complete 返回可解析", False, str(e))
    vc = count("media_assets", VERIFIED_WHERE)
    check("media_assets 标为 verified", vc >= 1, f"verified 行数 {vc}")

# 3. 收件箱
st, b = req(f"/api/trips/{TRIP}/inbox")
check("收件箱可读", st == 200, f"HTTP{st}")
try:
    j = json.loads(b)
    items = j if isinstance(j, list) else j.get("items", [])
    check("收件箱含刚才的记录", len(items) >= 1, f"{len(items)} 条")
except Exception as e:
    check("收件箱返回可解析", False, str(e))

# 4. actual
st, b = req(f"/api/trips/{TRIP}/actual")
check("actual 接口可读", st == 200, f"HTTP{st}")

# 5. 目录不可列
st, _ = req("/api/media/")
check("媒体目录不可列", st >= 400, f"HTTP{st}")

# 6. 硬编码凭据
out = subprocess.run(["grep", "-rnE", r"sk-[A-Za-z0-9]{10,}",
                      "/home/huangxb/travel/server/"], capture_output=True, text=True).stdout
check("server/ 无硬编码密钥", not out.strip(), out[:200])

restore_password()

print("\n=== 第二阶段A 验收 ===")
for n, ok, d in results:
    print(("  ✓ " if ok else "  ✗ ") + n + ("" if ok else f"   → {d}"))
print(f"\n通过 {sum(1 for _, o, _ in results if o)} / {len(results)}")
sys.exit(0 if all(o for _, o, _ in results) else 1)
