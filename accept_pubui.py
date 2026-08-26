"""公开区浏览器验收：不登录能看到什么、看不到什么。"""
import re, sys
import os
from playwright.sync_api import sync_playwright

BASE = os.environ.get("TRAVEL_API_BASE", "http://127.0.0.1:1591")
out = []
def check(n, ok, d=""): out.append((n, ok, d))

with sync_playwright() as p:
    b = p.chromium.launch()
    errs = []
    pg = b.new_page(viewport={"width": 1440, "height": 1000})
    pg.on("pageerror", lambda e: errs.append(str(e)))

    pg.goto(BASE + "/", wait_until="networkidle"); pg.wait_for_timeout(1200)
    body = pg.inner_text("body")
    check("公开首页打得开（未登录）", len(body) > 100, body[:80])
    check("首页出现这次旅行", "埃及" in body, body[:150])
    pg.screenshot(path="/tmp/pub_home.png", full_page=False)

    pg.goto(BASE + "/guide/2026-egypt", wait_until="networkidle"); pg.wait_for_timeout(2500)
    g = pg.inner_text("body")
    for w in ["圣索菲亚", "帝王谷", "卡纳克", "吉萨"]:
        check(f"攻略含景点「{w}」", w in g)
    check("攻略含物资清单", "物资" in g or "护照" in g, "")
    check("攻略含预算", "65,404" in g or "预算" in g, "")

    leaks = {
        "日期 11/xx": re.findall(r"11/[0-2]\d", g),
        "天编号 Dxx": re.findall(r"\bD[0-2]\d\b", g),
        "星期": re.findall(r"周[一二三四五六日]", g),
    }
    for name, hits in leaks.items():
        check(f"攻略不含{name}", not hits, str(hits[:5]))

    maps = pg.locator(".leaflet-container").count()
    check("攻略页有地图", maps >= 1, f"{maps} 个")
    tiles = pg.locator(".leaflet-tile").count()
    check("地图瓦片加载", tiles > 0, f"{tiles} 块")

    ow = pg.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
    check("桌面无横向溢出", ow[0] <= ow[1] + 1, str(ow))

    # 未登录点进成员行程应被挡
    pg.goto(BASE + "/trip/2026-egypt", wait_until="networkidle"); pg.wait_for_timeout(1500)
    t = pg.inner_text("body")
    check("未登录进不了成员行程", "阿斯旺" not in t or "登录" in t, t[:150])

    m = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    m.goto(BASE + "/guide/2026-egypt", wait_until="networkidle"); m.wait_for_timeout(2000)
    mw = m.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
    check("手机无横向溢出", mw[0] <= mw[1] + 1, str(mw))
    m.screenshot(path="/tmp/pub_guide_mobile.png")

    check("无 JS 运行时异常", not errs, str(errs[:2]))
    b.close()

print("\n=== 公开区浏览器验收 ===")
for n, ok, d in out:
    print(("  ✓ " if ok else "  ✗ ") + n + ("" if ok else f"   → {d}"))
print(f"\n通过 {sum(1 for _, o, _ in out if o)} / {len(out)}")
sys.exit(0 if all(o for _, o, _ in out) else 1)
