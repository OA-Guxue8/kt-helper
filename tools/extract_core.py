#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从《人工汉化总规》（杀戮小队三版官中修订版，当前 v12.1）逐字抽取为 data/core/core-rules.json。

这份总规数据只服务一件事：为队伍页的悬浮词条（data/glossary/core-terms.json）提供
逐字原文与页码。它不生成「总规页面」——总规页面不在当前范围内（见 AGENTS.md §3）。

红线（见 docs/00-定位与红线.md）：
  * 正文逐字来自 PDF 文本层；不改写、不翻译、不总结、不补写、不删减。
  * 每页用 Counter 比对「PDF 原始文本」与「JSON 文本」（剔除页脚页码），异常页必须为 0。
  * 颜色、粗体、图片、段落顺序尽量按原文件保留；插图原图导出到 data/core/assets/（不入库）。

用法：
  python tools/extract_core.py                 # 抽取 + 审计 + 自检
  python tools/extract_core.py --dump PATH     # 额外输出便于人读的块文本（调试）

版面补丁：新版 PDF 偶尔把上一段正文与标题排进同一个 PDF 文本块；抽取时按书签标题行拆开，
避免标题被吞进正文、书签定位退化为「按页兜底」（正文仍逐字保留）。

总规更新时：放新 PDF → 改 config/paths.local.json 的 core_rules_pdf →
  python tools/extract_core.py && python tools/build_core_terms.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import unicodedata
from collections import Counter

import pymupdf as fitz

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import extract_zh as ez  # noqa: E402  # 复用队伍抽取器的 PDF 版面工具，保证逐字审计口径一致

CONFIG_PATH = os.path.join(ROOT, "config", "paths.local.json")
OUT_DIR = os.path.join(ROOT, "data", "core")
ASSET_DIR = os.path.join(OUT_DIR, "assets")
JSON_PATH = os.path.join(OUT_DIR, "core-rules.json")

SCHEMA = "kt-zh-core/1"
SOURCE_KIND = "人工汉化总规"
META_TITLE = "核心规则"
VERSION_FALLBACK = "v12.1"   # 第 2 页解析不到「版本：Vxx」时使用

BODY_FALLBACK = 9.9
SIZE_H2 = 3.0          # 字号 >= 正文 + 3.0 → h2（本 PDF 里 14.1 / 15.9 为章节标题）
SIZE_H3 = 1.7          # 字号 >= 正文 + 1.7 → h3（本 PDF 里 11.1 的目录行不算）
SIZE_TOL = 0.9         # 合并同一段落允许的字号差（10.4 行是 9.9 行的排版变体）
RIGHT_MARGIN = 541.0   # A4 正文右边界（pt）
FULL_TOL = 8.0         # 行右端 >= 533 视为「排满一行，段落未结束」
FULL_TOL_WEAK = 46.0   # 行右端 >= 495 且行尾不是句末标点，也视为段落未结束
MARKER_START = "•▲◆▶▪■"
TERMINAL_PUNCT = "。！？；：，、）】》”」:"
SENTENCE_END = "。！？；）】》”」"
NEW_BLOCK_RE = re.compile(r"^(?:[A-Z]\s|\*|\d+\.|V\d|WCW|FAQ|问[：:]|答[：:]|校注附录|附录\d)")
LABEL_RE = re.compile(r"^(?:V?\d+(?:\.\d+)?\s*(?:FAQ|勘误|更新)?|WCW(?:FAQ)?|问|答|注)\s*[：:]?$")
PINYIN_REF_RE = re.compile(r"^[A-Z]\s+[\u4e00-\u9fff]{1,8}(?:x|\+)?\s*[：:]")
APPENDIX_RE = re.compile(r"^校注附录\d")
NUM_HEAD_RE = re.compile(r"^\d{1,2}\.[^\d\s]")
OP_HEAD_RE = re.compile(r"^(?:关键|击杀|战术|主要)行动op$")
BLOCK_KINDS = {"h2", "h3", "p", "li", "note", "faq", "update", "warn", "ref", "img"}


# ───────────────────────── 路径 / 配置 ─────────────────────────

def load_config() -> dict:
    try:
        with open(CONFIG_PATH, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return {}


def find_pdf(cfg: dict) -> str:
    cand = cfg.get("core_rules_pdf")
    if cand and os.path.exists(cand):
        return cand
    fallback_dir = os.path.join(os.path.dirname(ROOT), "人工汉化总规")
    if os.path.isdir(fallback_dir):
        cands = [os.path.join(fallback_dir, n) for n in os.listdir(fallback_dir)
                 if n.lower().endswith(".pdf") and "杀戮小队" in n]
        if cands:
            # 取修改时间最新的总规 PDF（同一目录可能留着旧版）
            return max(cands, key=os.path.getmtime)
    raise SystemExit(
        "找不到总规 PDF：请在 config/paths.local.json 填 core_rules_pdf（参考 paths.example.json）"
    )


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_title(text: str) -> str:
    """书签标题与版面标题比对：去掉全部空白即可（例如「转移 1AP」↔「转移1AP」）。"""
    return re.sub(r"\s+", "", text or "")


VERSION_RE = re.compile(r"版本[：:]\s*[Vv]?\s*(\d+(?:\.\d+)+)")


def toc_title_pages(doc) -> dict[str, set[int]]:
    """书签标题（去空白）→ 书签页码集合；同名标题（如「操作舱门 1AP」出现两次）保留全部页。"""
    pages: dict[str, set[int]] = {}
    for _level, title, page in doc.get_toc(simple=True):
        pages.setdefault(norm_title(title), set()).add(page)
    return pages


def is_toc_title_on_page(norm: str, page_no: int, title_pages: dict[str, set[int]]) -> bool:
    """书签标题出现在其书签页（或下一页，书签定位允许 page..page+1）才算标题行，
    避免正文里的同名单词（如「有效目标」）被误切。"""
    pages = title_pages.get(norm)
    return bool(pages) and (page_no in pages or (page_no - 1) in pages)


def split_block_by_toc(title_pages: dict[str, set[int]], page_no: int, block: dict) -> list[dict]:
    """新版 PDF 有时把上一段正文和标题排进同一个 PDF 文本块：
    「…玩家特工可以执行以下通用行动。／碉堡争斗1AP」「答：不放置。／校注附录1-…」。
    逐行扫描，遇到书签标题行就另起一项，避免标题被吞进上一段正文、书签定位落进「按页兜底」。
    其余块原样返回。"""
    lines = block.get("lines", [])
    if len(lines) < 2:
        return [block]
    groups: list[list[dict]] = []
    cur: list[dict] = []
    cur_text = ""
    for line in lines:
        line_text = "".join(s.get("text", "") for s in line.get("spans", []))
        if cur:
            line_norm = norm_title(line_text)
            cur_norm = norm_title(cur_text)
            if ((line_norm and is_toc_title_on_page(line_norm, page_no, title_pages))
                    or (cur_norm and is_toc_title_on_page(cur_norm, page_no, title_pages))):
                groups.append(cur)
                cur, cur_text = [], ""
        cur.append(line)
        cur_text += line_text
    if cur:
        groups.append(cur)
    if len(groups) == 1:
        return [block]
    out: list[dict] = []
    for g in groups:
        sub = dict(block)
        sub["lines"] = g
        sub["bbox"] = [min(l["bbox"][0] for l in g), min(l["bbox"][1] for l in g),
                       max(l["bbox"][2] for l in g), max(l["bbox"][3] for l in g)]
        out.append(sub)
    return out


def detect_version(doc) -> str:
    """从封面后的版本页解析版本号（如「版本：V12.1」→ v12.1）；解析不到用 VERSION_FALLBACK。"""
    for pno in range(min(4, len(doc))):
        m = VERSION_RE.search(doc[pno].get_text("text"))
        if m:
            return "v" + m.group(1)
    return VERSION_FALLBACK


# ───────────────────────── 版面行 / 块 ─────────────────────────

def clean_line(line: dict) -> tuple[list[str], list[str]]:
    """把一行 span 展平成字符+样式类（规则与 extract_zh.block_chars 一致）。"""
    chars: list[str] = []
    classes: list[str] = []
    for span in line.get("spans", []):
        t = span.get("text", "")
        if not t:
            continue
        cls = ez.color_class(span.get("color", 0)) + ez.font_class(span.get("font", ""), span.get("flags", 0))
        for ch in t:
            if ch in ez.BULLET_GLYPHS:
                ch = "\u2022"
            elif ch in ez.SPACE_LIKE:
                ch = " "
            elif unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs"):
                continue
            chars.append(ch)
            classes.append(cls)
    while chars and chars[0].isspace():
        chars.pop(0)
        classes.pop(0)
    while chars and chars[-1].isspace():
        chars.pop()
        classes.pop()
    out_c: list[str] = []
    out_cls: list[str] = []
    for ch, cls in zip(chars, classes):
        if ch == " " and out_c and out_c[-1] == " ":
            continue
        out_c.append(ch)
        out_cls.append(cls)
    return out_c, out_cls


def make_text_item(page_no: int, block: dict) -> dict | None:
    lines = block.get("lines", [])
    if not lines:
        return None
    chars: list[str] = []
    classes: list[str] = []
    nlines = 0
    for line in lines:
        lc, lcl = clean_line(line)
        if not lc:
            continue
        nlines += 1
        if chars and lc:
            last, first = chars[-1], lc[0]
            if last.isascii() and last.isalnum() and first.isascii() and first.isalnum():
                chars.append(" ")
                classes.append("")
        chars.extend(lc)
        classes.extend(lcl)
    if not chars:
        return None
    text, runs = ez.chars_to_text_runs(chars, classes)
    sizes = [s.get("size", 0) for line in lines for s in line.get("spans", [])]
    return {
        "type": "text",
        "page": page_no,
        "bbox": [round(v, 1) for v in block["bbox"]],
        "x0": round(lines[0]["bbox"][0], 1),
        "y0": round(block["bbox"][1], 1),
        "y1": round(block["bbox"][3], 1),
        "x1": round(block["bbox"][2], 1),
        "last_x1": round(lines[-1]["bbox"][2], 1),
        "size": round(max(sizes), 1) if sizes else BODY_FALLBACK,
        "line_count": nlines,
        "text": text,
        "runs": runs,
    }


def append_runs(para: dict, text: str, runs: list, sep: str) -> None:
    off = len(para["text"]) + len(sep)
    if sep:
        if para["runs"]:
            para["runs"][-1][1] = para["runs"][-1][1] + len(sep)
        else:
            para["runs"].append([0, len(sep), ""])
    para["text"] += sep + text
    for s, e, c in runs:
        s += off
        e += off
        if para["runs"] and para["runs"][-1][2] == c and para["runs"][-1][1] == s:
            para["runs"][-1][1] = e
        else:
            para["runs"].append([s, e, c])


def should_merge(para: dict, it: dict) -> bool:
    gap = it["y0"] - para["y1"]
    if not (-2.0 <= gap <= 9.0):
        return False
    if abs(it["size"] - para["size"]) > SIZE_TOL:
        return False
    if not (para["x0"] - 40.0 <= it["x0"] <= para["x0"] + 40.0):
        return False
    text = it["text"]
    if not text or text[0] in MARKER_START:
        return False
    if NEW_BLOCK_RE.match(text):
        return False
    prev_text = para["text"]
    last_char = prev_text[-1] if prev_text else ""
    prev_full = para["last_x1"] >= RIGHT_MARGIN - FULL_TOL
    prev_full_weak = (para["last_x1"] >= RIGHT_MARGIN - FULL_TOL_WEAK
                      and last_char not in SENTENCE_END)
    label_like = len(prev_text) <= 20 and (prev_text.endswith(("：", ":")) or LABEL_RE.match(prev_text))
    cont_punct = last_char in "，、；"
    if not (prev_full or prev_full_weak or label_like or cont_punct):
        return False
    prev_dom = ez.dominant_color(para)
    next_dom = ez.dominant_color(it)
    last_color = "".join(ch for ch in para["runs"][-1][2] if ch in "nrua") if para["runs"] else ""
    if next_dom and next_dom != prev_dom and last_color != next_dom:
        return False
    return True


def merge_page_items(page_items: list[dict]) -> list[dict]:
    out: list[dict] = []
    para: dict | None = None

    def flush() -> None:
        nonlocal para
        if para is not None:
            out.append(para)
            para = None

    for it in page_items:
        if it["type"] == "img":
            flush()
            out.append(it)
            continue
        if para is None:
            para = dict(it)
            para["runs"] = [list(r) for r in it["runs"]]
            continue
        if should_merge(para, it):
            last = para["text"][-1] if para["text"] else ""
            first = it["text"][0]
            sep = " " if (last.isascii() and last.isalnum() and first.isascii() and first.isalnum()) else ""
            append_runs(para, it["text"], it["runs"], sep)
            para["y1"] = it["y1"]
            para["last_x1"] = it["last_x1"]
            para["x1"] = max(para["x1"], it["x1"])
            para["line_count"] += it["line_count"]
            para["size"] = max(para["size"], it["size"])
            continue
        flush()
        para = dict(it)
        para["runs"] = [list(r) for r in it["runs"]]
    flush()
    return out


def extract_items(doc, title_pages: dict[str, set[int]] | None = None) -> list[dict]:
    """逐页：文本块（块内多行合并）→ 段落合并；再按页面位置穿插图片，得到阅读顺序。"""
    title_pages = title_pages or {}
    items: list[dict] = []
    for pno, page in enumerate(doc):
        page_items: list[dict] = []
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            for sub in split_block_by_toc(title_pages, pno + 1, b):
                it = make_text_item(pno + 1, sub)
                if it:
                    page_items.append(it)
        seen: set = set()
        for info in page.get_image_info(xrefs=True):
            x0, y0, x1, y1 = [round(v, 1) for v in info["bbox"]]
            w, h = round(x1 - x0, 1), round(y1 - y0, 1)
            if w < 36 or h < 8:  # 小图标（宽 < 40pt 阈值内）跳过，由审计登记
                continue
            key = (info["xref"], x0, y0, x1, y1)
            if key in seen:
                continue
            seen.add(key)
            page_items.append({
                "type": "img", "page": pno + 1, "bbox": [x0, y0, x1, y1],
                "x0": x0, "y0": y0, "y1": y1, "xref": info["xref"],
                "w": w, "h": h, "px_w": info["width"], "px_h": info["height"],
            })
        # 本 PDF 只有印刷目录（p5/p6）是双栏：按「左栏自上而下 → 右栏自上而下」排序；
        # 其余页面（含 p93/p94 的对照表）按行阅读（同一行内按 x 排序，项目符号在前）。
        toc_like = sum(1 for it in page_items
                       if it["type"] == "text" and 10.8 <= it["size"] <= 11.4)
        if toc_like >= 8:
            # 印刷目录页：双栏排序后每行独立成块，不参与段落合并
            page_items.sort(key=lambda it: (0 if it["x0"] < 300 else 1, it["y0"], it["x0"]))
            items.extend(page_items)
        else:
            page_items.sort(key=lambda it: (round(it["y0"] / 2.0), it["x0"]))
            items.extend(merge_page_items(page_items))
    return items


# ───────────────────────── 页码噪音 ─────────────────────────

def is_page_number_item(it: dict) -> bool:
    if it.get("type") != "text":
        return False
    t = it["text"].strip()
    if not t.isdigit() or len(t) > 3:
        return False
    if int(t) != it["page"]:
        return False
    if it["size"] > 9.5:          # 页码字号固定 9.0
        return False
    return it["y0"] > 740.0       # 页脚居中（y≈769）


# ───────────────────────── 段落合并 → 块 ─────────────────────────

def strip_bullet(text: str, runs: list) -> tuple[str, list]:
    n = 0
    while n < len(text) and (text[n] == "\u2022" or text[n].isspace()):
        n += 1
    if n == 0:
        return text, runs
    new_runs: list = []
    for s, e, c in runs:
        s2, e2 = max(0, s - n), max(0, e - n)
        if e2 <= s2:
            continue
        if new_runs and new_runs[-1][2] == c and new_runs[-1][1] == s2:
            new_runs[-1][1] = e2
        else:
            new_runs.append([s2, e2, c])
    return text[n:], new_runs


def heading_by_layout(it: dict, gap: float, body: float) -> bool:
    if it["size"] > body + 0.7:
        return False
    if it["line_count"] != 1:
        return False
    text = it["text"].strip()
    if not text or len(text) > 30:
        return False
    if text[-1] in TERMINAL_PUNCT:
        return False
    if text[0] in MARKER_START or text.startswith(("（", "《", "“", "「")):
        return False
    if re.search(r"[。！？；：，]$", text):
        return False
    return gap > 12.0


def heading_numeric(text: str, x0: float) -> bool:
    """「1.先手权」「2.特工属性:」这类 9.9 号小标题；只认左页边（x0≈54）的编号行，
    缩进的编号子项（附录流程、列表）不算标题。"""
    if x0 >= 60.0:
        return False
    if not NUM_HEAD_RE.match(text) or len(text) > 24:
        return False
    return text[-1] not in "。！？；，、）】》”」"


def annotation_kind_core(block: dict) -> str:
    """颜色语义：绿=校注、紫=WCW 更新、红=FAQ/勘误/更新；红字里再按文字细分 faq/update/warn。"""
    s = set()
    for r in block.get("runs", []):
        s.update(r[2])
    text = block.get("text", "")
    low = text.lower()
    if "n" in s:
        return "note"
    if "u" in s:
        return "update"
    if "更新" in text:
        return "update"
    if any(k in low for k in ("勘误", "faq", "问:", "问：", "答:", "答：", "错译")):
        return "faq"
    return "warn"


def make_block(it: dict, prev_bottom: float | None, body: float, pending_bullet: bool,
               allow_ref: bool) -> dict:
    page = it["page"]
    gap = (it["y0"] - prev_bottom) if prev_bottom is not None else 0.0
    text = it["text"]
    runs = [list(r) for r in it["runs"]]
    level = 0
    if pending_bullet or text.startswith("\u2022"):
        text, runs = strip_bullet(text, runs)
        level = 1 if it["x0"] < 60 else 2
        return {"k": "li", "text": text, "runs": runs, "page": page, "level": level}
    if it["size"] >= body + SIZE_H2:
        return {"k": "h2", "text": text, "runs": runs, "page": page}
    if it["size"] >= body + SIZE_H3 and len(text) <= 30:
        return {"k": "h3", "text": text, "runs": runs, "page": page}
    if APPENDIX_RE.match(text) and len(text) <= 24 and "..." not in text:
        return {"k": "h2", "text": text, "runs": runs, "page": page}
    if ez.is_annotation(it):
        kind = annotation_kind_core(it)
        return {"k": kind, "text": text, "runs": runs, "page": page}
    if OP_HEAD_RE.match(text) or heading_numeric(text, it["x0"]) or heading_by_layout(it, gap, body):
        return {"k": "h3", "text": text, "runs": runs, "page": page}
    if allow_ref and PINYIN_REF_RE.match(text):
        return {"k": "ref", "text": text, "runs": runs, "page": page}
    return {"k": "p", "text": text, "runs": runs, "page": page}


def blockify(items: list[dict], body: float, sink, start_bottom: float | None = None,
             allow_ref: bool = False) -> list[dict]:
    blocks: list[dict] = []
    prev_bottom = start_bottom
    pending_bullet = False
    for it in items:
        if it["type"] == "img":
            fn = sink.save(it, "fig")
            blocks.append({"k": "img", "role": "figure", "file": fn, "page": it["page"],
                           "w": it["px_w"], "h": it["px_h"]})
            prev_bottom = it["y1"]
            pending_bullet = False
            continue
        text = it["text"]
        if text.replace("\u2022", "").strip() == "":
            pending_bullet = True
            prev_bottom = it["y1"]
            continue
        b = make_block(it, prev_bottom, body, pending_bullet, allow_ref)
        pending_bullet = False
        if b["k"] != "img" and not b["text"].strip():
            prev_bottom = it["y1"]
            continue
        blocks.append(b)
        prev_bottom = it["y1"]
    return blocks


def block_single_color(b: dict) -> str:
    """文字块若通体只有一种颜色（n/r/u/a），返回该类；否则返回空串。"""
    if b.get("k") == "img":
        return ""
    cnt: Counter = Counter()
    for r in b.get("runs", []):
        c = "".join(ch for ch in r[2] if ch in "nrua")
        cnt[c] += r[1] - r[0]
    colors = {c for c, n in cnt.items() if c and n > 0}
    return colors.pop() if len(colors) == 1 else ""


def append_block(prev: dict, b: dict) -> None:
    off = len(prev["text"])
    prev["text"] += b["text"]
    for s, e, c in b["runs"]:
        s += off
        e += off
        if prev["runs"] and prev["runs"][-1][2] == c and prev["runs"][-1][1] == s:
            prev["runs"][-1][1] = e
        else:
            prev["runs"].append([s, e, c])


FRAGMENT_RE = re.compile(r"^(?:[）)】」”]+|\d{2,4})$")


def merge_pdf_fragments(blocks: list[dict]) -> list[dict]:
    """版式噪音补丁：图片/表格把句子截断时，会留下「）」「2025」这类颜色碎块。
    只认两种碎块（闭合括号、纯年份数字）；通体一种颜色、与最近的前文块同色、
    同页且前文未以句末标点结尾时，并回前文。其余颜色块一律保留。"""
    out: list[dict] = []
    for b in blocks:
        if b["k"] == "img":
            out.append(b)
            continue
        color = block_single_color(b)
        prev = None
        for cand in reversed(out):
            if cand["k"] != "img":
                prev = cand
                break
        if (color and prev is not None and FRAGMENT_RE.match(b["text"].strip())
                and prev["page"] == b["page"]
                and block_single_color(prev) == color
                and prev["text"] and prev["text"][-1] not in SENTENCE_END):
            append_block(prev, b)
            continue
        out.append(b)
    return out


# ───────────────────────── 板块切分 ─────────────────────────

def locate_sections(items: list[dict], toc: list[list]) -> tuple[list[int], list[bool], list[dict]]:
    starts: list[int] = []
    exact: list[bool] = []
    fallback: list[dict] = []
    pos = 0
    for lvl, title, page in toc:
        nt = norm_title(title)
        found = None
        for j in range(pos, len(items)):
            it = items[j]
            if it["page"] < page:
                continue
            if it["page"] > page + 1:
                break
            if it["type"] == "text" and norm_title(it["text"]) == nt:
                found = j
                break
        ok = found is not None
        if found is None:
            for j in range(pos, len(items)):
                if items[j]["page"] >= page:
                    found = j
                    break
            fallback.append({"title": title, "page": page})
        if found is None:
            found = pos
        starts.append(found)
        exact.append(ok)
        pos = found + 1
    return starts, exact, fallback


def build_sections(items: list[dict], toc: list[list], starts: list[int], exact: list[bool],
                   body: float, sink) -> tuple[list[dict], list[dict]]:
    sections: list[dict] = []
    consumed: list[dict] = []
    end = len(items)
    bounds = starts + [end]
    if starts[0] > 0:
        blocks = merge_pdf_fragments(blockify(items[:starts[0]], body, sink))
        sections.append({"id": "s-0", "level": 1, "title": "封面、修订记录与目录",
                         "page": 1, "blocks": blocks})
    for idx, (lvl, title, page) in enumerate(toc):
        start = starts[idx]
        stop = bounds[idx + 1]
        start_bottom = None
        if exact[idx]:
            title_item = items[start]
            consumed.append({"page": title_item["page"], "text": title_item["text"]})
            start_bottom = title_item["y1"]
            content = items[start + 1:stop]
        else:
            content = items[start:stop]
        allow_ref = norm_title(title) == norm_title("武器规则-拼音排序")
        blocks = merge_pdf_fragments(
            blockify(content, body, sink, start_bottom=start_bottom, allow_ref=allow_ref))
        sections.append({"id": "s-%d" % (idx + 1), "level": lvl, "title": title,
                         "page": page, "blocks": blocks})
    return sections, consumed


# ───────────────────────── 审计 / 自检 ─────────────────────────

def build_audit(doc, items_all: list[dict], sections: list[dict], consumed: list[dict],
                page_numbers: list[dict], image_stats: dict, body: float) -> tuple[dict, dict]:
    by_page_blocks: dict[int, list[str]] = {}
    for sec in sections:
        for b in sec["blocks"]:
            if b["k"] == "img":
                continue
            by_page_blocks.setdefault(b["page"], []).append(ez.normalize_for_audit(b["text"]))
    by_page_titles: dict[int, list[str]] = {}
    for t in consumed:
        by_page_titles.setdefault(t["page"], []).append(ez.normalize_for_audit(t["text"]))
    dropped_by_page: dict[int, str] = {}
    for it in page_numbers:
        dropped_by_page[it["page"]] = it["text"].strip()
    problems: list[dict] = []
    total = 0
    for pno, page in enumerate(doc):
        p = pno + 1
        original = Counter(ez.normalize_for_audit(page.get_text("text")))
        dropped = dropped_by_page.get(p, "")
        if dropped:
            original.subtract(Counter(dropped))
        extracted = Counter("".join(by_page_blocks.get(p, []) + by_page_titles.get(p, [])))
        total += max(0, sum(original.values()))
        if original != extracted:
            diff = (original - extracted) + (extracted - original)
            problems.append({
                "page": p,
                "pdf_chars": sum(original.values()),
                "json_chars": sum(extracted.values()),
                "char_diff": {ch: n for ch, n in list(diff.items())[:12]},
            })
        original.clear()
    audit = {
        "text_pages": len(doc),
        "text_chars": total,
        "page_char_mismatch": problems,
        "page_numbers_dropped": {
            "count": len(page_numbers),
            "pages": [it["page"] for it in page_numbers],
        },
        "images_in_pdf": image_stats["in_pdf"],
        "images_kept": image_stats["kept_blocks"],
        "images_placements": image_stats["placements"],
        "images_files": image_stats["files"],
        "images_skipped": image_stats["skipped"],
        "images_note": image_stats["note"],
    }
    return audit, {"by_page_blocks": by_page_blocks}


def validate_json(path: str, sections: list[dict], toc: list[list], audit: dict, asset_dir: str) -> list[str]:
    problems: list[str] = []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("schema") != SCHEMA:
        problems.append("schema 不是 %s" % SCHEMA)
    if len(data.get("toc", [])) != len(toc):
        problems.append("toc 条数 %d != %d" % (len(data.get("toc", [])), len(toc)))
    secs = data.get("sections", [])
    for sec in secs:
        if not isinstance(sec.get("blocks"), list):
            problems.append("%s 缺 blocks 数组" % sec.get("id"))
            continue
        for b in sec["blocks"]:
            k = b.get("k")
            if k not in BLOCK_KINDS:
                problems.append("%s 出现非法 k=%r" % (sec.get("id"), k))
                continue
            if k == "img":
                if not b.get("file"):
                    problems.append("%s 图片块缺 file" % sec.get("id"))
                elif not os.path.exists(os.path.join(asset_dir, b["file"])):
                    problems.append("%s 图片不存在：%s" % (sec.get("id"), b["file"]))
                if not b.get("w") or not b.get("h"):
                    problems.append("%s 图片块缺 w/h" % sec.get("id"))
                continue
            text = b.get("text", "")
            if not text.strip():
                problems.append("%s 出现空文字块（page %s）" % (sec.get("id"), b.get("page")))
            runs = b.get("runs", [])
            if not runs:
                problems.append("%s 文字块缺 runs（page %s）" % (sec.get("id"), b.get("page")))
                continue
            pos = 0
            for r in runs:
                if len(r) != 3 or not (isinstance(r[0], int) and isinstance(r[1], int)):
                    problems.append("%s runs 结构错误：%r" % (sec.get("id"), r))
                    break
                if r[0] != pos or r[1] <= r[0]:
                    problems.append("%s runs 不连续：%r（期望起点 %d）" % (sec.get("id"), r, pos))
                    break
                if any(ch not in "nruabi" for ch in r[2]):
                    problems.append("%s runs 出现未知样式 %r" % (sec.get("id"), r[2]))
                    break
                pos = r[1]
            if pos != len(text):
                problems.append("%s runs 覆盖 %d 字 != text %d 字（page %s）"
                                % (sec.get("id"), pos, len(text), b.get("page")))
            if k == "li" and b.get("level") not in (1, 2):
                problems.append("%s li 缺 level" % sec.get("id"))
    if audit["page_char_mismatch"]:
        problems.append("逐页文本审计不一致 %d 页" % len(audit["page_char_mismatch"]))
    return problems


# ───────────────────────── 主流程 ─────────────────────────

def dump_text(sections: list[dict], path: str) -> None:
    lines: list[str] = []
    for sec in sections:
        lines.append("")
        lines.append("=" * 70)
        lines.append("# %s  [%s] L%d p%d  blocks=%d" % (sec["title"], sec["id"], sec["level"], sec["page"], len(sec["blocks"])))
        lines.append("=" * 70)
        for b in sec["blocks"]:
            if b["k"] == "img":
                lines.append("[img] %s p%d %sx%s" % (b["file"], b["page"], b["w"], b["h"]))
            else:
                extra = " lv%s" % b.get("level") if b["k"] == "li" else ""
                lines.append("[%s%s] (p%d) %s" % (b["k"], extra, b["page"], b["text"]))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main() -> None:
    cfg = load_config()
    pdf_path = find_pdf(cfg)
    doc = fitz.open(pdf_path)
    fn = os.path.basename(pdf_path)
    version = detect_version(doc)
    print("PDF:", pdf_path)
    print("版本:", version, "| 页数:", len(doc), "| 书签:", len(doc.get_toc(simple=True)))

    os.makedirs(ASSET_DIR, exist_ok=True)
    for old in os.listdir(ASSET_DIR):
        if old.startswith("fig-"):
            try:
                os.remove(os.path.join(ASSET_DIR, old))
            except OSError:
                pass
    sink = ez.AssetSink(doc, ASSET_DIR)

    toc = doc.get_toc(simple=True)
    items_all = extract_items(doc, toc_title_pages(doc))
    page_numbers = [it for it in items_all if is_page_number_item(it)]
    pn_pages = Counter(it["page"] for it in page_numbers)
    items = [it for it in items_all if not is_page_number_item(it)]

    body = ez.body_size(items_all)
    starts, exact, fallback = locate_sections(items, toc)
    sections, consumed = build_sections(items, toc, starts, exact, body, sink)

    # 图片统计
    image_stats = {
        "in_pdf": sum(len(page.get_images(full=True)) for page in doc),
        "placements": sum(len(page.get_image_info(xrefs=True)) for page in doc),
        "kept_blocks": sum(1 for sec in sections for b in sec["blocks"] if b["k"] == "img"),
        "files": len([f for f in os.listdir(ASSET_DIR) if f.startswith("fig-")]),
        "skipped": [],
        "note": "",
    }
    skipped_detail = []
    for pno, page in enumerate(doc):
        seen = set()
        for info in page.get_image_info(xrefs=True):
            x0, y0, x1, y1 = [round(v, 1) for v in info["bbox"]]
            w, h = round(x1 - x0, 1), round(y1 - y0, 1)
            if w < 36 or h < 8:
                key = (info["xref"], x0, y0)
                if key in seen:
                    continue
                seen.add(key)
                skipped_detail.append({"page": pno + 1, "xref": info["xref"], "w": w, "h": h})
    image_stats["skipped"] = skipped_detail
    image_stats["note"] = (
        "PDF 内共 %d 个图像引用 / %d 处放置；宽<36pt 的小图标 %d 处未导出；"
        "%d 张图在同一页复用（同 xref 只导出一个文件）。"
        % (image_stats["in_pdf"], image_stats["placements"], len(skipped_detail),
           image_stats["placements"] - len(skipped_detail) - image_stats["kept_blocks"] + 1)
    )

    audit, _ = build_audit(doc, items_all, sections, consumed, page_numbers, image_stats, body)

    data = {
        "schema": SCHEMA,
        "source": {"kind": SOURCE_KIND, "file": fn, "version": version,
                   "sha256": file_sha256(pdf_path), "pages": len(doc)},
        "meta": {"title": META_TITLE, "version": version},
        "toc": [{"id": "s-%d" % (i + 1), "level": lvl, "title": title, "page": page}
                for i, (lvl, title, page) in enumerate(toc)],
        "sections": sections,
        "audit": audit,
    }
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))

    problems = validate_json(JSON_PATH, sections, toc, audit, ASSET_DIR)

    # 统计打印
    kinds = Counter(b["k"] for sec in sections for b in sec["blocks"])
    n_blocks = sum(kinds.values())
    empty_sections = [sec["id"] for sec in sections if not sec["blocks"]]
    print("板块:", len(sections), "（书签 %d + 前置 %d）" % (len(toc), len(sections) - len(toc)))
    print("块:", n_blocks, "| 类型:", dict(sorted(kinds.items())))
    print("正文:", audit["text_chars"], "字（已剔除页码）")
    print("书签标题定位: %d/%d" % (sum(exact), len(toc)), "| 按页兜底:", fallback)
    print("页码剔除:", len(page_numbers), "页（缺页码页:", [p for p in range(1, len(doc) + 1) if pn_pages.get(p, 0) != 1], "）")
    print("图片: PDF %d 引用 / %d 处放置 -> 导出 %d 文件，块 %d；跳过小图标 %d"
          % (image_stats["in_pdf"], image_stats["placements"], image_stats["files"],
             image_stats["kept_blocks"], len(skipped_detail)))
    print("逐页审计: 异常 %d 页；JSON 自检: %s" % (len(audit["page_char_mismatch"]),
                                          "通过" if not problems else "%d 个问题" % len(problems)))
    if empty_sections:
        print("提醒: 无内容的板块:", empty_sections)
    for p in problems[:20]:
        print("  !!", p)
    for m in audit["page_char_mismatch"][:10]:
        print("  !! 审计页", m)

    dump = None
    for i, a in enumerate(sys.argv):
        if a == "--dump" and i + 1 < len(sys.argv):
            dump = sys.argv[i + 1]
    if dump:
        dump_text(sections, dump)
        print("块文本已导出:", dump)

    if audit["page_char_mismatch"] or problems:
        raise SystemExit(1)
    print("OK", JSON_PATH)


if __name__ == "__main__":
    main()
