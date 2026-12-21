# -*- coding: utf-8 -*-
"""从《人工汉化小队规则》PDF 逐字抽取为结构化 JSON。

红线（见 docs/00-定位与红线.md）：
  * 只做版式重排。正文逐字来自 PDF 文本层；插图/卡图直接取自 PDF。
  * 不翻译、不改写、不解释、不总结、不补写、不删减正文。
  * 颜色、粗体、列表、段落顺序尽量按原文件保留。
  * 每页做文本完整性比对；异常写入 audit，绝不静默丢弃。

用法：
  python tools/extract_zh.py --all
  python tools/extract_zh.py plague-marines
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import sys
import unicodedata
from collections import Counter

import pymupdf as fitz
from PIL import Image, ImageOps

from fallback_slug import choose_slug as _choose_fallback_slug
from fallback_slug import display_name as _fallback_display_name

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "paths.local.json")
OUT_BASE = os.path.join(ROOT, "data", "teams")
OCR_TMP = os.path.join(ROOT, "data", "_ocr_tmp")

def _load_slug_map() -> dict[str, str]:
    """从 config/site-teams.json 加载 PDF 文件名 → slug 映射，不 hardcode 任何队伍。"""
    cfg_path = os.path.join(ROOT, "config", "site-teams.json")
    try:
        d = json.load(open(cfg_path, encoding="utf-8-sig"))
        return {t["pdf"]: t["slug"] for t in d.get("teams", []) if t.get("pdf") and t.get("slug")}
    except Exception:
        return {}

SLUG_OVERRIDES = _load_slug_map()

BULLET_GLYPHS = set("\uf0b7\uf0a7\uf0d8\uf0fc\u2022")
SPACE_LIKE = set("\u00a0\u3000\u2028\u2029")
SECTION_LABELS = ["阵营规则", "阵营装备", "战略计谋", "交战计谋"]
# 个别队伍 PDF 用了同义/错字标题（如"交战计划"），按原意归入对应板块
SECTION_ALIASES = {
    "阵营规则": ["阵营规则"],
    "阵营装备": ["阵营装备"],
    "战略计谋": ["战略计谋", "战略计划"],
    "交战计谋": ["交战计谋", "交战计划"],
}
TABLE_WORDS = ["名称", "攻击", "命中", "伤害", "武器规则", "APL", "移动", "豁免", "耐伤", "范围", "攻击骰"]

# 总规 v12.1 p96-98「武器规则」词条（逐字取自 PDF 的行首条目名；22 条与 v12.0 相同）
CORE_RULE_LABELS = [
    "精准", "平衡", "爆炸", "残暴", "无休", "毁灭", "重型", "过热", "致命", "有限", "穿刺", "重击",
    "范围", "毫不留情", "撕裂", "集中", "追踪", "严重", "震荡", "安静", "晕眩", "洪流",
]
RULE_REF_RE = re.compile(r"^(?:\*|[A-Z]\s+)\s*([\u4e00-\u9fff]{1,8})(?:x\+?|\+)?\s*[：:]")
LABEL_REF_RE = re.compile(r"^([\u4e00-\u9fff]{1,8})(?:x\+?|\+)?\s*[：:]")


# ───────────────────────── 基础 ─────────────────────────

def load_config() -> dict:
    if not os.path.isfile(CONFIG):
        raise SystemExit(
            "找不到 config/paths.local.json\n"
            "请先复制 config/paths.example.json 为 paths.local.json，"
            "然后填写 zh_team_dir（中文人工汉化 PDF 所在目录）等路径。"
        )
    with open(CONFIG, encoding="utf-8-sig") as f:
        return json.load(f)


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "team"


def color_class(color: int) -> str:
    if color in (0, 0xFFFFFF):
        return ""
    r = (color >> 16) & 0xFF
    g = (color >> 8) & 0xFF
    b = color & 0xFF
    if g > 90 and g > r + 20 and g > b + 10:
        return "n"
    if b > 110 and 50 < r < 190 and b > g + 40:
        return "u"
    if r > 150 and 60 <= g < 175 and b < 110:
        return "a"
    if r > 150 and g < 100 and b < 120:
        return "r"
    return ""


def font_class(font: str, flags: int) -> str:
    cls = ""
    f = (font or "").lower()
    if "bold" in f or "heavy" in f or (flags & 16):
        cls += "b"
    if "italic" in f or (flags & 2):
        cls += "i"
    return cls


def block_chars(block) -> tuple[list[str], list[str]]:
    chars: list[str] = []
    classes: list[str] = []
    for line in block.get("lines", []):
        for span in line.get("spans", []):
            t = span.get("text", "")
            if not t:
                continue
            cls = color_class(span.get("color", 0)) + font_class(span.get("font", ""), span.get("flags", 0))
            chars.extend(t)
            classes.extend([cls] * len(t))
    out_chars: list[str] = []
    out_cls: list[str] = []
    for ch, cls in zip(chars, classes):
        if ch in BULLET_GLYPHS:
            ch = "\u2022"
        elif ch in SPACE_LIKE:
            ch = " "
        elif unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs"):
            continue
        out_chars.append(ch)
        out_cls.append(cls)
    while out_chars and out_chars[0].isspace():
        out_chars.pop(0)
        out_cls.pop(0)
    while out_chars and out_chars[-1].isspace():
        out_chars.pop()
        out_cls.pop()
    final_chars, final_cls = [], []
    for ch, cls in zip(out_chars, out_cls):
        if ch == " " and final_chars and final_chars[-1] == " ":
            continue
        final_chars.append(ch)
        final_cls.append(cls)
    return final_chars, final_cls


def chars_to_text_runs(chars: list[str], classes: list[str]) -> tuple[str, list[list]]:
    # 相邻同 class 合并成单个区间，避免逐字 span
    runs: list[list] = []
    for i, cls in enumerate(classes):
        if not runs or runs[-1][2] != cls:
            runs.append([i, i + 1, cls])
        else:
            runs[-1][1] = i + 1
    return "".join(chars), runs


def normalize_runs(runs: list[list]) -> list[list]:
    """把 runs 规范化：按 start 排序、相邻重叠去重、相同 class 的相邻区间合并。"""
    if not runs:
        return []
    out: list[list] = []
    for r in sorted(runs, key=lambda x: (x[0], x[1])):
        s, e, cls = int(r[0]), int(r[1]), str(r[2] or "")
        if e <= s:
            continue
        if out and out[-1][2] == cls and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        elif out and s < out[-1][1]:
            # 重叠但 class 不同：截断前一个
            out[-1][1] = s
            out.append([s, e, cls])
        else:
            out.append([s, e, cls])
    return [r for r in out if r[1] > r[0]]


def normalize_for_audit(text: str) -> str:
    for g in BULLET_GLYPHS:
        text = text.replace(g, "")
    text = text.replace("\u2022", "").replace("\u2028", "").replace("\u2029", "")
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs"))
    return re.sub(r"\s+", "", text)


# ───────────────────────── 版面流 ─────────────────────────

def extract_items(doc) -> list[dict]:
    items: list[dict] = []
    for pno, page in enumerate(doc):
        page_items: list[dict] = []
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            chars, classes = block_chars(b)
            if not chars:
                continue
            text, runs = chars_to_text_runs(chars, classes)
            page_items.append({
                "type": "text", "page": pno + 1,
                "bbox": [round(v, 1) for v in b["bbox"]],
                "text": text, "runs": runs,
                "size": round(max(s["size"] for l in b["lines"] for s in l["spans"]), 1),
                "line_count": len(b["lines"]),
                "full": b["bbox"][2] >= page.rect.width - 50,
                "short": (b["bbox"][2] - b["bbox"][0]) < 260,
            })
        seen: set = set()
        for info in page.get_image_info(xrefs=True):
            x0, y0, x1, y1 = [round(v, 1) for v in info["bbox"]]
            w, h = round(x1 - x0, 1), round(y1 - y0, 1)
            if w < 36 or h < 8:
                continue
            key = (info["xref"], x0, y0, x1, y1)
            if key in seen:
                continue
            seen.add(key)
            page_items.append({
                "type": "img", "page": pno + 1, "bbox": [x0, y0, x1, y1],
                "xref": info["xref"], "w": w, "h": h,
                "px_w": info["width"], "px_h": info["height"],
            })
        page_items.sort(key=lambda it: (it["bbox"][1], it["bbox"][0]))
        items.extend(merge_page_items(page_items, page))
    return items


MARKER_STARTS = "▲◆●▶•"
LINE_START_NEW_PARA = re.compile(r"^(?:[A-Z]\s|\*|\d+\.)")


def dominant_color(item: dict) -> str:
    cnt: Counter = Counter()
    for r in item.get("runs", []):
        c = "".join(ch for ch in r[2] if ch in "nrua")
        cnt[c] += r[1] - r[0]
    return cnt.most_common(1)[0][0] if cnt else ""


def merge_page_items(page_items: list[dict], page) -> list[dict]:
    """PDF 里每行常是独立文本块：按"上一行是否顶满右边距"判断段落是否继续。"""
    right = page.rect.width - 34
    out: list[dict] = []
    para: dict | None = None

    def flush():
        nonlocal para
        if para is not None:
            out.append(para)
            para = None

    for it in page_items:
        if it["type"] == "img":
            flush()
            out.append(it)
            continue
        new_item = dict(it)
        new_item["runs"] = [list(r) for r in it["runs"]]
        new_item["line_count"] = 1
        if para is not None:
            gap = new_item["bbox"][1] - para["bbox"][3]
            prev_full = para.get("full", False)
            same_size = abs(new_item["size"] - para["size"]) < 0.3
            next_dom = dominant_color(new_item)
            same_color = next_dom == dominant_color(para)
            last_color = "".join(ch for ch in para["runs"][-1][2] if ch in "nrua") if para["runs"] else ""
            color_continues = bool(last_color) and last_color == next_dom
            same_x = abs(new_item["bbox"][0] - para["bbox"][0]) <= 8
            text = new_item["text"]
            clean_start = bool(text) and text[0] not in MARKER_STARTS and not LINE_START_NEW_PARA.match(text)
            label_break = (bool(re.match(r"^(?:\d+(?:\.\d+)?|V\d+(?:\.\d+)?|WCW|26\.\d+|校对|翻译|编制|版本|下方是)", text))
                           or "比赛记录表" in text)
            short_label = bool(re.match(r"^[\u4e00-\u9fff]{1,6}[：:]", text)) and para["text"][-1:] in "。！？）)】”"
            if (-2 <= gap <= 9 and prev_full and same_size and same_x and clean_start
                    and not label_break and not short_label and (same_color or color_continues)):
                last = para["text"][-1] if para["text"] else ""
                first = text[0] if text else ""
                sep = " " if (last.isascii() and last.isalnum() and first.isascii() and first.isalnum()) else ""
                off = len(para["text"]) + len(sep)
                para["text"] = para["text"] + sep + text
                for s, e, c in new_item["runs"]:
                    s += off
                    e += off
                    if para["runs"] and para["runs"][-1][2] == c:
                        para["runs"][-1][1] = e
                    else:
                        para["runs"].append([s, e, c])
                para["bbox"][2] = max(para["bbox"][2], new_item["bbox"][2])
                para["bbox"][3] = new_item["bbox"][3]
                para["line_count"] += 1
                continue
        flush()
        para = new_item
    flush()
    return out


def body_size(items: list[dict]) -> float:
    c: Counter = Counter()
    for it in items:
        if it["type"] == "text":
            c[it["size"]] += len(it["text"])
    return c.most_common(1)[0][0] if c else 10.0


def find_headings(items: list[dict], body: float) -> dict:
    thr = body + 2.5
    found: dict[str, int] = {}
    for i, it in enumerate(items):
        if it["type"] != "text":
            continue
        t = it["text"].strip()
        if "比赛记录表" in t and "record" not in found:
            found["record"] = i
            continue
        if it["size"] < thr:
            continue
        for label in SECTION_LABELS:
            if t in SECTION_ALIASES[label] and label not in found:
                found[label] = i
        if t == "特工" and "roster" not in found:
            found["roster"] = i
        if t == "原型" and "prototypes" not in found:
            found["prototypes"] = i
    return found


def is_annotation(block: dict) -> bool:
    colors = set()
    for r in block.get("runs", []):
        c = "".join(ch for ch in r[2] if ch in "nrua")
        colors.add(c)
    return len(colors) == 1 and next(iter(colors)) in ("n", "r", "u")


def annotation_kind(block: dict) -> str:
    s = set()
    for r in block.get("runs", []):
        s.update(r[2])
    text = block.get("text", "")
    if "n" in s:
        return "note"
    if "u" in s:
        return "update"
    if "更新" in text:
        return "update"
    if any(k in text for k in ("勘误", "FAQ", "问：", "答：", "错译")):
        return "faq"
    return "warn"


def make_text_block(it: dict, prev_bottom: float | None, body: float, pending_bullet: bool) -> dict:
    text = it["text"]
    runs = it["runs"]
    x0 = it["bbox"][0]
    gap = (it["bbox"][1] - prev_bottom) if prev_bottom is not None else 0.0
    kind = "p"
    level = 0
    if pending_bullet or text.startswith("\u2022"):
        kind = "li"
        if text.startswith("\u2022"):
            text = text[1:].strip()
            runs = [[max(0, r[0] - 1), max(0, r[1] - 1), r[2]] for r in runs]
        level = 1 if x0 < 60 else 2
    elif it["size"] >= body + 4:
        kind = "h2"
    elif it["size"] >= body + 2:
        kind = "h3"
    base = {"k": kind, "text": text, "runs": runs, "page": it["page"],
            "full": it.get("full", False), "short": it.get("short", False)}
    if level:
        base["level"] = level
    title_like = (len(text) <= 30 and it["line_count"] == 1 and it.get("short", False)
                  and text[-1] not in "。；：，" and not text.startswith(("▲", "◆", "•", "●")))
    if kind == "p" and is_annotation(it):
        ann = annotation_kind(it)
        if gap > 12 and title_like and not re.match(
                r"^(?:[（(]?校注|(?:V?\d+(?:\.\d+)?|WCW|26\.\d+)?\s*(?:更新|勘误)|更新|勘误|问[:：]|答[:：]|FAQ)",
                text):
            base["k"] = "h3"
            base.pop("full", None)
            return base
        return {"k": ann, "text": text, "runs": runs, "page": it["page"]}
    if kind == "p" and gap > 12 and title_like:
        base["k"] = "h3"
        base.pop("full", None)
    return base


class AssetSink:
    def __init__(self, doc, out_dir: str):
        self.doc = doc
        self.out_dir = out_dir
        self.counter = 0
        self.by_xref: dict[tuple, str] = {}

    def save(self, item: dict, prefix: str) -> str:
        key = (item["xref"], prefix)
        if key in self.by_xref:
            return self.by_xref[key]
        self.counter += 1
        data = self.doc.extract_image(item["xref"])
        ext = data.get("ext", "png")
        fn = f"{prefix}-{self.counter:03d}.{ext}"
        with open(os.path.join(self.out_dir, fn), "wb") as f:
            f.write(data["image"])
        self.by_xref[key] = fn
        return fn


def is_rule_ref(text: str) -> bool:
    """行首是字母前缀/* 加词条名，或词条名来自总规武器规则表 → 属"武器规则速查"块。"""
    if RULE_REF_RE.match(text):
        return True
    m = LABEL_REF_RE.match(text)
    return bool(m) and m.group(1) in CORE_RULE_LABELS


def merge_ref_continuations(blocks: list[dict]) -> list[dict]:
    """ref 解释跨行被拆开时（颜色变化导致），把续行并回同一 ref 块，保证显示为一条完整说明。"""
    out: list[dict] = []
    for b in blocks:
        prev = out[-1] if out else None
        if (prev is not None and prev.get("k") == "ref" and b.get("k") == "p"
                and prev.get("page") == b.get("page")
                and len(b.get("text", "")) <= 90
                and prev.get("text", "")[-1:] not in "。！？"
                and not is_rule_ref(b.get("text", ""))
                and not b.get("text", "").startswith(("●", "▲", "◆", "•"))):
            off = len(prev["text"])
            prev["text"] = prev["text"] + b["text"]
            for s, e, c in b.get("runs", []):
                s += off
                e += off
                if prev["runs"] and prev["runs"][-1][2] == c:
                    prev["runs"][-1][1] = e
                else:
                    prev["runs"].append([s, e, c])
            continue
        out.append(b)
    return out


def blockify(items: list[dict], body: float, sink: AssetSink) -> list[dict]:
    blocks: list[dict] = []
    prev_bottom = None
    pending_bullet = False
    for it in items:
        if it["type"] == "img":
            role = "figure"
            if it["h"] < 45 and it["w"] > 250:
                role = "keybar"
            fn = sink.save(it, "fig")
            blocks.append({"k": "img", "role": role, "file": fn, "page": it["page"],
                           "w": it["px_w"], "h": it["px_h"]})
            prev_bottom = it["bbox"][3]
            continue
        if it["text"].replace("\u2022", "").strip() == "":
            pending_bullet = True
            prev_bottom = it["bbox"][3]
            continue
        b = make_text_block(it, prev_bottom, body, pending_bullet)
        pending_bullet = False
        if b["k"] in ("p", "warn", "update") and is_rule_ref(b["text"]):
            b["k"] = "ref"
        blocks.append(b)
        prev_bottom = it["bbox"][3]
    return merge_ref_continuations(blocks)


TITLE_KINDS = ("p", "warn", "update")


def split_titled(blocks: list[dict]) -> tuple[list[dict], list[dict]]:
    """把"标题 + 正文"型板块（计谋/装备）切成条目；标题判定尽量跟 PDF 版式走。"""
    intro: list[dict] = []
    items: list[dict] = []
    cur = None
    prev = None
    for b in blocks:
        text = b.get("text", "")
        is_title = b["k"] == "h3"
        if not is_title and b["k"] in TITLE_KINDS and b.get("line_count", 1) == 1 \
                and len(text) <= 30 and b.get("short", False) and text[-1:] not in "。；：，":
            if cur is None:
                is_title = True                      # 板块正文开始前的第一行短句
            elif prev is not None and b["page"] != prev["page"]:
                is_title = True                      # 新页开头的短句（跨页后重新判定标题）
        if is_title:
            if cur:
                items.append(cur)
            cur = {"name": text, "page": b["page"], "blocks": []}
            prev = b
            continue
        if b["k"] in ("h2", "p", "li", "note", "warn", "update", "faq", "ref", "img"):
            if cur is None:
                intro.append(b)
            else:
                cur["blocks"].append(b)
        prev = b
    if cur:
        items.append(cur)
    return intro, items


def promote_titles(blocks: list[dict]) -> list[dict]:
    for b in blocks:
        if b.get("k") != "p":
            continue
        txt = b.get("text", "")
        if not txt or len(txt) > 30 or b.get("line_count", 1) != 1:
            continue
        if txt[-1] in "。；：，" or txt.startswith(("▲", "◆", "•", "●")):
            continue
        b["k"] = "h3"
    return blocks


def pages_of(items: list[dict]) -> list[int]:
    seen: list[int] = []
    for it in items:
        if it["page"] not in seen:
            seen.append(it["page"])
    return seen


# ───────────────────────── OCR ─────────────────────────

OCR_ENGINE = None
OCR_CACHE_PATH = os.path.join(ROOT, "data", "ocr-cache.json")
_OCR_CACHE: dict | None = None


def ocr_cache() -> dict:
    global _OCR_CACHE
    if _OCR_CACHE is None:
        try:
            with open(OCR_CACHE_PATH, encoding="utf-8") as f:
                _OCR_CACHE = json.load(f)
        except Exception:
            _OCR_CACHE = {}
    return _OCR_CACHE


def ocr_cache_save() -> None:
    if _OCR_CACHE is not None:
        with open(OCR_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(_OCR_CACHE, f, ensure_ascii=False)


def file_sha1(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def ocr_engine():
    global OCR_ENGINE
    if OCR_ENGINE is None:
        from winrt.windows.media.ocr import OcrEngine
        OCR_ENGINE = OcrEngine.try_create_from_user_profile_languages()
    return OCR_ENGINE


def ocr_image(path: str) -> str:
    try:
        # Windows OCR is an optional aid for image-only card labels. It is not a
        # required dependency for the text-layer extraction pipeline; if WinRT
        # bindings or the OS OCR engine are unavailable, keep extracting the PDF
        # and let the normal text/record-table name matching continue.
        from winrt.windows.graphics.imaging import BitmapDecoder
        from winrt.windows.storage import FileAccessMode, StorageFile

        async def run():
            engine = ocr_engine()
            if engine is None:
                return ""
            f = await StorageFile.get_file_from_path_async(os.path.normpath(path))
            stream = await f.open_async(FileAccessMode.READ)
            decoder = await BitmapDecoder.create_async(stream)
            bmp = await decoder.get_software_bitmap_async()
            res = await engine.recognize_async(bmp)
            return res.text or ""

        return asyncio.run(run())
    except Exception:
        return ""


def _cjk_keep(text: str) -> str:
    text = re.sub(r"\s+", "", text)
    keep = []
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff" or ch in "·0123456789XVXIvx-SC":
            keep.append(ch)
    return "".join(keep)


def _name_candidates(raw: str) -> list[str]:
    out = []
    for line in raw.splitlines():
        cand = _cjk_keep(line)
        if 2 <= len(cand) <= 20 and any("\u4e00" <= ch <= "\u9fff" for ch in cand) \
                and not any(tw in cand for tw in TABLE_WORDS):
            out.append(cand)
    return out


def ocr_card_name(path: str) -> str:
    """卡面名字：白字压暗底，二值化后 OCR；多区域/多阈值投票。"""
    sha = file_sha1(path)
    cache = ocr_cache()
    hit = cache.get(sha, {}).get("card")
    if hit is not None:
        hit = re.sub(r"^[0-9\s]+", "", hit)
        return re.sub(r"[0-9\s]+$", "", hit) if re.search(r"[\u4e00-\u9fff]", hit) else hit
    im = Image.open(path).convert("RGB")
    w, h = im.size
    os.makedirs(OCR_TMP, exist_ok=True)
    region1 = (0.0, 0.0, 0.72, 0.42)
    region2 = (0.0, 0.02, 0.62, 0.34)
    plan = [(region1, 4, 180), (region1, 4, 210), (region1, 3, 190), (region1, 3, 220),
            (region2, 4, 180), (region2, 4, 210)]
    votes: Counter = Counter()
    for idx, ((rx0, ry0, rx1, ry1), scale, thr) in enumerate(plan):
        crop = im.crop((int(rx0 * w), int(ry0 * h), int(rx1 * w), int(ry1 * h)))
        gray = ImageOps.grayscale(crop)
        tmp = os.path.join(OCR_TMP, f"card-{os.getpid()}-{idx}.png")
        bw = gray.point(lambda p, t=thr: 255 if p > t else 0)
        bw.resize((bw.width * scale, bw.height * scale), Image.LANCZOS).save(tmp)
        raw = ocr_image(tmp)
        try:
            os.remove(tmp)
        except OSError:
            pass
        for cand in _name_candidates(raw):
            votes[cand] += 1
    name = max(votes.items(), key=lambda kv: (kv[1], len(kv[0])))[0] if votes else ""
    name = re.sub(r"^[0-9\s]+", "", name)
    if re.search(r"[\u4e00-\u9fff]", name):
        name = re.sub(r"[0-9\s]+$", "", name)
    cache.setdefault(sha, {})["card"] = name
    ocr_cache_save()
    return name


def ocr_keywords(path: str) -> str:
    sha = file_sha1(path)
    cache = ocr_cache()
    hit = cache.get(sha, {}).get("kw")
    if hit is not None:
        return hit
    im = Image.open(path).convert("RGB")
    gray = ImageOps.grayscale(im)
    os.makedirs(OCR_TMP, exist_ok=True)
    tmp = os.path.join(OCR_TMP, f"kw-{os.getpid()}.png")
    gray.resize((gray.width * 2, gray.height * 2), Image.LANCZOS).save(tmp)
    text = re.sub(r"\s+", "", ocr_image(tmp) or "")
    try:
        os.remove(tmp)
    except OSError:
        pass
    cache.setdefault(sha, {})["kw"] = text
    ocr_cache_save()
    return text


# ───────────────────────── 记录表 ─────────────────────────

GROUP_KEYS = ("请勾选", "请填写", "计分表", "阵营规则-")


def classify_record_group(text: str) -> str:
    if "计分" in text:
        return "score"
    if "请勾选" in text or "特工：" in text or "请填写特工" in text:
        return "check"
    if "请填写" in text:
        return "text"
    return "check"


def build_record(items: list[dict], body: float, sink: AssetSink) -> dict:
    if not items:
        return {"title": "", "tables": []}
    title = ""
    rest: list[dict] = []
    started = False
    for it in items:
        if it["type"] == "text" and "比赛记录表" in it["text"] and not started:
            title = it["text"].strip()
            started = True
            continue
        if started:
            rest.append(it)
    tables: list[dict] = []
    per_side_last: dict[tuple, dict] = {}
    texts_by_page: dict[int, list[dict]] = {}
    for it in rest:
        texts_by_page.setdefault(it["page"], []).append(it)
    for page in sorted(texts_by_page):
        page_items = sorted(texts_by_page[page], key=lambda it: (it["bbox"][1], it["bbox"][0]))
        prev_bottom = None
        pending_bullet = False
        for it in page_items:
            if it["type"] == "img":
                fn = sink.save(it, "fig")
                tables.append({"page": page, "side": "full", "rows": [
                    {"k": "img", "file": fn, "w": it["px_w"], "h": it["px_h"]}]})
                prev_bottom = it["bbox"][3]
                continue
            t = it["text"].strip()
            if t in ("1", "2", "3", "123", "1 2 3") or t.startswith("对战局数"):
                continue
            b = make_text_block(it, prev_bottom, body, pending_bullet)
            pending_bullet = False
            prev_bottom = it["bbox"][3]
            side = "left" if it["bbox"][0] < 285 else "right"
            key = (page, side)
            if any(k in t for k in GROUP_KEYS):
                tables.append({"page": page, "side": side,
                               "rows": [{"k": "group", "text": b["text"], "variant": classify_record_group(b["text"])}]})
                per_side_last[key] = tables[-1]
                continue
            cur = per_side_last.get(key)
            if cur is None:
                cur = {"page": page, "side": side, "rows": []}
                tables.append(cur)
                per_side_last[key] = cur
            last_group = None
            for row in reversed(cur["rows"]):
                if row["k"] == "group":
                    last_group = row
                    break
            variant = last_group["variant"] if last_group else "check"
            cur["rows"].append({"k": "row", "text": b["text"], "variant": variant})
    return {"title": title, "tables": tables}


def split_faq_from_record(record: dict) -> tuple[dict, list[dict]]:
    """新版 PDF 把 FAQ/勘误移到文末，抽取时会被并入记录表；这里拆成阵营规则附录。

    返回 (record_without_faq, faq_blocks)。页面不渲染记录表，但 FAQ 是正文的一部分，
    必须放到可渲染的板块里（逐字，不增删）。旧版 PDF 没有这个表时原样返回。
    """
    faq_tables = []
    keep = []
    for table in record.get("tables") or []:
        rows = table.get("rows") or []
        if any((r.get("text") or "").strip() == "FAQ 与勘误汇总" for r in rows):
            faq_tables.append(table)
        else:
            keep.append(table)
    if not faq_tables:
        return record, []
    blocks: list[dict] = []
    for table in faq_tables:
        page = table.get("page")
        for row in table.get("rows") or []:
            if row.get("k") != "row":
                continue
            text = (row.get("text") or "").strip()
            if not text:
                continue
            if text == "FAQ 与勘误汇总":
                if not blocks:
                    blocks.append({"k": "h2", "text": text, "page": page})
                continue
            kind = "p"
            if text == "校注":
                kind = "h3"
            elif text.startswith("校注"):
                kind = "note"
            elif len(text) <= 44 and not text.endswith("。") and any(
                    key in text for key in ("勘误", "更新", "问答", "FAQ")):
                kind = "h3"
            blocks.append({"k": kind, "text": text, "page": page})
    record["tables"] = keep
    return record, blocks


# ───────────────────────── 队伍抽取 ─────────────────────────

def guess_meta(items: list[dict], body: float) -> dict:
    meta = {"name_zh": "", "name_en": "", "subtitle": "", "version": ""}
    big = [it for it in items if it["type"] == "text" and it["size"] >= 17]
    if big:
        meta["name_zh"] = big[0]["text"].strip()
    seen_title = False
    for it in items[:60]:
        if it["type"] != "text":
            continue
        t = it["text"].strip()
        if t == meta["name_zh"]:
            seen_title = True
            continue
        if not seen_title:
            continue
        if not meta["name_en"] and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\-\'\. ]{2,}", t) and re.search(r"[A-Za-z]{3,}", t):
            meta["name_en"] = t
            continue
        if meta["name_en"] and not meta["subtitle"] and len(t) <= 22 and not t.startswith(("版本", "翻译", "校对", "编制")):
            meta["subtitle"] = t
            continue
        if t.startswith("版本") and not meta["version"]:
            m = re.search(r"[vV]\s*(\d+(?:\.\d+)?)", t)
            if m:
                meta["version"] = "v" + m.group(1)
    return meta



# ───────────────────── 特工卡（普通版式 / 重叠大卡版式） ─────────────────────

def _bbox_overlap(a, b) -> float:
    x0 = max(a[0], b[0]); y0 = max(a[1], b[1])
    x1 = min(a[2], b[2]); y1 = min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    inter = (x1 - x0) * (y1 - y0)
    area_a = max((a[2] - a[0]) * (a[3] - a[1]), 1e-6)
    area_b = max((b[2] - b[0]) * (b[3] - b[1]), 1e-6)
    return inter / min(area_a, area_b)


def _union_bbox(boxes: list[list[float]]) -> list[float]:
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


class PageRaster:
    """按页缓存 200dpi 位图，用于特殊版式卡的裁图。"""

    ZOOM = 200 / 72

    def __init__(self, doc, out_dir: str):
        self.doc = doc
        self.out_dir = out_dir
        self.cache: dict[int, Image.Image] = {}
        self.idx = 0

    def image(self, page_no: int) -> Image.Image:
        if page_no not in self.cache:
            page = self.doc[page_no - 1]
            pix = page.get_pixmap(matrix=fitz.Matrix(self.ZOOM, self.ZOOM))
            self.cache[page_no] = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return self.cache[page_no]

    def save_crop(self, page_no: int, rect_pt: tuple[float, float, float, float], prefix: str) -> dict:
        im = self.image(page_no)
        z = self.ZOOM
        x0, y0, x1, y1 = [int(round(v * z)) for v in rect_pt]
        x0 = max(0, x0); y0 = max(0, y0)
        x1 = min(im.width, x1); y1 = min(im.height, y1)
        crop = im.crop((x0, y0, x1, y1))
        self.idx += 1
        fn = f"{prefix}-{self.idx:03d}.png"
        crop.save(os.path.join(self.out_dir, fn), optimize=True)
        return {"file": fn, "page": page_no, "w": crop.width, "h": crop.height}

    def find_table_bottom(self, page_no: int, top: float, ability_top: float) -> float:
        """从能力文字上方往上找第一条整行纯白（页面底色）——那就是武器表下边界的空隙。"""
        im = self.image(page_no)
        z = self.ZOOM
        px = im.load()
        x0, x1 = int(38 * z), int(556 * z)
        y = max(int((ability_top - 1) * z), int(top * z))
        y_min = int(top * z) + int(60 * z) // 240
        step = 4
        while y > y_min:
            total = 0
            white = 0
            for x in range(x0, x1, step):
                r, g, b = px[x, y]
                total += 1
                if r >= 250 and g >= 250 and b >= 250:
                    white += 1
            if total and white / total >= 0.985:
                return y / z
            y -= 1
        return max(top + 20, ability_top - 0.5)

    def dark_frac(self, im: Image.Image, y: int, x0: int, x1: int) -> float:
        if y < 0 or y >= im.height:
            return 0.0
        px = im.load()
        n = max(1, x1 - x0)
        dark = 0
        for x in range(x0, x1, 3):
            r, g, b = px[x, y]
            if r < 90 and g < 90 and b < 90:
                dark += 1
        return dark / max(1, len(range(x0, x1, 3)))


def _find_header_top(raster: PageRaster, page_no: int, ability_top: float, floor_pt: float) -> float:
    im = raster.image(page_no)
    z = raster.ZOOM
    y_start = max(int(floor_pt * z), 0)
    y_end = min(int(ability_top * z), im.height - 1)
    x0, x1 = int(40 * z), int(300 * z)
    for y in range(y_start, y_end):
        if raster.dark_frac(im, y, x0, x1) > 0.35:
            return y / z
    return max(floor_pt, 30.0)


def _find_keyword_band(raster: PageRaster, page_no: int, top: float, bottom: float) -> tuple[float, float] | None:
    im = raster.image(page_no)
    z = raster.ZOOM
    x0, x1 = int(40 * z), int(556 * z)
    y = max(int(top * z), 0)
    y_end = min(int(bottom * z), im.height)
    band_start = None
    while y < y_end:
        dark = raster.dark_frac(im, y, x0, x1) > 0.6
        if dark and band_start is None:
            band_start = y
        elif not dark and band_start is not None:
            height_pt = (y - band_start) / z
            if 10 <= height_pt <= 60:
                return band_start / z, y / z
            band_start = None
        y += 1
    if band_start is not None:
        height_pt = (y_end - band_start) / z
        if 10 <= height_pt <= 60:
            return band_start / z, y_end / z
    return None



def _detect_header_tops(raster: "PageRaster", page_no: int, page_height: float) -> list[float]:
    """找卡头（深色姓名条）顶端：左侧深、右侧不深（关键词条是整行深色，会被排除）。"""
    im = raster.image(page_no)
    z = raster.ZOOM
    zz = raster.ZOOM
    left0, left1 = int(40 * z), int(300 * z)
    right0, right1 = int(340 * z), int(520 * z)
    y, end = int(30 * zz), int((page_height - 45) * zz)
    tops: list[float] = []
    while y < end:
        def lf(yy):
            return raster.dark_frac(im, yy, left0, left1)
        def rf(yy):
            return raster.dark_frac(im, yy, right0, right1)
        if lf(y) > 0.35:
            start = y
            while y < end and lf(y) > 0.2:
                y += 1
            if (y - start) / zz >= 28:
                tops.append(start / zz)
        y += 1
    return tops


def build_operatives_special(op_items: list[dict], doc, assets_dir: str, body: float):
    """大卡版式（官方整卡图被裁片使用）：按页面渲染定位每张卡的卡头，裁出卡头与关键词条。"""
    raster = PageRaster(doc, assets_dir)
    pages = pages_of(op_items)
    operatives: list[dict] = []
    stray: list[dict] = []
    for page_no in pages:
        page = doc[page_no - 1]
        page_items = [it for it in op_items if it["page"] == page_no]
        text_items = [it for it in page_items if it["type"] == "text"
                      and it["text"].replace("•", "").strip() != ""]
        if not text_items:
            continue
        tops = _detect_header_tops(raster, page_no, page.rect.height)
        if not tops:
            tops = [max(30.0, min(it["bbox"][1] for it in text_items) - 180)]
        tops = sorted(tops)
        # 页顶、第一张卡头之前的文字（通常是上一张卡的后续更新/校注）不能丢：接到上一张卡末尾
        leading = [it for it in text_items if it["bbox"][1] < tops[0] - 2]
        if leading:
            lead_blocks: list[dict] = []
            pb = None
            for it in leading:
                b = make_text_block(it, pb, body, False)
                lead_blocks.append(b)
                pb = it["bbox"][3]
            if operatives:
                operatives[-1]["blocks"].extend(lead_blocks)
            else:
                stray.extend(lead_blocks)
        bounds = tops + [page.rect.height - 36]
        for i, top in enumerate(tops):
            bottom = bounds[i + 1]
            region = [it for it in text_items if top - 2 <= it["bbox"][1] < bottom - 2]
            region.sort(key=lambda it: (it["bbox"][1], it["bbox"][0]))
            if not region:
                continue
            first_text_top = region[0]["bbox"][1]
            header_bottom = min(first_text_top + 12.0, top + 300.0)
            header = raster.save_crop(page_no, (36, top, 559, header_bottom), "card")
            entry = {"card": [header], "keywords_img": None, "blocks": []}
            # 关键词条：卡头之后、页底之前的深色横条
            scan_top = max(it["bbox"][3] for it in region) + 1
            band = _find_keyword_band(raster, page_no, scan_top, bottom - 2)
            if band is None:
                # 关键词条也可能在能力文字之前（个别排版），再扫卡头到页底
                band = _find_keyword_band(raster, page_no, header_bottom + 2, bottom - 2)
            if band:
                entry["keywords_img"] = raster.save_crop(page_no, (36, band[0], 559, band[1]), "kw")
            blocks: list[dict] = []
            prev_bottom = None
            pending = False
            for it in region:
                if it["text"].replace("•", "").strip() == "":
                    pending = True
                    prev_bottom = it["bbox"][3]
                    continue
                b = make_text_block(it, prev_bottom, body, pending)
                pending = False
                blocks.append(b)
                prev_bottom = it["bbox"][3]
            promote_titles(blocks)
            for b in blocks:
                if b["k"] in ("p", "warn", "update") and is_rule_ref(b["text"]):
                    b["k"] = "ref"
            entry["blocks"] = merge_ref_continuations(blocks)
            name = ocr_card_name(os.path.join(assets_dir, header["file"]))
            entry["name"] = name
            entry["name_source"] = "ocr_card" if name else "none"
            if not name:
                entry["name"] = f"特工卡 {len(operatives) + 1}"
            operatives.append(entry)
    return operatives, stray


def build_operatives(op_items: list[dict], doc, assets_dir: str, sink: AssetSink, body: float):
    """把特工区切成卡片；自动处理"同一张卡由多张切片图组成"的两类版式。"""
    imgs = [it for it in op_items if it["type"] == "img"]
    special = any(it["px_h"] > 500 and (it["px_w"] / max(it["px_h"], 1)) < 2.0 for it in imgs)
    if special:
        return build_operatives_special(op_items, doc, assets_dir, body)
    cards: list[dict] = []
    cur: dict | None = None
    prev_bottom = None
    pending_bullet = False
    stray: list[dict] = []

    def new_card():
        return {"imgs": [], "items": [], "kw_img": None, "special": False}

    def group_match(img, card) -> bool:
        if not card["imgs"]:
            return False
        if img["page"] != card["imgs"][0]["page"]:
            return False
        if any(x["xref"] == img["xref"] for x in card["imgs"]):
            return True
        union = _union_bbox([x["bbox"] for x in card["imgs"]])
        return _bbox_overlap(img["bbox"], union) > 0.35

    def flush():
        nonlocal cur
        if cur is not None:
            cards.append(cur)
            cur = None

    for it in op_items:
        if it["type"] == "img":
            w, h = it["w"], it["h"]
            if h < 45 and w > 250:
                if cur is None:
                    cur = new_card()
                cur["kw_img"] = it
                prev_bottom = it["bbox"][3]
                continue
            is_full = it["px_h"] > 500 and (it["px_w"] / max(it["px_h"], 1)) < 2.0
            if cur is not None and group_match(it, cur):
                cur["imgs"].append(it)
            else:
                flush()
                cur = new_card()
                cur["imgs"].append(it)
            if is_full:
                cur["special"] = True
            prev_bottom = it["bbox"][3]
            continue
        if it["text"].replace("•", "").strip() == "":
            pending_bullet = True
            prev_bottom = it["bbox"][3]
            continue
        b = make_text_block(it, prev_bottom, body, pending_bullet)
        pending_bullet = False
        if cur is None:
            stray.append(b)
        else:
            cur["items"].append((it, b))
        prev_bottom = it["bbox"][3]
    flush()

    special_team = any(c["special"] for c in cards)
    raster = PageRaster(doc, assets_dir) if special_team else None

    operatives: list[dict] = []
    for idx, card in enumerate(cards):
        blocks = [b for _, b in card["items"]]
        promote_titles(blocks)
        for b in blocks:
            if b["k"] in ("p", "warn", "update") and is_rule_ref(b["text"]):
                b["k"] = "ref"
        blocks = merge_ref_continuations(blocks)
        entry = {"card": [], "keywords_img": None, "blocks": blocks}
        if special_team and raster is not None:
            page_no = card["imgs"][0]["page"] if card["imgs"] else (blocks[0]["page"] if blocks else 1)
            text_tops = [it["bbox"][1] for it, _ in card["items"]]
            ability_top = min(text_tops) if text_tops else None
            if ability_top is None:
                # 没有可定位文字：退化为整张卡图
                img = max(card["imgs"], key=lambda x: x["px_w"] * x["px_h"])
                fn = sink.save(img, "card")
                entry["card"].append({"file": fn, "page": img["page"], "w": img["px_w"], "h": img["px_h"]})
            else:
                group_top = min(x["bbox"][1] for x in card["imgs"])
                header_top = _find_header_top(raster, page_no, ability_top, max(30.0, group_top - 6))
                header_bottom = min(ability_top + 12.0, (header_top + 260.0))
                if header_bottom - header_top < 12:
                    img = max(card["imgs"], key=lambda x: x["px_w"] * x["px_h"])
                    fn = sink.save(img, "card")
                    entry["card"].append({"file": fn, "page": img["page"], "w": img["px_w"], "h": img["px_h"]})
                else:
                    header = raster.save_crop(page_no, (36, header_top, 559, header_bottom), "card")
                    entry["card"].append(header)
                # 关键词条：在能力文字之后、下一张卡之前找深色横条
                page_obj = doc[page_no - 1]
                page_bottom = page_obj.rect.height - 36
                if idx + 1 < len(cards):
                    nxt = cards[idx + 1]
                    next_top = min((x["bbox"][1] for x in nxt["imgs"]), default=page_bottom)
                    if nxt["imgs"] and nxt["imgs"][0]["page"] == page_no:
                        band_bottom = max(ability_top + 20, next_top - 4)
                    else:
                        band_bottom = page_bottom
                else:
                    band_bottom = page_bottom
                all_bottoms = [it["bbox"][3] for it, _ in card["items"]]
                scan_top = max(all_bottoms) + 2 if all_bottoms else ability_top + 100
                band = _find_keyword_band(raster, page_no, scan_top, band_bottom)
                if band:
                    entry["keywords_img"] = raster.save_crop(page_no, (36, band[0], 559, band[1]), "kw")
        else:
            imgs = card["imgs"]
            headers = [x for x in imgs if x["h"] < 280]
            chosen = headers[0] if headers else (max(imgs, key=lambda x: x["px_w"] * x["px_h"]) if imgs else None)
            if chosen is not None:
                fn = sink.save(chosen, "card")
                entry["card"].append({"file": fn, "page": chosen["page"], "w": chosen["px_w"], "h": chosen["px_h"]})
            kw = card["kw_img"]
            if kw is not None:
                fn = sink.save(kw, "kw")
                entry["keywords_img"] = {"file": fn, "page": kw["page"], "w": kw["px_w"], "h": kw["px_h"]}
        name = ""
        if entry["card"]:
            name = ocr_card_name(os.path.join(assets_dir, entry["card"][0]["file"]))
        entry["name"] = name
        entry["name_source"] = "ocr_card" if name else "keyword"
        if not name:
            entry["name"] = f"特工卡 {idx + 1}"
        operatives.append(entry)
    return operatives, stray


def _norm_name(s: str) -> str:
    return re.sub(r"[\s·•,，、；;:：]", "", s or "")


def collect_record_names(record: dict) -> list[str]:
    names: list[str] = []
    for table in record.get("tables", []):
        for row in table["rows"]:
            if row.get("k") == "row" and row.get("text"):
                names.append(row["text"])
    out: list[str] = []
    seen: set[str] = set()
    for n in names:
        norm = _norm_name(n)
        if len(norm) < 2 or norm in seen:
            continue
        if re.search(r"[0-9]X|手雷|掩体|爬梯|破拆|通信|通讯装置|弹药|铁丝网|地雷|烟雾|震荡|破片|穿甲", norm):
            continue
        seen.add(norm)
        out.append(n)
    return out


def _trim_record_name(text: str) -> str:
    t = (text or "").strip()
    for sep in ("，装备", ",装备", "；装备", "，携带", "，以及", "，附带", "，", ",", "；", ";"):
        if sep in t:
            head = t.split(sep)[0].strip()
            if len(head) >= 2:
                t = head
            break
    return re.sub(r"[；;，,：:\s]+$", "", t).strip()


def operative_names_from_roster(roster_blocks: list[dict]) -> list[str]:
    """从 PDF 编成原文顺序提取领袖与可选特工名，作为图片 OCR 不可用时的回退。"""
    if not isinstance(roster_blocks, list):
        return []
    names: list[str] = []
    list_started = False
    for block in roster_blocks:
        if not isinstance(block, dict):
            continue
        text = str(block.get("text") or "").strip()
        if not text:
            continue
        if not names:
            m = re.search(r"\d+\s*名(.+?)特工", text)
            if m:
                leader = m.group(1).strip()
                if "·" in leader:
                    leader = leader.rsplit("·", 1)[-1].strip()
                if leader:
                    names.append(leader)
                    continue
        if "从以下列表中进行选择" in text:
            list_started = True
            continue
        if not list_started:
            continue
        if "除了" in text and "特工" in text:
            break
        if block.get("k") != "li":
            continue
        name = re.split(r"[，,；;]", text, maxsplit=1)[0].strip()
        if name:
            names.append(name)
    return names


def restore_operative_art(operatives: list[dict], out_dir: str) -> int:
    """重新抽取中文 PDF 时，保留 extract_art.py 写进旧 team.json 的字段（art / name_en）。

    按特工名回填；只有旧数据里有、且新数据缺的才补，避免覆盖本次抽取结果。
    返回回填的条数（0 表示无需保留或缺旧文件）。
    """
    path = os.path.join(out_dir, "team.json")
    if not os.path.isfile(path):
        return 0
    try:
        with open(path, encoding="utf-8-sig") as f:
            old = json.load(f)
    except (OSError, ValueError):
        return 0
    old_items = (((old.get("sections") or {}).get("operatives") or {}).get("items") or [])
    by_name: dict[str, dict] = {}
    for op in old_items:
        if isinstance(op, dict) and op.get("name"):
            kept = {k: op[k] for k in ("art", "name_en") if op.get(k)}
            if kept:
                by_name[str(op["name"])] = kept
    if not by_name:
        return 0
    n = 0
    for op in operatives:
        if not isinstance(op, dict):
            continue
        kept = by_name.get(str(op.get("name") or ""))
        if not kept:
            continue
        filled = False
        for key, value in kept.items():
            if not op.get(key):
                op[key] = value
                filled = True
        if filled:
            n += 1
    return n


def refine_operative_names(operatives: list[dict], record: dict, assets_dir: str,
                           roster_blocks: list[dict] | None = None) -> None:
    """名字定位：关键词/卡面 OCR 优先，完整 roster 列表按卡片顺序兜底。"""
    roster_names = operative_names_from_roster(roster_blocks or [])
    roster_aligned = len(roster_names) == len(operatives) and bool(operatives)
    cands: list[str] = []
    seen: set[str] = set()
    for table in record.get("tables", []):
        for row in table["rows"]:
            if row.get("k") != "row" or not row.get("text"):
                continue
            t = _trim_record_name(row["text"])
            n = _norm_name(t)
            if len(n) < 2 or n in seen:
                continue
            if re.search(r"[0-9]X|手雷|掩体|爬梯|破拆|通信装置|通讯装置|弹药|铁丝网|地雷|烟雾|震荡|破片|穿甲|选项", n):
                continue
            seen.add(n)
            cands.append(t)
    for idx, op in enumerate(operatives):
        name = ""
        source = ""
        kw = ""
        kw_img = op.get("keywords_img")
        if kw_img:
            p = os.path.join(assets_dir, kw_img["file"])
            if os.path.exists(p):
                kw = ocr_keywords(p)
        parts = [p.strip() for p in re.split(r"[、,，]", kw) if p.strip()]
        # 关键词条 = PDF 原文；从最长的尾部组合开始，去记录表里对原文名字（越长越准）
        for k in range(min(len(parts), 5), 0, -1):
            suffix = "".join(parts[-k:])
            sn = _norm_name(suffix)
            if len(sn) < 2:
                continue
            exact = [c for c in cands if _norm_name(c) == sn]
            if exact:
                name, source = exact[0], "keyword"
                break
            ends = [c for c in cands if _norm_name(c).endswith(sn)]
            if ends:
                ends.sort(key=lambda c: (len(_norm_name(c)), c))
                name, source = ends[0], "keyword"
                break
            inside = [c for c in cands if sn in _norm_name(c)]
            if inside:
                inside.sort(key=lambda c: (len(_norm_name(c)), c))
                name, source = inside[0], "keyword"
                break
        if not name:
            card_n = _norm_name(op.get("name", ""))
            if card_n and not str(op.get("name", "")).startswith("特工卡"):
                hits = [c for c in cands if _norm_name(c) == card_n] \
                    or [c for c in cands if card_n in _norm_name(c)]
                if hits:
                    name, source = min(hits, key=len), "record"
                else:
                    name, source = op["name"], "ocr_card"
        if not name:
            name = parts[-1] if parts else f"特工卡 {idx + 1}"
            source = source or ("keyword" if parts else "none")
        # 完整 roster 是同一 PDF 的名单原文。若 OCR 卡名/关键词名已经与名单吻合，
        # 不让人工记录表里的异体字（例如“决斗者/决斗家”）把卡面原名改写掉。
        if roster_aligned and not str(name).startswith("特工卡"):
            nn = _norm_name(name)
            rn_list = [_norm_name(x) for x in roster_names]
            if any(rn and (nn == rn or nn.endswith(rn)) for rn in rn_list):
                op["name"] = name
                op["name_source"] = source
                continue
        # 兜底：把 OCR 残留（如"…老兵短炸才"）收敛到记录表里的原文名
        n = _norm_name(name)
        best = None
        best_score = 0.0
        for c in cands:
            cn = _norm_name(c)
            if not cn:
                continue
            if n == cn:
                best, best_score = c, 1.0
                break
            if n.startswith(cn) and len(cn) >= max(3, len(n) * 0.6):
                score = len(cn) / max(len(n), 1)
                if score > best_score:
                    best, best_score = c, score
            elif cn.startswith(n) and len(n) >= 3:
                score = len(n) / max(len(cn), 1)
                if score > best_score:
                    best, best_score = c, score
        if best is None and len(n) >= 3:
            import difflib
            for c in cands:
                r = difflib.SequenceMatcher(None, n, _norm_name(c)).ratio()
                if r > best_score:
                    best, best_score = c, r
            if best is not None and best_score < 0.74:
                best = None
        if best is not None and _norm_name(best) != n:
            name = best
        if str(op.get("name") or "").startswith("特工卡") and roster_aligned:
            # OCR 不可用时，按同一 PDF 的编成原文顺序回填可见卡名；不改正文/规则块。
            op["name"] = roster_names[idx]
            op["name_source"] = "roster"
            continue
        op["name"] = name
        op["name_source"] = source


def extract_team(pdf_path: str, cfg: dict) -> dict:
    fn = os.path.basename(pdf_path)
    doc = fitz.open(pdf_path)
    items = extract_items(doc)
    body = body_size(items)
    head = find_headings(items, body)
    missing = [k for k in SECTION_LABELS + ["record"] if k not in head]
    if missing:
        raise SystemExit(f"{fn}: 缺少板块 {missing}")
    meta = guess_meta(items, body)
    slug = SLUG_OVERRIDES.get(fn) or slugify(meta["name_en"] or meta["name_zh"])
    out_dir = os.path.join(OUT_BASE, slug)
    assets_dir = os.path.join(out_dir, "assets")
    os.makedirs(out_dir, exist_ok=True)
    if os.path.isdir(assets_dir):
        for old in os.listdir(assets_dir):
            # art-*.png 由 extract_art.py 从英文 PDF 生成，重新抽取中文 PDF 时应保留，
            # 否则每次重跑都要再跑一遍 extract_art.py（零基础接手时极易踩坑）。
            if old.startswith("art-"):
                continue
            p = os.path.join(assets_dir, old)
            try:
                os.remove(p)
            except OSError:
                pass
    else:
        os.makedirs(assets_dir)
    sink = AssetSink(doc, assets_dir)

    roster_idx = head.get("roster", head["阵营规则"])
    proto_idx = head.get("prototypes", head["阵营规则"])
    cover_items = items[:roster_idx]
    roster_items = items[roster_idx + 1:proto_idx] if "roster" in head and "prototypes" in head else []
    proto_items = items[proto_idx + 1:head["阵营规则"]] if "prototypes" in head else []
    rules_items = items[head["阵营规则"] + 1:head["阵营装备"]]
    equip_items = items[head["阵营装备"] + 1:head["战略计谋"]]
    strat_items = items[head["战略计谋"] + 1:head["交战计谋"]]
    record_idx = head["record"]
    op_start = None
    for i in range(head["交战计谋"] + 1, record_idx):
        it = items[i]
        if it["type"] == "img" and it["w"] >= 250 and it["h"] >= 45:
            op_start = i
            break
    if op_start is None:
        op_start = record_idx
    fire_items = items[head["交战计谋"] + 1:op_start]
    op_items = items[op_start:record_idx]
    record_items = items[record_idx:]

    cover_blocks = blockify(cover_items, body, sink)
    roster_blocks = blockify(roster_items, body, sink)
    proto_blocks = blockify(proto_items, body, sink)
    rules_blocks = promote_titles(blockify(rules_items, body, sink))
    equip_blocks = blockify(equip_items, body, sink)
    strat_blocks = blockify(strat_items, body, sink)
    fire_blocks = blockify(fire_items, body, sink)

    operatives, stray = build_operatives(op_items, doc, assets_dir, sink, body)

    record = build_record(record_items, body, sink)
    record, faq_blocks = split_faq_from_record(record)
    if faq_blocks:
        rules_blocks.extend(faq_blocks)
    refine_operative_names(operatives, record, assets_dir, roster_blocks)
    restored_art = restore_operative_art(operatives, out_dir)
    if restored_art:
        print(f"   保留 {restored_art} 名特工的全身图引用（extract_art.py 的产物）", flush=True)

    eq_intro, eq_items_split = split_titled(equip_blocks)
    st_intro, st_items_split = split_titled(strat_blocks)
    ff_intro, ff_items_split = split_titled(fire_blocks)

    def sec_info(idx: int, fallback: str) -> dict:
        it = items[idx]
        original = it["text"].strip() if it["type"] == "text" else fallback
        info = {"title": fallback}
        if original != fallback:
            info["title_original"] = original
        return info

    data = {
        "schema": "kt-zh-team/1",
        "slug": slug,
        "meta": {
            "name_zh": meta["name_zh"],
            "name_en": meta["name_en"],
            "subtitle": meta["subtitle"],
            "version": meta["version"],
        },
        "source": {
            "kind": "人工汉化小队规则",
            "file": fn,
            "sha256": file_sha256(pdf_path),
            "pages": len(doc),
        },
        "overview": {
            "cover": cover_blocks,
            "roster": {**(sec_info(head["roster"], "特工") if "roster" in head else {"title": "特工"}),
                       "blocks": roster_blocks},
            "prototypes": {**(sec_info(head["prototypes"], "原型") if "prototypes" in head else {"title": "原型"}),
                           "blocks": proto_blocks},
        },
        "sections": {
            "rules": {**sec_info(head["阵营规则"], "阵营规则"),
                      "pages": pages_of(rules_items), "blocks": rules_blocks},
            "equipment": {**sec_info(head["阵营装备"], "阵营装备"),
                          "pages": pages_of(equip_items), "intro": eq_intro, "items": eq_items_split},
            "strategic": {**sec_info(head["战略计谋"], "战略计谋"),
                          "pages": pages_of(strat_items), "intro": st_intro, "items": st_items_split},
            "firefight": {**sec_info(head["交战计谋"], "交战计谋"),
                          "pages": pages_of(fire_items), "intro": ff_intro, "items": ff_items_split},
            "operatives": {"title": "特工", "pages": pages_of(op_items),
                           "intro": stray, "items": operatives},
            "record": record,
        },
        "audit": build_audit(doc, items),
    }
    return data


def build_audit(doc, items: list[dict]) -> dict:
    by_page: dict[int, list[str]] = {}
    for it in items:
        if it["type"] == "text":
            by_page.setdefault(it["page"], []).append(normalize_for_audit(it["text"]))
    problems = []
    total = 0
    for pno, page in enumerate(doc):
        p = pno + 1
        original = normalize_for_audit(page.get_text("text"))
        extracted = "".join(by_page.get(p, []))
        total += len(extracted)
        if Counter(original) != Counter(extracted):
            diff = (Counter(original) - Counter(extracted)) + (Counter(extracted) - Counter(original))
            problems.append({
                "page": p, "pdf_chars": len(original), "extracted_chars": len(extracted),
                "char_diff": {ch: n for ch, n in list(diff.items())[:12]},
            })
    images_total = sum(len(page.get_images(full=True)) for page in doc)
    images_kept = sum(1 for it in items if it["type"] == "img")
    return {"text_pages": len(doc), "text_chars": total,
            "page_char_mismatch": problems,
            "images_in_pdf": images_total, "images_kept": images_kept}


def build_team_glossary(sections: dict, source_file: str) -> list[dict]:
    """从本队 PDF 的规则说明块（ref）生成关键词悬浮词条：逐字原文，不写解释。"""
    terms: dict[str, dict] = {}
    order: list[str] = []
    def add(b: dict):
        text = (b.get("text") or "").strip()
        if not text:
            return
        m = re.match(r"^(?:[A-Z]\s+)?([\u4e00-\u9fff]{1,10})(?:x\+?|\+)?\s*[：:]", text)
        if not m:
            return
        term = m.group(1).strip()
        if len(term) < 2 or term in ("校注", "更新", "注意"):
            return
        item = {"term": term, "aliases": [], "full": text,
                "source": {"file": source_file, "page": b.get("page")},
                "group": "本队规则", "priority": 0}
        if term in terms:
            if text not in terms[term]["full"]:
                terms[term]["full"] += "\n\n" + text
        else:
            terms[term] = item
            order.append(term)
    for b in sections.get("rules", {}).get("blocks", []):
        if b.get("k") == "ref":
            add(b)
    for key in ("equipment", "strategic", "firefight", "operatives"):
        for it in sections.get(key, {}).get("items", []):
            for b in it.get("blocks", []):
                if b.get("k") == "ref":
                    add(b)
    return [terms[t] for t in order]


def fix_glossary_pages(glossary: list[dict], pdf_path: str) -> list[dict]:
    """校准词条来源页：ref 合并可能跨页，找不到就删掉（宁可少标，不许错标）。"""
    import pymupdf
    doc = pymupdf.open(pdf_path)
    pages = {i + 1: norm_text(page.get_text("text")) for i, page in enumerate(doc)}
    fixed: list[dict] = []
    for g in glossary:
        full = g.get("full", "")
        pg = (g.get("source") or {}).get("page")
        if pg in pages and norm_text(full) in pages[pg]:
            fixed.append(g)
            continue
        hit = next((n for n, t in pages.items() if norm_text(full) in t), None)
        if hit:
            g["source"]["page"] = hit
            fixed.append(g)
    doc.close()
    return fixed


def norm_text(text: str) -> str:
    import re
    return re.sub(r"\s+", "", text or "")


def fallback_team(pdf: str, reason: object) -> dict:
    """版式识别失败时的兜底：按页保留全部文字与插图（不丢内容），页面标注“未识别版式”。

    只做「按页 + 文字保持 PDF 原始块顺序 + 图片按纵向位置插入」，不猜板块结构；
    文字与图片都进页面，保证换任何汉化组的奇怪排版时，仍是一张样式统一、
    可折叠、可打印的美化阅读页。注意：兜底不还原原版式的颜色/粗体/分栏语义，
    只保证文字（逐字）与插图不丢；审计会逐页核对字符是否守恒。
    """
    import hashlib
    import pymupdf
    base = os.path.basename(pdf)
    m = re.search(r"v(\d+\.\d+)", base)
    version = "v" + m.group(1) if m else ""
    name_zh = _fallback_display_name(base)
    sha = hashlib.sha256(open(pdf, "rb").read()).hexdigest()
    # 兜底页单独用「文件名 ascii 化」的 slug：不要复用 site-teams 里的登记 slug，
    # 否则 --force-fallback 一个已登记队伍会把它的正式 team.json 覆盖成按页数据。
    # 同目录下不同 PDF 撞名（都叫 …v1.0.pdf 的异版式文件很常见）时自动加短哈希，
    # 绝不静默覆盖；原因会打印出来（见 tools/fallback_slug.py）。
    slug, slug_note = _choose_fallback_slug(OUT_BASE, base, sha)
    if slug_note:
        print("   !! " + slug_note, flush=True)
    out_dir = os.path.join(OUT_BASE, slug)
    assets_dir = os.path.join(out_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    for old in os.listdir(assets_dir):
        if old.startswith("fig-"):
            try:
                os.remove(os.path.join(assets_dir, old))
            except OSError:
                pass
    doc = pymupdf.open(pdf)
    sink = AssetSink(doc, assets_dir)
    pages = []
    total = 0
    images = 0
    kept = 0
    for pno, page in enumerate(doc):
        text_entries = []   # 保持 PDF 的文本块顺序（不要整体按 y 重排，否则多栏会串栏）
        for b in page.get_text("blocks"):
            if b[6] != 0:
                continue
            t = (b[4] or "").strip()
            if not t:
                continue
            text = t.replace("\n", "")
            total += len(text)
            text_entries.append((b[1], {"k": "p", "text": text, "runs": [], "page": pno + 1}))
        blocks = [blk for _, blk in text_entries]
        seen: set[tuple] = set()
        img_entries = []
        for info in page.get_image_info(xrefs=True):
            x0, y0, x1, y1 = [round(v, 1) for v in info["bbox"]]
            w, h = round(x1 - x0, 1), round(y1 - y0, 1)
            if w < 36 or h < 8:
                continue
            key = (info["xref"], x0, y0, x1, y1)
            if key in seen:
                continue
            seen.add(key)
            images += 1
            try:
                fn = sink.save({"xref": info["xref"]}, "fig")
            except Exception:
                continue
            kept += 1
            img_entries.append((y0, {"k": "img", "role": "figure", "file": fn, "page": pno + 1,
                                     "w": info["width"], "h": info["height"]}))
        # 图片只影响自己的插入位置：文字保持原顺序，图片落在「第一段起点低于它顶部」的文字之前
        for offset, (img_y, blk) in enumerate(sorted(img_entries, key=lambda e: e[0])):
            pos = len(blocks)
            for idx, (text_y, _) in enumerate(text_entries):
                if text_y > img_y:
                    pos = idx
                    break
            blocks.insert(min(pos + offset, len(blocks)), blk)
        pages.append({"page": pno + 1, "blocks": blocks})
    # 审计：逐页核对「PDF 原文 vs 兜底页文字」，兜底也不能丢字
    problems = []
    for pno in range(len(doc)):
        original = normalize_for_audit(doc[pno].get_text("text"))
        extracted = "".join(normalize_for_audit(b["text"])
                            for b in pages[pno]["blocks"] if b["k"] == "p")
        if Counter(original) != Counter(extracted):
            diff = (Counter(original) - Counter(extracted)) + (Counter(extracted) - Counter(original))
            problems.append({"page": pno + 1, "pdf_chars": len(original),
                             "extracted_chars": len(extracted),
                             "char_diff": {ch: n for ch, n in list(diff.items())[:12]}})
    return {
        "schema": "kt-zh-team-fallback/1",
        "slug": slug,
        "meta": {"name_zh": name_zh, "name_en": "", "version": version,
                 "subtitle": "", "fallback": True},
        "source": {"kind": "人工汉化小队规则", "file": base, "sha256": sha, "pages": len(doc)},
        "pages": pages,
        "audit": {"fallback": True, "reason": str(reason), "text_pages": len(doc),
                  "text_chars": total, "images_in_pdf": images, "images_kept": kept,
                  "page_char_mismatch": problems},
    }


def main() -> None:
    if "--help" in sys.argv or "-h" in sys.argv:
        print(__doc__ or "")
        print(
            "用法：\n"
            "  python tools/extract_zh.py                        # 只抽取 config/site-teams.json 登记的队伍\n"
            "  python tools/extract_zh.py 队名片段 [...]          # 只抽取文件名含该片段的 PDF（新队伍用这个）\n"
            "  python tools/extract_zh.py --all-pdfs             # 抽取 zh_team_dir 下全部 PDF（慎用）\n"
            "  python tools/extract_zh.py --force-fallback 片段   # 强制按页兜底（演示/验证兜底用）\n"
            "\n"
            "注意：重新抽取会重写 data/teams/<slug>/team.json 与卡图；\n"
            "      art-*.png（extract_art.py 的全身图）与 team.json 里的全身图引用会被保留。\n"
            "      按页兜底页的 slug 由文件名生成；不同 PDF 撞名时自动加来源短哈希并提示，不会互相覆盖。\n"
        )
        return
    cfg = load_config()
    zh_dir = cfg["zh_team_dir"]
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    all_pdfs = [os.path.join(zh_dir, f) for f in sorted(os.listdir(zh_dir)) if f.lower().endswith(".pdf")]
    if "--all-pdfs" in sys.argv:
        pdfs = all_pdfs
    elif args:
        pdfs = [p for p in all_pdfs if any(a in os.path.basename(p) for a in args)]
    else:
        # 默认只处理 config/site-teams.json 里登记的队伍（工厂模式：按需生产，不批量铺开）
        allow_path = os.path.join(ROOT, "config", "site-teams.json")
        allow = json.loads(open(allow_path, encoding="utf-8-sig").read()).get("teams", [])
        wanted = [t["pdf"] for t in allow]
        pdfs = [os.path.join(zh_dir, w) for w in wanted if os.path.exists(os.path.join(zh_dir, w))]
        missing = [w for w in wanted if not os.path.exists(os.path.join(zh_dir, w))]
        if missing:
            raise SystemExit("config/site-teams.json 里有找不到的 PDF：" + "; ".join(missing))
    index = []
    errors = []
    fallback_ok = 0
    failed = 0
    force_fallback = "--force-fallback" in sys.argv
    for pdf in pdfs:
        print("…", os.path.basename(pdf), flush=True)
        if force_fallback:
            data = fallback_team(pdf, "forced by --force-fallback")
            fallback_ok += 1
            errors.append({"file": os.path.basename(pdf), "error": "force-fallback（演示/测试）"})
        else:
            try:
                data = extract_team(pdf, cfg)
            except (SystemExit, Exception) as e:  # 单队失败不拖垮全量：转入按页兜底，内容不丢
                import traceback
                reason = str(e) if isinstance(e, SystemExit) else repr(e)
                errors.append({"file": os.path.basename(pdf), "error": reason,
                               "trace": traceback.format_exc()[-1500:]})
                print("   !! 版式识别失败，转按页兜底：", reason, flush=True)
                try:
                    data = fallback_team(pdf, reason)
                    fallback_ok += 1
                except Exception as e2:
                    failed += 1
                    print("   !! 兜底也失败：", repr(e2), flush=True)
                    continue
        if data.get("schema") == "kt-zh-team/1":
            data["glossary"] = fix_glossary_pages(
                build_team_glossary(data["sections"], data["source"]["file"]), pdf)
        out_dir = os.path.join(OUT_BASE, data["slug"])
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "team.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        a = data["audit"]
        if data.get("schema") == "kt-zh-team-fallback/1":
            print(f"   {data['slug']}: [按页兜底] {a['text_chars']}字 {a['text_pages']}页 "
                  f"{a.get('images_kept', 0)}图", flush=True)
        else:
            secs = data["sections"]
            print(f"   {data['slug']}: {a['text_chars']}字 {a['images_kept']}/{a['images_in_pdf']}图 "
                  f"异常页{len(a['page_char_mismatch'])} 卡{len(secs['operatives']['items'])} "
                  f"装备{len(secs['equipment']['items'])} 战略{len(secs['strategic']['items'])} "
                  f"交战{len(secs['firefight']['items'])} 记录{len(secs['record']['tables'])}表", flush=True)
    # 索引永远从 data/teams/*/team.json 重建，避免单队增量抽取把索引覆盖成一支
    index = []
    for slug in sorted(os.listdir(OUT_BASE)):
        if slug.startswith("_"):  # 演示/临时数据不进总目录
            continue
        team_json = os.path.join(OUT_BASE, slug, "team.json")
        if not os.path.isfile(team_json):
            continue
        with open(team_json, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("schema") == "kt-zh-team-fallback/1":
            continue
        a = d.get("audit", {})
        secs = d.get("sections", {})
        index.append({"slug": d["slug"], "name_zh": d["meta"]["name_zh"],
                      "name_en": d["meta"]["name_en"], "version": d["meta"]["version"],
                      "subtitle": d["meta"]["subtitle"], "file": d["source"]["file"],
                      "pages": d["source"]["pages"], "chars": a.get("text_chars", 0),
                      "cards": len(secs.get("operatives", {}).get("items", []))})
    with open(os.path.join(OUT_BASE, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    if errors:
        with open(os.path.join(ROOT, "data", "extract-errors.json"), "w", encoding="utf-8") as f:
            json.dump(errors, f, ensure_ascii=False, indent=1)
        if fallback_ok:
            print(f"!! 有 {fallback_ok} 支队伍没识别出六板块，已自动按页兜底（页面仍可构建阅读，顶部有提示）")
        if failed:
            print(f"!! 有 {failed} 支队伍连兜底也失败，请检查 PDF（见 data/extract-errors.json）")


if __name__ == "__main__":
    main()
