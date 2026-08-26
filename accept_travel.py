"""旅行站点第一阶段验收：真浏览器跑一遍，逐条对任务书第 7 节的验收标准。"""
import sys, json
import os
from playwright.sync_api import sync_playwright

BASE = os.environ.get("TRAVEL_API_BASE", "http://127.0.0.1:1591")
errors, results = [], []

def check(name, ok, detail=""):
    results.append((name, ok, detail))
    if not ok:
        errors.append(f"{name}: {detail}")

with sync_playwright() as p:
    browser = p.chromium.launch()
    console_errors = []

    # 成员行程页现在要登录：先用接口拿会话，再把 cookie 灌进浏览器上下文。
    import json as _json, urllib.request as _u, http.cookiejar as _cj
    _jar = _cj.CookieJar()
    _op = _u.build_opener(_u.HTTPCookieProcessor(_jar))
    _req = _u.Request(BASE + "/api/auth/login",
                      data=_json.dumps({"email": os.environ["TEST_OWNER_EMAIL"],
                                        "password": os.environ["TEST_PW"]}).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    _op.open(_req, timeout=20)
    # 首登强制改密会把任何页面都重定向到 /change-password，先过掉这一关
    _TMP = "TravelUiProbe2026!x"
    _op.open(_u.Request(BASE + "/api/auth/change-password",
                        data=_json.dumps({"currentPassword": os.environ["TEST_PW"],
                                          "newPassword": _TMP}).encode(),
                        headers={"Content-Type": "application/json"}, method="POST"), timeout=20)
    _cookies = [{"name": c.name, "value": c.value, "domain": "127.0.0.1",
                 "path": "/", "httpOnly": False, "secure": False} for c in _jar]

    # ---------- 桌面 1440 ----------
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.context.add_cookies(_cookies)
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))

    page.goto(BASE + "/", wait_until="networkidle")
    cards = page.locator(".trip-card, .public-guide-card, [class*=trip-card]").count()
    check("首页有旅行卡片", cards >= 1, f"找到 {cards} 张")
    body_text = page.inner_text("body")
    check("首页显示旅行名称", "埃及" in body_text, body_text[:120])

    # 进详情页
    page.goto(f"{BASE}/trip/2026-egypt", wait_until="networkidle")
    page.wait_for_timeout(1500)

    days = page.locator("details.day-card").count()
    check("详情页 25 天全在", days == 25, f"实际 {days}")

    # 总览地图
    ov = page.locator(".leaflet-container").count()
    check("总览地图已渲染", ov >= 1, f"leaflet 容器 {ov} 个")
    tiles = page.locator(".leaflet-tile").count()
    check("地图瓦片已加载", tiles > 0, f"{tiles} 块瓦片")
    polylines = page.locator("path.leaflet-interactive").count()
    check("总览图有路线折线", polylines >= 8, f"{polylines} 条")

    # 展开一天有长途路线的（D10 赫尔格达→阿斯旺）
    d10 = page.locator("details.day-card").nth(9)
    d10.locator("summary").click()
    page.wait_for_timeout(1800)
    check("展开后出现路线图", d10.locator(".route-map.leaflet-container").count() >= 1,
          f"{d10.locator('.route-map.leaflet-container').count()}")
    rt = d10.inner_text()
    check("路线显示 km/导航时间/建议预留", "km" in rt and "纯导航" in rt and "建议预留" in rt, rt[:200])
    check("路线有 Google/OSM 外链",
          d10.locator("a[href*='google.com/maps']").count() >= 1 and d10.locator("a[href*='openstreetmap']").count() >= 1)

    # 展开一天有景点的（D02 老城历史线，4 个景点）
    d2 = page.locator("details.day-card").nth(1)
    if not d2.locator(".day-body").count():
        d2.locator("summary").click()
    page.wait_for_timeout(1800)
    places = d2.locator(".place-card, [class*=place-card]").count()
    check("D02 有 4 个景点卡", places == 4, f"实际 {places}")
    first_place = d2.locator(".place-card, [class*=place-card]").first
    check("景点卡第一张是定位地图", first_place.locator(".leaflet-container").count() >= 1)
    ptxt = first_place.inner_text()
    check("景点卡有页码", "/" in ptxt, ptxt[:100])

    # 时间卡总数（全部展开后数）
    for i in range(25):
        d = page.locator("details.day-card").nth(i)
        if not d.get_attribute("open") == "":
            try: d.locator("summary").click()
            except Exception: pass
    page.wait_for_timeout(2500)
    slots = page.locator(".time-card, [class*=time-card]").count()
    check("时间卡合计 84 张", slots == 84, f"实际 {slots}")
    allplaces = page.locator(".place-card, [class*=place-card]").count()
    check("景点卡引用合计 32", allplaces == 32, f"实际 {allplaces}")
    routemaps = page.locator(".route-map").count()
    check("长途路线框 7 个", routemaps == 7, f"实际 {routemaps}")

    # 预算联动
    page.goto(f"{BASE}/trip/2026-egypt", wait_until="networkidle")
    page.wait_for_timeout(800)
    txt = page.inner_text("body")
    check("预算合计 ¥65,404", "65,404" in txt, [l for l in txt.split("\n") if "65," in l][:3])
    check("人均 ¥16,351", "16,351" in txt, [l for l in txt.split("\n") if "16," in l][:3])
    inp = page.locator("input[type=number]").first
    inp.fill("30000")
    inp.dispatch_event("input")
    page.wait_for_timeout(400)
    txt2 = page.inner_text("body")
    check("改金额后合计跟着变", "65,404" not in txt2, "合计没变")
    page.reload(wait_until="networkidle"); page.wait_for_timeout(800)
    txt3 = page.inner_text("body")
    check("刷新后预算改动仍在(localStorage)", "65,404" not in txt3, "改动丢了")

    # 物资勾选
    boxes = page.locator("input[type=checkbox]")
    total_boxes = boxes.count()
    check("勾选框数量 >= 42 (37物资+5待办)", total_boxes >= 42, f"实际 {total_boxes}")
    before = page.inner_text("body")
    for i in range(3):
        boxes.nth(total_boxes - 1 - i).check()
    page.wait_for_timeout(400)
    after = page.inner_text("body")
    check("勾选后进度变化", before != after)
    page.reload(wait_until="networkidle"); page.wait_for_timeout(800)
    checked_now = sum(1 for i in range(page.locator("input[type=checkbox]").count())
                      if page.locator("input[type=checkbox]").nth(i).is_checked())
    check("刷新后勾选仍在", checked_now >= 3, f"仍勾 {checked_now}")

    # 横向溢出
    ow = page.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
    check("桌面无横向溢出", ow[0] <= ow[1] + 1, f"scrollWidth={ow[0]} innerWidth={ow[1]}")

    # ---------- 手机 390 ----------
    m = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    m.context.add_cookies(_cookies)
    m.on("pageerror", lambda e: console_errors.append(f"mobile pageerror: {e}"))
    m.goto(f"{BASE}/trip/2026-egypt", wait_until="networkidle")
    m.wait_for_timeout(1500)
    mw = m.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
    check("手机无横向溢出", mw[0] <= mw[1] + 1, f"scrollWidth={mw[0]} innerWidth={mw[1]}")
    md = m.locator("details.day-card").nth(1)
    md.locator("summary").click()
    m.wait_for_timeout(1800)
    mmap = md.locator(".leaflet-container").first
    if mmap.count():
        box = mmap.bounding_box()
        check("手机端地图不溢出容器", box and box["width"] <= 390, f"地图宽 {box and box['width']}")

    real_errors = [e for e in console_errors
                   if "already initialized" in e or "pageerror" in e
                   or ("Failed to load resource" not in e and "tile" not in e.lower())]
    check("无 Map container already initialized", not any("already initialized" in e for e in console_errors),
          [e for e in console_errors if "already initialized" in e])
    check("无 JS 运行时异常", not any("pageerror" in e for e in console_errors),
          [e for e in console_errors if "pageerror" in e][:3])

    browser.close()

# 复原密码并重新置上首登改密标记，不把账号留在测试态
try:
    _op.open(_u.Request(BASE + "/api/auth/change-password",
                        data=_json.dumps({"currentPassword": _TMP,
                                          "newPassword": os.environ["TEST_PW"]}).encode(),
                        headers={"Content-Type": "application/json"}, method="POST"), timeout=20)
    import sqlite3 as _sq
    _c = _sq.connect("/home/huangxb/travel/server/travel.db")
    _c.execute("update users set must_change_password=1 where email=?", (os.environ["TEST_OWNER_EMAIL"],))
    _c.commit()
except Exception as _e:
    print("复原密码失败：", _e)

print("\n=== 验收结果 ===")
for name, ok, detail in results:
    print(("  ✓ " if ok else "  ✗ ") + name + ("" if ok else f"   → {detail}"))
print(f"\n通过 {sum(1 for _,o,_ in results if o)} / {len(results)}")
if console_errors:
    print("\n控制台消息（前10条）:")
    for e in console_errors[:10]: print("   ", e[:160])
sys.exit(1 if errors else 0)
