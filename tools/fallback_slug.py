# -*- coding: utf-8 -*-
"""按页兜底的目录命名与显示名（纯标准库；extract_zh.py 与测试共用）。

背景：其他汉化组的 PDF 经常「版本号相同、只有中文名不同」（例如都叫
「XX 其他汉化组 v1.0.pdf」）。按页兜底的 slug 由文件名 ascii 化，中文会退化成
v1-0-pdf 这类；两份不同 PDF 会算到同一个目录。这里统一裁决：绝不静默覆盖
另一份 PDF 的数据——撞名时自动加来源短哈希后缀，并在抽取输出里打印原因。
"""
from __future__ import annotations

import json
import os
import re

FALLBACK_SCHEMA = "kt-zh-team-fallback/1"


def display_name(pdf_name: str) -> str:
    """PDF 文件名 → 页面显示的中文队名：去掉版本后缀，并去掉前导 ASCII 前缀。

    例：
      「凯恩之刃 官中修订版 v11.1.pdf」 → 凯恩之刃
      「yiban-one 异版式测试小队 其他汉化组 v1.0.pdf」 → 异版式测试小队 其他汉化组
    没有中文的文件名原样返回（英文/拼音文件名也照常显示）。
    """
    base = os.path.basename(pdf_name)
    name = re.split(r"\s+官中修订版|\s+v\d", base)[0].strip()
    stripped = re.sub(r"^[\x00-\x7F\s_.()\-]+(?=[\u4e00-\u9fff])", "", name).strip()
    return stripped or name


def ascii_slug(pdf_name: str, limit: int = 40) -> str:
    """PDF 文件名 → 兜底目录 slug（与 v1 行为一致：小写 + 非字母数字转 -）。"""
    base = os.path.basename(pdf_name)
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")[:limit] or "unknown-team"


def read_source(out_base: str, slug: str):
    """读 data/teams/<slug>/team.json 的来源信息：(schema, sha256, file)；不存在返回 None。"""
    path = os.path.join(out_base, slug, "team.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f) or {}
    except (OSError, ValueError):
        return ("", "", "")
    src = data.get("source") or {}
    return (str(data.get("schema") or ""), str(src.get("sha256") or ""), str(src.get("file") or ""))


def choose_slug(out_base: str, pdf_name: str, sha256: str) -> tuple[str, str]:
    """给按页兜底页选目录：返回 (slug, 提示)。提示非空时应打印给用户。

    规则：
      1. 目录不存在 / 是同一份 PDF（sha256 相同）→ 用原名 slug，覆盖重抽（幂等）；
      2. 撞到正式队伍数据（schema 不是 fallback）→ 加 -fallback 后缀，绝不覆盖正式数据；
      3. 撞到另一份兜底 PDF → 加来源短哈希后缀（如 -a1b2c3d4），两份都保留。
    同一份 PDF 再次抽取（包括已经加过后缀的目录）不重复提示。
    """
    base = ascii_slug(pdf_name)
    old = read_source(out_base, base)
    if old is None or not old[1] or old[1] == sha256:
        return base, ""
    if old[0] == FALLBACK_SCHEMA:
        slug = base + "-" + sha256[:8]
        note = ("兜底页 slug 撞名：" + base + " 已是另一份 PDF（" + old[2]
                + "），改用 " + slug + "，两份都保留")
    else:
        slug = base + "-fallback"
        note = ("兜底页 slug 与正式队伍 " + base + " 撞名，改用 " + slug
                + "，绝不覆盖正式数据")
    current = read_source(out_base, slug)
    if current is None or not current[1] or current[1] == sha256:
        return slug, (note if current is None else "")
    # 短哈希仍撞（实际几乎不可能）：用完整 sha256，保证唯一
    full = base + "-" + sha256
    return full, "兜底页 slug 连续撞名，改用 " + full
