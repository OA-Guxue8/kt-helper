# -*- coding: utf-8 -*-
"""kt-helper v2 构建脚本：把逐字抽取的 JSON 渲染成单文件离线美化阅读站。

定位：只做呈现层（排版/配色/导航/搜索/打印/深浅色/编号/锚点）。
正文、图片与标签文字来自 data/teams/<slug>/team.json 与 data/core/core-rules.json，
本脚本不生成、不改写任何规则文本。

用法：
    python tools/build.py --all          # 全部队伍 + 总目录（核心规则数据存在时一并构建）
    python tools/build.py <slug>         # 单队页
    python tools/build.py --core         # 只构建核心规则页
    python tools/build.py --index        # 只构建总目录

产物：dist/site/<slug>.html、dist/site/core-rules.html、dist/site/index.html
图片以 WebP（宽 <= 1100，质量 <= 82）base64 内联；单队页目标 <= 2.5MB。
"""
from __future__ import annotations

import base64
import html as html_lib
import io
import json
import os
import re
import sys
import time
import traceback

from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(ROOT, "template")
OUT_DIR = os.path.join(ROOT, "dist", "site")
TEAMS_DIR = os.path.join(ROOT, "data", "teams")
CORE_DIR = os.path.join(ROOT, "data", "core")
CORE_JSON = os.path.join(CORE_DIR, "core-rules.json")

# 板块顺序固定：概览 / 阵营规则 / 阵营装备 / 战略计谋 / 交战计谋 / 特工 / 比赛记录表
SECTION_ORDER = [
    ("rules", "阵营规则"),
    ("equipment", "阵营装备"),
    ("strategic", "战略计谋"),
    ("firefight", "交战计谋"),
    ("operatives", "特工"),
    ("record", "比赛记录表"),
]
ALL_ITEMS = [("overview", "概览")] + SECTION_ORDER
REQUIRED_KEYS = [k for k, _ in SECTION_ORDER]

# 图片预算 / 压缩档位（首档即满足"宽<=1100、质量<=82"；超预算时逐档降）
TEAM_BUDGET = 2_350_000
TEAM_TIERS = [(1100, 82), (1040, 78), (980, 74), (900, 68), (820, 62), (720, 56), (640, 50)]
CORE_BUDGET = 8_500_000
CORE_TIERS = [(1000, 80), (900, 74), (820, 68), (720, 60), (620, 52)]

RUN_ORDER = ["n", "r", "u", "a", "b", "i"]
BLOCK_META = {
    "h2": ("h3", "blk-h2"),
    "h3": ("h4", "blk-h3"),
    "p": ("p", "blk-p"),
    "note": ("aside", "blk-note"),
    "faq": ("aside", "blk-faq"),
    "update": ("aside", "blk-update"),
    "warn": ("aside", "blk-warn"),
    "ref": ("div", "blk-ref"),
}

# ---------------------------------------------------------------- 小工具
def esc(s) -> str:
    return html_lib.escape("" if s is None else str(s), quote=False)


def esc_attr(s) -> str:
    return html_lib.escape("" if s is None else str(s), quote=True)


def read_text(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def load_json(path: str):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def js_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def fill_template(tpl: str, values: dict) -> str:
    for key, val in values.items():
        tpl = tpl.replace("{{" + key + "}}", str(val))
    return tpl


def fmt_kb(n: int) -> str:
    return f"{n / 1024:.0f} KB"


def fmt_mb(n: int) -> str:
    return f"{n / 1024 / 1024:.2f} MB"


class BuildError(RuntimeError):
    pass


class SkipTeam(RuntimeError):
    pass


# ---------------------------------------------------------------- 行内样式（runs）
def render_runs(text, runs) -> str:
    """把 {text, runs:[[start,end,"nr...b i"]]} 渲染成带颜色的 HTML。

    同一个字符可能有多个 class（按位叠加）；runs 外的字符按普通文本显示。
    """
    text = "" if text is None else str(text)
    if not text:
        return ""
    n = len(text)
    flags = None
    if runs:
        for run in runs:
            if not isinstance(run, (list, tuple)) or len(run) < 2:
                continue
            try:
                start = int(run[0])
                end = int(run[1])
            except (TypeError, ValueError):
                continue
            classes = run[2] if len(run) > 2 else ""
            bits = 0
            for ch in str(classes):
                if ch in RUN_ORDER:
                    bits |= 1 << RUN_ORDER.index(ch)
            if not bits:
                continue
            start = max(0, min(n, start))
            end = max(0, min(n, end))
            if end <= start:
                continue
            if flags is None:
                flags = [0] * n
            for i in range(start, end):
                flags[i] |= bits
    if flags is None or not any(flags):
        return esc(text)
    out = []
    i = 0
    while i < n:
        f = flags[i]
        j = i + 1
        while j < n and flags[j] == f:
            j += 1
        seg = esc(text[i:j])
        if f:
            cls = " ".join("r" + c for idx, c in enumerate(RUN_ORDER) if f & (1 << idx))
            out.append('<span class="' + cls + '">' + seg + "</span>")
        else:
            out.append(seg)
        i = j
    return "".join(out)


# ---------------------------------------------------------------- 图片
def resolve_asset_path(base_dir: str, file_name) -> str | None:
    if not file_name:
        return None
    fn = str(file_name).replace("\\", "/").lstrip("/")
    parts = [p for p in fn.split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        return None
    candidates = [
        os.path.join(base_dir, *parts),
        os.path.join(base_dir, "assets", *parts),
        os.path.join(base_dir, "raw", *parts),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    # 兼容：JSON 里写 .png 但抽取产物实际是 .jpeg（同一文件名不同扩展）
    stem, ext = os.path.splitext(fn)
    if ext:
        for alt in (".png", ".jpeg", ".jpg", ".webp", ".gif"):
            if alt == ext.lower():
                continue
            alt_name = stem + alt
            alt_parts = [p for p in alt_name.split("/") if p not in ("", ".")]
            for sub in ("", "assets", "raw"):
                path = os.path.join(base_dir, sub, *alt_parts) if sub else os.path.join(base_dir, *alt_parts)
                if os.path.isfile(path):
                    return path
    return None


MIME_BY_EXT = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
               ".webp": "image/webp", ".gif": "image/gif"}


def encode_webp(path: str, max_w: int, quality: int) -> bytes:
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        im = im.convert("RGBA" if has_alpha else "RGB")
        w, h = im.size
        if w > max_w and w > 0:
            nh = max(1, int(round(h * max_w / float(w))))
            im = im.resize((max_w, nh), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="WEBP", quality=quality, method=6)
        return buf.getvalue()


def raw_data_uri(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    mime = MIME_BY_EXT.get(ext, "application/octet-stream")
    with open(path, "rb") as f:
        return "data:" + mime + ";base64," + base64.b64encode(f.read()).decode("ascii")


def bake_images(page_html: str, token_paths: dict, tiers, budget: int):
    """按档位把图片压成 WebP data URI 并替换占位符。

    返回 (html, stats)；若所有档位仍超预算，取最后一档并在 stats 里标记。
    """
    stats = {"count": len(token_paths), "bytes": 0, "width": 0, "quality": 0, "tier": 0,
             "over": False, "failed": []}
    if not token_paths:
        return page_html, stats
    # 图片文件在构建瞬间被并行抽取进程改写/删除时，用 1x1 透明占位，不拖垮整页（构建日志会警告）
    TINY = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
    failed: list[str] = []
    chosen = None
    for tier_idx, (max_w, quality) in enumerate(tiers):
        uris = {}
        total = 0
        for token, path in token_paths.items():
            uri = TINY
            if os.path.isfile(path):
                try:
                    data = encode_webp(path, max_w, quality)
                    uri = "data:image/webp;base64," + base64.b64encode(data).decode("ascii")
                except Exception:
                    try:
                        uri = raw_data_uri(path)
                    except Exception:
                        if path not in failed:
                            failed.append(path)
            else:
                if path not in failed:
                    failed.append(path)
            uris[token] = uri
            total += len(uri)
        stats.update({"bytes": total, "width": max_w, "quality": quality, "tier": tier_idx})
        chosen = uris
        if total <= budget:
            break
    if stats["bytes"] > budget:
        stats["over"] = True
    stats["failed"] = failed
    for token, uri in chosen.items():
        page_html = page_html.replace(token, uri)
    return page_html, stats


# ---------------------------------------------------------------- 块渲染器
class Renderer:
    def __init__(self, base_dir: str, lazy: bool = True):
        self.base_dir = base_dir
        self.lazy = lazy
        self.counts: dict[str, int] = {}
        self.total = 0
        self.seq: dict[str, int] = {}
        self.tokens: dict[str, str] = {}   # abs path -> token
        self.missing: list[str] = []
        self.unknown: set[str] = set()
        self.tables = 0

    def bump(self, sid: str) -> str:
        n = self.seq.get(sid, 0)
        self.seq[sid] = n + 1
        self.counts[sid] = self.counts.get(sid, 0) + 1
        self.total += 1
        return "b-" + sid + "-" + str(n)

    def token_for(self, path: str) -> str:
        tok = self.tokens.get(path)
        if tok is None:
            # 定长占位符，避免 @@KIMG1@@ 误替换 @@KIMG10@@ 的前缀
            tok = "@@KIMG" + str(len(self.tokens)).zfill(6) + "@@"
            self.tokens[path] = tok
        return tok

    def img(self, file_name, alt: str, cls: str = "", width=None, height=None) -> str:
        path = resolve_asset_path(self.base_dir, file_name)
        if path is None:
            self.missing.append(str(file_name))
            return ('<span class="img-missing">［图片文件缺失：' + esc(file_name) + "］</span>")
        tok = self.token_for(path)
        dims = ""
        try:
            if width and height:
                dims = ' width="' + str(int(width)) + '" height="' + str(int(height)) + '"'
        except (TypeError, ValueError):
            dims = ""
        cls_attr = ' class="' + esc_attr(cls) + '"' if cls else ""
        lazy_attr = ' loading="lazy"' if self.lazy else ""
        return ('<img src="' + tok + '"' + cls_attr + ' alt="' + esc_attr(alt) + '"'
                + dims + lazy_attr + ' decoding="async" data-zoom>')

    def render_blocks(self, blocks, sid: str) -> str:
        if not blocks:
            return ""
        out = []
        i = 0
        n = len(blocks)
        while i < n:
            b = blocks[i]
            if not isinstance(b, dict):
                i += 1
                continue
            kind = b.get("k")
            if kind == "li":
                out.append('<ul class="blk-ul">')
                while i < n and isinstance(blocks[i], dict) and blocks[i].get("k") == "li":
                    li = blocks[i]
                    bid = self.bump(sid)
                    try:
                        level = 2 if int(li.get("level") or 1) >= 2 else 1
                    except (TypeError, ValueError):
                        level = 1
                    out.append('<li class="blk-li lv' + str(level) + '" id="' + bid + '" data-search>'
                               + render_runs(li.get("text"), li.get("runs")) + "</li>")
                    i += 1
                out.append("</ul>")
                continue
            if kind == "img":
                bid = self.bump(sid)
                img = self.img(b.get("file"), "PDF 插图", "blk-img", b.get("w"), b.get("h"))
                out.append('<figure class="blk-fig" id="' + bid + '">' + img + "</figure>")
                i += 1
                continue
            if kind not in BLOCK_META:
                self.unknown.add(str(kind))
            tag, cls = BLOCK_META.get(kind, ("p", "blk-p"))
            bid = self.bump(sid)
            out.append("<" + tag + ' class="' + cls + '" id="' + bid + '" data-search>'
                       + render_runs(b.get("text"), b.get("runs")) + "</" + tag + ">")
            i += 1
        return "\n".join(out)


# ---------------------------------------------------------------- 公共片段
THEME_BTN = (
    '<button class="tool-btn" id="theme-btn" type="button" title="深浅色" aria-label="切换深浅色">'
    '<svg class="th-ico th-auto" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/>'
    '<path d="M12 3a9 9 0 0 0 0 18z" fill="currentColor" stroke="none"/></svg>'
    '<svg class="th-ico th-light" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/>'
    '<path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.2 5.2l1.6 1.6M17.2 17.2l1.6 1.6'
    'M18.8 5.2l-1.6 1.6M6.8 17.2l-1.6 1.6"/></svg>'
    '<svg class="th-ico th-dark" viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/></svg>'
    '<span class="tb-label">跟随系统</span></button>'
)
FONT_BTN = (
    '<button class="tool-btn" id="font-btn" type="button" title="字号" aria-label="切换字号">'
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20 10 4h2l6 16"/><path d="M6.5 14h9"/></svg>'
    '<span class="tb-label">标准</span></button>'
)
SEARCH_BTN = (
    '<button class="tool-btn" id="search-btn" type="button" title="搜索（/）" aria-label="站内搜索">'
    '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/>'
    '<path d="m15.4 15.4 5.1 5.1"/></svg><span class="tb-label">搜索</span></button>'
)
PRINT_BTN = (
    '<button class="tool-btn" id="print-btn" type="button" title="打印 / 导出 PDF" aria-label="打印">'
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 8V3h10v5"/>'
    '<rect x="4" y="8" width="16" height="8" rx="1.5"/><path d="M7 16h10v5H7z"/></svg>'
    '<span class="tb-label">打印</span></button>'
)


def tools_html(with_search=True, with_print=True) -> str:
    parts = [THEME_BTN, FONT_BTN]
    if with_search:
        parts.append(SEARCH_BTN)
    if with_print:
        parts.append(PRINT_BTN)
    return '<div class="tools" role="group" aria-label="阅读设置">' + "".join(parts) + "</div>"


def pages_hint(pages, cls: str = "sec-page") -> str:
    nums = []
    for p in pages or []:
        try:
            nums.append(int(p))
        except (TypeError, ValueError):
            continue
    if not nums:
        return ""
    nums = sorted(set(nums))
    if len(nums) == 1:
        txt = "p." + str(nums[0])
    elif len(nums) <= 6 and nums[-1] - nums[0] == len(nums) - 1:
        txt = "p." + str(nums[0]) + "–" + str(nums[-1])
    else:
        txt = "p." + "/".join(str(x) for x in nums[:6])
    return '<span class="' + cls + '">PDF ' + esc(txt) + "</span>"


def load_css_js():
    return (read_text(os.path.join(TEMPLATE_DIR, "site.css")),
            read_text(os.path.join(TEMPLATE_DIR, "site.js")),
            read_text(os.path.join(TEMPLATE_DIR, "overlays.html")))


def footer_html(kind: str, extra: str = "") -> str:
    legal = ("非官方阅读版 · 内容逐字取自人工汉化 PDF · 版权归 Games Workshop · 正式比赛以官方规则为准")
    lines = [
        '<footer class="foot"><div class="wrap">',
        '<p class="lead-legal">' + legal + "</p>",
        extra,
        '<p>《战锤 40,000：杀戮小队》及相关名称、美术版权归 Games Workshop 所有；'
        "人工汉化文本版权归原汉化者所有。本站为玩家自建的非盈利阅读页，如版权方有异议请联系删除。</p>",
        '<p class="build-stamp">由 kt-helper v2 从 JSON 构建 · 单文件离线可用 · 不引用任何外部资源</p>',
        "</div></footer>",
    ]
    return "\n".join(lines)


def hero_header(eyebrow: str, title_html: str, subtitle: str, chips: list[str], tools: str,
                home: str = '<a class="home-link" href="./index.html" aria-label="返回总目录">‹ 总目录</a>') -> str:
    sub_html = '<p class="team-sub">' + esc(subtitle) + "</p>" if subtitle else ""
    chip_html = "".join(chips)
    return (
        '<header class="mast"><div class="wrap">'
        '<div class="mast-top">' + home + tools + "</div>"
        '<p class="hero-eyebrow">' + esc(eyebrow) + "</p>"
        + title_html
        + sub_html
        + ('<div class="mast-meta">' + chip_html + "</div>" if chip_html else "")
        + "</div></header>"
    )


# ---------------------------------------------------------------- 单队页
def team_block_counts(team: dict) -> dict:
    counts = {"overview": 0}
    ov = team.get("overview") or {}
    counts["overview"] += len(ov.get("cover") or [])
    counts["overview"] += len((ov.get("roster") or {}).get("blocks") or [])
    counts["overview"] += len((ov.get("prototypes") or {}).get("blocks") or [])
    for key, _label in SECTION_ORDER:
        sec = (team.get("sections") or {}).get(key) or {}
        n = len(sec.get("blocks") or []) + len(sec.get("intro") or [])
        for it in sec.get("items") or []:
            if isinstance(it, dict):
                n += len(it.get("blocks") or [])
        counts[key] = n
    return counts


def section_shell(sid: str, num: str, title: str, page: str, body: str) -> str:
    num_html = '<span class="sec-num">' + esc(num) + "</span>" if num else ""
    return (
        '<section class="sec" id="' + sid + '" data-sec="' + sid + '" data-title="' + esc_attr(title) + '">'
        '<div class="sec-head">' + num_html
        + '<h2 id="hd-' + sid + '" data-search data-kind="板块">' + esc(title) + "</h2>"
        + page
        + "</div>"
        + '<div class="sec-body">' + body + "</div></section>"
    )


def render_overview(team: dict, r: Renderer) -> str:
    ov = team.get("overview") or {}
    parts = []
    roster = ov.get("roster") if isinstance(ov.get("roster"), dict) else {}
    if roster.get("blocks"):
        parts.append(
            '<div class="panel ov-block"><div class="ov-card-head">'
            '<h3 id="ov-roster-title" data-search data-kind="概览">编成</h3>'
            "</div>"
            '<div class="blocks">' + r.render_blocks(roster.get("blocks"), "overview") + "</div></div>"
        )
    proto = ov.get("prototypes") if isinstance(ov.get("prototypes"), dict) else {}
    if proto.get("blocks"):
        parts.append(
            '<div class="panel ov-block"><div class="ov-card-head">'
            '<h3 id="ov-prototypes-title" data-search data-kind="概览">原型</h3>'
            "</div>"
            '<div class="blocks">' + r.render_blocks(proto.get("blocks"), "overview") + "</div></div>"
        )
    cover = ov.get("cover") or []
    if cover:
        parts.append(
            '<div class="panel ov-block"><details class="cover-fold" open>'
            '<summary><h3 id="ov-cover-title" data-search data-kind="概览">版本与校对说明</h3>'
            '<span class="tag">封面原文</span></summary>'
            '<div class="blocks">' + r.render_blocks(cover, "overview") + "</div>"
            "</details></div>"
        )
    return "\n".join(parts)


def render_items(sec: dict, r: Renderer, sid: str, label: str) -> str:
    items = sec.get("items") or []
    parts = []
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        name = it.get("name") or ""
        page = it.get("page")
        iid = "item-" + sid + "-" + str(i + 1)
        page_html = '<span class="item-page">p.' + esc(page) + "</span>" if page else ""
        name_html = ""
        if name:
            name_html = ('<h3 id="' + iid + '-name" data-search data-kind="' + esc_attr(label) + '">'
                         + esc(name) + "</h3>")
        parts.append('<article class="item card" id="' + iid + '">')
        parts.append('<header class="item-head"><span class="item-idx">' + f"{i + 1:02d}" + "</span>"
                     + name_html + page_html + "</header>")
        parts.append('<div class="blocks">' + r.render_blocks(it.get("blocks"), sid) + "</div>")
        parts.append("</article>")
    if not parts:
        return ""
    return '<div class="item-list">' + "\n".join(parts) + "</div>"


def render_operatives(sec: dict, r: Renderer, sid: str) -> str:
    parts = []
    intro = sec.get("intro") or []
    if intro:
        parts.append('<div class="panel blocks intro-blocks">' + r.render_blocks(intro, sid) + "</div>")
    items = sec.get("items") or []
    if items:
        parts.append('<div class="op-list">')
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        oid = "op-" + str(i + 1)
        name = it.get("name") or ""
        name_html = ('<h3 id="' + oid + '-name" data-search data-kind="特工">' + esc(name) + "</h3>"
                     if name else "")
        media = []
        for card in it.get("card") or []:
            if not isinstance(card, dict):
                continue
            media.append('<figure class="op-card">'
                         + r.img(card.get("file"), "官方中文特工卡图", "op-img", card.get("w"), card.get("h"))
                         + "</figure>")
        kw = it.get("keywords_img")
        if isinstance(kw, dict) and kw.get("file"):
            media.append('<figure class="op-kw">'
                         + r.img(kw.get("file"), "特工关键词条", "op-kw-img", kw.get("w"), kw.get("h"))
                         + "</figure>")
        parts.append('<article class="op card" id="' + oid + '">')
        parts.append('<header class="op-head"><span class="op-idx">特工 ' + f"{i + 1:02d}" + "</span>"
                     + name_html + "</header>")
        if media:
            parts.append('<div class="op-media">' + "".join(media) + "</div>")
        blocks = it.get("blocks") or []
        if blocks:
            parts.append('<div class="op-body blocks">' + r.render_blocks(blocks, sid) + "</div>")
        parts.append("</article>")
    if items:
        parts.append("</div>")
    return "\n".join(parts)


def render_record(sec: dict, r: Renderer, slug: str) -> str:
    tables = sec.get("tables") or []
    parts = [
        '<div class="record-hint"><span>记录只保存在本机浏览器（localStorage），不会上传；'
        "打印时可只勾选本板块。</span>",
        '<span class="record-actions"><button class="btn small" id="record-clear" type="button">清空本页记录</button></span>'
        "</div>",
        '<div class="record-flex">',
    ]
    for ti, table in enumerate(tables):
        if not isinstance(table, dict):
            continue
        r.tables += 1
        side = table.get("side")
        if side not in ("left", "right", "full"):
            side = "full"
        parts.append('<div class="record-table-wrap ' + side + '">')
        parts.append('<table class="record-table" aria-label="比赛记录表">')
        parts.append('<thead><tr><th scope="col">对战局数</th>'
                     '<th scope="col">1</th><th scope="col">2</th><th scope="col">3</th></tr></thead><tbody>')
        for ri, row in enumerate(table.get("rows") or []):
            if not isinstance(row, dict):
                continue
            rk = row.get("k")
            text = row.get("text") or ""
            if rk == "img":
                img = r.img(row.get("file"), "比赛记录表插图", "rec-img", row.get("w"), row.get("h"))
                parts.append('<tr class="img-row"><td colspan="4">' + img + "</td></tr>")
                continue
            variant = row.get("variant") or "check"
            if rk == "group":
                parts.append('<tr class="grp"><th scope="rowgroup" colspan="4">' + esc(text) + "</th></tr>")
                continue
            parts.append("<tr>")
            parts.append('<th class="row-label" scope="row">' + esc(text) + "</th>")
            for col in (1, 2, 3):
                key = slug + ":t" + str(ti + 1) + ":r" + str(ri + 1) + ":c" + str(col)
                aria = esc_attr(text + " 第 " + str(col) + " 局")
                if variant == "check":
                    inp = '<input type="checkbox" data-rec="' + esc_attr(key) + '" aria-label="' + aria + '">'
                elif variant == "score":
                    inp = ('<input type="number" inputmode="numeric" min="0" step="1" data-rec="'
                           + esc_attr(key) + '" aria-label="' + aria + '">')
                else:
                    inp = '<input type="text" data-rec="' + esc_attr(key) + '" aria-label="' + aria + '">'
                parts.append('<td class="cell">' + inp + "</td>")
            parts.append("</tr>")
        parts.append("</tbody></table></div>")
    parts.append("</div>")
    return "".join(parts)


def build_team(slug: str, quiet: bool = False) -> dict:
    team_dir = os.path.join(TEAMS_DIR, slug)
    team_path = os.path.join(team_dir, "team.json")
    if not os.path.isfile(team_path):
        raise BuildError("找不到 " + os.path.relpath(team_path, ROOT))
    team = load_json(team_path)
    sections = team.get("sections")
    if not isinstance(sections, dict) or not sections:
        raise SkipTeam("旧 schema（没有 sections），跳过；请先用 tools/extract_zh.py 重新抽取")
    meta = team.get("meta") or {}
    source = team.get("source") or {}
    name_zh = meta.get("name_zh") or slug
    name_en = meta.get("name_en") or ""
    subtitle = meta.get("subtitle") or ""
    version = meta.get("version") or ""
    src_file = source.get("file") or ""
    src_pages = source.get("pages") or ""

    # 数据完整性检查（只提示，不阻断）
    missing_keys = [k for k in REQUIRED_KEYS if not isinstance(sections.get(k), dict)]
    unknown_sections = [k for k in sections if k not in REQUIRED_KEYS]

    r = Renderer(team_dir, lazy=False)   # 队伍页图片少，全部 eager，保证打印/截图不缺图
    nav_items = []
    units = []
    section_html = []

    # 01 概览
    overview_body = render_overview(team, r)
    overview_has = bool((team.get("overview") or {}).get("cover")
                        or ((team.get("overview") or {}).get("roster") or {}).get("blocks")
                        or ((team.get("overview") or {}).get("prototypes") or {}).get("blocks"))
    if overview_has:
        nav_items.append(("sec-overview", "01", "概览"))
        units.append({"id": "overview", "label": "概览", "num": "01", "ids": ["sec-overview"], "empty": False})
        section_html.append(section_shell("sec-overview", "01", "概览", "", overview_body))

    for idx, (key, label) in enumerate(SECTION_ORDER, start=2):
        sec = sections.get(key)
        if not isinstance(sec, dict) or not has_content(sec):
            continue
        # 板块名使用固定标签（导航与 h2 一致）；record 的 JSON title 是抽取时并入的正文，不能当标题
        title = label
        page = pages_hint(sec.get("pages"))
        if key == "rules":
            body = '<div class="panel blocks">' + r.render_blocks(sec.get("blocks") or [], key) + "</div>"
        elif key in ("equipment", "strategic", "firefight"):
            chunks = []
            intro = sec.get("intro") or []
            if intro:
                chunks.append('<div class="panel blocks intro-blocks">' + r.render_blocks(intro, key) + "</div>")
            chunks.append(render_items(sec, r, key, label))
            body = "".join(chunks)
        elif key == "operatives":
            body = render_operatives(sec, r, key)
        else:
            body = render_record(sec, r, slug)
        num = f"{len(nav_items) + 1:02d}"
        section_id = "sec-" + key
        nav_items.append((section_id, num, label))
        units.append({"id": key, "label": label, "num": num, "ids": [section_id], "empty": False})
        section_html.append(section_shell(section_id, num, title, page, body))

    # 块数校验：渲染块数必须与 JSON 完全一致（防止丢块）
    expect = team_block_counts(team)
    for sid, want in expect.items():
        got = r.counts.get(sid, 0)
        if want != got:
            raise BuildError("板块 " + sid + " 块数不一致：JSON " + str(want) + " / 渲染 " + str(got))

    # 记录表数量校验
    record_tables = ((sections.get("record") or {}).get("tables") or [])
    if len(record_tables) != r.tables:
        raise BuildError("比赛记录表数量不一致：JSON " + str(len(record_tables)) + " / 渲染 " + str(r.tables))

    nav_html = "".join(
        '<a href="#' + sid + '" data-target="' + sid + '"><span class="n">' + num + "</span>" + esc(label) + "</a>"
        for sid, num, label in nav_items
    )
    en_html = '<span class="team-en">' + esc(name_en) + "</span>" if name_en else ""
    chips = []
    if version:
        chips.append('<span class="chip ver">' + esc(version) + "</span>")
    source_text = "来源：人工汉化《" + src_file + "》"
    if src_pages:
        source_text += " · " + str(src_pages) + " 页"
    chips.append('<span class="chip src"><b>' + esc(source_text) + "</b></span>")
    header = hero_header(
        "人工汉化小队规则 · 美化阅读版",
        '<h1 class="team-name">' + esc(name_zh) + en_html + "</h1>",
        subtitle,
        chips,
        tools_html(True, True),
    ) + (
        '<nav class="nav" id="nav" aria-label="板块导航"><div class="wrap nav-in">' + nav_html + "</div></nav>"
    )

    print_head = (
        '<div id="print-head" aria-hidden="true">'
        '<p class="ph-title">' + esc(name_zh)
        + ('<span class="ph-en">' + esc(name_en) + "</span>" if name_en else "") + "</p>"
        '<p class="ph-meta">' + esc(version) + " · 来源：人工汉化《" + esc(src_file) + "》"
        + (" · " + str(src_pages) + " 页" if src_pages else "")
        + " · 打印板块：<span id=\"ph-scope\">全部</span></p>"
        '<p class="ph-legal">非官方阅读版 · 内容逐字取自人工汉化 PDF · 版权归 Games Workshop · 正式比赛以官方规则为准</p>'
        "</div>"
    )

    extra_footer = (
        "<p>本页是《人工汉化小队规则大全》中《" + esc(src_file) + "》的美化阅读版："
        "正文与图片逐字/原样取自该 PDF 的结构化抽取结果，未作改写、解释、翻译或补写。"
        '<a href="./index.html">返回总目录</a>。</p>'
    )
    footer = footer_html("team", extra_footer)

    page_data = {"kind": "team", "slug": slug, "printUnits": units}
    title = name_zh + (" · " + name_en if name_en else "") + "｜人工汉化规则美化阅读版"
    desc = (name_zh + "（" + name_en + "）" if name_en else name_zh) + \
        "小队规则：概览、阵营规则、阵营装备、战略计谋、交战计谋、特工卡与比赛记录表。" \
        "正文逐字取自人工汉化 PDF，非官方阅读版。"

    css, js, overlays = load_css_js()
    tpl = read_text(os.path.join(TEMPLATE_DIR, "team.html.tpl"))
    page = fill_template(tpl, {
        "TITLE": esc(title),
        "DESC": esc_attr(desc),
        "CSS": css,
        "HEADER": header,
        "PRINT_HEAD": print_head,
        "MAIN": "\n".join(section_html),
        "FOOTER": footer,
        "OVERLAYS": overlays,
        "PAGE_JSON": js_json(page_data),
        "JS": js,
    })
    page, img_stats = bake_images(page, {tok: p for p, tok in r.tokens.items()}, TEAM_TIERS, TEAM_BUDGET)

    out_path = os.path.join(OUT_DIR, slug + ".html")
    write_text(out_path, page)
    size = os.path.getsize(out_path)

    stats = {
        "slug": slug,
        "sections": len(nav_items),
        "blocks": r.total,
        "images": len(r.tokens),
        "missing": r.missing,
        "size": size,
        "img_stats": img_stats,
        "warnings": [],
        "unknown": sorted(r.unknown),
        "tables": len(record_tables),
    }
    if missing_keys:
        stats["warnings"].append("缺板块 " + "/".join(missing_keys))
    if unknown_sections:
        stats["warnings"].append("未知板块字段 " + "/".join(unknown_sections))
    if r.unknown:
        stats["warnings"].append("未知块类型 " + "/".join(sorted(r.unknown)))
    if r.missing:
        stats["warnings"].append("缺图 " + str(len(r.missing)) + " 个")
    if img_stats["over"]:
        stats["warnings"].append("图片超预算（已降到最后一档）")
    if img_stats.get("failed"):
        stats["warnings"].append("图片读取失败 " + str(len(img_stats["failed"])) + " 个（已用透明占位）")
    if size > 2_500_000:
        stats["warnings"].append("单页超过 2.5MB")
    if not quiet:
        print_team_stats(stats)
    return stats


def has_content(sec: dict) -> bool:
    if sec.get("blocks") or sec.get("intro") or sec.get("items") or sec.get("tables"):
        return True
    return False


def print_team_stats(st: dict) -> None:
    im = st["img_stats"]
    line = ("  " + st["slug"] + "：" + str(st["sections"]) + " 板块 · " + str(st["blocks"]) + " 块 · "
            + str(st["images"]) + " 图 · 记录表 " + str(st["tables"]) + " 张 · " + fmt_kb(st["size"]))
    if st["images"]:
        line += ("（图片 " + fmt_kb(im["bytes"]) + "，WebP 宽≤" + str(im["width"])
                 + " 质量" + str(im["quality"]) + "）")
    print(line)
    for w in st["warnings"]:
        print("    ! " + w)
    if st["missing"]:
        print("    ! 缺图片文件：" + ", ".join(st["missing"][:8]) + (" …" if len(st["missing"]) > 8 else ""))


# ---------------------------------------------------------------- 核心规则页
def safe_id(raw, used: set) -> str:
    base = re.sub(r"[^0-9A-Za-z_\-]+", "-", str(raw or "")).strip("-")
    if not base:
        base = "sec"
    candidate = base
    i = 2
    while candidate in used:
        candidate = base + "-" + str(i)
        i += 1
    used.add(candidate)
    return candidate


def core_is_ready() -> bool:
    return os.path.isfile(CORE_JSON)


def build_core(quiet: bool = False) -> dict | None:
    if not os.path.isfile(CORE_JSON):
        print("  ! 跳过核心规则页：data/core/core-rules.json 尚未生成（不报错）")
        return None
    data = load_json(CORE_JSON)
    sections = data.get("sections") or []
    if not isinstance(sections, list) or not sections:
        print("  ! 跳过核心规则页：core-rules.json 里没有 sections")
        return None
    meta = data.get("meta") or {}
    source = data.get("source") or {}
    toc = data.get("toc") or []
    title = meta.get("title") or "核心规则"
    version = meta.get("version") or ""
    src_file = source.get("file") or ""
    src_pages = source.get("pages") or ""

    # 1) 先整理 section 元数据（html id / 标题 / 层级 / 页码 / 块渲染）
    r = Renderer(CORE_DIR)
    used = set()
    section_meta = []
    sec_by_raw = {}
    sec_by_title = {}
    for idx, sec in enumerate(sections):
        if not isinstance(sec, dict):
            continue
        raw_id = str(sec.get("id") or ("s" + str(idx + 1)))
        html_id = "sec-" + safe_id(raw_id, used)
        title_sec = sec.get("title") or ""
        try:
            level = int(sec.get("level") or 1)
        except (TypeError, ValueError):
            level = 1
        body = '<div class="panel blocks">' + r.render_blocks(sec.get("blocks") or [],
                                                              "c-" + html_id) + "</div>"
        section_meta.append({"raw_id": raw_id, "html_id": html_id, "title": title_sec,
                             "level": level, "page": sec.get("page"), "body": body})
        sec_by_raw.setdefault(raw_id, html_id)
        if title_sec and title_sec not in sec_by_title:
            sec_by_title[title_sec] = html_id
    if not section_meta:
        print("  ! 跳过核心规则页：sections 全部无效")
        return None
    section_ids = [m["html_id"] for m in section_meta]
    doc_index = {}
    for i, m in enumerate(section_meta):
        doc_index[m["html_id"]] = i

    def target_for(entry: dict):
        raw = str(entry.get("id") or "")
        t = sec_by_raw.get(raw)
        if t is None:
            t = sec_by_title.get(str(entry.get("title") or ""))
        return t

    # 2) 目录：toc 优先（无 toc 时退回 sections 自身）
    toc_entries = [e for e in toc if isinstance(e, dict)]
    if not toc_entries:
        toc_entries = [{"id": m["raw_id"], "level": max(1, m["level"]), "title": m["title"]}
                       for m in section_meta]
    # 章节号取 toc 一级标题顺序，保证与目录显示一致
    chapter_no = {}
    n_ch = 0
    for entry in toc_entries:
        try:
            level = int(entry.get("level") or 1)
        except (TypeError, ValueError):
            level = 1
        if level <= 1:
            n_ch += 1
            t = target_for(entry)
            if t and t not in chapter_no:
                chapter_no[t] = f"{n_ch:02d}"
    toc_html = render_core_toc(toc_entries, target_for)

    # 3) 渲染 section
    section_elems = []
    for m in section_meta:
        num = chapter_no.get(m["html_id"], "")
        num_html = '<span class="sec-num">' + esc(num) + "</span>" if num else ""
        page = pages_hint([m["page"]] if m["page"] else [])
        cls = "sec core-sec" + (" lvl" + str(m["level"]) if m["level"] > 1 else "")
        section_elems.append(
            '<section class="' + cls + '" id="' + m["html_id"] + '" data-sec="' + m["html_id"]
            + '" data-title="' + esc_attr(m["title"]) + '">'
            '<div class="sec-head">' + num_html
            + '<h2 id="hd-' + m["html_id"] + '" data-search data-kind="板块">' + esc(m["title"]) + "</h2>"
            + page + '</div><div class="sec-body">' + m["body"] + "</div></section>"
        )

    # 4) 打印分组：按 toc 一级标题分组，按文档顺序排列
    units = []
    group = None
    used_targets = set()
    for entry in toc_entries:
        try:
            level = int(entry.get("level") or 1)
        except (TypeError, ValueError):
            level = 1
        target = target_for(entry)
        if level <= 1:
            group = {"id": "g" + str(len(units) + 1),
                     "label": entry.get("title") or ("第 " + str(len(units) + 1) + " 部分"),
                     "num": f"{len(units) + 1:02d}", "ids": [], "empty": False}
            units.append(group)
        if group is None:
            group = {"id": "g1", "label": "全部内容", "num": "01", "ids": [], "empty": False}
            units.append(group)
        if target and target not in group["ids"]:
            group["ids"].append(target)
            used_targets.add(target)
    unreferenced = [sid for sid in section_ids if sid not in used_targets]
    if unreferenced:
        label = "其余内容"
        if len(unreferenced) == 1:
            for m in section_meta:
                if m["html_id"] == unreferenced[0] and m["title"]:
                    label = m["title"]
                    break
        units.append({"id": "g" + str(len(units) + 1), "label": label,
                      "num": f"{len(units) + 1:02d}", "ids": unreferenced, "empty": False})
    units = [u for u in units if u["ids"]]
    if not units:
        units = [{"id": "all", "label": "全部内容", "num": "01", "ids": section_ids, "empty": False}]
    units.sort(key=lambda u: min(doc_index.get(x, 10 ** 9) for x in u["ids"]))
    for i, u in enumerate(units, start=1):
        u["num"] = f"{i:02d}"

    toc_count = len(toc_entries)
    toc_title_html = ('<p class="toc-title"><span>规则目录</span><span>' + str(toc_count) + "</span></p>")
    toc_block = toc_title_html + toc_html
    mobile = ('<details class="toc toc-mobile" id="toc-mobile"><summary>规则目录 · ' + str(toc_count)
              + " 条</summary>" + toc_html + "</details>")
    main = (mobile
            + '<div class="core-layout"><aside class="toc" aria-label="规则目录">' + toc_block + "</aside>"
            + '<div class="core-sections">' + "\n".join(section_elems) + "</div></div>")

    subtitle = src_file[:-4] if src_file.lower().endswith(".pdf") else src_file
    chips = []
    if version:
        chips.append('<span class="chip ver">' + esc(version) + "</span>")
    if src_file:
        src_text = "来源：人工汉化《" + src_file + "》"
        if src_pages:
            src_text += " · " + str(src_pages) + " 页"
        chips.append('<span class="chip src"><b>' + esc(src_text) + "</b></span>")
    header = hero_header(
        "人工汉化总规 · 美化阅读版",
        '<h1 class="team-name">' + esc(title) + "</h1>",
        subtitle,
        chips,
        tools_html(True, True),
    )
    print_head = (
        '<div id="print-head" aria-hidden="true">'
        '<p class="ph-title">' + esc(title) + "</p>"
        '<p class="ph-meta">' + esc(version)
        + (" · 来源：人工汉化《" + esc(src_file) + "》" if src_file else "")
        + (" · " + str(src_pages) + " 页" if src_pages else "")
        + " · 打印板块：<span id=\"ph-scope\">全部</span></p>"
        '<p class="ph-legal">非官方阅读版 · 内容逐字取自人工汉化 PDF · 版权归 Games Workshop · 正式比赛以官方规则为准</p>'
        "</div>"
    )
    extra_footer = (
        "<p>本页是《" + esc(src_file or title) + "》的美化阅读版："
        "正文与图片逐字/原样取自该 PDF 的结构化抽取结果，未作改写、解释、翻译或补写。"
        '<a href="./index.html">返回总目录</a>。</p>'
    )
    footer = footer_html("core", extra_footer)
    page_data = {"kind": "core", "slug": "core", "printUnits": units}
    page_title = title + (" · " + version if version else "") + "｜人工汉化规则美化阅读版"
    desc = ("《杀戮小队》第三版人工汉化总规核心规则的美化阅读版：完整目录、正文与插图逐字取自人工汉化 PDF，"
            "非官方阅读版。")

    css, js, overlays = load_css_js()
    tpl = read_text(os.path.join(TEMPLATE_DIR, "core.html.tpl"))
    page = fill_template(tpl, {
        "TITLE": esc(page_title),
        "DESC": esc_attr(desc),
        "CSS": css,
        "HEADER": header,
        "PRINT_HEAD": print_head,
        "MAIN": main,
        "FOOTER": footer,
        "OVERLAYS": overlays,
        "PAGE_JSON": js_json(page_data),
        "JS": js,
    })
    page, img_stats = bake_images(page, {tok: p for p, tok in r.tokens.items()}, CORE_TIERS, CORE_BUDGET)
    out_path = os.path.join(OUT_DIR, "core-rules.html")
    write_text(out_path, page)
    size = os.path.getsize(out_path)
    stats = {"sections": len(section_elems), "toc": toc_count, "blocks": r.total,
             "images": len(r.tokens), "size": size, "img_stats": img_stats,
             "missing": r.missing, "units": len(units)}
    if not quiet:
        print("  核心规则：" + str(len(section_elems)) + " 节 · 目录 " + str(toc_count) + " 条 · "
              + str(r.total) + " 块 · " + str(len(r.tokens)) + " 图 · " + fmt_kb(size)
              + ("（图片 " + fmt_kb(img_stats["bytes"]) + "，宽≤" + str(img_stats["width"])
                 + " 质量" + str(img_stats["quality"]) + "）" if r.tokens else ""))
        warns = []
        if r.missing:
            warns.append("缺图 " + str(len(r.missing)) + " 个")
        if img_stats.get("failed"):
            warns.append("图片读取失败 " + str(len(img_stats["failed"])) + " 个（已用透明占位）")
        for w in warns:
            print("    ! " + w)
    return stats


def render_core_toc(entries: list, target_for) -> str:
    out = []
    depth = 0
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        try:
            level = int(entry.get("level") or 1)
        except (TypeError, ValueError):
            level = 1
        level = max(1, min(level, 4))
        if level > depth + 1:
            level = depth + 1
        title = entry.get("title") or ""
        target = target_for(entry)
        label = esc(title)
        if target:
            link = ('<a href="#' + target + '" data-target="' + target + '">' + label + "</a>")
        else:
            link = '<span class="toc-plain">' + label + "</span>"
        while depth > level:
            out.append("</li></ul>")
            depth -= 1
        if level > depth:
            while depth < level:
                out.append('<ul class="toc-list">')
                depth += 1
            out.append('<li class="lvl' + str(level) + '">' + link)
        else:
            if out:
                out.append("</li>")
            out.append('<li class="lvl' + str(level) + '">' + link)
    while depth > 0:
        out.append("</li></ul>")
        depth -= 1
    return "".join(out) if out else '<p class="toc-empty">（无目录）</p>'


# ---------------------------------------------------------------- 总目录
def scan_teams() -> tuple[list[dict], list[str]]:
    teams = []
    skipped = []
    if not os.path.isdir(TEAMS_DIR):
        return teams, skipped
    for entry in sorted(os.listdir(TEAMS_DIR)):
        team_dir = os.path.join(TEAMS_DIR, entry)
        team_path = os.path.join(team_dir, "team.json")
        if not os.path.isfile(team_path):
            continue
        try:
            team = load_json(team_path)
        except Exception as exc:
            skipped.append(entry + "（JSON 解析失败：" + str(exc) + "）")
            continue
        if not isinstance(team.get("sections"), dict) or not team.get("sections"):
            skipped.append(entry + "（旧 schema，无 sections）")
            continue
        meta = team.get("meta") or {}
        source = team.get("source") or {}
        teams.append({
            "slug": str(team.get("slug") or entry),
            "dir": entry,
            "name_zh": meta.get("name_zh") or entry,
            "name_en": meta.get("name_en") or "",
            "subtitle": meta.get("subtitle") or "",
            "version": meta.get("version") or "",
            "pages": source.get("pages") or "",
            "file": source.get("file") or "",
            "operatives": len(((team.get("sections") or {}).get("operatives") or {}).get("items") or []),
            "ploys": len(((team.get("sections") or {}).get("strategic") or {}).get("items") or [])
            + len(((team.get("sections") or {}).get("firefight") or {}).get("items") or []),
        })
    return teams, skipped


def index_order() -> dict:
    path = os.path.join(TEAMS_DIR, "index.json")
    if not os.path.isfile(path):
        return {}
    try:
        data = load_json(path)
    except Exception:
        return {}
    order = {}
    if isinstance(data, list):
        for i, item in enumerate(data):
            if isinstance(item, dict) and item.get("slug"):
                order.setdefault(str(item["slug"]), i)
    return order


def build_index() -> dict:
    teams, skipped = scan_teams()
    order = index_order()
    teams.sort(key=lambda t: (order.get(t["dir"], 10 ** 6), order.get(t["slug"], 10 ** 6), t["slug"]))
    cards = []
    for t in teams:
        href = "./" + t["slug"] + ".html"
        has_page = os.path.isfile(os.path.join(OUT_DIR, t["slug"] + ".html"))
        meta_bits = []
        if t["pages"]:
            meta_bits.append("人工汉化 · <b>" + esc(t["pages"]) + "</b> 页")
        if t["operatives"]:
            meta_bits.append("特工 <b>" + str(t["operatives"]) + "</b>")
        if t["ploys"]:
            meta_bits.append("计谋 <b>" + str(t["ploys"]) + "</b>")
        text_attr = " ".join([t["name_zh"], t["name_en"], t["subtitle"]])
        en_html = '<span class="tc-en">' + esc(t["name_en"]) + "</span>" if t["name_en"] else ""
        ver_html = '<span class="tc-ver">' + esc(t["version"]) + "</span>" if t["version"] else ""
        sub_html = '<p class="tc-sub">' + esc(t["subtitle"]) + "</p>" if t["subtitle"] else '<p class="tc-sub"></p>'
        inner = (
            '<div class="tc-top"><span class="tc-name">' + esc(t["name_zh"]) + "</span>"
            + en_html + ver_html + "</div>"
            + sub_html
            + ('<div class="tc-meta">' + "".join("<span>" + b + "</span>" for b in meta_bits) + "</div>"
               if meta_bits else "")
        )
        if has_page:
            cards.append('<a class="team-card" href="' + href + '" data-team data-text="'
                         + esc_attr(text_attr) + '">' + inner + "</a>")
        else:
            cards.append('<div class="team-card" data-team data-text="' + esc_attr(text_attr)
                         + '" style="opacity:.6"><div class="tc-top"><span class="tc-name">'
                         + esc(t["name_zh"]) + "</span>" + en_html + ver_html + "</div>" + sub_html
                         + '<div class="tc-meta"><span>尚未构建</span></div></div>')

    core_html = ""
    core_meta = {}
    if os.path.isfile(CORE_JSON):
        try:
            cdata = load_json(CORE_JSON)
            core_meta = cdata.get("meta") or {}
            csource = cdata.get("source") or {}
            core_meta["pages"] = csource.get("pages") or ""
            core_meta["file"] = csource.get("file") or ""
            core_meta["toc"] = len(cdata.get("toc") or [])
        except Exception:
            core_meta = {}
    if os.path.isfile(os.path.join(OUT_DIR, "core-rules.html")):
        ctitle = core_meta.get("title") or "核心规则"
        cver = core_meta.get("version") or ""
        csub = []
        if core_meta.get("toc"):
            csub.append("目录 " + str(core_meta["toc"]) + " 条")
        if core_meta.get("pages"):
            csub.append(str(core_meta["pages"]) + " 页")
        if core_meta.get("file"):
            csub.append("人工汉化《" + core_meta["file"] + "》")
        core_html = (
            '<a class="core-card" href="./core-rules.html">'
            '<span class="cc-badge">总规</span>'
            '<span class="cc-body"><span class="cc-title">' + esc(ctitle)
            + ((" · " + esc(cver)) if cver else "") + "</span>"
            '<span class="cc-sub">' + esc(" · ".join(csub) if csub else "完整核心规则") + "</span></span>"
            '<span class="cc-go">打开 →</span></a>'
        )

    grid = core_html + "".join(cards)
    main = ('<div class="grid" id="idx-grid">' + grid + "</div>"
            '<div class="idx-empty" id="idx-empty" style="display:none">没有匹配的队伍，换个关键词试试。</div>')

    n_teams = len(teams)
    header = (
        '<header class="mast"><div class="wrap">'
        '<div class="mast-top"><span class="home-link" aria-hidden="true">人工汉化规则 · 美化阅读版</span>'
        + tools_html(False, False) + "</div>"
        '<div class="idx-hero"><p class="en">KILL TEAM · 第三版 · 人工汉化</p>'
        "<h1>杀戮小队 人工汉化规则大全</h1>"
        "<p>《人工汉化小队规则大全》与《杀戮小队 三版 官中修订版 v12.0》这两批人工汉化 PDF 的美化阅读版："
        "正文逐字取自 PDF，仅做排版、导航、搜索、打印与记录表。</p>"
        '<div class="idx-toolbar"><label class="idx-filter" for="idx-filter">'
        '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/>'
        '<path d="m15.4 15.4 5.1 5.1"/></svg>'
        '<input id="idx-filter" type="search" placeholder="筛选队伍：中文名 / 英文名 / 副标题" '
        'aria-label="筛选队伍" autocomplete="off" spellcheck="false"></label>'
        '<span class="idx-count" id="idx-count">' + str(n_teams) + " 支</span></div>"
        "</div></div></header>"
    )
    extra = (
        "<p>本站是《人工汉化小队规则大全》（已收录 " + str(n_teams) + " 支小队）与"
        "《杀戮小队 三版 官中修订版 v12.0》人工汉化 PDF 的美化阅读版：所有规则正文、卡图与插图均"
        "逐字/原样取自对应 PDF 的结构化抽取结果，未作改写、解释、翻译或补写。</p>"
        '<p>核心规则入口：<a href="./core-rules.html">核心规则</a> · '
        "队伍页均为单文件，可离线打开或直接分享。</p>"
    )
    footer = footer_html("index", extra)
    page_data = {"kind": "index", "slug": "site", "printUnits": []}
    css, js, _overlays = load_css_js()
    tpl = read_text(os.path.join(TEMPLATE_DIR, "index.html.tpl"))
    page = fill_template(tpl, {
        "TITLE": "杀戮小队 人工汉化规则大全｜人工汉化规则美化阅读版",
        "DESC": "《人工汉化小队规则大全》与《杀戮小队 三版 官中修订版 v12.0》人工汉化 PDF 的美化阅读版："
                "正文逐字取自 PDF，非官方。",
        "CSS": css,
        "HEADER": header,
        "MAIN": main,
        "FOOTER": footer,
        "PAGE_JSON": js_json(page_data),
        "JS": js,
    })
    out_path = os.path.join(OUT_DIR, "index.html")
    write_text(out_path, page)
    size = os.path.getsize(out_path)
    print("  总目录：" + str(n_teams) + " 支队伍 · " + fmt_kb(size))
    for s in skipped:
        print("    ! 跳过 " + s)
    return {"teams": n_teams, "size": size, "skipped": skipped}


# ---------------------------------------------------------------- 顶层入口
def prune_output(keep: set) -> None:
    if not os.path.isdir(OUT_DIR):
        return
    removed = 0
    for name in os.listdir(OUT_DIR):
        path = os.path.join(OUT_DIR, name)
        if os.path.isfile(path) and name.endswith(".html") and name not in keep:
            os.remove(path)
            removed += 1
    if removed:
        print("  清理过期页面 " + str(removed) + " 个")


def build_all() -> int:
    started = time.time()
    os.makedirs(OUT_DIR, exist_ok=True)
    teams, skipped = scan_teams()
    if not teams:
        print("data/teams 下还没有可构建的队伍（需要 team.json 且含 sections）。")
    built = []
    errors = []
    total = len(teams)
    for i, t in enumerate(teams, start=1):
        slug = t["dir"]
        print("[" + str(i) + "/" + str(total) + "] " + slug)
        try:
            st = build_team(slug)
            built.append(slug)
        except SkipTeam as exc:
            print("  ! 跳过：" + str(exc))
        except Exception as exc:
            errors.append((slug, exc))
            print("  × 构建失败：" + str(exc))
            if os.environ.get("KT_DEBUG"):
                traceback.print_exc()
    core_ok = False
    try:
        core_stats = build_core()
        core_ok = core_stats is not None
    except Exception as exc:
        errors.append(("core-rules", exc))
        print("  × 核心规则页构建失败：" + str(exc))
        if os.environ.get("KT_DEBUG"):
            traceback.print_exc()
    try:
        build_index()
    except Exception as exc:
        errors.append(("index", exc))
        print("  × 总目录构建失败：" + str(exc))
        if os.environ.get("KT_DEBUG"):
            traceback.print_exc()
    keep = set(s + ".html" for s in built)
    keep.add("index.html")
    # 核心规则页构建失败时保留上一版成品，避免站点突然少一个页面
    if core_ok or os.path.exists(os.path.join(OUT_DIR, "core-rules.html")):
        keep.add("core-rules.html")
    prune_output(keep)
    for s in skipped:
        print("  ! 跳过 " + s)
    size_total = 0
    for s in built:
        size_total += os.path.getsize(os.path.join(OUT_DIR, s + ".html"))
    secs = time.time() - started
    print("")
    print("完成：" + str(len(built)) + " 个队伍页" + (" + 核心规则页" if core_ok else "")
          + " + 总目录；用时 " + f"{secs:.1f}s；队伍页合计 " + fmt_mb(size_total))
    if errors:
        print("失败 " + str(len(errors)) + " 项：")
        for name, exc in errors:
            print("  × " + name + "：" + str(exc))
        return 1
    return 0


def build_one(slug: str) -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    try:
        st = build_team(slug)
    except SkipTeam as exc:
        print("跳过：" + str(exc))
        return 0
    except Exception as exc:
        print("构建失败：" + str(exc))
        if os.environ.get("KT_DEBUG"):
            traceback.print_exc()
        return 1
    print("  输出 " + os.path.join("dist", "site", slug + ".html")
          + "（" + fmt_kb(st["size"]) + "）")
    return 0


def build_core_only() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    try:
        st = build_core()
    except Exception as exc:
        print("构建失败：" + str(exc))
        if os.environ.get("KT_DEBUG"):
            traceback.print_exc()
        return 1
    if st is None:
        return 0
    print("  输出 " + os.path.join("dist", "site", "core-rules.html") + "（" + fmt_kb(st["size"]) + "）")
    return 0


def build_index_only() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    try:
        build_index()
    except Exception as exc:
        print("构建失败：" + str(exc))
        if os.environ.get("KT_DEBUG"):
            traceback.print_exc()
        return 1
    return 0


USAGE = """用法：
  python tools/build.py --all         全部队伍 + 总目录（核心规则数据存在时一并构建）
  python tools/build.py <slug>        单队页
  python tools/build.py --core        只构建核心规则页
  python tools/build.py --index       只构建总目录
"""


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(USAGE)
        return 0 if args else 1
    if "--all" in args:
        return build_all()
    if "--core" in args:
        return build_core_only()
    if "--index" in args:
        return build_index_only()
    slug = args[0]
    return build_one(slug)


if __name__ == "__main__":
    sys.exit(main())
