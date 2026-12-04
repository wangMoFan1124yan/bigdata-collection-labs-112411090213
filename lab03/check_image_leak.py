# -*- coding: utf-8 -*-
"""内容级泄漏检查 —— 隐私复核工具。

用途
----
给定「原始截图」和「打码后的交付截图」，逐个检查敏感区域，
判断「原始文字是否还能被读出来」。

★ 判据：连通块面积，不是笔画百分比
  抗锯齿边缘会留下 1~2 个孤立像素 —— 它们在数学上算"笔画保留"，
  但人眼完全读不出是什么字。
  所以判据改成：**是否存在面积 >= MIN_BLOB 的连通块**。
  单个中文字符的笔画连通块通常 20~100 像素，
  而抗锯齿残留只有个位数，用 8 做阈值能干净区分。

  为什么要用「无标签版」比对：
  实测原图文字灰度 55~148（中位 130+）、打码灰块 156、说明标签底色 126 ——
  三者**重叠**。所以拿「带标签」的图做灰度阈值比对，
  会把标签底色误判成"文字残留"，产生假阳性。
  正确做法：让打码脚本用 --no-tag 生成一份**无标签版**来比对。
  标签是"已打码"的证明，不是泄漏。

用法
----
    python check_image_leak.py <原图路径> <打码后图片路径> [打码脚本路径]

    给了第三个参数（打码脚本）时，会自动调用它生成无标签版并比对 ——
    这是推荐用法。

说明
----
* 敏感区域的**标签只写位置描述，不写具体值**。
  写出真实 QQ 号或验证码本身就已经构成泄漏 —— 即使语境是"检查它有没有被遮住"。
* 需要 numpy 与 pillow。
"""
from pathlib import Path
import subprocess
import sys
import tempfile

try:
    from PIL import Image
    import numpy as np
except ImportError:
    print("需要 numpy 与 pillow：pip install numpy pillow")
    sys.exit(1)


# ---- 敏感区域清单 ----
# (标签, x0, y0, x1, y1)  —— 坐标基准 1436×848
# 标签只描述"哪一块"，不写真实内容
SENSITIVE = [
    ("账号区(QQ号与邮箱)", 444, 128, 628, 141),
    ("地址栏URL(会话凭据)", 294, 86, 470, 101),
    ("noVNC地址栏(密码参数)", 396, 30, 470, 48),
    ("邮件行1 发件人", 352, 274, 700, 288),
    ("邮件行1 摘要", 350, 288, 700, 302),
    ("邮件行2 发件人", 350, 310, 420, 324),
    ("邮件行2 主题", 350, 330, 640, 344),
    ("邮件行2 摘要", 350, 346, 700, 360),
    ("邮件行3 发件人", 350, 396, 430, 410),
    ("邮件行3 主题", 350, 415, 560, 428),
    ("邮件行3 摘要", 350, 432, 700, 448),
    ("邮件行4 发件人", 350, 478, 500, 492),
    ("邮件行4 主题", 350, 496, 560, 510),
    ("邮件行4 摘要", 350, 515, 700, 530),
    ("邮件行5 发件人", 350, 550, 420, 562),
    ("邮件行5 主题", 350, 568, 720, 582),
    ("邮件行5 摘要", 350, 586, 720, 600),
    ("列表底部残留", 336, 620, 905, 656),
]

BASE_W = 1436          # 坐标基准宽度
MIN_BLOB = 8           # 连通块面积阈值：>= 此值才算"还能读出内容"
STROKE_LT = 150        # 灰度小于此值算"笔画"


def largest_blob(mask):
    """求布尔矩阵里最大的 8-连通块面积。"""
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return 0, None
    pts = set(zip(ys.tolist(), xs.tolist()))
    seen = set()
    best = 0
    best_box = None
    for p in pts:
        if p in seen:
            continue
        stack = [p]
        seen.add(p)
        comp = []
        while stack:
            cy, cx = stack.pop()
            comp.append((cy, cx))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    q = (cy + dy, cx + dx)
                    if q in pts and q not in seen:
                        seen.add(q)
                        stack.append(q)
        if len(comp) > best:
            best = len(comp)
            cy = [c[0] for c in comp]
            cx = [c[1] for c in comp]
            best_box = (min(cy), max(cy), min(cx), max(cx))
    return best, best_box


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    raw_path = Path(sys.argv[1])
    masked_path = Path(sys.argv[2])
    mask_script = Path(sys.argv[3]) if len(sys.argv) > 3 else None

    for p in (raw_path, masked_path):
        if not p.exists():
            print(f"找不到文件: {p}")
            sys.exit(1)

    # ---- 生成无标签版（推荐路径）----
    compare_to = masked_path
    if mask_script and mask_script.exists():
        tmp = Path(tempfile.gettempdir()) / "_inbox_nolabel_check.png"
        r = subprocess.run(
            [sys.executable, str(mask_script), str(raw_path), str(tmp), "--no-tag"],
            capture_output=True, text=True)
        if r.returncode == 0 and tmp.exists():
            compare_to = tmp
            print("[比对对象] 无标签版（避免说明标签被误判为文字残留）")
        else:
            print("[警告] 无标签版生成失败，退回比对交付版，结果可能含假阳性")
            print(r.stderr[-300:])
    else:
        print("[提示] 未提供打码脚本路径，将直接比对交付版。"
              "说明标签可能造成假阳性。")

    raw_im = Image.open(raw_path).convert("L")
    mk_im = Image.open(compare_to).convert("L")

    scale = mk_im.size[0] / BASE_W
    if raw_im.size != mk_im.size:
        print(f"[坐标换算] 原图 {raw_im.size} → 对齐到 {mk_im.size}，"
              f"比例 {scale:.4f}")
        raw_im = raw_im.resize(mk_im.size, Image.LANCZOS)

    raw = np.array(raw_im, dtype=np.int16)
    mk = np.array(mk_im, dtype=np.int16)
    H, W = mk.shape

    print(f"\n=== 敏感内容可读性（判据：连通块 >= {MIN_BLOB} 像素即算可读）===")
    leaks = []
    for name, bx0, by0, bx1, by1 in SENSITIVE:
        x0 = int(bx0 * scale); y0 = int(by0 * scale)
        x1 = min(int(bx1 * scale), W); y1 = min(int(by1 * scale), H)
        if x0 >= x1 or y0 >= y1:
            print(f"  SKIP  {name:26s} （区域越界）")
            continue
        stroke = raw[y0:y1, x0:x1] < STROKE_LT
        total = int(stroke.sum())
        if total == 0:
            print(f"  SKIP  {name:26s} （该区域无文字）")
            continue
        kept_mask = stroke & (mk[y0:y1, x0:x1] < STROKE_LT)
        blob, box = largest_blob(kept_mask)
        ok = blob < MIN_BLOB
        if not ok:
            leaks.append((name, blob, box))
        extra = ""
        if box and not ok:
            extra = (f"  位置 y{box[0]+y0}..{box[1]+y0} "
                     f"x{box[2]+x0}..{box[3]+x0}")
        print(f"  {'PASS' if ok else 'FAIL'}  {name:26s} "
              f"原笔画 {total:5d}  最大连通块 {blob:4d} 像素{extra}")

    print()
    if leaks:
        print("!! 仍可读：")
        for n, b, box in leaks:
            print(f"   {n}  最大连通块 {b} 像素")
        print("\n结论：截图尚有隐私泄漏，不可提交")
        sys.exit(1)
    print("CONTENT_LEAK_OK: 全部敏感内容均已不可读")
    print("（可提交：截图中的隐私信息已全部遮盖）")


if __name__ == "__main__":
    main()
