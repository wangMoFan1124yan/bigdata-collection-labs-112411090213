"""Generate the three public (desensitized) CSVs from private_data/.

Run this INSIDE the course container after collection is finished:
    python make_public_csv.py

Design rules (from the lab brief):
- Real names, real email addresses, real subjects and real bodies stay in
  private_data/ and are never uploaded.
- The public copies keep the same rows and the same 邮件ID so the three
  CSVs stay joinable, but every personal field is masked.
- 正文 is replaced by a length-only marker plus the first few characters of
  non-identifying structure, so the teacher can see "body was really read"
  without seeing private content.
"""
from pathlib import Path
import hashlib
import re

import pandas as pd

PRIVATE = Path(__file__).resolve().parent / "private_data"
PUBLIC = Path(__file__).resolve().parent / "data"
PUBLIC.mkdir(exist_ok=True)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def mask_name(text):
    """生成稳定代号，不保留任何原文。

    同一个发件人始终得到同一个代号（"发件人1"、"发件人2"……），
    不同发件人得到不同代号。这样老师仍能验证"发件人字段确实提取出来了、
    同一发件人的多封邮件代号一致"，但看不到任何真实姓名。
    早期版本保留首字（中文就是姓氏），仍然算个人信息，已去掉。
    """
    text = (text or "").strip()
    if not text:
        return ""
    key = short_hash(text)
    return f"发件人_{key}"


def mask_email(text):
    """只保留域名，本地部分（通常是账号名）完全去掉。"""
    text = (text or "").strip()
    if not text:
        return ""
    m = EMAIL_RE.search(text)
    if not m:
        return "无邮箱格式"
    local, domain = m.group(0).split("@", 1)
    return f"<{len(local)}字符>@{domain}"


def mask_subject(text):
    """保留长度和结构特征，不保留任何原文。

    早期版本保留前6个字，但真实邮件主题的前几个字常常是人名、项目名或
    金额等敏感内容，所以现在完全不留原文，只留下可核对的长度与字符构成。
    """
    text = (text or "").strip()
    if not text:
        return ""
    cjk = sum("\u4e00" <= ch <= "\u9fff" for ch in text)
    letters = sum(ch.isalpha() and ch.isascii() for ch in text)
    digits = sum(ch.isdigit() for ch in text)
    other = len(text) - cjk - letters - digits
    return f"[脱敏主题{len(text):03d}字 汉字={cjk} 字母={letters} 数字={digits} 其他={other}]"


def mask_body(text):
    """Keep only structural evidence: length, line count, digit/letter ratio."""
    text = text or ""
    if not text.strip():
        return ""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    digits = sum(ch.isdigit() for ch in text)
    letters = sum(ch.isalpha() for ch in text)
    cjk = sum("\\u4e00" <= ch <= "\\u9fff" for ch in text)
    return (f"[脱敏正文] 字符={len(text)} 行={len(lines)} "
            f"汉字={cjk} 字母={letters} 数字={digits}")


def short_hash(value):
    return hashlib.sha1(str(value).encode("utf-8")).hexdigest()[:8]


JOBS = [
    ("mail_basic.csv", "mail_basic_public.csv", ["发件人", "邮箱", "主题", "时间"]),
    ("mail_pages.csv", "mail_pages_public.csv",
     ["邮件ID", "发件人", "邮箱", "主题", "时间"]),
    ("mail_details.csv", "mail_details_public.csv",
     ["邮件ID", "发件人", "邮箱", "主题", "时间", "正文", "附件文件"]),
]


def build(src_name, dst_name, columns):
    src = PRIVATE / src_name
    if not src.exists():
        print(f"[跳过] {src_name} 尚未生成")
        return
    df = pd.read_csv(src, dtype=str, keep_default_na=False)

    out = df.copy()
    if "邮件ID" in out.columns:
        # 保留ID的对应关系，但把原始长ID换成稳定的短哈希，方便跨表join。
        out["邮件ID"] = out["邮件ID"].map(
            lambda v: f"id_{short_hash(v)}" if v else "")
    if "发件人" in out.columns:
        out["发件人"] = out["发件人"].map(mask_name)
    if "邮箱" in out.columns:
        out["邮箱"] = out["邮箱"].map(mask_email)
    if "主题" in out.columns:
        out["主题"] = out["主题"].map(mask_subject)
    if "正文" in out.columns:
        out["正文"] = out["正文"].map(mask_body)
    if "附件文件" in out.columns:
        out["附件文件"] = out["附件文件"].map(
            lambda v: f"[附件名已脱敏,{len(v.splitlines()) if v else 0}个]" if v else "")

    keep = [c for c in columns if c in out.columns]
    out = out[keep]
    dst = PUBLIC / dst_name
    out.to_csv(dst, index=False, encoding="utf-8-sig")
    print(f"[完成] {dst_name}  {len(out)} 行 x {len(out.columns)} 列  -> {dst}")


for s, d, c in JOBS:
    build(s, d, c)

print("\\n提示：public CSV 只应在确认脱敏无误后再上传。")
