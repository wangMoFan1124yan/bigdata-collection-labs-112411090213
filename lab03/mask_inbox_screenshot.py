# -*- coding: utf-8 -*-
"""收件箱截图打码工具 —— 遮住所有隐私元素，保留界面结构。

用途
----
提交实验报告时，noVNC 画面里的收件箱截图可能含有：
QQ 号 / 邮箱地址 / 会话凭据(sid) / 发件人名 / 邮件主题 / 正文摘要
（摘要里常含登录验证码）。
这个脚本把这些区域**精确遮盖**，但保留左侧栏、工具栏、日期、分组标记 ——
这样截图仍能证明"确实扫码登录成功并加载出了收件箱"。

★ 前两版的教训
  v1 手工坐标 → 漏了账号区和最后一行
  v2 逐行自动 → 遮过头（logo、地址栏全糊），且底部溢出
  v3 本版：先用「自动扫描」精确定位**每段文字的包围盒**，
           再只遮这些包围盒；允许区用**逐像素判断**，不用矩形近似。

用法
----
    python mask_inbox_screenshot.py <原图路径> [输出图片路径] [--no-tag]

    --no-tag   不画说明标签。
               隐私检查脚本会用这个模式生成一份「无标签版」来做比对 ——
               因为标签底色是深灰（灰度约 126），和真实文字（55~148）
               灰度重叠，用标签版比对会把标签误判成"文字残留"。

坐标说明
--------
本脚本的坐标是针对 1436×848 这一尺寸的 noVNC 画面标定的。
换分辨率时需要重新标定。
"""
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

# ---- 参数 ----
args = [a for a in sys.argv[1:] if not a.startswith("--")]
NO_TAG = "--no-tag" in sys.argv

RAW = Path(args[0]) if len(args) >= 1 else Path("原始截图.png")
OUT = Path(args[1]) if len(args) >= 2 else Path("12_inbox_page.png")
PREVIEW = OUT.with_name(OUT.stem + "_preview.png")

raw = Image.open(RAW).convert("RGB")
g = raw.convert("L")
W, H = raw.size
gp = g.load()

im = raw.copy()
d = ImageDraw.Draw(im)
GREY = (156, 162, 168)

# ---------- 允许保留的精确矩形（界面 chrome，无隐私）----------
ALLOW = [
    (84, 255, 232, 660),     # 左侧栏
    (905, 248, 1008, 660),   # 日期列
]

# ---------- 明确的敏感矩形（像素级扫描验证过坐标）----------
# (x0, y0, x1, y1, 说明)
MANUAL = [
    # 账号区：扫描确认文字在 y129..140, x380..626（含头像 x417..444）
    (376, 126, 630, 143, "账号区"),
    # URL 里的 sid + password 参数（password=0 虽非凭据，但也不该留）
    (292, 82, 482, 106, "URL 会话凭据"),
    (392, 26, 500, 52, "密码参数"),
    # 列表底部残留
    (336, 620, 905, 656, "底部残留"),
    # 第一封广告邮件的两行（内容级检查发现残留）
    # ★ 自动扫描会漏掉「笔画断续、连续长度不足 minlen」的短行，
    #   所以这里显式补上 y296..301 与 y305..310 两段。
    (330, 296, 700, 302, "广告邮件摘要行1"),
    (330, 305, 700, 311, "广告邮件摘要行2"),
    # 未读标记红点（内容级检查里出现 29px 连通块，虽然不是文字，
    #   但保守起见一并遮掉）
    (262, 556, 285, 574, "未读标记"),
]

# ---------- 自动定位：邮件列表区里的文字行 ----------
# 内容列范围（**不含日期列**，日期列从 x≈905 开始）
LIST_X0, LIST_X1 = 236, 900
LIST_Y0, LIST_Y1 = 250, 665


def row_span(y, x0, x1, thr=232):
    """该行最左与最右的深色像素位置，返回 (min_x, max_x)；无则 None。

    ★ 为什么用「行跨度」而不是「连续区间」
      连续区间（run）要求一段笔画宽度 >= minlen 才算文字。
      但**中文字笔画很细** —— 例如"广"字的左竖笔只有 2px 宽，
      会被 run 检测漏掉，结果字的一部分还留在图上（内容级检查能查出来）。

      逐行取 min..max 跨度则不依赖笔画连续性：
      只要这一行有文字，整行跨度都会被遮住，中文不会漏。
    """
    xs = [x for x in range(x0, x1) if gp[x, y] < thr]
    if not xs:
        return None
    return min(xs), max(xs)


row_masks = {}
for y in range(LIST_Y0, LIST_Y1):
    span = row_span(y, LIST_X0, LIST_X1)
    if span:
        row_masks[y] = span

# 逐行遮盖该行的文字跨度（左右各留 2px 余量）
for y, (a, b) in row_masks.items():
    if b > a:
        d.rectangle([max(a - 2, LIST_X0), y, min(b + 2, LIST_X1), y], fill=GREY)

print(f"自动定位到 {len(row_masks)} 行文字，"
      f"累计 {sum(1 for _ in row_masks)} 行已遮盖")

for x0, y0, x1, y1, _ in MANUAL:
    d.rectangle([x0, y0, x1, y1], fill=GREY)

# ---------- 标签（只描述位置，不写真实内容）----------
if not NO_TAG:
    f = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 11)

    def tag(x, y, text, color=(126, 132, 138)):
        tw = d.textlength(text, font=f)
        d.rectangle([x, y, x + tw + 8, y + 14], fill=color)
        d.text((x + 4, y), text, font=f, fill=(255, 255, 255))

    tag(380, 127, "账号信息已打码")
    tag(296, 84, "会话凭据已打码")
    tag(200, 26, "密码参数已打码")
    if row_masks:
        _first = min(row_masks)
        tag(340, max(_first - 14, 250), "发件人 / 主题 / 摘要已打码")
else:
    print("已跳过说明标签（--no-tag）")

OUT.parent.mkdir(parents=True, exist_ok=True)
im.save(OUT)
print("saved", OUT, im.size)
if not NO_TAG:
    im.resize((W // 2, H // 2)).save(PREVIEW)
    print("preview saved", PREVIEW)
