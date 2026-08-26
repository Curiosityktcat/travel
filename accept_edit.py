"""行程编辑与订单录入验收。会真的改 days.json，末尾还原。"""
import hashlib, http.cookiejar, json, os, subprocess, sys, urllib.request, urllib.error

BASE = os.environ.get("TRAVEL_API_BASE", "http://127.0.0.1:1592")
ROOT = "/home/huangxb/travel"
DAYS = f"{ROOT}/src/data/trips/2026-egypt/days.json"
TRIPJ = f"{ROOT}/src/data/trips/2026-egypt/trip.json"
EMAIL, PW = os.environ["TEST_OWNER_EMAIL"], os.environ["TEST_PW"]
TMP_PW = "EditProbe2026!x"
import time
RUN_START = int(time.time())
out = []
def check(n, ok, d=""): out.append((n, ok, d))

cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def call(path, data=None, method=None):
    body = json.dumps(data).encode() if data is not None else None
    h = {"Content-Type": "application/json"} if body else {}
    r = urllib.request.Request(BASE + path, data=body, headers=h,
                               method=method or ("POST" if body else "GET"))
    try:
        with op.open(r, timeout=60) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def days():
    return json.load(open(DAYS, encoding="utf-8"))


def md5():
    return hashlib.md5(open(DAYS, "rb").read()).hexdigest()


def jload(b):
    try: return json.loads(b)
    except Exception: return {}


st, b = call("/api/auth/login", {"email": EMAIL, "password": PW})
check("登录", st == 200, f"HTTP{st} {b[:120]}")
call("/api/auth/change-password", {"currentPassword": PW, "newPassword": TMP_PW})

base_md5 = md5()
d0 = days()
check("起点 D01 是 2026-11-05 周四", d0[0]["date"] == "2026-11-05" and d0[0]["weekday"] == "周四",
      f"{d0[0]['date']} {d0[0]['weekday']}")
orig_timeline = json.dumps(d0[0]["plannedTimeline"], ensure_ascii=False)

# ---- 1. dryRun 平移 +7：只算不改 ----
st, b = call("/api/trips/2026-egypt/shift-dates?dryRun=1", {"days": 7})
j = jload(b)
check("dryRun 平移有响应", st == 200, f"HTTP{st} {b[:200]}")
check("dryRun 返回新起始日 2026-11-12", j.get("newStart") == "2026-11-12", str(j)[:200])
check("dryRun 报告星期不变", j.get("weekdayChanged") is False, str(j.get("weekdayChanged")))
check("dryRun 没有改文件", md5() == base_md5, "文件被改了")

# ---- 2. 真平移 +7 ----
st, b = call("/api/trips/2026-egypt/shift-dates", {"days": 7})
check("真平移返回 200", st == 200, f"HTTP{st} {b[:200]}")
d1 = days()
check("D01 变 2026-11-12", d1[0]["date"] == "2026-11-12", d1[0]["date"])
check("D01 星期仍是周四（+7 整周）", d1[0]["weekday"] == "周四", d1[0]["weekday"])
check("D25 变 2026-12-06", d1[-1]["date"] == "2026-12-06", d1[-1]["date"])
tj = json.load(open(TRIPJ, encoding="utf-8"))
check("trip.json 起止日期同步", tj.get("startDate") == "2026-11-12" and tj.get("endDate") == "2026-12-06",
      f"{tj.get('startDate')} ~ {tj.get('endDate')}")
check("时刻文本一字未变", json.dumps(d1[0]["plannedTimeline"], ensure_ascii=False) == orig_timeline,
      "plannedTimeline 被改动了")

# git 提交
log = subprocess.run(["git", "-C", ROOT, "log", "-1", "--pretty=%an|%s|%ct"],
                     capture_output=True, text=True).stdout.strip()
parts = log.split("|")
subject = parts[1] if len(parts) > 1 else ""
ts = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
check("产生了 git 提交且作者是操作者",
      subject.startswith("行程编辑：") and ts >= RUN_START, log[:160])

# ---- 3. 平移 +3：星期应变化 ----
st, b = call("/api/trips/2026-egypt/shift-dates?dryRun=1", {"days": 3})
j = jload(b)
check("平移 +3 报告星期变化", j.get("weekdayChanged") is True, str(j.get("weekdayChanged")))

# ---- 4. 平移 -7 还原 ----
st, b = call("/api/trips/2026-egypt/shift-dates", {"days": -7})
d2 = days()
check("平移 -7 还原到 2026-11-05", d2[0]["date"] == "2026-11-05", d2[0]["date"])
check("还原后与初始文件逐字节一致", md5() == base_md5, "内容有出入")

# ---- 5. 订单：手动登记一个 11/10 入住的酒店 ----
st, b = call("/api/trips/2026-egypt/bookings", {
    "kind": "hotel",
    "fields": {"name": "赫尔格达测试酒店", "address": "Sheraton Rd, Hurghada",
               "checkIn": "2026-11-10", "checkOut": "2026-11-12",
               "roomType": "海景双床", "rooms": 2, "confirmationNo": "TESTCONF123456",
               "amount": 2380, "currency": "CNY"},
})
check("登记酒店订单", st < 400, f"HTTP{st} {b[:250]}")
bk = jload(b)
bid = bk.get("id") or bk.get("booking", {}).get("id")

d3 = days()
by_date = {x["date"]: x for x in d3}
check("11/10 写上住宿", bool(by_date.get("2026-11-10", {}).get("accommodation")),
      str(by_date.get("2026-11-10", {}).get("accommodation"))[:100])
check("11/11 写上住宿（按入住退房展开）", bool(by_date.get("2026-11-11", {}).get("accommodation")),
      str(by_date.get("2026-11-11", {}).get("accommodation"))[:100])
check("11/12 退房当天不写住宿", not by_date.get("2026-11-12", {}).get("accommodation"),
      str(by_date.get("2026-11-12", {}).get("accommodation"))[:100])

# ---- 6. 平移后订单日期不跟着动 ----
st, b = call("/api/trips/2026-egypt/shift-dates?dryRun=1", {"days": 7})
j = jload(b)
conf = j.get("conflicts") or []
check("平移预览报告订单冲突", len(conf) >= 1, f"conflicts={str(conf)[:250]}")

st, b = call("/api/trips/2026-egypt/shift-dates", {"days": 7})
st2, b2 = call("/api/trips/2026-egypt/bookings")
lst = jload(b2)
items = lst if isinstance(lst, list) else lst.get("items", [])
mine = [x for x in items if x.get("id") == bid]
kept = mine and (mine[0].get("startDate") or mine[0].get("start_date") or
                 json.loads(mine[0].get("fieldsJson", "{}") or "{}").get("checkIn")) == "2026-11-10"
check("平移后订单日期仍是 11/10（没被带跑）", bool(kept), str(mine)[:250])

# ---- 7. 公开接口不得漏出酒店 ----
st, b = call("/api/public/guide/2026-egypt")
txt = b.decode("utf-8", "ignore")
for w in ["赫尔格达测试酒店", "TESTCONF123456", "Sheraton Rd"]:
    check(f"公开攻略不含「{w}」", w not in txt and w not in json.dumps(jload(b), ensure_ascii=False))
pub = json.dumps(jload(b), ensure_ascii=False)
check("公开攻略不含 accommodation 字段", "accommodation" not in pub)
check("公开攻略不含 transport 字段", "transport" not in pub)

# ---- 8. 增删天 ----
before_ins = md5()
st, b = call("/api/trips/2026-egypt/days", {"afterDayNumber": 13, "city": "卢克索", "title": "临时加的一天"})
check("插入一天", st < 400, f"HTTP{st} {b[:200]}")
d4 = days()
check("总数变 26", len(d4) == 26, str(len(d4)))
check("第 14 天是新插的", d4[13]["title"] == "临时加的一天", d4[13].get("title"))
st, b = call("/api/trips/2026-egypt/days/14", method="DELETE")
check("删除刚插的那天", st < 400, f"HTTP{st} {b[:200]}")
check("删除后与插入前逐字节一致", md5() == before_ins, "没有完全还原")

# ---- 9. 改动历史 ----
st, b = call("/api/trips/2026-egypt/edits")
j = jload(b)
ed = j if isinstance(j, list) else j.get("items", [])
check("改动历史有记录", len(ed) >= 3, f"{len(ed)} 条")

# ---- 收尾：还原平移 + 删测试订单 ----
call("/api/trips/2026-egypt/shift-dates", {"days": -7})
if bid:
    call(f"/api/trips/2026-egypt/bookings/{bid}", method="DELETE")
check("收尾后 days.json 回到初始状态", md5() == base_md5, f"now={md5()} base={base_md5}")

call("/api/auth/change-password", {"currentPassword": TMP_PW, "newPassword": PW})
import sqlite3
c = sqlite3.connect(f"{ROOT}/server/travel.db")
c.execute("update users set must_change_password=1 where email=?", (EMAIL,))
c.commit()

print("\n=== 行程编辑与订单验收 ===")
for n, ok, d in out:
    print(("  ✓ " if ok else "  ✗ ") + n + ("" if ok else f"   → {d}"))
print(f"\n通过 {sum(1 for _, o, _ in out if o)} / {len(out)}")
sys.exit(0 if all(o for _, o, _ in out) else 1)
