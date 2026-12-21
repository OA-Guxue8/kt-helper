# -*- coding: utf-8 -*-
"""kt-helper 构建脚本：把逐字抽取的 JSON 渲染成单文件离线美化阅读页。

定位：presentation 层（排版/配色/导航/搜索/打印/深浅色/锚点/关键词浮层/编队交互），
正文、图片与所有文字来自 data/teams/<slug>/ 下的逐字抽取 JSON，本脚本不生成、不改写规则文本。

支持的数据（全部可选，缺了就优雅降级，不崩不空白）：
- team.json                队伍正文（sections / overview / operatives[].art）
- builder.json             编队数据（composition / operatives[].groups / equipment）
- data/glossary/glossary.json  关键词词条（最长匹配 + 浮层逐字条文 + 来源）
- team.json schema=kt-zh-team-fallback/1  版式未识别时的“按页呈现”通用页

ref 块（武器规则/关键词解释）在条目末尾按「规则说明」分组完整显示，并带 data-kind="ref"
供 tools/verify.py 统计，打印时同样保留。

用法：
    python tools/build.py --all          # 全部登记队伍 + 总目录（构建前清理过期页面）
    python tools/build.py <slug>         # 单队页
    python tools/build.py --index        # 只构建总目录

产物：dist/site/<slug>.html、dist/site/index.html
图片以 WebP（宽 <= 1100，质量 <= 82）base64 内联；单队页目标 <= 2.5MB。
首屏加载反馈：构建时把每张 <img> 在 gzip 传输流中的位置写进 window.KT_BOOT，
template/loader.js 据此显示真实百分比与「正在加载什么」；无 JS / 打印时自动隐藏。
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
import zlib

from PIL import Image, ImageOps

from operative_abilities import ability_heading, split_ability_blocks
from texture_guard import paper_texture_ok

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(ROOT, "template")
OUT_DIR = os.path.join(ROOT, "dist", "site")
TEAMS_DIR = os.path.join(ROOT, "data", "teams")
GLOSSARY_PATH = os.path.join(ROOT, "data", "glossary", "glossary.json")
THEMES_PATH = os.path.join(ROOT, "config", "team-themes.json")
DEFAULT_THEME = {"accent": "#c8501f", "glyph": "◆"}

# 板块顺序固定：概览 / 阵营规则 / 阵营装备 / 战略计谋 / 交战计谋 / 特工 / 编队
SECTION_ORDER = [
    ("rules", "阵营规则"),
    ("equipment", "阵营装备"),
    ("strategic", "战略计谋"),
    ("firefight", "交战计谋"),
    ("operatives", "特工"),
]
REQUIRED_KEYS = [k for k, _ in SECTION_ORDER]
# 板块英文副标（与旧版设计一致，纯展示层，不涉及规则文字）
SECTION_EN = {
    "rules": "FACTION RULES",
    "equipment": "FACTION EQUIPMENT",
    "strategic": "STRATEGIC PLOYS",
    "firefight": "FIREFIGHT PLOYS",
    "operatives": "OPERATIVES",
    "overview": "OVERVIEW",
}
FALLBACK_SCHEMA = "kt-zh-team-fallback/1"

# 卡册风各板块的卡片默认折叠：规则正文量大，先给「卡名索引」，点开再读；
# 装备/计谋是速查卡，默认展开。要调整只改这里（true/false）。
CODEX_FOLD_DEFAULT = {"rules": True, "equipment": False, "strategic": False, "firefight": False}

# 图片预算 / 压缩档位（首档即满足"宽<=1100、质量<=82"；超预算时逐档降）
TEAM_BUDGET = 2_350_000
TEAM_TIERS = [(1100, 82), (1040, 78), (980, 74), (900, 68), (820, 62), (720, 56), (640, 50)]

# 首屏加载进度：模板占位符 → inject_boot() 换成每页的真实里程碑 JSON
BOOT_JSON_TOKEN = "__KT_BOOT_JSON__"
IMG_TAG_RE = re.compile(r"<img\s[^>]*>", re.I)
TEMPLATE_OPEN_RE = re.compile(r"<template\b", re.I)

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


def load_team_themes() -> dict:
    """队伍视觉主题（阵营强调色 + 章节徽记字）。纯展示层，不影响任何规则文字。"""
    try:
        data = load_json(THEMES_PATH)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


TEAM_THEMES = load_team_themes()


def team_theme(slug: str) -> dict:
    theme = dict(DEFAULT_THEME)
    raw = TEAM_THEMES.get(slug)
    if isinstance(raw, dict):
        for key in ("accent", "glyph"):
            if raw.get(key):
                theme[key] = str(raw[key])
    return theme


def load_team_textures(slug: str) -> dict:
    """官方卡面材质贴图（extract_card_texture.py 生成）：黑卡头纹理 + 纸面纹理。

    纸面贴图会在卡身里平铺；注入前再过一次质量闸门，带深色杂点的旧素材
    直接忽略（页面退回干净的 CSS 纸面），不能把黑斑带上线。
    """
    out = {}
    base = os.path.join(TEAMS_DIR, slug, "assets")
    for key, name in (("head", "card-tex-head.png"), ("paper", "card-tex-paper.png")):
        path = os.path.join(base, name)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        if data and len(data) <= 200_000:
            if key == "paper":
                try:
                    with Image.open(io.BytesIO(data)) as tile:
                        if not paper_texture_ok(tile.convert("RGB").tobytes(), 3):
                            print("    ! 纸面材质含深色杂点，已忽略：" + path)
                            continue
                except Exception:
                    print("    ! 纸面材质无法解析，已忽略：" + path)
                    continue
            out[key] = "data:image/png;base64," + base64.b64encode(data).decode("ascii")
    return out


def load_team_emblem(slug: str) -> tuple[str, str]:
    """官方阵营徽记（extract_faction_emblem.py 生成）：返回 (data URI, 主色)。

    没有徽记时返回 ("", "")，页面退回单字徽记与 config 里的强调色。
    """
    path = os.path.join(TEAMS_DIR, slug, "assets", "faction-emblem.png")
    if not os.path.isfile(path):
        return "", ""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return "", ""
    if not data or len(data) > 200_000:
        return "", ""
    color = ""
    meta_path = os.path.join(TEAMS_DIR, slug, "assets", "faction-emblem.json")
    try:
        with open(meta_path, encoding="utf-8") as fh:
            color = str((json.load(fh) or {}).get("color") or "")
    except (OSError, ValueError):
        color = ""
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = ""
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii"), color


def _hex_rgb(color: str) -> tuple[int, int, int]:
    text = str(color or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        text = "c8501f"
    try:
        return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except ValueError:
        return 200, 80, 31


def theme_css(theme: dict, emblem: str = "", textures: dict | None = None) -> str:
    """把队伍主题注入成 CSS 变量（只覆盖视觉层；emblem=官方徽记，textures=官方卡面材质）。"""
    accent = str(theme.get("accent") or DEFAULT_THEME["accent"])
    r, g, b = _hex_rgb(accent)
    css = (
        "\n/* ---- 队伍主题（config/team-themes.json，纯视觉层） ---- */\n"
        ":root{--faction:%s;--faction-rgb:%d,%d,%d;"
        "--faction-soft:rgba(%d,%d,%d,.14);--faction-line:rgba(%d,%d,%d,.45);"
        % (accent, r, g, b, r, g, b, r, g, b)
    )
    if emblem:
        css += '--faction-emblem:url("' + emblem + '");'
    textures = textures or {}
    for key, var in (("head", "--tex-head"), ("paper", "--tex-paper")):
        if textures.get(key):
            css += var + ':url("' + str(textures[key]) + '");'
    css += "}\n"
    return css


def _glossary_term(raw: dict, fallback_file: str = "") -> dict | None:
    if not isinstance(raw, dict) or not raw.get("term") or not raw.get("full"):
        return None
    source = raw.get("source") if isinstance(raw.get("source"), dict) else {}
    src = {"file": source.get("file") or fallback_file, "page": source.get("page")}
    try:
        priority = int(raw.get("priority") or 0)
    except (TypeError, ValueError):
        priority = 0
    return {
        "id": str(raw.get("id") or raw["term"]),
        "term": str(raw["term"]),
        "aliases": [str(a) for a in (raw.get("aliases") or []) if a],
        "full": str(raw["full"]),
        "source": src,
        "group": str(raw.get("group") or ""),
        "priority": priority,
    }


def load_glossary(slug: str, team: dict | None = None) -> list[dict]:
    """合并关键词词条：data/glossary/core-terms.json（总规逐字）+ team.json 的 glossary（本队逐字）。

    同名词条以本队 glossay 优先（更贴合该队 PDF 原文）。缺文件/坏文件都优雅跳过。
    输出字段：id/term/aliases/full/source{file,page}/group/priority，供页面内浮层使用。
    """
    merged: dict[str, dict] = {}

    def add(term: dict | None):
        if not term:
            return
        merged[term["term"]] = term

    def load_file(path: str):
        if not os.path.isfile(path):
            return
        try:
            data = load_json(path)
        except Exception as exc:
            print("    ! 关键词词条库解析失败（已忽略）：" + os.path.basename(path) + "：" + str(exc))
            return
        terms = data.get("terms") if isinstance(data, dict) else None
        if not isinstance(terms, list):
            return
        for raw in terms:
            term = _glossary_term(raw)
            if not term:
                continue
            teams = raw.get("teams")
            if isinstance(teams, list) and teams and "all" not in teams and slug not in teams:
                continue
            add(term)

    load_file(GLOSSARY_PATH)                                   # 兼容旧契约 glossary.json
    load_file(os.path.join(ROOT, "data", "glossary", "core-terms.json"))
    if isinstance(team, dict) and isinstance(team.get("glossary"), list):
        src_file = ((team.get("source") or {}).get("file")) or ""
        for idx, raw in enumerate(team["glossary"]):
            if not isinstance(raw, dict):
                continue
            raw = dict(raw)
            raw.setdefault("id", slug + "-glossary-" + str(idx + 1))
            term = _glossary_term(raw, fallback_file=src_file)
            if term:
                term["priority"] = int(raw.get("priority") or 0)
                term["group"] = str(raw.get("group") or "本队规则")
                term["source"] = {"file": src_file, "page": (raw.get("source") or {}).get("page")
                                  if isinstance(raw.get("source"), dict) else raw.get("page")}
                add(term)
    return list(merged.values())


def load_builder(team_dir: str) -> dict | None:
    path = os.path.join(team_dir, "builder.json")
    if not os.path.isfile(path):
        return None
    try:
        data = load_json(path)
        return data if isinstance(data, dict) else None
    except Exception as exc:
        print("    ! builder.json 解析失败（已忽略）：" + str(exc))
        return None


def is_fallback_team(team: dict) -> bool:
    if str(team.get("schema") or "") == FALLBACK_SCHEMA:
        return True
    pages = team.get("pages")
    return (not isinstance(team.get("sections"), dict) or not team.get("sections")) \
        and isinstance(pages, list) and bool(pages)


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


def _template_ranges(page: str) -> list[tuple[int, int]]:
    """<template>…</template> 的区间：里面的 <img> 不会进入 document.images，算进度时要跳过。"""
    ranges = []
    pos = 0
    while True:
        m = TEMPLATE_OPEN_RE.search(page, pos)
        if not m:
            break
        end = page.find("</template>", m.end())
        stop = len(page) if end < 0 else end + len("</template>")
        ranges.append((m.start(), stop))
        pos = stop
    return ranges


def _gzip_milestones(page: str) -> tuple[int, list[int]]:
    """返回 (gzip 后总字节数, 每张可见 <img> 结束处的 gzip 字节位置)。

    GitHub Pages 以 gzip 传输页面；按压缩后的位置算百分比，进度才和真实下载
    时间对得上。增量压缩，整体 O(页面大小)。
    """
    ranges = _template_ranges(page)
    comp = zlib.compressobj(6)
    total = 0
    marks: list[int] = []
    prev = 0
    for m in IMG_TAG_RE.finditer(page):
        if any(a <= m.start() < b for a, b in ranges):
            continue
        total += len(comp.compress(page[prev:m.end()].encode("utf-8")))
        prev = m.end()
        marks.append(total)
    total += len(comp.compress(page[prev:].encode("utf-8"))) + len(comp.flush())
    return total, marks


def boot_config(page: str, kind: str) -> dict:
    """首屏加载进度配置：总字节数 + 每张图片到达时的千分比位置。

    loader.js 用 document.images.length 观察“解析到第几张图”，把它映射成
    传输百分比；这样百分比会随真实下载推进，而不是假动画。
    """
    gz_total, marks = _gzip_milestones(page)
    raw_total = len(page.encode("utf-8"))
    pcts: list[int] = []
    last = 0
    for pos in marks:
        pct = int(round(1000.0 * pos / max(1, gz_total)))
        if pct <= last:
            pct = last + 1
        pcts.append(pct)
        last = pct
    # 收尾余量：最后一张图之后还有脚本/数据要下载解析，进度条留到 97% 以内
    if pcts and pcts[-1] > 970:
        scale = 970.0 / pcts[-1]
        pcts = [int(round(p * scale)) for p in pcts]
        last = 0
        for i, pct in enumerate(pcts):
            if pct <= last:
                pct = last + 1
            pcts[i] = pct
            last = pct
    return {"bytes": raw_total, "gz": gz_total, "imgs": len(pcts), "pct": pcts, "kind": kind}


def inject_boot(page: str, kind: str = "team") -> str:
    """把模板里的 BOOT_JSON 占位符换成该页真实进度配置（须在图片内联之后调用）。"""
    if BOOT_JSON_TOKEN not in page:
        raise BuildError("模板缺少加载进度占位符 " + BOOT_JSON_TOKEN)
    return page.replace(BOOT_JSON_TOKEN, js_json(boot_config(page, kind)))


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
        self.refs = 0
        self.glossary_entries = []      # [(label, term)]，按 label 长度降序
        self.glossary_first = {}        # 首字 -> [(label, term)]
        self.glossary_used = {}         # sid -> set(priority=1 term id)，每节只标第一次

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

    def img(self, file_name, alt: str, cls: str = "", width=None, height=None,
            data_kind: str = "") -> str:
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
        kind_attr = ' data-kind="' + esc_attr(data_kind) + '"' if data_kind else ""
        return ('<img src="' + tok + '"' + cls_attr + ' alt="' + esc_attr(alt) + '"'
                + dims + kind_attr + lazy_attr + ' decoding="async" data-zoom>')

    def set_glossary(self, terms) -> None:
        """设置页面关键词词条：正文渲染时做最长匹配并输出 <span class="kw" data-term=...>。"""
        entries = []
        for term in terms or []:
            if not isinstance(term, dict) or not term.get("term"):
                continue
            labels = [str(term["term"])]
            for alias in term.get("aliases") or []:
                alias = str(alias)
                if alias and alias not in labels:
                    labels.append(alias)
            for label in labels:
                if label:
                    entries.append((label, term))
        entries.sort(key=lambda x: len(x[0]), reverse=True)
        self.glossary_entries = entries
        self.glossary_first = {}
        for label, term in entries:
            self.glossary_first.setdefault(label[0], []).append((label, term))
        self.glossary_used = {}

    @staticmethod
    def _normalize_runs(runs):
        """把相邻且 class 相同的 runs 合并（如 [[3,4,'a'],[4,5,'a'],[5,6,'a']] -> [3,6,'a']），
        避免逐字符 span 让中文被拆成一字一行。返回 [(start, end, bits)]。"""
        merged = []
        for run in runs or []:
            if not isinstance(run, (list, tuple)) or len(run) < 2:
                continue
            try:
                start = int(run[0])
                end = int(run[1])
            except (TypeError, ValueError):
                continue
            bits = 0
            for ch in str(run[2] if len(run) > 2 else ""):
                if ch in RUN_ORDER:
                    bits |= 1 << RUN_ORDER.index(ch)
            if not bits:
                continue
            if start >= end:
                continue
            if merged and merged[-1][2] == bits and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end), bits)
            else:
                merged.append((start, end, bits))
        return merged

    def _run_flags(self, text: str, runs):
        n = len(text)
        flags = None
        for start, end, bits in self._normalize_runs(runs):
            if start >= n:
                continue
            start = max(0, start)
            end = max(start, min(n, end))
            if end <= start:
                continue
            if flags is None:
                flags = [0] * n
            for i in range(start, end):
                flags[i] |= bits
        if flags is not None and not any(flags):
            return None
        return flags

    def _keyword_hits(self, text: str, sid: str):
        """最长匹配词条库；priority=1 的词条每个板块只标第一次出现。"""
        if not self.glossary_entries:
            return []
        used = self.glossary_used.setdefault(sid, set())
        hits = []
        i = 0
        n = len(text)
        while i < n:
            found = None
            for label, term in self.glossary_first.get(text[i], ()):
                if i + len(label) > n or not text.startswith(label, i):
                    continue
                tid = str(term.get("id") or term.get("term"))
                try:
                    priority = int(term.get("priority") or 0)
                except (TypeError, ValueError):
                    priority = 0
                if priority == 1 and tid in used:
                    continue
                found = (label, term, tid, priority)
                break
            if found:
                label, term, tid, priority = found
                hits.append((i, i + len(label), term, tid))
                if priority == 1:
                    used.add(tid)
                i += len(label)
            else:
                i += 1
        return hits

    def render_text(self, text, runs, sid: str) -> str:
        """正文文本：行内 runs 上色 + 关键词最长匹配（kw span 带 data-term）。"""
        text = "" if text is None else str(text)
        if not text:
            return ""
        n = len(text)
        flags = self._run_flags(text, runs)
        hits = self._keyword_hits(text, sid)
        kw_at = {}   # char index -> (term, tid)
        for start, end, term, tid in hits:
            for i in range(start, end):
                kw_at[i] = (term, tid)
        out = []
        i = 0
        while i < n:
            f = flags[i] if flags else 0
            kw = kw_at.get(i)
            j = i + 1
            while j < n:
                nf = flags[j] if flags else 0
                if nf != f or kw_at.get(j) != kw:
                    break
                j += 1
            seg = esc(text[i:j])
            classes = []
            if kw:
                classes.append("kw")
            if f:
                classes.extend("r" + c for idx, c in enumerate(RUN_ORDER) if f & (1 << idx))
            if classes:
                attr = ' class="' + " ".join(classes) + '"'
                if kw:
                    term, tid = kw
                    attr += ' data-term="' + esc_attr(term.get("term")) + '" data-kw="' + esc_attr(tid) + '"'
                out.append("<span" + attr + ">" + seg + "</span>")
            else:
                out.append(seg)
            i = j
        return "".join(out)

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
                               + self.render_text(li.get("text"), li.get("runs"), sid) + "</li>")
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
            ref_attr = ""
            if kind == "ref":
                # verify.py 通过 data-kind="ref" 统计“关键词说明”是否完整呈现（含打印）
                self.refs += 1
                ref_attr = ' data-kind="ref"'
            text = b.get("text") or ""
            content = self.render_text(text, b.get("runs"), sid)
            out.append("<" + tag + ' class="' + cls + '" id="' + bid + '" data-search'
                       + ref_attr + ">" + content + "</" + tag + ">")
            i += 1
        return "\n".join(out)

    @staticmethod
    def split_trailing_refs(blocks):
        """把条目末尾连续的一串 ref 单独切出来；中间夹在正文里的 ref 保持原位。"""
        if not blocks:
            return [], []
        i = len(blocks)
        while i > 0 and isinstance(blocks[i - 1], dict) and blocks[i - 1].get("k") == "ref":
            i -= 1
        return blocks[:i], blocks[i:]

    def render_ref_group(self, refs, sid: str) -> str:
        """条目末尾的「规则说明」分组：ref 原文完整显示（不折叠、不 tooltip，打印可见）。"""
        if not refs:
            return ""
        return ('<section class="rules-note" aria-label="规则说明">'
                '<h4 class="rules-note-title">规则说明</h4>'
                '<div class="rules-note-body blocks">'
                + self.render_blocks(refs, sid) + "</div></section>")

    def render_item_blocks(self, blocks, sid: str) -> str:
        body, refs = self.split_trailing_refs(blocks or [])
        return self.render_blocks(body, sid) + self.render_ref_group(refs, sid)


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
    '<div class="font-ctrl" role="group" aria-label="字号调节">'
    '<button class="font-step" id="font-minus" type="button" aria-label="减小字号" title="减小字号">−</button>'
    '<label class="font-slider-wrap" title="字号（可拖动或点 −／＋）" aria-label="字号调节">'
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20 10 4h2l6 16"/><path d="M6.5 14h9"/></svg>'
    '<input id="font-slider" class="font-slider" type="range" min="12" max="22" step="0.5" value="16"'
    ' style="--pct:45%" aria-label="字号大小">'
    '<span id="font-sz-label" class="font-sz-label">16px</span>'
    '</label>'
    '<button class="font-step" id="font-plus" type="button" aria-label="增大字号" title="增大字号">＋</button>'
    '</div>'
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
    css = read_text(os.path.join(TEMPLATE_DIR, "site.css"))
    extra = os.path.join(TEMPLATE_DIR, "glossary-windows.css")
    if os.path.isfile(extra):
        css = css + "\n\n/* ---- 关键词多窗口 ---- */\n" + read_text(extra)
    return (css,
            read_text(os.path.join(TEMPLATE_DIR, "site.js")),
            read_text(os.path.join(TEMPLATE_DIR, "overlays.html")))


def load_loader_js() -> str:
    """首屏加载进度脚本（放在 body 开头内联，必须比其他脚本更早执行）。"""
    return read_text(os.path.join(TEMPLATE_DIR, "loader.js"))


def team_source_copy(art_count: int, gw_weapon_count: int) -> dict:
    """按页面实际附带的英文素材生成来源声明，素材缺失时不得沿用“来自 GW”的通用话术。"""
    if art_count and gw_weapon_count:
        return {
            "legal": "非官方阅读版 · 中文正文来自人工汉化 PDF · 英文武器表来自 GW 队规 · 版权归 Games Workshop",
            "detail": "全身模型图与可切换的武器文字版来自 GW 英文队规。",
        }
    if art_count:
        return {
            "legal": "非官方阅读版 · 中文正文来自人工汉化 PDF · 全身模型图来自 GW 队规 · 版权归 Games Workshop",
            "detail": "全身模型图来自 GW 英文队规；本页未提供 GW 武器文字版。",
        }
    if gw_weapon_count:
        return {
            "legal": "非官方阅读版 · 中文正文来自人工汉化 PDF · 武器文字版数值对照来自 GW 队规 · 版权归 Games Workshop",
            "detail": "可切换的武器文字版数值对照来自 GW 英文队规；本页未附全身模型图。",
        }
    return {
        "legal": "非官方阅读版 · 中文正文与卡图来自人工汉化 PDF · 本页未附 GW 英文素材 · 版权归 Games Workshop",
        "detail": "本页未附 GW 英文全身模型图或可切换的武器文字版，特工以中文 PDF 原卡图展示。",
    }


def footer_html(kind: str, extra: str = "", legal: str = "") -> str:
    if not legal:
        legal = "非官方阅读版 · 中文正文来自人工汉化 PDF · 部分队伍另含 GW 英文素材 · 版权归 Games Workshop"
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
                blocks = it.get("blocks") or []
                n += len(split_ability_blocks(blocks) if key == "operatives" else blocks)
        counts[key] = n
    return counts


def count_ref_blocks(team: dict) -> int:
    """统计 JSON 里所有 ref 块（阵营规则里原位保留的 + 条目末尾规则说明分组里的）。"""
    n = 0

    def walk(blocks):
        nonlocal n
        for b in blocks or []:
            if isinstance(b, dict) and b.get("k") == "ref":
                n += 1

    ov = team.get("overview") or {}
    walk(ov.get("cover"))
    walk((ov.get("roster") or {}).get("blocks"))
    walk((ov.get("prototypes") or {}).get("blocks"))
    for key, _label in SECTION_ORDER:
        sec = (team.get("sections") or {}).get(key) or {}
        walk(sec.get("blocks"))
        walk(sec.get("intro"))
        for it in sec.get("items") or []:
            if isinstance(it, dict):
                walk(it.get("blocks"))
    return n


def section_shell(sid: str, num: str, title: str, page: str, body: str,
                  en: str = "", count: str = "", open_: bool = False,
                  codex: bool = False, glyph: str = "", faction: str = "",
                  cards_folded: bool = False, emblem: str = "") -> str:
    num_html = '<span class="sec-num">' + esc(num) + "</span>" if num else ""
    en_html = '<span class="sec-en">' + esc(en) + "</span>" if en else ""
    count_html = '<span class="sec-count">' + esc(count) + "</span>" if count else ""
    body_id = sid + "-body"
    cls = "sec" if open_ else "sec is-folded"
    if codex:
        cls += " sec--codex"
    expanded = "true" if open_ else "false"
    toggle_label = "收起" if open_ else "展开"
    toggle_html = ('<button class="sec-toggle" type="button" aria-expanded="' + expanded
                   + '" aria-controls="' + esc_attr(body_id) + '"><span class="sec-toggle-label">'
                   + toggle_label + "</span></button>")
    glyph_attr = ' data-glyph="' + esc_attr(glyph or "◆") + '"' if codex else ""
    if codex and emblem:
        glyph_attr += ' data-emblem="1"'
    if codex:
        # 官方卡册风：章节头 = 黑底烫字标题带（阵营徽记 + 章节名 + 页脚信息）
        crest = esc(glyph or "◆")
        if emblem:
            # 徽记复用 CSS 变量 --faction-emblem（全页只内联一次，避免 data URI 重复撑大页面）
            crest_inner = '<span class="sec-crest-emblem" aria-hidden="true"></span>'
        else:
            crest_inner = '<span class="sec-crest-glyph">' + crest + "</span>"
        head = (
            '<div class="sec-head">'
            '<span class="sec-crest" aria-hidden="true">' + crest_inner + "</span>"
            '<div class="sec-head-main">'
            '<p class="sec-kicker">' + num_html
            + '<span class="sec-kicker-en">'
            + ('<span class="sec-kicker-faction">' + esc(faction) + "◆</span> " if faction else "")
            + "KILL TEAM<span class=\"sec-kicker-sep\">·</span>"
            + esc(en or title) + "</span></p>"
            '<h2 id="hd-' + sid + '" data-search data-kind="板块">' + esc(title) + en_html + "</h2>"
            "</div>"
            '<div class="sec-head-side">'
            + '<button class="codex-fold-all" type="button" data-codex-sec="' + esc_attr(sid)
            + '" aria-expanded="' + ("false" if cards_folded else "true") + '">'
            + ("展开卡片" if cards_folded else "收起卡片") + "</button>"
            + count_html + page + toggle_html + "</div>"
            "</div>"
        )
    else:
        head = ('<div class="sec-head">' + num_html
                + '<h2 id="hd-' + sid + '" data-search data-kind="板块">' + esc(title) + en_html + "</h2>"
                + count_html + page + toggle_html
                + "</div>")
    body_glyph = (' data-glyph="' + esc_attr(glyph or "◆") + '"') if codex else ""
    wm = '<span class="codex-wm codex-wm-section" aria-hidden="true"></span>' if (codex and emblem) else ""
    return (
        '<section class="' + cls + '" id="' + sid + '" data-sec="' + sid
        + '" data-title="' + esc_attr(title) + '"' + glyph_attr + ">"
        + head
        + '<div class="sec-body" id="' + esc_attr(body_id) + '"' + body_glyph + ">"
        + wm + body + "</div></section>"
    )


def nav_markup(nav_items, aria_label: str = "板块导航") -> str:
    """吸顶导航：板块链接 + 展开/收起全部按钮。"""
    links = "".join(
        '<a href="#' + sid + '" data-target="' + sid + '"><span class="n">' + esc(num) + "</span>"
        + esc(label) + "</a>" for sid, num, label in nav_items
    )
    fold = ('<button class="nav-fold" id="nav-fold" type="button" aria-label="展开全部板块"'
            ' title="展开全部板块"><span class="nav-fold-ico" aria-hidden="true"></span>'
            '<span class="nav-fold-label">展开</span></button>')
    return ('<nav class="nav" id="nav" aria-label="' + esc_attr(aria_label) + '">'
            '<div class="wrap nav-row"><div class="nav-in">' + links + "</div>" + fold + "</div></nav>")


def render_overview(team: dict, r: Renderer, builder_html: str = "",
                    composition: dict | None = None) -> str:
    ov = team.get("overview") or {}
    parts = []
    roster = ov.get("roster") if isinstance(ov.get("roster"), dict) else {}
    hint = ""
    if isinstance(composition, dict):
        try:
            leaders = int(composition.get("leaders") or 0)
            troopers = int(composition.get("troopers") or 0)
        except (TypeError, ValueError):
            leaders = troopers = 0
        bits = []
        if leaders:
            bits.append(str(leaders) + " 领袖")
        if troopers:
            bits.append(str(troopers) + " 队员")
        hint = " · ".join(bits)
    if roster.get("blocks") or builder_html:
        parts.append(
            '<div class="panel ov-block ov-roster"><div class="ov-card-head">'
            '<h3 id="ov-roster-title" data-search data-kind="概览">编成</h3>'
            + ('<span class="ov-card-hint">' + esc(hint) + "</span>" if hint else "")
            + "</div>"
            + ('<details class="roster-fold" open><summary><span class="roster-fold-title">PDF 编成原文</span>'
               '<span class="tag">逐字</span></summary>'
               '<div class="blocks roster-blocks">'
               + r.render_blocks(roster.get("blocks"), "overview") + "</div></details>"
               if roster.get("blocks") else "")
            + builder_html
            + "</div>"
        )
    proto = ov.get("prototypes") if isinstance(ov.get("prototypes"), dict) else {}
    if proto.get("blocks"):
        parts.append(
            '<div class="panel ov-block ov-proto"><div class="ov-card-head">'
            '<h3 id="ov-prototypes-title" data-search data-kind="概览">原型</h3>'
            "</div>"
            '<div class="blocks">' + r.render_blocks(proto.get("blocks"), "overview") + "</div></div>"
        )
    cover = ov.get("cover") or []
    if cover:
        parts.append(
            '<div class="panel ov-block ov-cover"><details class="cover-fold" open>'
            '<summary><h3 id="ov-cover-title" data-search data-kind="概览">版本与校对说明</h3>'
            '<span class="tag">封面原文</span></summary>'
            '<div class="blocks">' + r.render_blocks(cover, "overview") + "</div>"
            "</details></div>"
        )
    return "\n".join(parts)


def render_items(sec: dict, r: Renderer, sid: str, label: str, glyph: str = "", faction: str = "",
                folded: bool = False, emblem: str = "") -> str:
    items = sec.get("items") or []
    parts = []
    # 根据 section key 确定类型（strategic/firefight/equipment）
    item_type = {"strategic": "strategic", "firefight": "firefight", "equipment": "equipment"}.get(sid, "")
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        name = it.get("name") or ""
        page = it.get("page")
        iid = "item-" + sid + "-" + str(i + 1)
        body_id = iid + "-body"
        page_html = '<span class="item-page">p.' + esc(page) + "</span>" if page else ""
        name_html = ""
        if name:
            name_html = ('<h3 id="' + iid + '-name" data-search data-kind="' + esc_attr(label) + '">'
                         + esc(name) + "</h3>")
        type_attr = ' data-type="' + esc_attr(item_type) + '"' if item_type else ""
        glyph_attr = ' data-glyph="' + esc_attr(glyph) + '"' if glyph else ""
        fold_cls = " is-folded" if folded else ""
        expanded = "false" if folded else "true"
        fold_label = "展开条目" if folded else "收起条目"
        faction_line = esc(faction) + "◆" if faction else ""
        name_chip = ('<span class="card-name-chip">' + esc(name) + "</span>") if name else ""
        parts.append('<article class="item card' + fold_cls + '"' + type_attr + glyph_attr + ' id="' + iid + '">')
        parts.append('<header class="item-head">'
                     '<span class="item-faction">' + faction_line + "</span>"
                     '<span class="item-kind">' + esc(label) + "</span>"
                     + name_chip + page_html
                     + '<button class="fold-btn item-toggle" type="button" aria-expanded="' + expanded + '"'
                     + ' aria-controls="' + esc_attr(body_id) + '" aria-label="' + fold_label + '">'
                     + '<span class="fold-ico" aria-hidden="true"></span></button>'
                     + "</header>")
        parts.append('<div class="fold-body blocks" id="' + esc_attr(body_id) + '">')
        if emblem:
            parts.append('<span class="codex-wm codex-wm-card" aria-hidden="true"></span>')
        if name:
            parts.append('<h3 class="card-name-band" id="' + iid + '-name" data-search data-kind="'
                         + esc_attr(label) + '">' + r.render_text(name, None, sid) + "</h3>")
        parts.append('<div class="card-blocks blocks">'
                     + r.render_item_blocks(it.get("blocks"), sid) + "</div></div>")
        parts.append("</article>")
    if not parts:
        return ""
    return '<div class="item-list">' + "\n".join(parts) + "</div>"


_NUM_RULE_RE = re.compile(r"^\d+(?:\.\d+)?\s*[.、]")


def _merge_rule_chapters(groups: list) -> list:
    """把「章标题 + 多个子条目」合成一张章卡（规则小块别拆太碎）。

    三种可用信号（都要求章标题本身有正文）：
    1. 编号条目串：如死亡天使「战团战术」→「1.猛攻」…「8.攻城战专家」；
    2. 同族标题：如蛇虫「钻地」→「钻地1AP」（子标题以章标题开头）；
    3. 关键词章：如军团「混沌印记」→「恐虐/狂怒攻势」「纳垢/恼人生命力」…
       （章正文出现「关键词」，子条目都是「关键词 + 能力名」两行标题，≥3 组）。
    """
    def last_title(g):
        return (g["heads"][-1].get("text") or "").strip()

    def merge(g, run):
        return {
            "heads": g["heads"],
            "body": g["body"],
            "chapter": True,
            "subs": [{"heads": h["heads"], "body": h["body"]} for h in run],
        }

    out = []
    i = 0
    while i < len(groups):
        g = groups[i]
        title = last_title(g)
        # 1) 编号条目串
        if g.get("body") and len(g["heads"]) == 1 and not _NUM_RULE_RE.match(title):
            j = i + 1
            while j < len(groups):
                h = groups[j]
                if (len(h["heads"]) == 1 and h.get("body")
                        and _NUM_RULE_RE.match(last_title(h))):
                    j += 1
                else:
                    break
            if j - i - 1 >= 2:
                out.append(merge(g, groups[i + 1:j]))
                i = j
                continue
        # 2) 同族标题（钻地 → 钻地1AP）
        if g.get("body") and len(g["heads"]) == 1 and len(title) >= 2:
            j = i + 1
            while j < len(groups):
                h = groups[j]
                ht = last_title(h)
                if (len(h["heads"]) == 1 and h.get("body") and ht.startswith(title)
                        and len(ht) > len(title) and not _NUM_RULE_RE.match(ht)):
                    j += 1
                else:
                    break
            if j - i - 1 >= 1:
                out.append(merge(g, groups[i + 1:j]))
                i = j
                continue
        # 3) 关键词章（混沌印记 → 恐虐/狂怒攻势 ×5）
        parent_text = " ".join(str(b.get("text") or "") for b in (g.get("body") or []))
        if g.get("body") and len(g["heads"]) == 1 and "关键词" in parent_text:
            j = i + 1
            while j < len(groups):
                h = groups[j]
                if len(h["heads"]) >= 2 and h.get("body") and not _NUM_RULE_RE.match(last_title(h)):
                    j += 1
                else:
                    break
            if j - i - 1 >= 3:
                out.append(merge(g, groups[i + 1:j]))
                i = j
                continue
        out.append(g)
        i += 1
    return out


def _split_h3_rules(blocks):
    """没有 h2 章节时：按 h3 切规则卡。

    空 h3 标题并入下一张卡当 eyebrow（例如军团「恐虐」+「狂怒攻势」）；
    章标题+连续子条目会再合成一张章卡（见 _merge_rule_chapters）。
    """
    intro = []
    groups = []
    current = None
    for block in blocks or []:
        if not isinstance(block, dict):
            continue
        if block.get("k") in ("h2", "h3"):
            current = {"heads": [block], "body": []}
            groups.append(current)
        elif current is None:
            intro.append(block)
        else:
            current["body"].append(block)
    merged = []
    pending = []
    for group in groups:
        heads = group["heads"]
        if not group["body"]:
            if pending and pending[-1].get("k") != heads[0].get("k"):
                merged.append({"heads": pending, "body": []})
                pending = []
            pending.extend(heads)
            continue
        if pending and pending[-1].get("k") != heads[0].get("k"):
            merged.append({"heads": pending, "body": []})
            pending = []
        merged.append({"heads": pending + heads, "body": group["body"]})
        pending = []
    if pending:
        merged.append({"heads": pending, "body": []})
    # 章下有编号小节（如死亡天使「战团战术」→「1.猛攻」「2.决斗家」…）：
    # 小节卡顶部标回所属章名，避免看起来像互不相干的散卡。
    num_re = re.compile(r"^\d+(?:\.\d+)?\s*[.、]")
    for idx, group in enumerate(merged):
        if not group.get("body") or group.get("eyebrow"):
            continue
        title = (group["heads"][-1].get("text") or "").strip()
        if num_re.match(title) or len(group["heads"]) != 1:
            continue
        for nxt in merged[idx + 1:]:
            nxt_title = (nxt["heads"][-1].get("text") or "").strip()
            if len(nxt["heads"]) == 1 and num_re.match(nxt_title):
                nxt.setdefault("eyebrow", title)
            else:
                break
    merged = _merge_rule_chapters(merged)
    return intro, merged


def split_rule_groups(blocks):
    """把阵营规则切成「章卡」——一份章节内容不再被拆成一地碎卡。

    - **h2 是章标题**（如「FAQ 与勘误汇总」「标识/指示物」）：整章合成一张卡，
      章内 h3 小节（勘误/版本更新/问答等）留在卡内当子标题，阅读顺序连续。
    - 没有 h2 的部分按 h3 规则卡处理（空 h3 标题并入下一张卡当 eyebrow）。
    返回 (intro, groups)，intro 是第一个标题之前的正文块。
    """
    items = [b for b in (blocks or []) if isinstance(b, dict)]
    intro: list[dict] = []
    groups: list[dict] = []
    segment: list[dict] = []

    def flush():
        if not segment:
            return
        s_intro, s_groups = _split_h3_rules(segment)
        intro.extend(s_intro)
        groups.extend(s_groups)
        segment.clear()

    i = 0
    while i < len(items):
        block = items[i]
        if block.get("k") == "h2":
            flush()
            body = []
            j = i + 1
            while j < len(items) and items[j].get("k") != "h2":
                body.append(items[j])
                j += 1
            groups.append({"heads": [block], "body": body, "chapter": True})
            i = j
        else:
            segment.append(block)
            i += 1
    flush()
    return intro, groups


def render_rules(sec: dict, r: Renderer, sid: str, label: str = "阵营规则", glyph: str = "",
                 faction: str = "", folded: bool = False, emblem: str = "") -> str:
    """阵营规则：h2/h3 分组折叠（每张卡标题逐字来自 PDF）。"""
    intro, groups = split_rule_groups(sec.get("blocks") or [])
    parts = []
    if intro:
        parts.append('<div class="panel blocks rules-intro">' + r.render_blocks(intro, sid) + "</div>")
    if groups:
        cards = []
        for gi, group in enumerate(groups):
            heads = group["heads"]
            body = group["body"]
            subs = group.get("subs") or []
            has_body = bool(body or subs)
            total_blocks = len(body) + sum(len(s["heads"]) + len(s["body"]) for s in subs)
            gid = "rg-" + sid + "-" + str(gi)
            body_id = gid + "-body"
            names = []
            band_parts = []
            page = heads[-1].get("page") if heads else None
            if group.get("eyebrow"):
                eyebrow_text = str(group["eyebrow"])
                names.append(eyebrow_text)
                band_parts.append('<span class="rg-eyebrow" id="' + gid + '-eyebrow'
                                  + '" data-search data-kind="' + esc_attr(label) + '">'
                                  + esc(eyebrow_text) + "</span>")
            for hi, hb in enumerate(heads):
                bid = r.bump(sid)
                text = hb.get("text") or ""
                names.append(text)
                rendered = r.render_text(text, hb.get("runs"), sid)
                if hi == len(heads) - 1:
                    tag = "h2" if hb.get("k") == "h2" else "h3"
                    band_parts.append('<' + tag + ' class="rg-title" id="' + bid
                                      + '" data-search data-kind="' + esc_attr(label) + '">'
                                      + rendered + "</" + tag + ">")
                else:
                    band_parts.append('<span class="rg-eyebrow" id="' + bid
                                      + '" data-search data-kind="' + esc_attr(label) + '">'
                                      + rendered + "</span>")
            glyph_attr = ' data-glyph="' + esc_attr(glyph) + '"' if glyph else ""
            extra_cls = "" if has_body else " is-headless"
            if group.get("chapter"):
                extra_cls += " is-chapter"
            if total_blocks > 14:
                extra_cls += " is-long"
            if folded and has_body:
                extra_cls += " is-folded"
            faction_line = esc(faction) + "◆" if faction else ""
            chip = esc(" / ".join(n for n in names if n))
            page_html = '<span class="rg-page">p.' + esc(page) + "</span>" if page else ""
            card = ['<section class="rule-group' + extra_cls + '" id="'
                    + gid + '" data-rule-names="' + esc_attr("|".join(names)) + '"' + glyph_attr + ">",
                    '<div class="rule-group-head">'
                    '<span class="rg-faction">' + faction_line + "</span>"
                    '<span class="rg-kind">' + esc(label) + "</span>"
                    + ('<span class="card-name-chip">' + chip + "</span>" if chip else "")
                    + page_html]
            if has_body:
                expanded = "false" if folded else "true"
                fold_label = "展开规则" if folded else "收起规则"
                card.append('<button class="fold-btn rg-toggle" type="button" aria-expanded="' + expanded + '"'
                            ' aria-controls="' + esc_attr(body_id) + '" aria-label="' + fold_label + '">'
                            '<span class="fold-ico" aria-hidden="true"></span></button>')
            card.append("</div>")
            if has_body:
                card.append('<div class="rule-group-body blocks" id="' + esc_attr(body_id) + '">')
                if emblem:
                    card.append('<span class="codex-wm codex-wm-card" aria-hidden="true"></span>')
                card.append('<div class="card-name-band rg-nameband">' + "".join(band_parts) + "</div>")
                inner = []
                if body:
                    inner.append('<div class="chapter-intro">' + r.render_blocks(body, sid) + "</div>")
                for sub in subs:
                    sub_heads = sub["heads"]
                    sub_parts = []
                    for hi, hb in enumerate(sub_heads):
                        if hi < len(sub_heads) - 1:
                            bid = r.bump(sid)
                            rendered = r.render_text(hb.get("text") or "", hb.get("runs"), sid)
                            sub_parts.append('<span class="rg-eyebrow chapter-eyebrow" id="' + bid
                                             + '" data-search data-kind="' + esc_attr(label) + '">'
                                             + rendered + "</span>")
                        else:
                            sub_parts.append(r.render_blocks([hb], sid))
                    if sub["body"]:
                        sub_parts.append(r.render_blocks(sub["body"], sid))
                    inner.append('<section class="chapter-sub">' + "".join(sub_parts) + "</section>")
                card.append('<div class="card-blocks blocks chapter-body">' + "".join(inner) + "</div></div>")
            card.append("</section>")
            cards.append("".join(card))
        parts.append('<div class="rule-groups">' + "".join(cards) + "</div>")
    return "".join(parts)


def render_weapon_card(r: Renderer, card: dict, profile: dict, source: str, labels: dict) -> str:
    image = r.img(card.get("file"), "中文特工数据卡", "op-img", card.get("w"), card.get("h"))
    original = '<figure class="op-card">' + image + '</figure>'
    if not profile.get("rows"):
        return original
    weapons = []
    for row in profile["rows"]:
        name = row["name"]
        rule_text = row["rules"]
        try:
            title = esc(labels["names"][name])
            rule_zh = labels["rules"][rule_text]
        except KeyError as exc:
            raise BuildError(f"中文卡面未校对：{r.base_dir} / {name} / {exc}") from exc
        cells = ''.join('<div><dt>' + label + '</dt><dd>' + esc(row[key]) + '</dd></div>'
                        for key, label in (("atk", "攻击"), ("hit", "命中"), ("dmg", "伤害")))
        cells += '<div><dt>武器规则</dt><dd>' + esc(rule_zh) + '</dd></div>'
        weapons.append('<li><strong>' + title + '</strong><dl>' + cells + '</dl></li>')
    page = int(profile["page"])
    credit = "GW 英文队规 · 第 " + str(page) + " 页"
    if source:
        credit = '<a href="' + esc_attr(source) + '#page=' + str(page) + '">' + credit + '</a>'
    return ('<div class="weapon-view"><details><summary>武器文字版</summary><p>名称与规则取自中文卡面 · 数值对照：' + credit + '</p><ul>'
            + ''.join(weapons) + '</ul></details>' + original + '</div>')


def render_operative_abilities(blocks, r: Renderer, sid: str) -> str:
    """Emphasize abilities in their original position and keep annotations in sequence."""
    body = []
    i = 0
    while i < len(blocks):
        start = i
        heading = ability_heading(blocks[i])
        i += 1
        while i < len(blocks) and not ability_heading(blocks[i]):
            if heading and blocks[i].get("k") == "ref":
                break
            i += 1
        if not heading:
            body.append(r.render_blocks(blocks[start:i], sid))
            continue
        name, kind = heading
        tag = "专属行动" if kind == "action" else "特工能力"
        first = blocks[start]
        # The first original block spans both the heading and its inline description.
        # Count/index it once, preserving all original characters and color offsets.
        bid = r.bump(sid)
        cut = len(name)
        runs = first.get("runs") or []
        cost = re.search(r"\d+ *AP$", name) if kind == "action" else None
        stop = cost.start() if cost else cut
        title = r.render_text(name[:stop], runs, sid)
        cost_html = ('<span class="op-skill-cost">' + render_runs(name[stop:],
                     [[max(0, s-stop), e-stop, c] for s, e, c in runs if e > stop]) + '</span>') if cost else ''
        tail = first["text"][cut:]
        punctuation = tail[:1] if tail[:1] in ("：", ":") else ""
        cut += len(punctuation)
        remainder = first["text"][cut:]
        tail_runs = [[max(0, s-cut), e-cut, c] for s, e, c in runs if e > cut]
        lead = (f'<p class="blk-p" id="{bid}-text" data-search>' + r.render_text(remainder, tail_runs, sid)
                + '</p>') if remainder else ''
        details = lead + r.render_blocks(blocks[start+1:i], sid)
        body.append(f'<section class="op-skill" data-type="{kind}" aria-labelledby="{bid}">'
                    f'<h4 class="op-skill-head" id="{bid}" data-search>'
                    f'<span class="op-skill-kind">{tag}</span><span class="op-skill-name">{title}{esc(punctuation)}</span>{cost_html}</h4>'
                    + (f'<div class="op-skill-body blocks">{details}</div>' if details else '') + '</section>')
    return ''.join(body)


def render_operatives(sec: dict, r: Renderer, sid: str, roles: dict | None = None) -> str:
    parts = []
    intro = sec.get("intro") or []
    if intro:
        parts.append('<div class="panel blocks intro-blocks">' + r.render_blocks(intro, sid) + "</div>")
    items = sec.get("items") or []
    if items:
        chips = []
        for i, op in enumerate(items, 1):
            if not isinstance(op, dict) or not op.get("name"):
                continue
            name = op["name"]
            badge = {"leader": "领袖", "trooper": "队员"}.get((roles or {}).get(name), "")
            chips.append('<button class="op-chip" type="button" data-op-target="op-' + str(i)
                         + '" aria-current="false">'
                         + ('<span class="op-chip-role">' + badge + "</span>" if badge else "")
                         + esc(name) + "</button>")
        parts.append('<nav class="op-switch" id="op-switch" aria-label="特工快速切换">'
                     '<button class="op-switch-btn" id="op-prev" type="button" aria-label="上一名特工">'
                     '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 18-6-6 6-6"/></svg></button>'
                     '<div class="op-chips" id="op-chips">' + "".join(chips) + "</div>"
                     '<button class="op-switch-btn" id="op-next" type="button" aria-label="下一名特工">'
                     '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg></button>'
                     "</nav>")
        parts.append('<div class="op-list">')
    profile_path = os.path.join(r.base_dir, "gw-weapons.json")
    profiles = load_json(profile_path) if os.path.isfile(profile_path) else {}
    cfg = os.path.join(ROOT, "config")
    def optional_config(name):
        path = os.path.join(cfg, name)
        return load_json(path) if os.path.isfile(path) else {}
    def card_labels(filename):
        path = os.path.join(r.base_dir, filename)
        return load_json(path) if os.path.isfile(path) else {}
    names_zh = card_labels("weapon-names-zh.json")
    rules_zh = card_labels("weapon-rules-zh.json")
    manifest = optional_config("gw-sources.json").get(os.path.basename(r.base_dir), {})
    if profiles and manifest and manifest.get("sha256") != profiles.get("sha256"):
        raise BuildError("GW 武器表与已核对的官方 PDF 版本不一致，请更新来源记录。")
    source = manifest.get("url", "")
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        oid = "op-" + str(i + 1)
        name = it.get("name") or ""
        name_html = ('<h3 id="' + oid + '-name" data-search data-kind="特工">' + esc(name) + "</h3>"
                     if name else "")
        # 全身图（官方英文版选人页模型图，可选）：官方 app 风格的特工主视觉
        art = it.get("art")
        art_html = ""
        if isinstance(art, dict) and art.get("file"):
            art_img = r.img(art.get("file"), "官方英文选人页全身模型图", "op-art-img",
                            art.get("w"), art.get("h"), data_kind="art")
            art_html = '<figure class="op-art">' + art_img + '</figure>'
        profile = profiles.get("operatives", {}).get(name, {})
        media = []
        for card in it.get("card") or []:
            if not isinstance(card, dict):
                continue
            labels = {"names": names_zh.get(name, {}), "rules": rules_zh}
            media.append(render_weapon_card(r, card, profile, source, labels))
        kw = it.get("keywords_img")
        if isinstance(kw, dict) and kw.get("file"):
            media.append('<figure class="op-kw">'
                         + r.img(kw.get("file"), "特工关键词条", "op-kw-img", kw.get("w"), kw.get("h"))
                         + "</figure>")
        blocks = it.get("blocks") or []
        body_blocks, ref_blocks = r.split_trailing_refs(split_ability_blocks(blocks))
        role = (roles or {}).get(name)
        badge = {"leader": "领袖", "trooper": "队员"}.get(role, "")
        body_id = oid + "-body"
        stats = profile.get("stats", {})
        fields = (("apl", "APL"), ("move", "移动"), ("save", "豁免"), ("wounds", "耐伤"))
        parts.append('<article class="op card is-folded" id="' + oid + '"><header class="op-head">')
        parts.append('<div class="op-head-main" role="button" tabindex="0" aria-expanded="false"'
                     ' aria-controls="' + esc_attr(body_id) + '">')
        if badge:
            parts.append('<span class="op-role">' + badge + "</span>")
        parts.append(name_html)
        if it.get("name_en"):
            parts.append('<span class="op-en" lang="en">' + esc(it["name_en"]) + "</span>")
        if all(key in stats for key, _ in fields):
            parts.append('<dl class="op-stats" aria-label="GW 英文卡属性">' + "".join(
                "<div><dt>" + label + "</dt><dd>" + esc(stats[key]) + "</dd></div>" for key, label in fields
            ) + "</dl>")
        parts.append('<span class="op-chevron" aria-hidden="true"></span>')
        parts.append("</div></header>")
        ability_body = render_operative_abilities(body_blocks, r, sid)
        parts.append('<div class="op-fold-body" id="' + esc_attr(body_id) + '">')
        parts.append('<div class="op-main' + (" has-art" if art_html else "") + '">')
        parts.append('<div class="op-media">' + "".join(media) + "</div>" + art_html + "</div>")
        parts.append('<div class="op-body blocks">' + ability_body + "</div>")
        parts.append(r.render_ref_group(ref_blocks, sid))
        parts.append("</div></article>")
    if items:
        parts.append("</div>")
    return "\n".join(parts)


def _choices_text(choice) -> str:
    """把 builder.json 的一个选项（字符串/字符串数组）显示成一行名字，不改写任何文字。"""
    if isinstance(choice, (list, tuple)):
        return "、".join(str(x) for x in choice if str(x).strip())
    return str(choice)


def _choice_items(choice) -> list[str]:
    """编队选项拆成逐项装备名，供跨特工数量上限计数（不改显示文本）。"""
    if isinstance(choice, (list, tuple)):
        return [str(x).strip() for x in choice if str(x).strip()]
    text = str(choice).strip()
    return [text] if text else []


def render_builder(builder: dict | None, slug: str,
                   abilities: dict | None = None) -> tuple[str, bool]:
    """编队工具 v2：数量上限/可重复、特工实例、阵营规则选项、每名特工选择、装备、摘要。

    全部名字/选项来自 builder.json（PDF 记录表/规则标题逐字）；本函数不写任何规则文字。
    返回 (html, 是否有可用编队数据)。
    """
    empty_html = (
        '<div class="builder builder-empty" id="builder"><div class="builder-empty-card">'
        "<h3>编队</h3><p>本队暂未提供编队数据（builder.json）。</p>"
        '<p class="builder-empty-hint">数据就绪后重新构建，这里会出现「选领袖/队员、武器装备选项、'
        '装备勾选、复制编队摘要」的编队工具。</p></div></div>'
    )
    if not isinstance(builder, dict):
        return empty_html, False
    composition = builder.get("composition") if isinstance(builder.get("composition"), dict) else {}
    try:
        leaders_need = max(0, int(composition.get("leaders") or 0))
    except (TypeError, ValueError):
        leaders_need = 0
    try:
        troopers_need = max(0, int(composition.get("troopers") or 0))
    except (TypeError, ValueError):
        troopers_need = 0
    note = composition.get("note") or ""
    ops = [op for op in (builder.get("operatives") or []) if isinstance(op, dict) and op.get("name")]
    if not ops:
        return empty_html, False
    ability_map = abilities or {}
    faction_choices = [c for c in (builder.get("faction_choices") or [])
                       if isinstance(c, dict) and c.get("options")]
    team_choices = [c for c in (builder.get("team_choices") or [])
                    if isinstance(c, dict) and c.get("options")]
    operative_choices = [c for c in (builder.get("operative_choices") or [])
                         if isinstance(c, dict) and c.get("options")]
    limits = []
    for lim in builder.get("limits") or []:
        if not isinstance(lim, dict):
            continue
        try:
            cap = int(lim.get("max") or 0)
        except (TypeError, ValueError):
            cap = 0
        choices_hit = [str(x).strip() for x in (lim.get("choices") or []) if str(x).strip()]
        if lim.get("id") and lim.get("label") and cap > 0 and choices_hit:
            limits.append({"id": str(lim["id"]), "label": str(lim["label"]), "max": cap, "choices": set(choices_hit)})

    def choice_limit_counts(choice) -> dict:
        items = _choice_items(choice)
        counts = {}
        for lim in limits:
            n = sum(1 for item in items if item in lim["choices"])
            if n:
                counts[lim["id"]] = n
        return counts

    def op_max(op: dict) -> int:
        try:
            value = int(op.get("max") or 1)
        except (TypeError, ValueError):
            value = 1
        return max(1, value)

    def excluded_values(op_name: str, choice: dict) -> set:
        exclude = choice.get("exclude") if isinstance(choice.get("exclude"), dict) else {}
        values = exclude.get(op_name) or []
        return {str(v) for v in values}

    def rule_link(ref: str) -> str:
        if not ref:
            return ""
        return ('<a class="b-rule-link" data-rule-ref="' + esc_attr(ref)
                + '" href="#sec-rules" hidden>规则</a>')

    def faction_row(choice: dict) -> str:
        cid = str(choice.get("id") or "")
        label = str(choice.get("label") or "")
        ref = str(choice.get("rule_ref") or "")
        option_html = ['<option value="">请选择</option>']
        for option in choice.get("options") or []:
            text = str(option)
            option_html.append('<option value="' + esc_attr(text) + '" data-rule-ref="'
                               + esc_attr(text) + '">' + esc(text) + "</option>")
        cond = ""
        hidden = ""
        if choice.get("show_if_leader_ability"):
            cond += (' data-show-if-leader-ability="'
                     + esc_attr(str(choice["show_if_leader_ability"])) + '"')
            hidden = " hidden"
        if choice.get("show_if_operative"):
            cond += (' data-show-if-operative="'
                     + esc_attr(str(choice["show_if_operative"])) + '"')
            hidden = " hidden"
        required = bool(choice.get("required"))
        if required:
            cond += ' data-required="1"'
        return ('<div class="b-faction-row" data-choice-id="' + esc_attr(cid) + '"' + cond + hidden + ">"
                '<div class="b-faction-label"><label for="bf-' + esc_attr(cid) + '">' + esc(label)
                + ('<span class="b-req">必选</span>' if required else '')
                + "</label>" + rule_link(ref) + "</div>"
                '<select class="b-faction-select" id="bf-' + esc_attr(cid) + '" data-choice="'
                + esc_attr(cid) + '" data-label="' + esc_attr(label) + '"'
                + (' data-required="1"' if required else '') + ">"
                + "".join(option_html) + "</select></div>")

    def op_choice_select(choice: dict, op_name: str) -> str:
        cid = str(choice.get("id") or "")
        label = str(choice.get("label") or "")
        ref = str(choice.get("rule_ref") or "")
        excluded = excluded_values(op_name, choice)
        option_html = ['<option value="">请选择</option>']
        for option in choice.get("options") or []:
            text = str(option)
            if text in excluded:
                continue
            option_html.append('<option value="' + esc_attr(text) + '" data-rule-ref="'
                               + esc_attr(text) + '">' + esc(text) + "</option>")
        return ('<div class="b-op-choice" data-choice-id="' + esc_attr(cid) + '">'
                '<label><span class="b-op-choice-label">' + esc(label) + "</span>"
                '<select class="b-choice-select" data-choice="' + esc_attr(cid)
                + '" data-label="' + esc_attr(label) + '"'
                + (' data-required="1"' if choice.get("required") else "")
                + ">" + "".join(option_html) + "</select></label>"
                + rule_link(ref) + "</div>")

    def op_tile(op: dict, role_label: str) -> str:
        name = str(op.get("name") or "")
        role = "leader" if role_label == "领袖" else "trooper"
        max_copies = op_max(op)
        if max_copies <= 1:
            limit = "唯一"
        elif role == "trooper" and max_copies >= troopers_need:
            limit = "可重复"
        else:
            limit = "最多 " + str(max_copies) + " 名"
        groups = [g for g in (op.get("groups") or []) if isinstance(g, dict)]
        group_html = []
        for gi, group in enumerate(groups):
            mode = str(group.get("mode") or "pick_one")
            label = str(group.get("label") or "")
            choices = group.get("choices") or []
            if mode == "fixed":
                fixed_text = "；".join(_choices_text(c) for c in choices if _choices_text(c))
                group_html.append('<div class="b-fixed"><span class="b-fixed-label">' + esc(label)
                                  + '</span><span class="b-fixed-items">' + esc(fixed_text) + "</span></div>")
                continue
            exclusive = ' data-exclusive="1"' if group.get("exclusive") else ""
            choice_html = []
            for ci, choice in enumerate(choices):
                counts = choice_limit_counts(choice)
                lim_attr = (' data-limit-counts="'
                            + esc_attr(json.dumps(counts, ensure_ascii=False, separators=(",", ":"))) + '"') if counts else ""
                choice_html.append(
                    '<label class="b-choice"' + lim_attr + '><input type="radio" class="b-pick" value="' + str(ci) + '">'
                    "<span>" + esc(_choices_text(choice)) + "</span></label>"
                )
            group_html.append('<fieldset class="b-group" data-group="' + str(gi) + '"' + exclusive
                              + "><legend>" + esc(label) + "</legend>" + "".join(choice_html) + "</fieldset>")
        choice_html = "".join(op_choice_select(c, name) for c in operative_choices)
        excludes = {}
        for choice in operative_choices:
            values = excluded_values(name, choice)
            if values:
                excludes[str(choice.get("id") or "")] = sorted(values)
        attrs = ""
        if excludes:
            attrs = ' data-choice-excludes="' + esc_attr(
                json.dumps(excludes, ensure_ascii=False, separators=(",", ":"))) + '"'
        inst = ('<div class="b-inst"><div class="b-inst-head"><span class="b-inst-title">'
                + esc(name) + '</span><button class="b-inst-remove" type="button">移除</button></div>'
                + "".join(group_html) + choice_html + "</div>")
        return ('<div class="b-op" data-op-name="' + esc_attr(name) + '" data-role="' + role
                + '" data-max="' + str(max_copies) + '" data-abilities="'
                + esc_attr("|".join(ability_map.get(name) or [])) + '"'
                + (' data-option-distinct="1"' if op.get("option_distinct") else "")
                + attrs + ">"
                '<div class="b-op-head"><span class="b-op-name">' + esc(name) + "</span>"
                '<span class="b-op-role">' + esc(role_label) + "</span>"
                '<span class="b-op-limit">' + esc(limit) + "</span>"
                '<button class="b-add" type="button" aria-label="加入' + esc_attr(name) + '">＋</button></div>'
                '<div class="b-insts"></div><template class="b-inst-tpl">' + inst + "</template></div>")

    leader_ops = [op for op in ops if str(op.get("role") or "") == "leader"]
    trooper_ops = [op for op in ops if str(op.get("role") or "") != "leader"]

    def eq_name(item) -> str:
        if isinstance(item, dict):
            return str(item.get("name") or item.get("text") or "").strip()
        return str(item or "").strip()

    def eq_chips(items, kind: str) -> str:
        chips = []
        for item in items or []:
            name = eq_name(item)
            if not name:
                continue
            chips.append('<label class="b-chip"><input type="checkbox" class="b-eq" data-kind="'
                         + esc_attr(kind) + '" value="' + esc_attr(name) + '"><span>'
                         + esc(name) + "</span></label>")
        return "".join(chips)

    equipment = builder.get("equipment") if isinstance(builder.get("equipment"), dict) else {}
    faction_eq = equipment.get("faction") or []
    common_eq = equipment.get("common") or []
    groups_html = []
    if leader_ops:
        groups_html.append(
            '<section class="builder-group" id="builder-leaders"><header class="builder-group-head">'
            "<h4>领袖</h4><span class=\"builder-group-hint\">" + str(leaders_need)
            + ' 名 · 点＋加入</span></header><div class="b-op-grid">'
            + "".join(op_tile(op, "领袖") for op in leader_ops) + "</div></section>"
        )
    if trooper_ops:
        groups_html.append(
            '<section class="builder-group" id="builder-troopers"><header class="builder-group-head">'
            "<h4>队员</h4><span class=\"builder-group-hint\">" + str(troopers_need)
            + ' 名 · 点＋加入</span></header><div class="b-op-grid">'
            + "".join(op_tile(op, "队员") for op in trooper_ops) + "</div></section>"
        )
    eq_sections = []
    if faction_eq:
        eq_sections.append(
            '<section class="builder-group" id="builder-eq-faction"><header class="builder-group-head">'
            '<h4>阵营装备</h4><span class="builder-group-hint">可勾选</span></header>'
            '<div class="b-chip-grid">' + eq_chips(faction_eq, "faction") + "</div></section>"
        )
    if common_eq:
        eq_sections.append(
            '<section class="builder-group" id="builder-eq-common"><header class="builder-group-head">'
            '<h4>通用装备</h4><span class="builder-group-hint">可勾选</span></header>'
            '<div class="b-chip-grid">' + eq_chips(common_eq, "common") + "</div></section>"
        )
    note_html = ('<p class="builder-note">' + esc(note) + "</p>" if note else "")
    faction_html = ""
    top_choices = faction_choices + team_choices
    if top_choices:
        faction_html = ('<div class="builder-faction" id="builder-faction">'
                        + "".join(faction_row(c) for c in top_choices) + "</div>")
    limits_html = ""
    limits_attr = ""
    if limits:
        limits_html = ('<span class="builder-limits" id="builder-limits">' + "".join(
            '<span class="b-limit" data-limit="' + esc_attr(lim["id"]) + '"><span class="b-limit-label">'
            + esc(lim["label"]) + '</span> <b data-limit-used>0</b>/' + str(lim["max"]) + "</span>"
            for lim in limits) + "</span>")
        limits_attr = ' data-limits="' + esc_attr(json.dumps(
            [{"id": lim["id"], "label": lim["label"], "max": lim["max"]} for lim in limits],
            ensure_ascii=False, separators=(",", ":"))) + '"'
    equipment_fold = ""
    if eq_sections:
        equipment_fold = ('<details class="b-equipment-fold" id="builder-equipment"><summary>装备 '
                          '<span class="b-eq-count">阵营 ' + str(len(faction_eq)) + " · 通用 "
                          + str(len(common_eq)) + "</span></summary>" + "".join(eq_sections) + "</details>")
    total_need = leaders_need + troopers_need
    summary_card = (
        '<div class="builder-summary-card is-folded" id="builder-summary-card">'
        '<div class="builder-summary-head"><h4>编队摘要</h4>'
        '<span class="b-sum-count" id="b-sum-count">0/' + str(total_need) + "</span>"
        '<button class="fold-btn b-sum-toggle" id="b-sum-toggle" type="button" aria-expanded="false"'
        ' aria-controls="builder-summary-body">展开</button></div>'
        '<div class="builder-summary-body" id="builder-summary-body">'
        '<div id="builder-summary" class="builder-summary"></div>'
        '<p class="builder-summary-hint">选择会自动保存在本机浏览器；打印时只打印摘要，不打印勾选控件。</p>'
        "</div></div>"
    )
    html = (
        '<span class="anchor-compat" id="sec-builder" aria-hidden="true"></span>'
        '<div class="builder" id="builder" data-slug="' + esc_attr(slug) + '"'
        ' data-leaders="' + str(leaders_need) + '" data-troopers="' + str(troopers_need) + '"'
        + limits_attr + '>'
        '<div class="builder-bar"><div class="builder-counts">'
        '<span>领袖 <b id="b-count-leaders">0</b>/' + str(leaders_need) + "</span>"
        '<span>队员 <b id="b-count-troopers">0</b>/' + str(troopers_need) + "</span>"
        '<span class="builder-full" id="b-full" hidden>已满编</span>'
        + limits_html + "</div>"
        '<div class="builder-actions">'
        '<button class="btn small accent" id="builder-copy" type="button">复制编队摘要</button>'
        '<button class="btn small" id="builder-clear" type="button">清空</button>'
        '<span class="builder-toast" id="builder-toast" role="status" aria-live="polite"></span>'
        "</div></div>"
        + note_html
        + faction_html
        + '<div class="builder-layout"><div class="builder-main">' + "".join(groups_html)
        + equipment_fold + "</div>"
        + '<aside class="builder-side">' + summary_card
        + '<div id="builder-print" class="builder-print" aria-hidden="true"></div>'
        + "</aside></div></div>"
    )
    return html, True


def operative_ability_map(team: dict) -> dict:
    """特工名 -> 能力名列表（从 PDF 能力标题识别，供编队条件选择用，如「战团老兵」）。"""
    result = {}
    for item in ((team.get("sections") or {}).get("operatives") or {}).get("items") or []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        names = []
        for block in split_ability_blocks(item.get("blocks") or []):
            heading = ability_heading(block)
            if heading:
                names.append(heading[0])
        result[str(item["name"])] = names
    return result


def build_team(slug: str, quiet: bool = False) -> dict:
    team_dir = os.path.join(TEAMS_DIR, slug)
    team_path = os.path.join(team_dir, "team.json")
    if not os.path.isfile(team_path):
        raise BuildError("找不到 " + os.path.relpath(team_path, ROOT))
    team = load_json(team_path)
    if is_fallback_team(team):
        return build_fallback_team(slug, team, quiet)
    sections = team.get("sections")
    if not isinstance(sections, dict) or not sections:
        raise SkipTeam("旧 schema（没有 sections 也没有 pages），跳过；请先用 tools/extract_zh.py 重新抽取")
    builder_data = load_builder(team_dir)
    glossary_terms = load_glossary(slug, team)
    theme = team_theme(slug)
    emblem, emblem_color = load_team_emblem(slug)
    textures = load_team_textures(slug)
    if emblem_color:
        # 有官方徽记时，卡册章节/卡头的强调色改用官方徽记主色（官方模板配色统一为橙系）
        theme = dict(theme)
        theme["accent"] = emblem_color
    meta = team.get("meta") or {}
    source = team.get("source") or {}
    name_zh = meta.get("name_zh") or slug
    name_en = meta.get("name_en") or ""
    subtitle = meta.get("subtitle") or ""
    version = meta.get("version") or ""
    src_file = source.get("file") or ""
    src_pages = source.get("pages") or ""

    # 数据完整性检查（只提示，不阻断）；record 是旧数据保留字段，新页面不再渲染
    missing_keys = [k for k in REQUIRED_KEYS if not isinstance(sections.get(k), dict)]
    unknown_sections = [k for k in sections if k not in REQUIRED_KEYS and k != "record"]

    r = Renderer(team_dir, lazy=False)   # 队伍页图片少，全部 eager，保证打印/截图不缺图
    r.set_glossary(glossary_terms)
    nav_items = []
    units = []
    section_html = []

    # 01 概览（编成 + 编队工具）
    ability_map = operative_ability_map(team)
    builder_html, builder_has = render_builder(builder_data, slug, ability_map)
    composition = (builder_data or {}).get("composition") if isinstance(builder_data, dict) else None
    overview_body = render_overview(team, r, builder_html, composition if isinstance(composition, dict) else None)
    overview_has = bool((team.get("overview") or {}).get("cover")
                        or ((team.get("overview") or {}).get("roster") or {}).get("blocks")
                        or ((team.get("overview") or {}).get("prototypes") or {}).get("blocks")
                        or builder_has)
    if overview_has:
        nav_items.append(("sec-overview", "01", "概览"))
        units.append({"id": "overview", "label": "概览 · 编队", "num": "01",
                      "ids": ["sec-overview"], "empty": False})
        # 每次进入小队页，所有顶层板块（含概览）一律默认收起；点导航/深链再展开。
        section_html.append(section_shell("sec-overview", "01", "概览", "", overview_body, open_=False))

    for idx, (key, label) in enumerate(SECTION_ORDER, start=2):
        sec = sections.get(key)
        if not isinstance(sec, dict) or not has_content(sec):
            continue
        # 板块名使用固定标签（导航与 h2 一致）；record 的 JSON title 是抽取时并入的正文，不能当标题
        title = label
        page = pages_hint(sec.get("pages"))
        codex = key in ("rules", "equipment", "strategic", "firefight")
        cards_folded = bool(CODEX_FOLD_DEFAULT.get(key)) if codex else False
        codex_count = ""
        if key == "rules":
            body = render_rules(sec, r, key, label, glyph=theme["glyph"], faction=name_zh,
                                folded=cards_folded, emblem=emblem)
            codex_count = str(len(split_rule_groups(sec.get("blocks") or [])[1])) + " 条"
        elif key in ("equipment", "strategic", "firefight"):
            chunks = []
            intro = sec.get("intro") or []
            if intro:
                chunks.append('<div class="panel blocks intro-blocks">' + r.render_blocks(intro, key) + "</div>")
            chunks.append(render_items(sec, r, key, label, glyph=theme["glyph"], faction=name_zh,
                                       folded=cards_folded, emblem=emblem))
            codex_count = str(len(sec.get("items") or [])) + " 条"
            body = "".join(chunks)
        else:  # operatives
            roles = {op["name"]: op.get("role") for op in (builder_data or {}).get("operatives", []) if op.get("name")}
            body = render_operatives(sec, r, key, roles)
        num = f"{len(nav_items) + 1:02d}"
        section_id = "sec-" + key
        nav_items.append((section_id, num, label))
        units.append({"id": key, "label": label, "num": num, "ids": [section_id], "empty": False})
        count_text = str(len(sec["items"])) + " 名" if key == "operatives" else codex_count
        section_html.append(section_shell(section_id, num, title, page, body, SECTION_EN[key],
                                          count_text, codex=codex, glyph=theme["glyph"],
                                          faction=name_zh if codex else "",
                                          cards_folded=cards_folded, emblem=emblem if codex else ""))

    # 块数校验：渲染块数必须与 JSON 完全一致（防止丢块）
    expect = team_block_counts(team)
    for sid, want in expect.items():
        got = r.counts.get(sid, 0)
        if want != got:
            raise BuildError("板块 " + sid + " 块数不一致：JSON " + str(want) + " / 渲染 " + str(got))

    # ref（关键词说明）数量校验：JSON 的每一条都必须在页面里以 data-kind="ref" 完整出现
    json_refs = count_ref_blocks(team)
    if json_refs != r.refs:
        raise BuildError("ref 说明数量不一致：JSON " + str(json_refs) + " / 渲染 " + str(r.refs))

    nav_html = nav_markup(nav_items)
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
    ) + nav_html

    gw_items = ((sections.get("operatives") or {}).get("items") or [])
    art_count = sum(1 for it in gw_items if isinstance(it, dict) and isinstance(it.get("art"), dict) and it["art"].get("file"))
    gw_profiles_path = os.path.join(team_dir, "gw-weapons.json")
    gw_profiles = load_json(gw_profiles_path) if os.path.isfile(gw_profiles_path) else {}
    gw_profiles_ops = gw_profiles.get("operatives") if isinstance(gw_profiles, dict) else {}
    gw_weapon_count = sum(1 for it in gw_items if isinstance(it, dict) and isinstance(gw_profiles_ops, dict) and it.get("name") in gw_profiles_ops)
    source_copy = team_source_copy(art_count, gw_weapon_count)

    print_head = (
        '<div id="print-head" aria-hidden="true">'
        '<p class="ph-title">' + esc(name_zh)
        + ('<span class="ph-en">' + esc(name_en) + "</span>" if name_en else "") + "</p>"
        '<p class="ph-meta">' + esc(version) + " · 来源：人工汉化《" + esc(src_file) + "》"
        + (" · " + str(src_pages) + " 页" if src_pages else "")
        + " · 打印板块：<span id=\"ph-scope\">全部</span>"
        + " · <span id=\"ph-orient\">A4 纵向</span></p>"
        '<p class="ph-legal">' + esc(source_copy["legal"]) + '</p>'
        "</div>"
    )

    extra_footer = (
        "<p>本页是《人工汉化小队规则大全》中《" + esc(src_file) + "》的美化阅读版："
        "中文规则、文字与卡图来自该 PDF。" + esc(source_copy["detail"]) +
        '<a href="./index.html">返回总目录</a>。</p>'
    )
    footer = footer_html("team", extra_footer, source_copy["legal"])

    page_data = {"kind": "team", "slug": slug, "printUnits": units,
                 "glossary": len(glossary_terms), "builder": bool(builder_has)}
    title = name_zh + (" · " + name_en if name_en else "") + "｜人工汉化规则美化阅读版"
    desc = (name_zh + "（" + name_en + "）" if name_en else name_zh) + \
        "小队规则：概览、阵营规则、阵营装备、战略计谋、交战计谋、特工卡与编队工具。" \
        "正文逐字取自人工汉化 PDF，非官方阅读版。"

    css, js, overlays = load_css_js()
    css = css + theme_css(theme, emblem, textures)
    if emblem:
        css += "/* 官方模板皮：标记该页使用官方徽记 */\n.sec--codex[data-emblem=\"1\"]{--codex-official:1;}\n"
    loader_js = load_loader_js()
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
        "GLOSSARY_JSON": js_json(glossary_terms),
        "JS": js,
        "BOOT_JSON": BOOT_JSON_TOKEN,
        "LOADER_JS": loader_js,
    })
    page, img_stats = bake_images(page, {tok: p for p, tok in r.tokens.items()}, TEAM_TIERS, TEAM_BUDGET)
    page = inject_boot(page)

    out_path = os.path.join(OUT_DIR, slug + ".html")
    write_text(out_path, page)
    size = os.path.getsize(out_path)

    builder_ops = len([o for o in ((builder_data or {}).get("operatives") or []) if isinstance(o, dict)])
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
        "refs": r.refs,
        "art": art_count,
        "builder_ops": builder_ops,
        "glossary": len(glossary_terms),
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


def build_fallback_team(slug: str, team: dict, quiet: bool = False) -> dict:
    """版式未识别兜底页：不猜板块结构，按 PDF 页原样呈现每个 page.blocks。

    顶部有可见提示；导航/打印按页；页眉页脚/工具条与普通队伍页一致。
    绝不因为 JSON 结构不同而崩掉或输出空白页。
    """
    team_dir = os.path.join(TEAMS_DIR, slug)
    meta = team.get("meta") or {}
    source = team.get("source") or {}
    name_zh = meta.get("name_zh") or team.get("name_zh") or slug
    name_en = meta.get("name_en") or team.get("name_en") or ""
    subtitle = meta.get("subtitle") or team.get("subtitle") or ""
    version = meta.get("version") or team.get("version") or ""
    src_file = source.get("file") or team.get("file") or ""
    src_pages = source.get("pages") or ""
    pages = [p for p in (team.get("pages") or []) if isinstance(p, dict)]
    if not pages:
        raise BuildError("fallback 数据里没有可渲染的 pages[]")

    glossary_terms = load_glossary(slug, team)
    r = Renderer(team_dir, lazy=False)
    r.set_glossary(glossary_terms)
    section_html = []
    nav_items = []
    units = []
    for idx, page in enumerate(pages, start=1):
        try:
            page_no = int(page.get("page") or idx)
        except (TypeError, ValueError):
            page_no = idx
        blocks = page.get("blocks") or page.get("content") or []
        page_hint = '<span class="sec-page">PDF p.' + esc(page_no) + "</span>"
        body = '<div class="panel blocks">' + r.render_blocks(blocks, "page-" + str(idx)) + "</div>"
        if not blocks:
            body = ('<div class="panel blocks fallback-empty">（本页未抽取到文字块）</div>')
        sid = "sec-page-" + str(idx)
        title = "第 " + str(idx) + " 页"
        nav_items.append((sid, f"{idx:02d}", title))
        units.append({"id": "page-" + str(idx), "label": title, "num": f"{idx:02d}",
                      "ids": [sid], "empty": not blocks})
        section_html.append(section_shell(sid, f"{idx:02d}", title, page_hint, body, open_=(idx == 1)))

    img_count = 0
    for page in pages:
        for b in (page.get("blocks") or []):
            if isinstance(b, dict) and b.get("k") == "img":
                img_count += 1
    preserved = "文字" + ("与 " + str(img_count) + " 张插图" if img_count else "")
    notice = (
        '<div class="fallback-notice" role="status">'
        '<b>该 PDF 的版式未被抽取器识别，已改为按页阅读。</b>'
        "<span>本页" + preserved + "都按 PDF 页顺序保留，可折叠、搜索与打印；"
        "只是暂未分成六板块。若需要六板块美化版，按 docs/06 更新抽取规则（tools/extract_zh.py）后重新生成。</span>"
        "</div>"
    )
    nav_html = nav_markup(nav_items, "按页导航")
    en_html = '<span class="team-en">' + esc(name_en) + "</span>" if name_en else ""
    chips = []
    if version:
        chips.append('<span class="chip ver">' + esc(version) + "</span>")
    if src_file:
        src_text = "来源：人工汉化《" + src_file + "》"
        if src_pages:
            src_text += " · " + str(src_pages) + " 页"
        chips.append('<span class="chip src"><b>' + esc(src_text) + "</b></span>")
    chips.append('<span class="chip warn-chip">版式未识别 · 按页阅读</span>')
    header = hero_header(
        "人工汉化小队规则 · 版式兜底",
        '<h1 class="team-name">' + esc(name_zh) + en_html + "</h1>",
        subtitle,
        chips,
        tools_html(True, True),
    ) + nav_html
    print_head = (
        '<div id="print-head" aria-hidden="true">'
        '<p class="ph-title">' + esc(name_zh)
        + ('<span class="ph-en">' + esc(name_en) + "</span>" if name_en else "") + "</p>"
        '<p class="ph-meta">' + esc(version) + " · 来源：人工汉化《" + esc(src_file) + "》"
        + (" · " + str(src_pages) + " 页" if src_pages else "")
        + " · 版式未识别，按页呈现 · 打印板块：<span id=\"ph-scope\">全部</span>"
        + " · <span id=\"ph-orient\">A4 纵向</span></p>"
        '<p class="ph-legal">' + esc(team_source_copy(0, 0)["legal"]) + '</p>'
        "</div>"
    )
    extra_footer = (
        "<p>本页是《" + esc(src_file or name_zh) + "》的兜底阅读页：正文与图片逐字/原样取自该 PDF 的"
        "结构化抽取结果，未作改写、解释、翻译或补写。"
        '<a href="./index.html">返回总目录</a>。</p>'
    )
    footer = footer_html("team", extra_footer, team_source_copy(0, 0)["legal"])
    page_data = {"kind": "fallback", "slug": slug, "printUnits": units,
                 "glossary": len(glossary_terms), "builder": False}
    title = name_zh + (" · " + name_en if name_en else "") + "｜人工汉化规则美化阅读版（按页兜底）"
    desc = (name_zh + "（" + name_en + "）" if name_en else name_zh) + \
        "小队规则（PDF 版式未识别，按页原样呈现）。正文逐字取自人工汉化 PDF，非官方阅读版。"
    css, js, overlays = load_css_js()
    loader_js = load_loader_js()
    tpl = read_text(os.path.join(TEMPLATE_DIR, "team.html.tpl"))
    page = fill_template(tpl, {
        "TITLE": esc(title),
        "DESC": esc_attr(desc),
        "CSS": css,
        "HEADER": header,
        "PRINT_HEAD": print_head,
        "MAIN": notice + "\n" + "\n".join(section_html),
        "FOOTER": footer,
        "OVERLAYS": overlays,
        "PAGE_JSON": js_json(page_data),
        "GLOSSARY_JSON": js_json(glossary_terms),
        "JS": js,
        "BOOT_JSON": BOOT_JSON_TOKEN,
        "LOADER_JS": loader_js,
    })
    page, img_stats = bake_images(page, {tok: p for p, tok in r.tokens.items()}, TEAM_TIERS, TEAM_BUDGET)
    page = inject_boot(page)
    out_path = os.path.join(OUT_DIR, slug + ".html")
    write_text(out_path, page)
    size = os.path.getsize(out_path)
    stats = {
        "slug": slug, "sections": len(section_html), "blocks": r.total,
        "images": len(r.tokens), "missing": r.missing, "size": size,
        "img_stats": img_stats, "warnings": [], "unknown": sorted(r.unknown),
        "refs": r.refs, "art": 0, "builder_ops": 0, "glossary": len(glossary_terms),
        "fallback": True,
    }
    if r.missing:
        stats["warnings"].append("缺图 " + str(len(r.missing)) + " 个")
    if img_stats.get("failed"):
        stats["warnings"].append("图片读取失败 " + str(len(img_stats["failed"])) + " 个（已用透明占位）")
    if size > 2_500_000:
        stats["warnings"].append("单页超过 2.5MB")
    if not quiet:
        print("  [fallback] " + slug + "：按页呈现 " + str(len(section_html)) + " 页 · "
              + str(r.total) + " 块 · " + str(len(r.tokens)) + " 图 · " + fmt_kb(size))
        for w in stats["warnings"]:
            print("    ! " + w)
    return stats


def has_content(sec: dict) -> bool:
    if sec.get("blocks") or sec.get("intro") or sec.get("items") or sec.get("tables"):
        return True
    return False


def print_team_stats(st: dict) -> None:
    im = st["img_stats"]
    line = ("  " + st["slug"] + "：" + str(st["sections"]) + " 板块 · " + str(st["blocks"]) + " 块"
            + "（ref " + str(st.get("refs", 0)) + " 条） · " + str(st["images"]) + " 图"
            + "（全身图 " + str(st.get("art", 0)) + "） · 编队 " + str(st.get("builder_ops", 0)) + " 项"
            + " · 词条 " + str(st.get("glossary", 0)) + " · " + fmt_kb(st["size"]))
    if st["images"]:
        line += ("（图片 " + fmt_kb(im["bytes"]) + "，WebP 宽≤" + str(im["width"])
                 + " 质量" + str(im["quality"]) + "）")
    print(line)
    for w in st["warnings"]:
        print("    ! " + w)
    if st["missing"]:
        print("    ! 缺图片文件：" + ", ".join(st["missing"][:8]) + (" …" if len(st["missing"]) > 8 else ""))


# ---------------------------------------------------------------- 总目录
def scan_teams() -> tuple[list[dict], list[str]]:
    teams = []
    skipped = []
    if not os.path.isdir(TEAMS_DIR):
        return teams, skipped
    for entry in sorted(os.listdir(TEAMS_DIR)):
        if entry.startswith("_"):
            # 下划线目录 = 演示/夹具页，只能按 slug 显式构建，不进入 --all / 总目录
            continue
        team_dir = os.path.join(TEAMS_DIR, entry)
        team_path = os.path.join(team_dir, "team.json")
        if not os.path.isfile(team_path):
            continue
        try:
            team = load_json(team_path)
        except Exception as exc:
            skipped.append(entry + "（JSON 解析失败：" + str(exc) + "）")
            continue
        fallback = is_fallback_team(team)
        if not fallback and (not isinstance(team.get("sections"), dict) or not team.get("sections")):
            skipped.append(entry + "（旧 schema，无 sections/pages）")
            continue
        meta = team.get("meta") or {}
        source = team.get("source") or {}
        ops_data = ((team.get("sections") or {}).get("operatives") or {}).get("items") or []
        gw_path = os.path.join(team_dir, "gw-weapons.json")
        gw_doc = load_json(gw_path) if os.path.isfile(gw_path) else {}
        gw_ops = gw_doc.get("operatives") if isinstance(gw_doc, dict) else {}
        has_gw_art = any(isinstance(o, dict) and isinstance(o.get("art"), dict) and o["art"].get("file") for o in ops_data)
        has_gw_weapons = isinstance(gw_ops, dict) and any(isinstance(o, dict) and o.get("name") in gw_ops for o in ops_data)
        teams.append({
            "slug": str(team.get("slug") or entry),
            "dir": entry,
            "name_zh": meta.get("name_zh") or team.get("name_zh") or entry,
            "name_en": meta.get("name_en") or team.get("name_en") or "",
            "subtitle": meta.get("subtitle") or team.get("subtitle") or "",
            "version": meta.get("version") or team.get("version") or "",
            "pages": source.get("pages") or (len(team.get("pages") or []) if fallback else ""),
            "file": source.get("file") or team.get("file") or "",
            "operatives": len(((team.get("sections") or {}).get("operatives") or {}).get("items") or []),
            "ploys": len(((team.get("sections") or {}).get("strategic") or {}).get("items") or [])
            + len(((team.get("sections") or {}).get("firefight") or {}).get("items") or []),
            "has_gw": bool(has_gw_art or has_gw_weapons),
            "fallback": fallback,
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
        if t.get("fallback"):
            meta_bits.append("按页兜底阅读")
        elif not t.get("has_gw"):
            meta_bits.append("仅中文素材")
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

    grid = "".join(cards)
    main = ('<div class="grid" id="idx-grid">' + grid + "</div>"
            '<div class="idx-empty" id="idx-empty" style="display:none">没有匹配的队伍，换个关键词试试。</div>')

    n_teams = len(teams)
    header = (
        '<header class="mast"><div class="wrap">'
        '<div class="mast-top"><span class="home-link" aria-hidden="true">人工汉化规则 · 美化阅读版</span>'
        + tools_html(False, False) + "</div>"
        '<div class="idx-hero"><p class="en">KILL TEAM · 第三版 · 人工汉化</p>'
        "<h1>杀戮小队 人工汉化规则大全</h1>"
        "<p>《人工汉化小队规则大全》人工汉化 PDF 的美化阅读版："
        "正文逐字取自 PDF，配关键词悬浮查询、按来源提供全身模型图、编队工具与 A4 打印。当前维护 "
        + str(n_teams) + " 支样例队伍。</p>"
        '<div class="idx-toolbar"><label class="idx-filter" for="idx-filter">'
        '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/>'
        '<path d="m15.4 15.4 5.1 5.1"/></svg>'
        '<input id="idx-filter" type="search" placeholder="筛选队伍：中文名 / 英文名 / 副标题" '
        'aria-label="筛选队伍" autocomplete="off" spellcheck="false"></label>'
        '<span class="idx-count" id="idx-count">' + str(n_teams) + " 支</span></div>"
        "</div></div></header>"
    )
    extra = (
        "<p>本站是《人工汉化小队规则大全》（当前收录 " + str(n_teams) + " 支样例队伍）的美化阅读版："
        "中文正文与卡图取自汉化 PDF；附有英文来源的队伍另提供 GW 队规的模型图或武器文字版，具体以各队页署名与来源标注为准，"
        "未作改写、解释、翻译或补写。</p>"
        "<p>每支队伍页都是单文件，可离线打开或直接分享；关键词浮层、编队选择与打印排版均为本地功能，"
        "不联网、不上传。页脚注明非官方与版权归属。</p>"
    )
    footer = footer_html("index", extra)
    page_data = {"kind": "index", "slug": "site", "printUnits": []}
    css, js, _overlays = load_css_js()
    loader_js = load_loader_js()
    tpl = read_text(os.path.join(TEMPLATE_DIR, "index.html.tpl"))
    page = fill_template(tpl, {
        "TITLE": "杀戮小队 人工汉化规则大全｜人工汉化规则美化阅读版",
        "DESC": "《人工汉化小队规则大全》人工汉化 PDF 的美化阅读版："
                "正文逐字取自 PDF，非官方。",
        "CSS": css,
        "HEADER": header,
        "MAIN": main,
        "FOOTER": footer,
        "PAGE_JSON": js_json(page_data),
        "JS": js,
        "BOOT_JSON": BOOT_JSON_TOKEN,
        "LOADER_JS": loader_js,
    })
    page = inject_boot(page, "index")
    out_path = os.path.join(OUT_DIR, "index.html")
    write_text(out_path, page)
    size = os.path.getsize(out_path)
    print("  总目录：" + str(n_teams) + " 支队伍 · " + fmt_kb(size))
    for s in skipped:
        print("    ! 跳过 " + s)
    return {"teams": n_teams, "size": size, "skipped": skipped}


# ---------------------------------------------------------------- 顶层入口
def prune_output(keep: set) -> None:
    """删除 dist/site 里不属于当前构建范围的旧 html。"""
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
    # 构建前清理：dist/site 里不属于当前队伍集合的旧 html（含上一版批量队伍/核心规则页）
    expected = set(t["dir"] + ".html" for t in teams)
    expected.add("index.html")
    prune_output(expected)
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
    try:
        build_index()
    except Exception as exc:
        errors.append(("index", exc))
        print("  × 总目录构建失败：" + str(exc))
        if os.environ.get("KT_DEBUG"):
            traceback.print_exc()
    keep = set(s + ".html" for s in built)
    keep.add("index.html")
    prune_output(keep)
    for s in skipped:
        print("  ! 跳过 " + s)
    size_total = 0
    for s in built:
        size_total += os.path.getsize(os.path.join(OUT_DIR, s + ".html"))
    secs = time.time() - started
    print("")
    print("完成：" + str(len(built)) + " 个队伍页 + 总目录；用时 "
          + f"{secs:.1f}s；队伍页合计 " + fmt_mb(size_total))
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
  python tools/build.py --all         全部登记队伍 + 总目录（构建前清理过期页面）
  python tools/build.py <slug>        单队页
  python tools/build.py --index       只构建总目录
"""


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(USAGE)
        return 0 if args else 1
    if "--all" in args:
        return build_all()
    if "--index" in args:
        return build_index_only()
    slug = args[0]
    return build_one(slug)


if __name__ == "__main__":
    sys.exit(main())
