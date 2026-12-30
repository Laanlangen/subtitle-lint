"""术语表与参考译文加载。

术语表 CSV 列：term,approved,note,forbidden
  term      出现即需统一的写法（如 "AI"）
  approved  规范写法（如 "人工智能"）；留空表示只做禁用词检查
  note      说明
  forbidden 禁用写法，多个用 | 分隔，如 "AI|ai"
"""
from __future__ import annotations

import csv
import io
from typing import Dict, Optional


def load_glossary(text: str) -> Dict:
    """返回 {"terms": {term: approved}, "forbidden": {bad: why}}。"""
    terms: Dict[str, str] = {}
    forbidden: Dict[str, str] = {}
    reader = csv.DictReader(io.StringIO((text or "").lstrip("\ufeff")))
    for row in reader:
        row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        term = row.get("term") or ""
        if not term:
            continue
        approved = row.get("approved") or ""
        if approved:
            terms[term] = approved
        for bad in (row.get("forbidden") or "").split("|"):
            bad = bad.strip()
            if bad:
                forbidden[bad] = row.get("note") or "规范写法为「%s」" % (approved or term)
    return {"terms": terms, "forbidden": forbidden}


def load_reference(text: str) -> list:
    """参考译文/参考转写：一行一条，顺序与待检文件一致。"""
    out = []
    for ln in (text or "").replace("\r\n", "\n").split("\n"):
        s = ln.strip()
        if s:
            out.append(s)
    return out
