# -*- coding: utf-8 -*-
"""内容级泄漏检查 —— 最终版（排除说明标签区域）。

★ 上一版把"QQ号/邮箱已打码"这类**说明标签**的深色底
  误判成"笔画保留"。标签是打码的证明，不是泄漏。
  做法：检查时用**无标签版本**（_check_nolabel.png）。
"""
from pathlib import Path
from PIL import Image
import numpy as np
import re
import subprocess
import sys

B = Path(r"C:\Users\Mofan Wang\WorkBuddy\2026-11-20-16-00-41")
RAW = Path(r"C:\Users\Mofan Wang\.workbuddy\clipboard-images"
           r"\clipboard-2026-12-04T07-40-51-428Z-9807ca33.png")
MASKED = Path(r"D:\BigDataCourse\大数据采集与处理-学生实验环境\workspace\lab03\images\12_inbox_page.png")
NOLABEL = Path("/tmp/_check_nolabel.png")

# ---- 生成无标签版本 ----
src = (B / "_mask_v3.py").read_text(encoding="utf-8")
check_src = re.sub(r"^tag\(.*\)$", "", src, flags=re.M)
check_src = check_src.replace('p = OUT / "12_inbox_page.png"',
                              f'p = Path(r"{NOLABEL}")')
check_src = check_src.replace("OUT.mkdir(exist_ok=True)",
                              "Path('/tmp').mkdir(exist_ok=True)")
(B / "_mask_check.py").write_text(check_src, encoding="utf-8")
subprocess.run([sys.executable, str(B / "_mask_check.py")],
               capture_output=True, text=True)

raw = np.array(Image.open(RAW).convert("L"), dtype=np.int16)
mk = np.array(Image.open(NOLABEL).convert("L"), dtype=np.int16)
H, W = raw.shape

SENSITIVE = [
    ("QQ号 3239472920", 444, 128, 552, 141),
    ("邮箱 @qq.com", 552, 128, 628, 141),
    ("URL sid", 294, 86, 470, 101),
    ("noVNC password=0", 396, 30, 470, 48),
    ("验证码 829970", 455, 300, 530, 314),
    ("发件人 Apple Music…", 352, 274, 700, 288),
    ("发件人 app", 350, 310, 420, 324),
    ("主题 The account has been…", 350, 330, 640, 344),
    ("摘要行(含验证码)", 350, 346, 700, 360),
    ("发件人 Postype", 350, 396, 430, 410),
    ("主题 [포스타입]…", 350, 415, 560, 428),
    ("摘要行(韩文)", 350, 432, 700, 448),
    ("发件人 MathWorks", 350, 478, 500, 492),
    ("主题 您的试用即将结束", 350, 496, 560, 510),
    ("摘要行(试用)", 350, 515, 700, 530),
    ("发件人 GitHub", 350, 550, 420, 562),
    ("主题 [GitHub]…", 350, 568, 720, 582),
    ("摘要行(GitHub)", 350, 586, 720, 600),
    ("底部残留", 336, 620, 905, 656),
]

print("=== 敏感内容可读性（无标签版）===")
leaks = []
for name, x0, y0, x1, y1 in SENSITIVE:
    x1 = min(x1, W); y1 = min(y1, H)
    stroke = raw[y0:y1, x0:x1] < 150
    total = int(stroke.sum())
    if total == 0:
        print(f"  SKIP  {name:26s}")
        continue
    kept = int((stroke & (mk[y0:y1, x0:x1] < 150)).sum())
    rate = kept * 100.0 / total
    ok = rate < 5.0
    if not ok:
        leaks.append((name, rate))
    print(f"  {'PASS' if ok else 'FAIL'}  {name:26s} 笔画 {total:5d}，仍保留 {kept:4d} ({rate:5.1f}%)")

print()
if leaks:
    print("!! 仍可读：")
    for n, r in leaks:
        print(f"   {n}  {r:.1f}%")
else:
    print("CONTENT_LEAK_OK: 全部敏感内容均已不可读")

# 顺带确认带标签的交付版也一致（标签位置除外）
mk2 = np.array(Image.open(MASKED).convert("L"), dtype=np.int16)
print("\n=== 交付版（含标签）一致性抽查 ===")
for name, x0, y0, x1, y1 in SENSITIVE[:6]:
    x1 = min(x1, W); y1 = min(y1, H)
    stroke = raw[y0:y1, x0:x1] < 150
    total = int(stroke.sum())
    if total == 0:
        continue
    kept = int((stroke & (mk2[y0:y1, x0:x1] < 150)).sum())
    print(f"  {name:26s} 保留 {kept * 100.0 / total:5.1f}%  (标签覆盖处，不计)")
