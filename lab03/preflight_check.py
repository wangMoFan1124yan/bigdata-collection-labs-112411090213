"""真实验收前的环境自检（不需要扫码，30秒内出结果）。

在课程容器内运行：
    cd /workspace/lab03
    python preflight_check.py

检查四件事：
  1. 可视化显示服务是否就绪（DISPLAY/XAUTHORITY 能不能拿到）
  2. Playwright 能不能在 noVNC 画面里启动**有头**浏览器
  3. 能不能访问 mail.qq.com（HTTP 200 且标题正确）
  4. 登录页有没有渲染出二维码
     （必须先点开“QQ邮箱登录”标签，默认的“QQ登录”标签里没有二维码）

全部通过 → 可以放心去扫码。
任何一项失败 → 按提示处理，不要开始扫码（免得白等10分钟）。
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, "/workspace/L07_L08_visual")

FAILS = []
NOTES = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail else ""))
    if not ok:
        FAILS.append(name)
    return ok


async def switch_to_mail_tab(page):
    """切到“QQ邮箱登录”标签。

    QQ 邮箱登录页默认选中“QQ登录”（账号密码登录），
    那个标签里**没有二维码**，必须切到“QQ邮箱登录”才会渲染扫码框。
    """
    for label in ["QQ邮箱登录", "邮箱登录", "QQ邮箱"]:
        try:
            loc = page.get_by_text(label, exact=True).filter(visible=True)
            if await loc.count():
                await loc.first.click(timeout=8000)
                print(f"  已切换到“{label}”标签")
                return True
        except Exception:
            pass
    return False


async def find_qr(page):
    """找登录页上的二维码。

    实测：二维码是主 frame 里的 <img class="cmp-app-qrcode-img">，
    在 iframe 里找不到（老版本才是 iframe）。
    """
    for sel in ["img.cmp-app-qrcode-img", ".cmp-app-qrcode img", ".cmp-app-qrcode"]:
        loc = page.locator(sel).filter(visible=True)
        if await loc.count():
            src = await loc.first.get_attribute("src") or ""
            return True, f"{sel}（src={src[:60]}）"

    # 老版本：二维码在 iframe 里
    for frame in page.frames:
        if "ptlogin2" in frame.url or "graph.qq.com" in frame.url:
            try:
                imgs = await frame.evaluate(
                    "() => Array.from(document.querySelectorAll('img'))"
                    ".map(i => i.src || '')")
                if any("ptqrshow" in s for s in imgs):
                    return True, f"iframe {frame.url.split('/')[2]}"
            except Exception:
                pass

    # 兜底：尺寸像二维码的方块
    hit = await page.evaluate("""() => {
        for (const el of document.querySelectorAll('*')) {
            const r = el.getBoundingClientRect();
            if (r.width > 100 && r.width < 320 && r.height > 100 && r.height < 320
                && el.tagName !== 'BODY') {
                const c = (el.className || '').toString();
                if (/qr/i.test(c) || el.tagName === 'IMG' || el.tagName === 'CANVAS')
                    return {tag: el.tagName, cls: c.slice(0, 40)};
            }
        }
        return null;
    }""")
    if hit:
        return True, f"疑似二维码元素 {hit}"
    return False, "没找到"


async def main():
    # ---- 1. 显示服务 ----
    print("[1/4] 可视化显示服务")
    try:
        import course_visual
        info = course_visual.prepare()
        import os
        display = os.environ.get("DISPLAY", "")
        xauth = os.environ.get("XAUTHORITY", "")
        check("course_visual.prepare()", bool(info.get("display_ready")),
              f"DISPLAY={display}")
        check("Xauthority 文件存在", Path(xauth).is_file() if xauth else False,
              xauth or "未设置")
        if not xauth:
            NOTES.append("显示认证缺失 → 双击 start-course-visual.bat")
    except Exception as exc:
        check("course_visual.prepare()", False,
              f"{type(exc).__name__}: {exc}")
        NOTES.append("可视化未启用 → 双击 start-course-visual.bat")
        print("\n可视化没起来，后面的检查没意义，先处理这个问题。")
        return

    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        # ---- 2. 有头浏览器 ----
        print("\n[2/4] 有头浏览器启动")
        try:
            browser = await p.chromium.launch(
                headless=False, args=["--disable-dev-shm-usage"])
            check("chromium 有头启动", True, "OK")
        except Exception as exc:
            check("chromium 有头启动", False,
                  f"{type(exc).__name__}: {str(exc)[:160]}")
            NOTES.append("浏览器起不来 → 确认 start-course-visual.bat 正在运行")
            return

        ctx = await browser.new_context(viewport={"width": 1000, "height": 700})
        page = await ctx.new_page()
        page.set_default_timeout(45000)

        # ---- 3. 访问 QQ 邮箱 ----
        print("\n[3/4] 访问 mail.qq.com")
        try:
            resp = await page.goto("https://mail.qq.com/",
                                   wait_until="domcontentloaded")
            status = resp.status if resp else 0
            title = await page.title()
            check("HTTP 状态", status == 200, f"status={status}")
            check("页面标题是登录QQ邮箱", "QQ邮箱" in title or "QQ" in title,
                  title)
        except Exception as exc:
            check("访问 mail.qq.com", False,
                  f"{type(exc).__name__}: {str(exc)[:160]}")
            NOTES.append("连不上 QQ 邮箱 → 检查容器网络/DNS")
            await browser.close()
            return

        # ---- 4. 二维码 ----
        print("\n[4/4] 登录页二维码")
        switched = await switch_to_mail_tab(page)
        if not switched:
            print("  （没找到“QQ邮箱登录”标签，继续按原样检测）")

        # 二维码是异步渲染的，最多等 40 秒
        qr_found, qr_detail = False, ""
        for _ in range(16):
            await page.wait_for_timeout(2500)
            qr_found, qr_detail = await find_qr(page)
            if qr_found:
                break
        check("登录页二维码可见", qr_found, qr_detail or
              "没找到 → 刷新 noVNC 画面看是否停在登录页")
        if not qr_found:
            NOTES.append("二维码没渲染出来 → 刷新页面或稍等几秒再试")

        shot = Path("/tmp/preflight/login_page.png")
        shot.parent.mkdir(exist_ok=True)
        await page.screenshot(path=str(shot))
        print(f"  登录页截图已保存: {shot}")

        await browser.close()

    print("\n" + "=" * 60)
    if FAILS:
        print("自检未通过，请先处理上面的问题：")
        for n in NOTES:
            print("  -", n)
        print("=" * 60)
        sys.exit(1)
    print("自检全部通过 ✅  现在可以去 noVNC 画面扫码登录了。")
    print("=" * 60)


asyncio.run(main())
