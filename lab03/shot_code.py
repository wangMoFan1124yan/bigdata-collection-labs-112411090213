# -*- coding: utf-8 -*-
"""把 Python 代码片段渲染成带语法高亮的 PNG（提交用截图）。

中英混排：ASCII 用 Cascadia Mono（真等宽），中文用 SimSun（双字节等宽），
按字符逐个测量宽度，保证换行对齐。

用法：
    python shot_code.py <out.png> <file> <start_line> <end_line> [title]
"""
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# ---------------- 配色（浅色主题，贴合 Word 文档）----------------
BG = (250, 250, 252)
MARGIN_BG = (238, 240, 245)
BORDER = (198, 202, 212)

C_KEY = (0, 92, 197)
C_STR = (163, 21, 21)
C_COM = (106, 115, 125)
C_NUM = (9, 134, 88)
C_FUN = (111, 66, 193)
C_CLS = (14, 132, 177)
C_TXT = (36, 41, 47)
C_HDR = (31, 35, 41)
C_LN = (150, 155, 165)
C_HL = (255, 249, 196)
C_TITLE = (31, 35, 41)

F_ASCII = r"C:\Windows\Fonts\CascadiaMono.ttf"
F_CJK = r"C:\Windows\Fonts\simsun.ttc"
F_TITLE = r"C:\Windows\Fonts\msyhbd.ttc"
F_LABEL = r"C:\Windows\Fonts\msyh.ttc"

KEYWORDS = {
    "def", "class", "return", "if", "elif", "else", "for", "while", "in",
    "not", "and", "or", "None", "True", "False", "async", "await", "import",
    "from", "as", "with", "try", "except", "finally", "raise", "lambda",
    "yield", "global", "pass", "break", "continue", "assert", "del", "is",
    "print", "range", "len", "str", "int", "float", "list", "dict", "set",
    "tuple", "bool", "isinstance", "getattr", "hasattr", "sum", "min", "max",
    "sorted", "enumerate", "zip", "open", "any", "all", "type", "super",
}


def is_cjk(ch):
    o = ord(ch)
    return (0x2E80 <= o <= 0x9FFF or 0x3000 <= o <= 0x303F
            or 0xFF00 <= o <= 0xFFEF or 0x3400 <= o <= 0x4DBF)


# 等宽字体缺的符号（★ ● ▶ 等），用雅黑补
SYM_FALLBACK = set("★☆●▶◀■□✓✔✗✘※→←↑↓")


def is_symbol(ch):
    return ch in SYM_FALLBACK


class Painter:
    """中英混排绘制：逐字符选字体并累加真实宽度。"""

    def __init__(self, draw, fs):
        self.d = draw
        self.f_ascii = ImageFont.truetype(F_ASCII, fs)
        self.f_cjk = ImageFont.truetype(F_CJK, fs)
        self.f_sym = ImageFont.truetype(F_LABEL, fs)
        self.f_title = ImageFont.truetype(F_TITLE, 15)
        self.f_label = ImageFont.truetype(F_LABEL, 12)

    def _font(self, ch):
        if is_cjk(ch):
            return self.f_cjk
        if is_symbol(ch):
            return self.f_sym
        return self.f_ascii

    def width(self, text):
        w = 0.0
        for ch in text:
            w += self.d.textlength(ch, font=self._font(ch))
        return w

    def draw_text(self, xy, text, color):
        x, y = xy
        for ch in text:
            f = self._font(ch)
            self.d.text((x, y), ch, font=f, fill=color)
            x += self.d.textlength(ch, font=f)
        return x


def tokenize(line):
    out = []
    i, n = 0, len(line)
    while i < n:
        ch = line[i]
        if ch == "#":
            out.append((line[i:], C_COM))
            break
        if ch in "\"'":
            q = ch
            j = i + 1
            while j < n:
                if line[j] == "\\":
                    j += 2
                    continue
                if line[j] == q:
                    j += 1
                    break
                j += 1
            out.append((line[i:j], C_STR))
            i = j
            continue
        if ch.isalpha() or ch == "_":
            j = i
            while j < n and (line[j].isalnum() or line[j] == "_"):
                j += 1
            word = line[i:j]
            if word in KEYWORDS:
                color = C_KEY
            elif j < n and line[j] == "(":
                color = C_FUN
            elif word[:1].isupper():
                color = C_CLS
            else:
                color = C_TXT
            out.append((word, color))
            i = j
            continue
        if ch.isdigit():
            j = i
            while j < n and (line[j].isdigit() or line[j] in "._"):
                j += 1
            out.append((line[i:j], C_NUM))
            i = j
            continue
        out.append((ch, C_TXT))
        i += 1
    return out


def render(code_lines, out_path, title=None, start_no=1, hl=None,
           tag="run_lab03.py", width=1000):
    fs = 15
    lh = 22
    pad = 16
    gutter = 56
    head = 38 if title else 0
    body_h = lh * len(code_lines)
    total_h = head + pad * 2 + body_h

    img = Image.new("RGB", (width, total_h), BG)
    d = ImageDraw.Draw(img)
    p = Painter(d, fs)

    if title:
        d.rectangle([0, 0, width, head], fill=MARGIN_BG)
        d.line([0, head, width, head], fill=BORDER, width=1)
        p.draw_text((pad, 9), title, C_TITLE)
        tw = p.width(tag)
        p.draw_text((width - tw - pad, 11), tag, C_LN)

    y = head + pad
    for k, raw in enumerate(code_lines):
        lineno = start_no + k
        if hl and lineno in hl:
            d.rectangle([gutter, y, width - pad, y + lh], fill=C_HL)
        num = str(lineno)
        d.text((gutter - 10 - d.textlength(num, font=p.f_ascii), y + 3),
               num, font=p.f_ascii, fill=C_LN)
        x = float(gutter)
        for txt, color in tokenize(raw):
            if txt.strip():
                x = p.draw_text((x, y + 3), txt, color)
            else:
                x += p.width(txt)
        y += lh

    d.rectangle([0, 0, width - 1, total_h - 1], outline=BORDER, width=1)
    img.save(out_path)
    return out_path


def render_lines(text, out_path, title=None, tag="Terminal", width=940,
                 fs=14, lh=21):
    head = 38 if title else 0
    pad = 16
    lines = text.rstrip("\n").split("\n")
    total_h = head + pad * 2 + lh * len(lines)
    img = Image.new("RGB", (width, total_h), BG)
    d = ImageDraw.Draw(img)
    p = Painter(d, fs)

    if title:
        d.rectangle([0, 0, width, head], fill=MARGIN_BG)
        d.line([0, head, width, head], fill=BORDER, width=1)
        p.draw_text((pad, 9), title, C_TITLE)
        tw = p.width(tag)
        p.draw_text((width - tw - pad, 11), tag, C_LN)

    y = head + pad
    for raw in lines:
        color = C_TXT
        s = raw.strip()
        if raw.startswith("[") and "]" in raw[:12]:
            color = (0, 110, 190)
        elif s.startswith("#") or s.startswith("===") or s.startswith("---"):
            color = C_COM
        elif any(k in raw for k in ("✓", "OK", "完成", "通过", "成功")):
            color = (9, 120, 60)
        elif any(k in raw for k in ("!!", "失败", "错误", "Traceback")):
            color = (190, 30, 30)
        p.draw_text((pad, y + 3), raw, color)
        y += lh

    d.rectangle([0, 0, width - 1, total_h - 1], outline=BORDER, width=1)
    img.save(out_path)
    return out_path


def render_table(headers, rows, out_path, title=None, tag="CSV",
                 width=1060, fs=13, lh=24, hl_rows=None, max_col=340,
                 wrap=False):
    """渲染表格（CSV 内容截图）。

    wrap=True 时长单元格内部换行显示，不截断。
    """
    head = 38 if title else 0
    pad = 14
    hh = 30
    p_img = None
    total_h = head + pad + hh + lh * len(rows) + pad
    img = Image.new("RGB", (width, total_h), BG)
    d = ImageDraw.Draw(img)
    p = Painter(d, fs)

    if title:
        d.rectangle([0, 0, width, head], fill=MARGIN_BG)
        d.line([0, head, width, head], fill=BORDER, width=1)
        p.draw_text((pad, 9), title, C_TITLE)
        tw = p.width(tag)
        p.draw_text((width - tw - pad, 11), tag, C_LN)

    cols = len(headers)

    # 预先把每个单元格切成显示行
    if wrap:
        disp_rows = []
        for r in rows:
            cells = []
            for cell in r:
                s = str(cell)
                maxw = max_col - 24
                lines = []
                cur = ""
                for ch in s:
                    if p.width(cur + ch) > maxw and cur:
                        lines.append(cur)
                        cur = ch
                    else:
                        cur += ch
                if cur:
                    lines.append(cur)
                cells.append(lines or [""])
            disp_rows.append(cells)
        row_hs = []
        for cells in disp_rows:
            maxn = max(len(c) for c in cells)
            row_hs.append(lh * maxn)
    else:
        disp_rows = [[str(c) for c in r] for r in rows]
        row_hs = [lh] * len(rows)

    total_h = head + pad + hh + sum(row_hs) + pad
    img = Image.new("RGB", (width, total_h), BG)
    d = ImageDraw.Draw(img)
    p = Painter(d, fs)

    if title:
        d.rectangle([0, 0, width, head], fill=MARGIN_BG)
        d.line([0, head, width, head], fill=BORDER, width=1)
        p.draw_text((pad, 9), title, C_TITLE)
        tw = p.width(tag)
        p.draw_text((width - tw - pad, 11), tag, C_LN)

    # 列宽
    widths = []
    for i in range(cols):
        w = p.width(headers[i]) + 24
        for r in rows:
            w = max(w, p.width(str(r[i])) + 24)
        widths.append(min(w, max_col))

    total_w = sum(widths)
    if total_w < width - pad * 2:
        extra = (width - pad * 2 - total_w) // cols
        widths = [w + extra for w in widths]

    x0 = pad
    y = head + pad
    d.rectangle([x0, y, x0 + sum(widths), y + hh], fill=(233, 236, 242))
    x = x0
    for i, htxt in enumerate(headers):
        p.draw_text((x + 12, y + 7), str(htxt), (31, 41, 55))
        x += widths[i]
    y += hh
    d.line([x0, y, x0 + sum(widths), y], fill=BORDER, width=1)

    for ri, r in enumerate(disp_rows):
        rh = row_hs[ri]
        if hl_rows and ri in hl_rows:
            d.rectangle([x0, y, x0 + sum(widths), y + rh], fill=C_HL)
        x = x0
        for i, cell_lines in enumerate(r):
            for li, ln in enumerate(cell_lines):
                p.draw_text((x + 12, y + 5 + li * lh), ln, C_TXT)
            x += widths[i]
        y += rh
        if ri < len(disp_rows) - 1:
            d.line([x0, y, x0 + sum(widths), y], fill=(232, 234, 238), width=1)

    d.rectangle([x0, head + pad, x0 + sum(widths), y], outline=BORDER, width=1)
    img.save(out_path)
    return out_path


if __name__ == "__main__":
    out = sys.argv[1]
    src = Path(sys.argv[2])
    a = int(sys.argv[3])
    b = int(sys.argv[4])
    title = sys.argv[5] if len(sys.argv) > 5 else None
    all_lines = src.read_text(encoding="utf-8").split("\n")
    seg = all_lines[a - 1:b]
    render(seg, out, title=title, start_no=a)
    print("saved", out, len(seg), "lines")
