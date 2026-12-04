#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实验三 QQ邮箱采集 —— 一键运行脚本（Playwright 版）。

在课程容器内运行：
    cd /workspace/lab03
    python run_lab03.py

这个脚本把 Notebook 的四个阶段串成一条流水线，直接满足老师的检查要求：
    1. 自动打开浏览器（有头，出现在 noVNC 画面里）
    2. 人工扫码登录（程序等待会话建立，最长10分钟）
    3. 自动爬取邮件列表
    4. 自动爬取若干封邮件正文

★ 采集内核说明（2026-12 重写）
--------------------------
QQ 邮箱在 2026 年改版成了「微信版」（wx.mail.qq.com），是 React 单页应用。
旧版的 DOM 类名（.mail-list-page-item / [data-mailid] / .cmp-account-nick …）
其实**依然有效**，但走 JSON 接口更稳 —— 不受前端改版影响，也不用滚虚拟列表。

本脚本直接调用这些接口拿结构化数据，不再依赖任何 CSS 类名。
★ 这些接口全是 **POST + form-urlencoded**，参数必须和前端完全一致
  （下面是实测抓前端真实请求得到的，2026-12）：

    POST /list/folderlist          参数: sid, language
    POST /list/maillist            参数: sid, language, dir, dirid, func=1,
                                        sort_type=1, sort_direction=1,
                                        page_now, page_size,
                                        enable_topmail=true
    POST /read/readmail            参数: sid, language, mailid, func=1

响应结构（实测）：
    head.ret == 0        表示成功
    body.list            邮件数组
    mail.emailid         邮件ID
    mail.subject         主题
    mail.senders.item[0].email / .nick   发件人邮箱 / 昵称
    mail.totime          时间

接口在**浏览器上下文里**发起（page.evaluate + fetch），
这样自动带上登录 Cookie，不需要手动导出 cookie。

DOM 抓取保留为**降级兜底**：万一接口被改，也能靠通用探测继续跑。

结果输出：
    private_data/mail_pages.csv      列表数据（原始，含隐私，仅本地）
    private_data/mail_details.csv    正文数据（原始，仅本地）
    data/*_public.csv                脱敏副本（可提交）

常用参数：
    python run_lab03.py --max-mails 10     # 采几封（默认10）
    python run_lab03.py --batches 3        # 滚几批（默认3）
    python run_lab03.py --details 3        # 采几封正文（默认3，0表示不采正文）
    python run_lab03.py --engine auto      # 采集引擎：auto/api/dom（默认auto）
"""

import argparse
import asyncio
import csv
import json
import os
import re
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------- 路径与目录
HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private_data"
PUBLIC = HERE / "data"
PRIVATE.mkdir(exist_ok=True)
PUBLIC.mkdir(exist_ok=True)

# course_visual 属于已安装的可视化环境，不需要另外发文件。
sys.path.insert(0, "/workspace/L07_L08_visual")


# ---------------------------------------------------------------- 选择器
#
# ⚠️ 重要：QQ 邮箱的界面语言可以在账号设置里切换（中文 / English），
# 切换后**文字全部变了**（收件箱 → Inbox、已发送 → Sent …），
# 但**类名不变**（都是 xmail 框架的一套 class）。
# 所以：
#   · 定位元素一律用 **class**，不要用中文文字 —— 文字会随语言变；
#   · 判断"是否登录成功"要**同时认中文和英文**（见 INBOX_TEXTS）；
#   · 登录判据的首选不是文字，而是"URL 变成 /home/ 且出现邮件行"。
#
ROW_CSS = ".mail-list-page-item"          # 一条邮件（带 data-mailid）
SENDER_CSS = ".cmp-account-nick"          # 行内发件人昵称
AD_CSS = ".gg-unread-count"               # 广告聚合入口标记，不是单封邮件
SUBJECT_CSS = ".mail-subject"             # 行内主题
TIME_CSS = ".mail-time"                   # 行内时间
HOVER_CSS = ".cmp-account-nick"           # 行内发件人悬停区域
EMAIL_CSS = ".cmp-account-email"          # 悬停后浮出的账号卡片里的邮箱
SCROLL_CSS = ".mail-list-page .ui-float-scroll-body-scrolling"
BODY_CSS = ".mail-detail-content"         # 详情页正文容器

# 收件箱入口的文字：中文界面和英文界面各一套
INBOX_TEXTS = ["收件箱", "Inbox"]
BACK_TEXTS = ["返回", "Back"]

# 左侧文件夹列表的候选容器
INBOX_CONTAINERS = [
    ".sidebar-menus",     # 左侧文件夹列表（当前版本）
    ".sidebar-menu",
    ".sidebar",
    "body",               # 兜底：全页面找文字
]

BACK_SELECTORS = [
    ".xmail-ui-toolbar-back",
    ".mail-detail-back",
    ".toolbar-back",
    ".mail-list-page-toolbar .back",
]


# ---------------------------------------------------------------- API 采集
#
# ★ 2026-12 新版 QQ邮箱（wx.mail.qq.com）走的是 JSON 接口。
#   旧类名其实依然有效，但接口更稳 —— 不受前端改版影响，也不用滚虚拟列表。
#
# 下面这组接口和字段是**实测抓前端真实请求**得到的（2026-12）：
#   POST /list/folderlist        → 校验会话、拿文件夹
#        参数: sid, language
#   POST /list/maillist          → 拿邮件列表
#        参数: sid, language, dir, dirid, func=1, sort_type=1,
#              sort_direction=1, page_now, page_size, enable_topmail=true
#   POST /read/readmail          → 拿单封正文
#        参数: sid, language, mailid, func=1
#
# ★★ 必须是 POST，参数必须和前端完全一致 ——
#    用 GET 会返回 ret:-5002 eXMErrInvalidParam；
#    maillist 少一个 enable_topmail=true 也会报同样的错。
#
# 响应结构：
#   head.ret == 0               成功（否则看 head.msg / head.stack）
#   body.list.sys_list[]        文件夹（ID 字段叫 dirid，不是 id）
#   body.list                   邮件数组
#   body.list[i].emailid        邮件ID
#   body.list[i].subject        主题
#   body.list[i].senders.item[0].email / .nick   发件人邮箱 / 昵称
#   body.list[i].totime         时间
#
# 所有请求都在**页面上下文**里用 fetch 发出（page.evaluate），
# 这样浏览器会自动带上登录 Cookie —— 不需要手动导出 cookie 文件。

API_BASE = ""          # 空 = 用当前页面同源（wx.mail.qq.com）
API_FOLDERLIST = "/list/folderlist"
API_MAILLIST = "/list/maillist"
API_READMAIL = "/read/readmail"


def _api_js_post(path_expr: str, params_expr: str) -> str:
    """生成在页面里执行的 **POST** fetch 语句。

    ★ 新版 QQ邮箱（wx.mail.qq.com）的接口全是 POST + form-urlencoded，
      不是 GET —— 这是实测抓前端请求发现的：
        POST /list/maillist
        sid=…&r=…&language=zh&dir=1&dirid=1&func=1
        &sort_type=1&sort_direction=1&page_now=0&page_size=50
        &enable_topmail=true

    少一个参数（尤其 enable_topmail）就返回
    ret:-5002 eXMErrInvalidParam。
    """
    return f"""
        (async () => {{
            const rnd = () => Math.random().toString().slice(2) + Date.now();
            const path = {path_expr};
            const params = Object.assign({{}}, {params_expr});
            params.r = rnd();
            const body = new URLSearchParams(params).toString();
            const resp = await fetch(path, {{
                method: 'POST',
                credentials: 'include',
                headers: {{'Content-Type': 'application/x-www-form-urlencoded'}},
                body: body,
            }});
            const text = await resp.text();
            try {{ return {{ok: true, status: resp.status, data: JSON.parse(text)}}; }}
            catch (e) {{
                return {{ok: false, status: resp.status,
                         err: 'JSON parse failed: ' + text.slice(0, 200)}};
            }}
        }})()
    """


async def api_post(page, path_expr: str, params_expr: str):
    """在页面上下文里发一个 POST，返回 {'ok':bool, 'data':...}。"""
    try:
        return await page.evaluate(_api_js_post(path_expr, params_expr))
    except Exception as exc:
        return {"ok": False, "err": f"{type(exc).__name__}: {exc}"}


async def get_session_info(page):
    """从当前 URL 取 sid。

    ★ 新版 URL 形如：
        https://wx.mail.qq.com/home/index?sid=zRhOcIxvUWYuFmlOAMFPTgAA#/list/1
      注意 `#` 后面是前端路由（#/list/1），**不属于 sid** ——
      带上 `#` 会让接口返回 ret:-5002。
    """
    url = page.url
    sid = ""
    if "sid=" in url:
        tail = url.split("sid=", 1)[1]
        sid = ""
        for ch in tail:
            if ch.isalnum() or ch in "-_":
                sid += ch
            else:
                break   # 遇到 & / # / ? 就停
    return sid


async def api_folder_list(page, sid):
    """校验会话 + 拿文件夹列表。返回 (ok, folders)。

    ★ 真实响应结构（实测）：
        body.list.sys_list[]      系统文件夹（Inbox/Star/Send/Draft/Trash/Spam）
        body.list.personal_list[]  个人文件夹
        body.list.tag_list[]       标签
        body.list.features_list[]  功能文件夹
      每个文件夹对象的 ID 字段叫 **dirid**（不是 id）。
    """
    if not sid:
        return False, []
    res = await api_post(
        page, f"'{API_FOLDERLIST}'",
        f"{{sid: {sid!r}, language: 'zh'}}")
    if not res.get("ok") or not isinstance(res.get("data"), dict):
        return False, []
    data = res["data"]
    if data.get("head", {}).get("ret") != 0:
        return False, []
    body = data.get("body") or {}
    folders = []
    lst = body.get("list")
    if isinstance(lst, dict):
        for key in ("sys_list", "personal_list", "tag_list",
                    "features_list"):
            v = lst.get(key)
            if isinstance(v, list):
                folders.extend(v)
    elif isinstance(lst, list):
        folders = lst
    else:
        for key in ("folderList", "folderlist", "folders"):
            v = body.get(key)
            if isinstance(v, list) and v:
                folders = v
                break
    folders = [f for f in folders if isinstance(f, dict)]
    return True, folders


def _pick_folder(folders, want_name=None):
    """从文件夹列表里挑出收件箱。

    ★ 实测新版文件夹名字是**英文**（Inbox / Star / Send / Draft / Trash / Spam），
      哪怕界面语言是中文 —— 所以按名字匹配必须认英文。

    优先按名字匹配（收件箱/Inbox），
    匹配不到就取第一个 dirid==1 的（QQ邮箱约定：1 = 收件箱）。
    """
    if not folders:
        return None
    for f in folders:
        name = str(f.get("name") or f.get("folderName") or "").strip()
        if want_name and want_name.lower() == name.lower():
            return f
    for f in folders:
        name = str(f.get("name") or f.get("folderName") or "").strip()
        if "收件箱" in name or name.lower() == "inbox":
            return f
    for f in folders:
        if str(_folder_id(f)) == "1":
            return f
    return folders[0]


def _folder_id(f):
    """从文件夹对象里取 ID —— 兼容多种字段名。

    ★ 真实版是 **dirid**（实测：{"dirid":1,"name":"Inbox",...}）。
    """
    if not isinstance(f, dict):
        return ""
    for key in ("dirid", "id", "folderId", "folderid", "fid", "folder_id"):
        if f.get(key) not in (None, ""):
            return f[key]
    return ""


def _normalize_mail(raw):
    """把一条 API 邮件记录规范化成我们自己的字段。

    ★ 真实字段（实测 body.list[i]）：
        emailid / dirid / senders.item[0].email / .nick
        subject / maildigest / totime / fromtime / unread / ad
      下面的多路兼容是防不同版本字段名有出入。
    """
    def pick(*names):
        for n in names:
            v = raw.get(n)
            if v not in (None, "", []):
                return v
        return ""

    mail_id = str(pick("emailid", "mailid", "mailId", "id", "emailId"))
    subject = str(pick("subject", "title", "mail_subject"))

    senders = raw.get("senders")
    items = []
    if isinstance(senders, dict):
        # 常见形态：{"item": [ {...}, {...} ]}
        it = senders.get("item")
        if isinstance(it, list):
            items = it
        elif isinstance(it, dict):
            items = [it]
        else:
            # 也可能直接把字段摊在 senders 里：{"email":..., "nick":...}
            items = [senders]
    elif isinstance(senders, list):
        # 变体：senders 本身就是数组
        items = senders
    first = items[0] if items and isinstance(items[0], dict) else {}

    email = str(first.get("email") or pick("senderEmail", "from", "fromEmail"))
    nick = str(first.get("nick") or first.get("name")
               or pick("senderName", "sender", "fromNick"))

    totime = raw.get("totime") or raw.get("ctime") or raw.get("date") or ""
    totime = _format_time(totime)

    return {
        "邮件ID": mail_id,
        "发件人": nick or email,
        "邮箱": email,
        "主题": subject,
        "时间": totime,
        "_raw": raw,
    }


def _format_time(value):
    """把接口返回的时间转成可读字符串。

    ★ 实测 totime 是 **Unix 时间戳**（整数秒），
      例如 1795963665 → 2026-11-30 08:07:45。
      不是字符串日期，直接存进 CSV 老师会看不懂。
    """
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)):
        try:
            return time.strftime("%Y-%m-%d %H:%M:%S",
                                 time.localtime(int(value)))
        except Exception:
            return str(int(value))
    s = str(value).strip()
    # 纯数字字符串也当时间戳处理
    if s.isdigit() and len(s) >= 9:
        try:
            return time.strftime("%Y-%m-%d %H:%M:%S",
                                 time.localtime(int(s)))
        except Exception:
            return s
    return s


async def api_fetch_list(page, sid, folder_id, page_now=0, page_size=50):
    """调用 /list/maillist 取一页邮件。返回 (ok, records, head_msg)。

    ★ 必须 POST，且参数要跟前端完全一致（实测前端请求体）：
        sid, language, dir, dirid, func, sort_type, sort_direction,
        page_now, page_size, enable_topmail
      少 enable_topmail 会 ret:-5002。
    """
    params = {
        "sid": sid,
        "language": "zh",
        "dir": str(folder_id),
        "dirid": str(folder_id),
        "func": "1",
        "sort_type": "1",
        "sort_direction": "1",
        "page_now": str(page_now),
        "page_size": str(page_size),
        "enable_topmail": "true",
    }
    res = await api_post(page, f"'{API_MAILLIST}'", repr(params))
    if not res.get("ok"):
        return False, [], res.get("err", "请求失败")
    data = res.get("data")
    if not isinstance(data, dict):
        return False, [], "响应不是 JSON 对象"
    head = data.get("head") or {}
    if head.get("ret") != 0:
        return False, [], (f"ret={head.get('ret')} "
                           f"{head.get('msg', '')} "
                           f"{head.get('stack', '')}").strip()
    body = data.get("body") or {}
    raw_list = body.get("list") or body.get("mailList") or []
    records = [_normalize_mail(m) for m in raw_list if isinstance(m, dict)]
    records = [r for r in records if r["邮件ID"]]
    return True, records, ""



async def api_fetch_detail(page, sid, mail_id):
    """调用 /read/readmail 取一封邮件的正文。返回 (ok, body_text, attach_names)。

    ★ 真实请求（实测前端发的）：
        POST /read/readmail
        sid=…&language=zh&mailid=…&func=1

    ★ 真实响应结构（实测）：
        body.item.info.maildigest   正文**纯文本**（不是 HTML！）
        body.item.from.nick/.email  发件人
        body.item.info.totime       时间
        body.item.info.attach       附件信息

    注意：广告聚合邮件（emailid 以 "CAD000_" 开头）读不了，
    返回 ret:-73002 readmail error —— 跳过即可。
    """
    params = {"sid": sid, "language": "zh",
              "mailid": str(mail_id), "func": "1"}
    res = await api_post(page, f"'{API_READMAIL}'", repr(params))
    if not res.get("ok"):
        return False, "", []
    data = res.get("data")
    if not isinstance(data, dict):
        return False, "", []
    head = data.get("head") or {}
    if head.get("ret") != 0:
        return False, "", []

    body = data.get("body") or {}
    item = body.get("item")
    if not isinstance(item, dict):
        item = body
    info = item.get("info") if isinstance(item.get("info"), dict) else {}

    # 正文：实测在 item.info.maildigest（纯文本）。
    # 兜底再试几个常见位置（有的版本给 html）。
    text = ""
    for holder, key in ((info, "maildigest"), (info, "html"),
                        (item, "maildigest"), (item, "html"),
                        (item, "content"), (item, "body"),
                        (body, "maildigest"), (body, "html"),
                        (body, "content"), (body, "text")):
        v = holder.get(key)
        if isinstance(v, str) and v.strip():
            text = v
            break
        if isinstance(v, dict):
            for k2 in ("text", "content", "html"):
                v2 = v.get(k2)
                if isinstance(v2, str) and v2.strip():
                    text = v2
                    break
            if text:
                break
    if not text:
        items = body.get("list") or []
        if isinstance(items, dict):
            items = [items]
        if isinstance(items, list) and items and isinstance(items[0], dict):
            first = items[0]
            inf = first.get("info") if isinstance(first.get("info"), dict) else {}
            for holder, key in ((inf, "maildigest"), (inf, "html"),
                                (first, "maildigest"), (first, "html")):
                v = holder.get(key)
                if isinstance(v, str) and v.strip():
                    text = v
                    break

    # 正文可能是 HTML，转成纯文本；已经是纯文本时 html_to_text 也不会破坏它
    plain = html_to_text(text)

    # 附件名：实测在 item.info.attach 里，字段叫 filename / filesize
    attaches = []
    for holder in (info, item, body):
        raw_list = (holder.get("attach") or holder.get("normal_attach")
                    or holder.get("attachList") or [])
        if isinstance(raw_list, list):
            for a in raw_list:
                if isinstance(a, dict):
                    nm = (a.get("filename") or a.get("fileName")
                          or a.get("name") or "")
                    if nm:
                        attaches.append(str(nm))
        if attaches:
            break
    return True, plain, attaches



def html_to_text(html: str) -> str:
    """把正文 HTML 转成可读纯文本。

    不引入额外依赖（容器里不一定有 bs4），用正则做保守清洗：
    块级标签转换行、去掉 script/style、还原实体、压缩空行。
    """
    if not html:
        return ""
    s = html
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</(p|div|tr|li|h[1-6]|table)>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "- ", s)
    s = re.sub(r"(?s)<[^>]+>", "", s)
    s = (s.replace("&nbsp;", " ").replace("&amp;", "&")
          .replace("&lt;", "<").replace("&gt;", ">")
          .replace("&quot;", '"').replace("&#39;", "'"))
    lines = [ln.strip() for ln in s.splitlines()]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)



def say(msg):
    """带时间戳打印，容器里看输出更清楚。"""
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# 邮箱卡片类名是否已探测过（探测一次就够了，避免每封邮件都扫一遍 DOM）
_EMAIL_DETECTED = False


async def auto_detect_selectors(page):
    """预设选择器失效时，自动探测真实类名并修正全局变量。

    探测依据（都不依赖界面语言）：
    · 带 data-mailid 的元素 → ROW_CSS
    · 行内看起来像时间（含数字和分隔符）→ TIME_CSS
    · 行内文本最长且不是时间/发件人的 → SUBJECT_CSS
    · 可 hover 的昵称类名 → SENDER_CSS / HOVER_CSS
    · scrollHeight > clientHeight 的容器 → SCROLL_CSS

    返回 True 表示修正成功。
    """
    global ROW_CSS, SENDER_CSS, SUBJECT_CSS, TIME_CSS, HOVER_CSS
    global SCROLL_CSS, BODY_CSS, AD_CSS

    found = await page.evaluate("""() => {
        // 1. 邮件行
        const rows = Array.from(document.querySelectorAll('[data-mailid]'));
        if (!rows.length) return null;
        const rowClasses = [...new Set(rows.map(
            e => (e.className || '').toString().trim()))]
            .filter(c => c && c.indexOf(' ') < 0);
        if (!rowClasses.length) return null;
        const rowSel = '.' + rowClasses[0];

        // 2. 首行内部结构
        const first = document.querySelector('[data-mailid]');
        const leaves = Array.from(first.querySelectorAll('*')).filter(n => {
            const r = n.getBoundingClientRect();
            const t = (n.innerText || '').trim();
            return r.width > 0 && r.height > 0 && t && t.length < 80;
        });
        // 判断"看起来像时间"：含数字且含分隔符(- / : 年 月)或冒号
        const looksLikeTime = t => {
            if (!t || t.length > 20) return false;
            if (t.indexOf(':') >= 0 && t.indexOf(' ') < 0) return true;
            let digits = 0;
            for (const ch of t) if (ch >= '0' && ch <= '9') digits++;
            if (digits < 3) return false;
            return t.indexOf('-') >= 0 || t.indexOf('/') >= 0
                    || t.indexOf('年') >= 0;
        };
        // 取第一个不含空格的 class
        const firstCls = el => {
            for (const c of (el.classList || [])) {
                if (c && c.indexOf(' ') < 0) return c;
            }
            return null;
        };
        const timeLike = leaves.find(n => looksLikeTime((n.innerText || '').trim()));
        const timeCls = timeLike ? firstCls(timeLike) : null;

        // 主题 = 排除时间后文本最长的那个叶子
        const others = leaves.filter(n => n !== timeLike);
        const subjLike = others.sort((a, b) =>
            (b.innerText || '').length - (a.innerText || '').length)[0];
        const subjCls = subjLike ? firstCls(subjLike) : null;

        // 发件人 = 类名带 nick/account/sender 的
        const nickLike = leaves.find(n => {
            const c = (n.className || '').toString();
            return /nick|account|sender|from/i.test(c);
        });
        const nickCls = nickLike ? firstCls(nickLike) : null;

        // 滚动容器：**沿邮件行的祖先链往上找**。
        // 比"全页面找 scrollHeight 大的 div"准得多 ——
        // 后者会命中整个页面容器，而不是真正装列表的那个。
        let scrollSel = null;
        let el = first.parentElement;
        let depth = 0;
        while (el && depth < 12) {
            if (el.scrollHeight > el.clientHeight + 20 && el.clientHeight > 80) {
                const c = (el.className || '').toString().trim();
                if (c) { scrollSel = '.' + c.split(' ')[0]; break; }
            }
            el = el.parentElement;
            depth++;
        }
        // 祖先链上没找到，就退回全页面扫
        if (!scrollSel) {
            for (const e2 of document.querySelectorAll('div,ul,section')) {
                if (e2.scrollHeight > e2.clientHeight + 40
                        && e2.clientHeight > 100) {
                    const c = (e2.className || '').toString().trim();
                    if (c) { scrollSel = '.' + c.split(' ')[0]; break; }
                }
            }
        }

        return {rowSel, timeCls, subjCls, nickCls, scrollSel,
                rowText: (first.innerText || '').slice(0, 120)};
    }""")

    if not found or not found.get("rowSel"):
        return False

    changed = []
    if found["rowSel"] != ROW_CSS:
        ROW_CSS = found["rowSel"]
        changed.append(f"ROW_CSS={ROW_CSS}")
    if found.get("timeCls") and found["timeCls"] != TIME_CSS:
        TIME_CSS = "." + found["timeCls"]
        changed.append(f"TIME_CSS={TIME_CSS}")
    if found.get("subjCls") and found["subjCls"] != SUBJECT_CSS:
        SUBJECT_CSS = "." + found["subjCls"]
        changed.append(f"SUBJECT_CSS={SUBJECT_CSS}")
    if found.get("nickCls") and found["nickCls"] != SENDER_CSS:
        SENDER_CSS = "." + found["nickCls"]
        HOVER_CSS = SENDER_CSS
        changed.append(f"SENDER_CSS={SENDER_CSS}")
    if found.get("scrollSel") and found["scrollSel"] != SCROLL_CSS:
        SCROLL_CSS = found["scrollSel"]
        changed.append(f"SCROLL_CSS={SCROLL_CSS}")

    if changed:
        say("  已自动修正选择器：")
        for c in changed:
            say(f"    {c}")
    else:
        say("  预设选择器本来就可用")
    return True


async def report_selectors_async(page):
    """登录后自动体检：报告各选择器命中情况，并给出可用替代值。

    QQ 邮箱的界面语言可以在账号设置里切换（中文/English），
    也可能改版。预设的选择器不一定适用 —— 这里自动探测并打印，
    让使用者一眼看出哪里对不上。
    """
    say("-" * 62)
    say("选择器体检：")
    data = await page.evaluate("""() => {
        // A. 各候选选择器命中数
        const cands = {
            '邮件行(带data-mailid)': ['.mail-list-page-item', '[data-mailid]',
                                     'li[data-mailid]'],
            '发件人': ['.cmp-account-nick', '.mail-sender'],
            '主题': ['.mail-subject', '.mail-subject-text'],
            '时间': ['.mail-time', '.time-text'],
            '邮箱卡片': ['.cmp-account-email'],
            '滚动容器': ['.mail-list-page .ui-float-scroll-body-scrolling',
                         '.ui-float-scroll-body-scrolling'],
            '详情正文': ['.mail-detail-content'],
        };
        const hits = {};
        for (const [k, list] of Object.entries(cands)) {
            hits[k] = list.map(sel => {
                try { return sel + '=' + document.querySelectorAll(sel).length; }
                catch (e) { return sel + '=err'; }
            }).join('  ');
        }

        // B. 真正带 data-mailid 的元素类名
        const rowClasses = [...new Set(Array.from(
            document.querySelectorAll('[data-mailid]'))
            .map(e => (e.className || '').toString()))].slice(0, 5);

        // C. 首行内部 class 清单
        const first = document.querySelector('[data-mailid]');
        const inner = first ? [...new Set(Array.from(first.querySelectorAll('*'))
            .map(n => n.classList && n.classList.length
                      ? [...n.classList].join('.') : ''))].filter(Boolean) : [];

        // D. 语言线索
        const sidebar = document.querySelector('.sidebar-menus');
        const sidebarItems = sidebar
            ? Array.from(sidebar.querySelectorAll('*'))
                   .map(e => (e.innerText || '').trim())
                   .filter(t => t && t.length < 24).slice(0, 12) : [];
        return {
            hits, rowClasses, inner,
            url: location.href.slice(0, 70),
            lang: document.documentElement.lang,
            sidebarItems,
            rowCount: document.querySelectorAll('[data-mailid]').length,
        };
    }""")

    for key, val in data["hits"].items():
        flag = "OK " if any(p.split("=")[-1].isdigit()
                            and int(p.split("=")[-1]) > 0 for p in val.split("  ")) else "-- "
        say(f"  {flag}{key:22s} {val}")

    say(f"  邮件行数量 = {data['rowCount']}   当前URL = {data['url']}")
    if data["rowClasses"]:
        say(f"  带data-mailid元素的class = {data['rowClasses']}")
        say(f"  → 如果与预设不同，把 ROW_CSS 改成对应的类名")
    if data["inner"]:
        say(f"  首行内部class = {data['inner'][:12]}")
    if data["sidebarItems"]:
        say(f"  左侧菜单文字 = {data['sidebarItems']}")
        if not any(t in ("收件箱",) for t in data["sidebarItems"]):
            say(f"  → 界面语言不是中文（{data['lang']}），"
                "登录判据已按中英文双语言处理")
    say("-" * 62)


# ---------------------------------------------------------------- 页面辅助
async def wait_scroll_settled(page, box=None, timeout=15000, interval=250):
    """等待列表滚动真正停下来。

    指导书用 wait_for(state="hidden") 等滚动结束，但滚动容器本身始终可见，
    等 hidden 永远等不到（实测 15 秒超时）。改成采样 scrollTop：
    连续两次采样值相同即认为滚动已停止。
    """
    box = box or page.locator(SCROLL_CSS)
    deadline = time.monotonic() + timeout / 1000
    last = None
    while time.monotonic() < deadline:
        top = await box.evaluate("el => el.scrollTop")
        if top == last:
            return top
        last = top
        await asyncio.sleep(interval / 1000)
    return last


async def wait_card(page, email_css=None, state="visible", timeout=15000):
    """等待邮箱卡片出现/消失，只等可见的那个。

    如果 EMAIL_CSS 没命中（改版换了类名），会尝试自动探测一次。
    """
    sel = email_css or EMAIL_CSS
    try:
        return await page.locator(f"{sel}:visible").first.wait_for(
            state=state, timeout=timeout)
    except Exception:
        if email_css is not None:
            raise
        # 预设类名可能失效了 —— 探测一下卡片里有没有邮箱地址
        found = await detect_email_card(page)
        if found:
            return await page.locator(
                f"{found}:visible").first.wait_for(state=state, timeout=timeout)
        raise


async def grab_visible_email(page, timeout_ms=4000):
    """扫全页找**可见的、含 @ 的**文本。

    这是最不依赖类名的取邮箱方式 —— QQ邮箱改过好几版，
    账号卡片的类名从 `.cmp-account-email` 变成过 `.xmail-cmp-account-text` 等，
    但"页面上出现一个可见的邮箱地址"这件事本身是稳定的。
    优先取**最短**的那个（含 @ 的元素里最精确的通常是那个纯邮箱文本节点）。
    """
    deadline = time.monotonic() + timeout_ms / 1000
    best = ""
    while time.monotonic() < deadline:
        best = await page.evaluate("""() => {
            let hit = '';
            for (const el of document.querySelectorAll('*')) {
                const r = el.getBoundingClientRect();
                if (r.width < 1 || r.height < 1) continue;
                // 只要叶子节点，避免拿到包含整段文字的大容器
                if (el.children.length > 0) continue;
                const t = (el.innerText || el.textContent || '').trim();
                if (!t || t.length > 120) continue;
                if (t.indexOf('@') < 0) continue;
                if (t.indexOf(' ') >= 0) continue;
                if (!hit || t.length < hit.length) hit = t;
            }
            return hit;
        }""")
        if best:
            return best
        await asyncio.sleep(0.25)
    return ""


async def detect_email_card(page):
    """探测账号卡片（挂件）里装邮箱地址的那个节点的类名。

    判据（按优先级）：
    · 文本或属性里**含 @** 的元素 —— 这是邮箱地址节点本身，最准；
    · 类名带 email/account/card 的元素 —— 次选。

    注意两点：
    ① **不要求元素可见** —— 卡片未悬停时是隐藏的，但类名照样在 DOM 里；
    ② **不排除"在邮件行内部"的元素** —— 新版 xmail 的账号卡片
       （`.xmail-cmp-account-text`）就挂在行内，不是 body 下的浮层。
       老版本 `.cmp-account-email` 才是浮层。两版都要支持。
    """
    global EMAIL_CSS
    info = await page.evaluate("""() => {
        const out = [];
        document.querySelectorAll('*').forEach(el => {
            const c = (el.className || '').toString();
            if (!c || c.indexOf(' ') >= 0) return;
            if (!/email|account|card|addr/i.test(c.toLowerCase())) return;
            // 排除发件人昵称节点
            if (/nick|sender|from/i.test(c)) return;
            const t = (el.innerText || '').trim();
            const attrs = Array.from(el.attributes || [])
                .map(a => a.name + '=' + a.value).join(' ');
            out.push({cls: c, text: t.slice(0, 80),
                      attrs: attrs.slice(0, 140),
                      inRow: !!el.closest('[data-mailid]')});
        });
        return out.slice(0, 30);
    }""")
    # 优先：文本或属性里有 @ 的 —— 这就是邮箱地址节点
    for item in info:
        blob = (item.get("text", "") or "") + " " + (item.get("attrs", "") or "")
        if "@" in blob:
            EMAIL_CSS = "." + item["cls"]
            where = "行内" if item.get("inRow") else "浮层"
            say(f"  自动探测到邮箱地址节点类名：{EMAIL_CSS}（{where}）")
            return EMAIL_CSS
    # 次选：类名里带 email 的第一个
    for item in info:
        if "email" in item["cls"].lower():
            EMAIL_CSS = "." + item["cls"]
            say(f"  自动探测到邮箱卡片类名：{EMAIL_CSS}")
            return EMAIL_CSS
    return None


async def detect_body_container(page):
    """进详情后探测正文容器类名。

    判据（不依赖具体类名）：
    · 元素**可见**、宽 > 200、高 > 60；
    · 文本长度 >= 10；
    · **不在左侧菜单/工具栏里**（那些容器文字短、位置偏左）；
    · 文本最长的那个就是正文块。

    另外排除明显的容器类名（detail-mode / detail-view 这种外层壳）。
    """
    global BODY_CSS
    info = await page.evaluate("""() => {
        const out = [];
        document.querySelectorAll('*').forEach(el => {
            const c = (el.className || '').toString();
            if (!c || /\\s/.test(c)) return;
            // 排除外层壳（detail-mode 是 body 的 class，detail-view 是整块视图）
            if (/^(detail-mode|detail-view|detail-viewer|mail-detail-view)$/.test(c))
                return;
            const r = el.getBoundingClientRect();
            if (r.width < 200 || r.height < 60) return;
            // 排除左侧菜单区域
            if (r.left < 260 && r.width < 400) return;
            const t = (el.innerText || '').trim();
            if (t.length < 10) return;
            out.push({cls: c, len: t.length, x: Math.round(r.left),
                      w: Math.round(r.width)});
        });
        out.sort((a, b) => b.len - a.len);
        return out.slice(0, 6);
    }""")
    if info:
        BODY_CSS = "." + info[0]["cls"]
        say(f"  自动探测到详情正文类名：{BODY_CSS}")
        return BODY_CSS
    return None


async def wait_ids_change(page, old_ids, timeout=15000):
    """等待虚拟列表异步重绘后，ID列表发生变化。"""
    await page.wait_for_function("""data => {
        const ids = Array.from(document.querySelectorAll(data.selector),
                               node => node.getAttribute('data-mailid'));
        return ids.length > 0 && JSON.stringify(ids) !== JSON.stringify(data.ids);
    }""", arg={"selector": ROW_CSS, "ids": old_ids}, timeout=timeout)


async def ensure_row_visible(page, mail_id):
    """确保目标邮件行在滚动容器的可视区内。

    滚动幅度取最小值：虚拟列表只渲染可视区附近的行，一次跳太远会把
    还没处理的行直接甩出 DOM。也不用 scroll_into_view_if_needed ——
    它会触发浏览器自己的滚动，在虚拟列表上容易引起整表重绘。
    """
    info = await page.evaluate("""args => {
        const row = document.querySelector(args.rowSel)
                    || document.querySelector('[data-mailid]');
        const box = document.querySelector(args.boxSel);
        if (!row || !box) return null;
        const r = row.getBoundingClientRect();
        const b = box.getBoundingClientRect();
        return {top: r.top, bottom: r.bottom,
                boxTop: b.top, boxBottom: b.bottom,
                clientH: box.clientHeight, scrollTop: box.scrollTop,
                scrollH: box.scrollHeight};
    }""", arg={"rowSel": f'{ROW_CSS}[data-mailid="{mail_id}"]',
               "boxSel": SCROLL_CSS})
    if not info:
        return False
    if info["top"] >= info["boxTop"] and info["bottom"] <= info["boxBottom"]:
        return True
    if info["top"] < info["boxTop"]:
        delta = info["top"] - info["boxTop"]
    else:
        delta = info["bottom"] - info["boxBottom"]
    target = max(0, min(info["scrollTop"] + delta,
                        info["scrollH"] - info["clientH"]))
    await page.locator(SCROLL_CSS).evaluate("(el, v) => { el.scrollTop = v; }",
                                            target)
    await wait_scroll_settled(page)
    return await page.locator(
        f'{ROW_CSS}[data-mailid="{mail_id}"]').count() > 0


async def move_mouse_away(page, row):
    """把鼠标移到时间上，让上一张账号卡片消失。"""
    try:
        await row.locator(TIME_CSS).first.hover(timeout=5000)
    except Exception:
        await page.mouse.move(2, 2)


# ---------------------------------------------------------------- 列表解析
async def get_ids(page):
    """一次读取整批ID，避免列表更新时逐个保存旧元素。

    优先用 ROW_CSS；预设类名失效时回退到 [data-mailid] 属性
    （这个属性是 QQ邮箱的约定，不会随改版变）。
    """
    try:
        await page.locator(ROW_CSS).first.wait_for(timeout=15000)
        ids = await page.locator(ROW_CSS).evaluate_all(
            "rows => rows.map(row => row.getAttribute('data-mailid'))")
    except Exception:
        await page.locator("[data-mailid]").first.wait_for(timeout=15000)
        ids = await page.locator("[data-mailid]").evaluate_all(
            "rows => rows.map(row => row.getAttribute('data-mailid'))")
    if not ids or not all(ids):
        raise ValueError("没有取得有效邮件ID，请检查页面")
    return ids


def get_row(page, mail_id):
    """按ID重新定位行 —— 虚拟列表滚动后旧节点会被回收。"""
    return page.locator(f'{ROW_CSS}[data-mailid="{mail_id}"]')


async def read_list_mail(page, mail_id):
    """解析一封邮件的列表信息（发件人/邮箱/主题/时间）。

    每一步都重新定位元素，不跨步骤复用节点对象。
    """
    global _EMAIL_DETECTED
    for attempt in range(2):
        try:
            if not await ensure_row_visible(page, mail_id):
                await asyncio.sleep(0.3)
                continue

            row = get_row(page, mail_id)
            # 广告聚合入口不是单封邮件，跳过。
            if await row.locator(AD_CSS).count():
                return None

            sender = await row.locator(SENDER_CSS).first.inner_text(timeout=8000)
            subject = await row.locator(SUBJECT_CSS).first.inner_text(timeout=8000)
            time_text = await row.locator(TIME_CSS).first.inner_text(timeout=8000)

            # 悬停取邮箱。
            #
            # 关键：QQ邮箱新版（xmail）的账号卡片类名变了
            # （.cmp-account-email → .xmail-cmp-account-text 等），
            # 死等某个类名会每封超时15秒、整批采不到。
            # 所以这里**不等类名**：悬停后直接扫全页找可见的、
            # 含 @ 的叶子节点 —— 这个判据不随改版变化。
            await move_mouse_away(page, get_row(page, mail_id))
            await asyncio.sleep(0.2)
            await get_row(page, mail_id).locator(HOVER_CSS).first.hover(timeout=8000)
            email = await grab_visible_email(page)
            if not email:
                # 退一步：按类名试一次（老版本可能更快命中）
                try:
                    await wait_card(page, state="visible", timeout=3000)
                    email = await page.locator(
                        f"{EMAIL_CSS}:visible").first.inner_text(timeout=3000)
                except Exception:
                    email = ""
            if not email:
                raise ValueError("悬停后没找到邮箱地址")
            return {"邮件ID": mail_id, "发件人": sender, "邮箱": email,
                    "主题": subject, "时间": time_text}
        except Exception as exc:
            say(f"  跳过 {mail_id[:12]}：第{attempt + 1}次解析失败"
                f"（{type(exc).__name__}）")
            await asyncio.sleep(0.3)
    return None


# ---------------------------------------------------------------- 详情正文
async def back_to_list(page, inbox):
    """从详情页回到邮件列表，并确认列表真的回来了。

    页面上可能同时存在多个"返回"（列表工具栏里那个在详情模式下是隐藏的），
    点错就点不到 —— 所以只点可见的那个。最后统一用"列表行重新可见"
    作为成功判据。

    注意：英文界面里这个按钮叫 "Back"，所以中英文都要试。
    """
    clicked = False
    for text in BACK_TEXTS:
        btn = page.get_by_text(text, exact=True)
        for i in range(await btn.count()):
            if await btn.nth(i).is_visible():
                await btn.nth(i).click(timeout=8000)
                clicked = True
                break
        if clicked:
            break
    if not clicked:
        for sel in BACK_SELECTORS:
            loc = page.locator(f"{sel}:visible")
            if await loc.count():
                await loc.first.click(timeout=8000)
                clicked = True
                break
    if not clicked:
        # 兜底：左侧收件箱入口始终可见，点它一样能回到列表。
        # inbox 可能是 None（英文界面没匹配到文字），此时跳过。
        if inbox is not None:
            await inbox.click(timeout=8000)
    # 判据：列表行重新可见，才算真的回来了。
    try:
        await page.locator(f"{ROW_CSS}:visible").first.wait_for(state="visible")
    except Exception:
        # 预设类名可能失效 —— 用 data-mailid 属性兜底判断
        await page.locator("[data-mailid]:visible").first.wait_for(state="visible")


async def read_detail(page, inbox, mail_id):
    """进入详情读正文，然后回到列表并恢复滚动位置。

    记位置 → 操作 → 还原位置：虚拟列表重绘会把 scrollTop 重置到顶部，
    不还原的话后面未处理的邮件不在 DOM 里，会漏采。
    """
    top = await page.locator(SCROLL_CSS).evaluate("box => box.scrollTop")
    try:
        await ensure_row_visible(page, mail_id)
        await get_row(page, mail_id).locator(SUBJECT_CSS).first.click(timeout=10000)
        body_node = page.locator(f"{BODY_CSS}:visible").first
        try:
            await body_node.wait_for(state="visible", timeout=15000)
        except Exception:
            # 预设正文类名可能失效了 —— 进详情后探测一次
            await page.wait_for_timeout(1000)
            if await detect_body_container(page):
                body_node = page.locator(f"{BODY_CSS}:visible").first
                await body_node.wait_for(state="visible", timeout=15000)
            else:
                raise
        body = (await body_node.inner_text()).strip()
        return {"正文": body, "附件文件": ""}
    finally:
        # 无论正文处理是否成功，都必须回到列表，否则后面所有行都读不到。
        await back_to_list(page, inbox)
        await page.locator(SCROLL_CSS).evaluate(
            "(box, value) => box.scrollTop = value", top)
        await wait_scroll_settled(page)


# ---------------------------------------------------------------- 批次循环
async def parse_batch(page, inbox, mail_ids, seen_ids, detail_budget=None,
                     max_mails=0):
    """解析一批邮件。

    处理每一封都会滚动列表，虚拟列表随之重绘，原来的 mail_ids 列表
    很快就会过期。所以每处理一封就重新读一次ID，只处理当前仍在DOM里的行。

    detail_budget 是列表 [剩余几封要读正文]：
      - 为 None 表示这一轮只读列表字段，不进详情；
      - 传入 [n] 时，读满 n 封正文后自动停止进详情。

    max_mails 是本轮最多采多少封（0 = 不限），采够就停。
    """
    result = []
    pending = list(mail_ids)
    while pending:
        if detail_budget is not None and detail_budget[0] <= 0:
            break
        if max_mails and len(seen_ids) >= max_mails:
            break
        alive = set(await get_ids(page))
        mail_id = next((m for m in pending if m in alive), None)
        if mail_id is None:
            break
        pending.remove(mail_id)
        # 判断这个ID是否已在集合中（去重）
        if mail_id in seen_ids:
            continue
        record = await read_list_mail(page, mail_id)
        if record is None:
            continue
        if detail_budget is not None and detail_budget[0] > 0:
            record.update(await read_detail(page, inbox, mail_id))
            detail_budget[0] -= 1
        result.append(record)
        seen_ids.add(mail_id)
    return result


# ---------------------------------------------------------------- API 编排
async def collect_by_api(page, max_mails=0, details=0, batches=3,
                          page_size=50):
    """用 JSON 接口采集列表 + 正文。

    返回 (list_records, detail_records, detail_map)。
    detail_map: {邮件ID: {"正文": ..., "附件文件": ...}}
    """
    sid = await get_session_info(page)
    if not sid:
        say("  !! URL 里没有 sid 参数，无法调用接口")
        return [], [], {}

    say(f"  会话 sid = {sid[:12]}…（从 URL 提取）")

    ok, folders = await api_folder_list(page, sid)
    if not ok:
        say("  !! /list/folderlist 校验失败，接口可能已变更")
        return [], [], {}

    inbox_folder = _pick_folder(folders, "收件箱")
    if inbox_folder is None:
        say("  !! 文件夹列表里找不到收件箱")
        return [], [], {}
    folder_id = _folder_id(inbox_folder)
    fname = (inbox_folder.get("name")
             or inbox_folder.get("folderName") or "")
    if folder_id in ("", None):
        say(f"  !! 收件箱没有 ID 字段，文件夹对象 = {inbox_folder}")
        return [], [], {}
    say(f"  文件夹校验通过：收件箱 id={folder_id} 名称={fname!r}"
        f"（共 {len(folders)} 个文件夹）")

    # ---- 列表 ----
    records, seen = [], set()
    page_now = 0
    max_pages = max(1, int(batches))
    while len(records) < max_mails if max_mails else True:
        ok, page_records, err = await api_fetch_list(
            page, sid, folder_id, page_now=page_now, page_size=page_size)
        if not ok:
            if page_now == 0:
                say(f"  !! /list/maillist 调用失败：{err}")
                return [], [], {}
            say(f"  列表翻页到第 {page_now + 1} 页时停止：{err}")
            break
        if not page_records:
            say(f"  第{page_now + 1}页没有更多邮件了")
            break
        new = 0
        skipped = 0
        for r in page_records:
            if r["邮件ID"] in seen:
                continue
            # 广告聚合行（emailid 以 CAD000_ 开头）不是一封真实邮件，
            # 正文也读不出来 —— 直接跳过，不占采集名额。
            if r["邮件ID"].startswith("CAD000_"):
                skipped += 1
                continue
            seen.add(r["邮件ID"])
            records.append(r)
            new += 1
            if max_mails and len(records) >= max_mails:
                break
        say(f"  第{page_now + 1}页返回 {len(page_records)} 封，新增 {new} 封，"
            f"累计 {len(records)} 封"
            + (f"（跳过广告聚合 {skipped} 条）" if skipped else ""))
        if max_mails and len(records) >= max_mails:
            break
        if new == 0:
            break
        page_now += 1
        if page_now >= max_pages + 4:      # 安全上限，避免无限翻页
            break

    say(f"列表采集完成：{len(records)} 封，唯一ID {len(seen)} 个，"
        f"重复ID {len(records) - len(seen)} 个")

    # _raw 是接口原始记录，只在调试时有用，不进 CSV
    for r in records:
        r.pop("_raw", None)

    # ---- 正文 ----
    detail_map = {}
    if details:
        say(f"  读取正文 {details} 封…")
        # 正文要挑**能读出来的**邮件 —— 广告聚合行 readmail 会报错，
        # 挨个试直到凑够 details 封。
        tried = 0
        for r in records:
            if len(detail_map) >= details:
                break
            tried += 1
            if tried > details * 4 + 8:      # 别在一堆读不出来的邮件上死磕
                break
            ok, text, attaches = await api_fetch_detail(page, sid, r["邮件ID"])
            if not ok:
                say(f"    跳过 {r['邮件ID'][:20]}…：正文接口没返回内容")
                continue
            if not text.strip():
                continue
            detail_map[r["邮件ID"]] = {
                "正文": text,
                "附件文件": ", ".join(attaches),
            }
        bodies = sum(1 for v in detail_map.values() if v.get("正文", "").strip())
        say(f"  正文采集完成：{len(detail_map)} 封，其中 {bodies} 封有可见文字")

    return records, [], detail_map


# ---------------------------------------------------------------- API 编排
async def collect(page, inbox, batches=3, max_mails=0, details=0):
    """滚动采集。

    每批：读当前屏ID → 逐封解析 → 滚到下一屏 → 等列表重绘。

    details > 0 时，前 details 封会进详情读正文，其余只读列表字段。
    """
    # 回列表。inbox 可能是 None（英文界面没匹配到收件箱文字），
    # 这时不能靠点收件箱，只能靠"列表行重新可见"来判断。
    if inbox is not None:
        try:
            await inbox.click(timeout=8000)
        except Exception:
            pass
    await page.locator(f"{ROW_CSS}:visible").first.wait_for(timeout=20000)

    # 回到顶部。
    # 注意：列表是虚拟列表，滚回顶部后DOM会重绘，要等它真的稳定下来。
    # 判据是"位置已到顶"或"ID已变化"两者之一 —— 只等ID变化会在
    # 本来就在顶部时永远等不到（ID不会变），白等15秒超时。
    old_top = await page.locator(SCROLL_CSS).evaluate("box => box.scrollTop")
    old_ids = await get_ids(page)
    await page.locator(SCROLL_CSS).evaluate("box => box.scrollTop = 0")
    await wait_scroll_settled(page)
    if old_top > 0:
        try:
            await page.wait_for_function("""data => {
                const ids = Array.from(document.querySelectorAll(data.selector),
                                       node => node.getAttribute('data-mailid'));
                const box = document.querySelector(data.scroll);
                const reached = box && Math.abs(box.scrollTop) < 2;
                return reached ||
                       (ids.length > 0 && JSON.stringify(ids) !== JSON.stringify(data.ids));
            }""", arg={"selector": ROW_CSS, "ids": old_ids,
                       "scroll": SCROLL_CSS}, timeout=15000)
        except Exception:
            pass  # 已经在顶部时ID不变属于正常情况，不阻断

    records, seen_ids = [], set()
    detail_budget = [details] if details else None
    for batch in range(batches):
        top = await page.locator(SCROLL_CSS).evaluate("box => box.scrollTop")
        result = await parse_batch(page, inbox, await get_ids(page), seen_ids,
                                   detail_budget=detail_budget,
                                   max_mails=max_mails)
        records.extend(result)
        say(f"第{batch + 1}批，新增{len(result)}，累计{len(seen_ids)}")
        if batch == batches - 1:
            break
        if max_mails and len(seen_ids) >= max_mails:
            break
        if detail_budget is not None and detail_budget[0] <= 0:
            break

        box = page.locator(SCROLL_CSS)
        height = await box.evaluate("box => box.clientHeight")
        full_height = await box.evaluate("box => box.scrollHeight")
        # 下一屏位置 = 本批起点 + 一屏高度，且不超过末尾
        next_top = min(top + height, full_height - height)
        if next_top <= top:
            say("已到列表末尾")
            break
        old_ids = await get_ids(page)
        await box.evaluate("(box, value) => box.scrollTop = value", next_top)
        await wait_scroll_settled(page)
        await page.wait_for_function("""data => {
            const ids = Array.from(document.querySelectorAll(data.selector),
                                   node => node.getAttribute('data-mailid'));
            const box = document.querySelector(data.scroll);
            const reached = box && Math.abs(box.scrollTop - data.target) < 2;
            return reached ||
                   (ids.length > 0 && JSON.stringify(ids) !== JSON.stringify(data.ids));
        }""", arg={"selector": ROW_CSS, "ids": old_ids,
                   "scroll": SCROLL_CSS, "target": next_top})
    return records, seen_ids


# ---------------------------------------------------------------- 保存
LIST_COLUMNS = ["邮件ID", "发件人", "邮箱", "主题", "时间"]
DETAIL_COLUMNS = LIST_COLUMNS + ["正文", "附件文件"]

# 登录态缓存 —— 扫码一次，之后就不用再扫了
STATE_FILE = PRIVATE / ".qq_state.json"


def load_state():
    """读取上次保存的登录态（cookies）。没有就返回 None。

    只要文件本身是合法 JSON 且带 cookies 键就算有效 ——
    即便 cookies 列表为空（比如站点本来就不设 cookie），
    也应该拿去试试，不能因为"看起来没用"就丢掉，
    否则每次都要重新扫码。
    """
    if not STATE_FILE.exists():
        return None
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) or "cookies" not in data:
        return None
    return data


async def save_state(context):
    """把当前登录态存到 private_data（仅本地，绝不上传）。

    ⚠️ context.storage_state() 是**协程**，必须 await。
    """
    try:
        data = await context.storage_state()
        data["saved_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        STATE_FILE.write_text(json.dumps(data, ensure_ascii=False),
                               encoding="utf-8")
        say(f"登录态已保存到 {STATE_FILE.name}"
            f"（下次运行可自动复用，不用再扫码）")
        return True
    except Exception as exc:
        say(f"  保存登录态失败（不影响本次采集）：{type(exc).__name__}")
        return False


def save_csv(records, filename, columns):
    """存到 private_data（原始数据，只留本地）。"""
    path = PRIVATE / filename
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for rec in records:
            writer.writerow(rec)
    say(f"已保存 {path}  {len(records)} 行 x {len(columns)} 列")
    return path


# ---------------------------------------------------------------- 主流程
async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="https://mail.qq.com/")
    ap.add_argument("--max-mails", type=int, default=10)
    ap.add_argument("--batches", type=int, default=3)
    ap.add_argument("--details", type=int, default=3,
                    help="采几封邮件正文；0 表示不采正文")
    ap.add_argument("--wait", type=int, default=600,
                    help="等扫码的最长秒数")
    ap.add_argument("--engine", default="auto",
                    choices=["auto", "api", "dom"],
                    help="采集引擎：auto=接口优先失败降级DOM（默认），"
                         "api=只用JSON接口，dom=只用DOM抓取")
    ap.add_argument("--use-state", dest="use_state", action="store_true",
                    default=False,
                    help="复用上次保存的登录态（可选，默认关闭）")
    ap.add_argument("--no-state", dest="use_state", action="store_false",
                    help="不复用登录态（默认行为，每次都扫码）")
    args = ap.parse_args()

    import course_visual
    course_visual.prepare()

    from playwright.async_api import async_playwright

    say("=" * 62)
    say("实验三 QQ邮箱采集 —— 一键运行")
    say(f"DISPLAY = {os.environ.get('DISPLAY', '(未设置)')}")
    say(f"目标网址 = {args.url}")
    # 注意：f-string 里不能直接写 args.max-mails（会被当成减法），
    # 用下划线形式的属性名。
    say(f"计划：滚动{args.batches}批 / 上限{args.max_mails}封 / 正文{args.details}封")
    say("=" * 62)

    # ---- 单实例保护 ----
    # 同一个显示屏幕只能承载一个浏览器窗口。开两个实例会互相覆盖画面，
    # 表现为"画面在闪"、"二维码一会儿有一会儿没"，非常难排查。
    lock = PRIVATE / ".run_lab03.lock"
    if lock.exists():
        try:
            old_pid = int(lock.read_text().strip())
            os.kill(old_pid, 0)          # 只检查存活，不真杀
            say(f"!! 已有另一个 run_lab03.py 在运行（PID {old_pid}）。")
            say("   两个实例会抢同一个 noVNC 画面。先在那个终端按 Ctrl+C 结束它，"
                "再重新运行本脚本。")
            return 2
        except (ValueError, OSError):
            lock.unlink(missing_ok=True)   # 残留的锁文件，删掉
    lock.write_text(str(os.getpid()))
    say(f"已登记运行锁 PID {os.getpid()}（结束时自动清除）")

    async with async_playwright() as p:
        # ---- 步骤1：自动打开浏览器 ----
        say("步骤1/4  启动浏览器（有头，画面在 noVNC 里）...")
        browser = await p.chromium.launch(headless=False,
                                           args=["--disable-dev-shm-usage"])

        # 复用上次的登录态（如果有）—— 不用每次都重新扫码。
        # ⚠️ 变量名用 cached_state，不要叫 state ——
        # 下面登录轮询循环里有一个同名的 state（页面状态），
        # 同名会互相覆盖，导致登录成功后 save_state 永远不执行。
        cached_state = load_state() if args.use_state else None
        if cached_state:
            say(f"发现上次保存的登录态"
                f"（{cached_state.get('saved_at', '?')}），"
                "尝试直接进入邮箱…")
            context = await browser.new_context(
                viewport={"width": 1000, "height": 620},
                accept_downloads=True, storage_state=cached_state)
        else:
            context = await browser.new_context(
                viewport={"width": 1000, "height": 620},
                accept_downloads=True)
        page = await context.new_page()
        page.set_default_timeout(45000)
        say("浏览器已启动")

        # ---- 步骤2：打开邮箱 + 人工扫码登录 ----
        say("步骤2/4  打开 QQ邮箱登录页...")
        await page.goto(args.url, wait_until="domcontentloaded")

        # 复用登录态时，等一会儿看是不是直接进了邮箱；
        # 直接进了就跳过二维码那一整套。
        reused_ok = False
        if cached_state:
            say("  等待复用登录态（最多 15 秒）…")
            for _ in range(15):
                await page.wait_for_timeout(1000)
                has_sid = "sid=" in page.url
                if has_sid:
                    reused_ok = True
                    break

        if not reused_ok:
            # 切到"QQ邮箱登录"标签 —— 默认的"QQ登录"标签里没有二维码。
            # 找不到时不报错，继续往下走（登录页可能已经是邮箱登录模式）。
            switched = False
            for label in ["QQ邮箱登录", "邮箱登录", "QQ邮箱", "扫码登录"]:
                tab = page.get_by_text(label).filter(visible=True)
                if await tab.count():
                    try:
                        await tab.first.click(timeout=8000)
                        say(f"已切换到「{label}」标签")
                        switched = True
                        break
                    except Exception:
                        continue
            if not switched:
                say("  （未找到「QQ邮箱登录」标签，"
                    "可能页面已是邮箱登录模式）")

            # 等二维码真正渲染出来（最多 40 秒）。
            # 二维码是异步加载的，固定等 6 秒可能不够 —— 这里主动轮询，
            # 出现了就立刻告诉你，省得干等。
            qr_seen = False
            for _ in range(20):
                await page.wait_for_timeout(2000)
                found = await page.evaluate(
                    """() => !!document.querySelector('.cmp-app-qrcode-img')
                              || !!document.querySelector('[class*="qrcode"]')""")
                if found:
                    qr_seen = True
                    say("二维码已渲染，可以扫码")
                    break
            if not qr_seen:
                say("  还没检测到二维码（页面上可能是账号密码登录框）——"
                    "请在画面里点开「QQ邮箱登录」标签")
            else:
                # 把二维码区域高亮描边 —— noVNC 画面分辨率不高，
                # 加个红框能一眼确认"码在这个位置"，不会扫错。
                await page.evaluate("""() => {
                    const q = document.querySelector('.cmp-app-qrcode-img')
                           || document.querySelector('[class*="qrcode"]');
                    if (!q) return;
                    const box = document.createElement('div');
                    const r = q.getBoundingClientRect();
                    box.id = '__qr_highlight__';
                    box.style.cssText = 'position:fixed;left:' + (r.left - 8) + 'px;'
                        + 'top:' + (r.top - 8) + 'px;width:' + (r.width + 16) + 'px;'
                        + 'height:' + (r.height + 16) + 'px;border:4px solid #e54d42;'
                        + 'border-radius:8px;pointer-events:none;z-index:99999;';
                    document.body.appendChild(box);
                }""")
                say("二维码已用红框标出（在 noVNC 画面右侧）")

            say("请在 noVNC 画面里用手机 QQ邮箱 App 扫码"
                "（二维码约 5~15 秒后出现）")
            say(f"程序最多等待 {args.wait} 秒……")
        else:
            say(f"  复用成功，已直接进入邮箱（URL: {page.url[:70]}）")

        # ---- 等待登录完成 ----
        # 判据按可靠性排序（新版 wx.mail.qq.com 实测）：
        #   ① URL 里出现 sid=          —— ★ 最可靠，登录成功后必然带会话ID
        #   ② URL 里出现 /home/ 或 /list/  —— 已进入邮箱主界面
        #   ③ 页面上出现邮件行（带 data-mailid）—— 老版判据，新版可能没有
        #   ④ 找到收件箱入口（中文或英文）
        #
        # ⚠️ 关键：登录判据**不能只认中文「收件箱」**。
        # QQ邮箱界面语言可在账号设置里切换，英文界面显示的是 "Inbox"，
        # 只找中文会永远匹配不到（实测踩过）。
        inbox = None
        logged_in = False
        deadline = time.monotonic() + args.wait
        tick = 0
        while time.monotonic() < deadline:
            state = await page.evaluate("""() => {
                const rows = document.querySelectorAll('[data-mailid]');
                return {
                    hasQr: !!document.querySelector('.cmp-app-qrcode-img')
                           || !!document.querySelector('[class*="qrcode"]'),
                    inHome: location.pathname.indexOf('/home/') >= 0
                            || location.pathname.indexOf('/list/') >= 0,
                    hasSid: location.href.indexOf('sid=') >= 0,
                    rowCount: rows.length,
                    url: location.href.slice(0, 70),
                    title: (document.title || '').slice(0, 30),
                };
            }""")

            # ① 最强判据：URL 里有会话ID
            if state["hasSid"]:
                say(f"检测到会话已建立（URL: {state['url']}）")
                logged_in = True
                break

            # ③ 找收件箱入口（中文或英文都认）
            for container in INBOX_CONTAINERS:
                for text in INBOX_TEXTS:
                    try:
                        candidate = (page.locator(container)
                                     .get_by_text(text)
                                     .filter(visible=True).first)
                    except Exception:
                        continue
                    if await candidate.count():
                        try:
                            label = (await candidate.inner_text()).strip()
                        except Exception:
                            label = text
                        # 排除长文本节点 —— 邮件正文里出现"收件箱"两个字也会命中
                        if 0 < len(label) <= 20:
                            inbox = candidate
                            say(f"已定位收件箱入口，容器 = {container}，"
                                f"文本 = {label!r}")
                            break
                if inbox is not None:
                    break
            if inbox is not None:
                logged_in = True
                break

            tick += 1
            if tick % 2 == 1:      # 每 10 秒提示一次（轮询间隔 5 秒）
                qr_hint = "二维码已显示" if state.get("hasQr") else "二维码未出现"
                left = int(deadline - time.monotonic())
                say(f"  等待扫码中…（{qr_hint}，剩余 {left} 秒）")
            await asyncio.sleep(5)

        if not logged_in:
            # 还没登录 —— 但如果已经在 /home/ 且列表可见，就算登录成功，
            # 直接往下走（英文界面下可能左侧结构不同）。
            state = await page.evaluate("""() => ({
                inHome: location.pathname.indexOf('/home/') >= 0
                        || location.pathname.indexOf('/list/') >= 0,
                hasSid: location.href.indexOf('sid=') >= 0,
                rowCount: document.querySelectorAll('[data-mailid]').length,
                url: location.href.slice(0, 70),
            })""")
            if not (state["inHome"] or state["rowCount"] > 0
                    or state["hasSid"]):
                say("!! 等待超时，没有等到登录。请检查 noVNC 画面里的扫码情况。")
                say("   常见原因：① 没切到「QQ邮箱登录」标签 ② 二维码没刷新出来 "
                    "③ 扫码后没在手机上点确认")
                await browser.close()
                return 1
            say(f"已登录（通过页面特征判断：{state['url']}）")

        say("登录成功")

        # ---- 等邮件列表真正渲染出来 ----
        #
        # ★ 这一步以前没有，是"选择器体检全 0"的真正原因。
        #   登录成功后 URL 立刻变成 /home/index?sid=…，
        #   但前端还要异步拉列表 + 渲染，**要好几秒**。
        #   如果登录一成功就立刻体检，此时列表还没渲染出来，
        #   所有选择器当然都是 0 —— 会被误判成"QQ邮箱改版了"。
        #   （实测：登录后 0 秒体检 → 全部 0；等 3 秒 → 全部命中 8 个。）
        say("等待邮件列表渲染…")
        list_ready = False
        wait_deadline = time.monotonic() + 30
        while time.monotonic() < wait_deadline:
            n = await page.locator("[data-mailid]").count()
            if n > 0:
                say(f"  邮件列表已渲染（{n} 行）")
                list_ready = True
                break
            await asyncio.sleep(500)
        if not list_ready:
            say("  提示：等了 30 秒还没看到列表行 —— "
                "可能是列表加载失败，或页面结构又变了")
        if inbox is not None:
            try:
                await inbox.click(timeout=8000)
            except Exception:
                pass   # 点不进去没关系，只要已经在列表页

        # 登录成功后把会话存下来 —— 下次运行直接复用，不用再扫码。
        if not cached_state:
            await save_state(context)

        # ---- 采集引擎选择 ----
        # auto（默认）：先试 JSON 接口，失败再降级到 DOM 抓取
        # api           ：只用接口
        # dom           ：只用 DOM（老版调试用）
        engine = args.engine
        list_records = []
        detail_records = []

        if engine in ("auto", "api"):
            say("=" * 62)
            say("步骤3/4  用 JSON 接口采集邮件列表…")
            say("  （新版 QQ邮箱走 /list/maillist 接口，不依赖任何 CSS 类名）")
            api_lists, _, detail_map = await collect_by_api(
                page, max_mails=args.max_mails, details=args.details,
                batches=args.batches)
            if api_lists:
                list_records = api_lists
                # 正文合并进列表记录
                for r in list_records:
                    if r["邮件ID"] in detail_map:
                        r.update(detail_map[r["邮件ID"]])
                detail_records = [r for r in list_records
                                  if r["邮件ID"] in detail_map]
                say(f"接口采集成功：列表 {len(list_records)} 封，"
                    f"正文 {len(detail_records)} 封")
            else:
                say("!! 接口采集没拿到数据")
                if engine == "api":
                    await browser.close()
                    return 4
                say("   降级到 DOM 抓取…")

        if not list_records and engine in ("auto", "dom"):
            # ---- 降级路径：DOM 抓取 ----
            say("=" * 62)
            say("选择器体检（DOM 降级路径）：")
            await report_selectors_async(page)

            need_fix = []
            for name, sel in (("ROW_CSS", ROW_CSS), ("SENDER_CSS", SENDER_CSS),
                              ("SUBJECT_CSS", SUBJECT_CSS), ("TIME_CSS", TIME_CSS),
                              ("SCROLL_CSS", SCROLL_CSS), ("EMAIL_CSS", EMAIL_CSS)):
                n = await page.locator(sel).count()
                if n == 0:
                    need_fix.append((name, sel))
            if need_fix:
                say("以下预设选择器没命中，自动探测真实值：")
                for name, sel in need_fix:
                    say(f"  {name} = {sel}")
                if any(n == "EMAIL_CSS" for n, _ in need_fix):
                    await detect_email_card(page)
                fixed = await auto_detect_selectors(page)
                if not fixed:
                    say("!! 自动探测也失败了 —— 说明新版 QQ邮箱的 DOM 结构"
                        "已彻底改变，接口路径也不可用。请把体检报告发出来。")
                    await browser.close()
                    return 3
                await report_selectors_async(page)
            else:
                say("所有预设选择器均命中，无需修正")

            try:
                await page.locator(f"{ROW_CSS}:visible").first.wait_for(
                    timeout=20000)
                say("邮件列表已加载")
            except Exception:
                say(f"  提示：没等到 {ROW_CSS} 出现，"
                    "界面结构可能变了，请看上面的体检报告")
                await browser.close()
                return 3

            say(f"步骤3/4  DOM 抓取邮件列表（滚动{args.batches}批，"
                f"最多{args.max_mails}封）...")
            list_records, seen_ids = await collect(
                page, inbox, batches=args.batches, max_mails=args.max_mails)
            if args.max_mails and len(list_records) > args.max_mails:
                list_records = list_records[:args.max_mails]
                seen_ids = {r["邮件ID"] for r in list_records}

            if args.details:
                say(f"步骤4/4  DOM 抓取 {args.details} 封邮件正文…")
                detail_records, _ = await collect(
                    page, inbox, batches=args.batches, details=args.details)

        if not list_records:
            say("!! 一封邮件都没采到。")
            await browser.close()
            return 4

        save_csv(list_records, "mail_pages.csv", LIST_COLUMNS)
        say(f"列表采集完成：{len(list_records)} 封，"
            f"唯一ID {len({r['邮件ID'] for r in list_records})} 个，"
            f"重复ID {len(list_records) - len({r['邮件ID'] for r in list_records})} 个")

        if args.details:
            if detail_records:
                save_csv(detail_records, "mail_details.csv", DETAIL_COLUMNS)
                bodies = sum(1 for r in detail_records
                             if r.get("正文", "").strip())
                say(f"正文采集完成：{len(detail_records)} 封，"
                    f"其中 {bodies} 封有可见文字")
            else:
                say("步骤4/4  没采到正文")
        else:
            say("步骤4/4  跳过（--details 0）")

        await browser.close()

    say("=" * 62)
    say("全部完成。原始数据在 private_data/（仅本地，请勿上传）")
    say("生成脱敏副本：python make_public_csv.py")
    say("=" * 62)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        print("\n[已中断] Ctrl+C 结束", flush=True)
        sys.exit(130)
    finally:
        # 无论正常结束、报错还是 Ctrl+C，都要把运行锁清掉，
        # 否则下次运行会误判"已有实例在跑"。
        lock = PRIVATE / ".run_lab03.lock"
        try:
            if lock.exists() and lock.read_text().strip() == str(os.getpid()):
                lock.unlink()
        except Exception:
            pass
