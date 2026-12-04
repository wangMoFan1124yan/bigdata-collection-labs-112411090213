# -*- coding: utf-8 -*-
"""生成预览 HTML（真正的 markdown 解析 + 图片内嵌 base64）。

用法：
    python make_report_preview.py
产出：
    lab03/实验报告-预览.html    —— 双击打开即可看排版，Ctrl+P 可打印 PDF
"""
import base64
import re
import sys
from pathlib import Path

import markdown

LAB = Path(r"D:\BigDataCourse\大数据采集与处理-学生实验环境\workspace\lab03")
DOC = LAB / "实验报告-Playwright版.md"
IMGS = LAB / "images"
OUTDIR = LAB / "images_print"
MAXW = 900

# ---------- 1. 过宽的图缩到适合打印的宽度 ----------
try:
    from PIL import Image
    OUTDIR.mkdir(exist_ok=True)
    for p in sorted(IMGS.glob("*.png")):
        im = Image.open(p)
        w, h = im.size
        if w <= MAXW:
            continue
        nh = int(h * MAXW / w)
        im2 = im.resize((MAXW, nh), Image.LANCZOS)
        im2.convert("P", palette=Image.ADAPTIVE, colors=128).save(
            OUTDIR / p.name, optimize=True)
except Exception as e:
    print("缩放跳过:", e)

# ---------- 2. markdown → html，先把图片换成 base64 ----------
md = DOC.read_text(encoding="utf-8")


def inline(m):
    alt, rel = m.group(1), m.group(2)
    path = LAB / rel
    if not path.exists():
        return m.group(0)
    small = OUTDIR / Path(rel).name
    use = small if small.exists() else path
    data = base64.b64encode(use.read_bytes()).decode()
    return (f'<img src="data:image/png;base64,{data}" alt="{alt}">')


md2 = re.sub(r"!\[([^\]]*)\]\((images/[^)]+)\)", inline, md)

html = markdown.markdown(
    md2,
    extensions=["tables", "fenced_code", "codehilite", "nl2br", "sane_lists"],
)

CSS = """
@page { size: A4; margin: 2cm 1.6cm; }
body { font-family: "Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif;
       max-width: 860px; margin: 0 auto; padding: 26px;
       line-height: 1.8; color: #1f2329; font-size: 15px; }
h1 { font-size: 26px; border-bottom: 3px solid #2b6cb0; padding-bottom: 10px; }
h2 { font-size: 21px; margin-top: 42px; color: #2b6cb0;
     border-left: 5px solid #2b6cb0; padding-left: 11px; }
h3 { font-size: 17px; margin-top: 30px; color: #2d3748; }
table { border-collapse: collapse; width: 100%; margin: 14px 0; font-size: 13.5px; }
th, td { border: 1px solid #cbd5e0; padding: 7px 10px; text-align: left;
         vertical-align: top; }
th { background: #edf2f7; font-weight: 600; }
code { background: #f1f3f5; padding: 1px 5px; border-radius: 3px;
       font-family: Consolas,monospace; font-size: 13px; }
pre { background: #f8f9fa; border: 1px solid #e2e6ea; border-radius: 5px;
      padding: 12px 14px; overflow-x: auto; line-height: 1.55; }
pre code { background: none; padding: 0; }
blockquote { border-left: 4px solid #a0aec0; margin: 12px 0; padding: 4px 14px;
             color: #4a5568; background: #f7fafc; }
blockquote p { margin: 5px 0; }
img { max-width: 100%; border: 1px solid #cbd5e0; border-radius: 4px;
      display: block; margin: 16px auto 6px; }
hr { border: 0; border-top: 1px solid #e2e6ea; margin: 34px 0; }
ul,ol { padding-left: 26px; } li { margin: 4px 0; }
@media print {
  body { padding: 0; max-width: none; font-size: 11pt; }
  img { page-break-inside: avoid; max-height: 22cm; }
  h2,h3 { page-break-after: avoid; }
  table { page-break-inside: avoid; }
}
"""

out = LAB / "实验报告-预览.html"
out.write_text(
    f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
    f'<title>实验报告-Playwright版</title><style>{CSS}</style></head>'
    f'<body>{html}</body></html>',
    encoding="utf-8")

# 统计
imgs = re.findall(r'<img ', html)
print(f"预览 HTML: {out.name}  ({out.stat().st_size//1024} KB)")
print(f"内嵌图片: {len(imgs)} 张")
print("双击打开可看排版；Ctrl+P → 另存为 PDF")
