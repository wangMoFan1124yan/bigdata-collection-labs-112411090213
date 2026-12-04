# -*- coding: utf-8 -*-
"""打码 v3：精确遮住已确认的敏感元素，不动其他界面。

★ 前两版的问题：
  v1 手工坐标 → 漏了账号区和最后一行
  v2 逐行自动 → 遮过头（logo/地址栏全糊），且底部溢出
  v3 本版：先用"自动扫描"精确定位**每段文字的包围盒**，
           再只遮这些包围盒；允许区用**逐像素判断**，不用矩形近似。

定位方法：对每个 y 行，找该行深色像素的**连续区间**（run），
只遮宽度 > 8px 的 run（文字行），不遮孤立噪点。
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

RAW = Path(r"C:\Users\Mofan Wang\.workbuddy\clipboard-images"
           r"\clipboard-2026-12-04T07-40-51-428Z-9807ca33.png")
OUT = Path(r"D:\BigDataCourse\大数据采集与处理-学生实验环境\workspace\lab03\images")
PREVIEW = Path(r"C:\Users\Mofan Wang\WorkBuddy\2026-11-20-16-00-41\_masked_half.png")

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
    (376, 126, 630, 143, "QQ号与邮箱"),
    # URL 里的 sid + password 参数（password=0 虽非凭据，但也不该留）
    (292, 82, 482, 106, "URL 的 sid"),
    (392, 26, 500, 52, "password"),
    # 列表底部残留（y 624..652）
    (336, 620, 905, 656, "底部残留"),
    # 第一封广告邮件的摘要行（Apple Music… 那行，检查发现残留 7 px）
    (330, 272, 700, 292, "广告邮件摘要行"),
]

# ---------- 自动定位：邮件列表区里的文字行 ----------
# 在 x 236..905（内容列，不含日期）里，按 y 找深色像素
LIST_X0, LIST_X1 = 236, 905
LIST_Y0, LIST_Y1 = 250, 665


def row_runs(y, x0, x1, thr=232, minlen=8):
    """该行深色像素的连续区间（宽度>=minlen 才算文字）。

    ★ 阈值要够高：摘要行是**浅灰**文字（亮度约 200+），
      阈值 185 只盖得住深色的发件人/主题，浅灰摘要会漏掉。
    """
    xs = [x for x in range(x0, x1) if gp[x, y] < thr]
    if not xs:
        return []
    runs, s, p = [], xs[0], xs[0]
    for x in xs[1:]:
        if x - p <= 6:
            p = x
        else:
            runs.append((s, p))
            s = p = x
    runs.append((s, p))
    return [(a, b) for a, b in runs if b - a >= minlen]


# 收集每一行要遮的区间
row_masks = {}
for y in range(LIST_Y0, LIST_Y1):
    for a, b in row_runs(y, LIST_X0, LIST_X1):
        row_masks.setdefault(y, []).append((a, b))

# 逐行直接盖（不再跨行合并，避免区间合并出 x1<x0 的错误）
for y, runs in row_masks.items():
    for a, b in runs:
        if b > a:
            d.rectangle([a, y, b, y], fill=GREY)

print(f"自动定位到 {sum(len(v) for v in row_masks.values())} 段文字，"
      f"覆盖 {len(row_masks)} 行")

# 手动三处
for x0, y0, x1, y1, _ in MANUAL:
    d.rectangle([x0, y0, x1, y1], fill=GREY)

# ---------- 标签 ----------
f = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 11)


def tag(x, y, text, color=(126, 132, 138)):
    tw = d.textlength(text, font=f)
    d.rectangle([x, y, x + tw + 8, y + 14], fill=color)
    d.text((x + 4, y), text, font=f, fill=(255, 255, 255))


tag(380, 127, "QQ号与邮箱已打码")
tag(296, 84, "sid 已打码")
tag(200, 26, "password 已打码")
if row_masks:
    _first = min(row_masks)
    tag(340, max(_first - 14, 250), "发件人 / 主题 / 摘要已打码（含验证码）")
OUT.mkdir(exist_ok=True)
p = OUT / "12_inbox_page.png"
im.save(p)
print("\nsaved", p, im.size)
im.resize((W // 2, H // 2)).save(PREVIEW)
print("preview saved")
