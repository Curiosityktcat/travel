"""相机同名不同内容：两份都要留住，不能覆盖也不能卡死。"""
import hashlib, http.cookiejar, json, os, sqlite3, sys, urllib.request, urllib.error, uuid

BASE = os.environ.get("TRAVEL_API_BASE", "http://127.0.0.1:1592")
DB = "/home/huangxb/travel/server/travel.db"
EMAIL, PW = os.environ["TEST_OWNER_EMAIL"], os.environ["TEST_PW"]
TMP_PW = "CollisionProbe2026!x"
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
out = []


def req(path, data=None, method=None, raw=False, headers=None):
    h = dict(headers or {})
    body = data if raw else (json.dumps(data).encode() if data is not None else None)
    if data is not None and not raw:
        h.setdefault("Content-Type", "application/json")
    r = urllib.request.Request(BASE + path, data=body, headers=h,
                               method=method or ("POST" if body is not None else "GET"))
    try:
        with op.open(r, timeout=60) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


req("/api/auth/login", {"email": EMAIL, "password": PW})
req("/api/auth/change-password", {"currentPassword": PW, "newPassword": TMP_PW})

NAME = "IMG_0001.JPG"           # 相机换卡后会重复出现的名字
paths = []
for label in ("第一张", "第二张"):
    blob = os.urandom(3 * 1024 * 1024)
    sha = hashlib.sha256(blob).hexdigest()
    st, b = req("/api/uploads/init", {
        "clientId": str(uuid.uuid4()), "tripId": "2026-egypt",
        "filename": NAME, "fileSize": len(blob), "sha256": sha,
        "mimeType": "image/jpeg", "takenAt": "2026-11-17T08:00:00+03:00",
        "person": "shirui", "device": "camera-a7", "sourceType": "camera",
    })
    if st >= 400:
        out.append((f"{label} init", False, f"HTTP{st} {b[:150]}")); continue
    j = json.loads(b); uid = j.get("id") or j.get("uploadId")
    ps = j.get("partSize") or j.get("uploadPartSize") or 4 * 1024 * 1024
    parts = [blob[i:i + ps] for i in range(0, len(blob), ps)]
    for n, part in enumerate(parts):
        req(f"/api/uploads/{uid}/part/{n}", part, method="PUT", raw=True,
            headers={"Content-Type": "application/octet-stream",
                     "X-Part-Sha256": hashlib.sha256(part).hexdigest()})
    st, b = req("/api/uploads/complete", {"uploadId": uid})
    ok = st < 400
    out.append((f"{label}（同名不同内容）上传成功", ok, f"HTTP{st} {b[:180]}"))
    if ok:
        c = sqlite3.connect(DB)
        row = c.execute("select original_path, checksum, status from media_assets where id=?", (uid,)).fetchone()
        paths.append(row)
        out.append((f"{label} 状态 verified", row[2] == "verified", str(row)))

if len(paths) == 2:
    out.append(("两份存在不同路径（没被覆盖）", paths[0][0] != paths[1][0],
                f"{paths[0][0]}  vs  {paths[1][0]}"))
    out.append(("两份内容各自独立", paths[0][1] != paths[1][1], "checksum 应不同"))
    root = os.environ.get("TRAVEL_MEDIA_ROOT", os.path.expanduser("~/travel-media"))
    for p in paths:
        full = os.path.join(root, p[0])
        out.append((f"文件实际落盘 {os.path.basename(p[0])}", os.path.isfile(full), full))

# 复原密码
req("/api/auth/change-password", {"currentPassword": TMP_PW, "newPassword": PW})
c = sqlite3.connect(DB)
c.execute("update users set must_change_password=1 where email=?", (EMAIL,))
c.commit()

print("\n=== 相机同名文件冲突 ===")
for n, ok, d in out:
    print(("  ✓ " if ok else "  ✗ ") + n + ("" if ok else f"   → {d}"))
print(f"\n通过 {sum(1 for _, o, _ in out if o)} / {len(out)}")
sys.exit(0 if all(o for _, o, _ in out) else 1)
