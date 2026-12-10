#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从官方英文队规 PDF 抽取「阵营徽记」，生成页面模板皮用的透明 PNG。

每个队伍的官方队规 PDF 左上角都有该阵营的专属徽记（橙色），本工具：
  1. 在 PDF 前几页左上角找橙色徽记像素并裁出紧致包围盒；
  2. 把白底去成透明（按橙色程度设 alpha），边缘抗锯齿保留；
  3. 输出 data/teams/<slug>/assets/faction-emblem.png（不入库，可重建）
     + faction-emblem.json（来源页/包围盒/主色，便于回溯）。

用途：页面「官方卡册风」章节徽记与卡面水印会优先用这个官方徽记；
没有英文 PDF / 抽取失败时，构建自动退回原来的单字徽记，不影响出页。

用法：python tools/extract_faction_emblem.py [队名片段 ...]
"""
from __future__ import annotations

import io
import json
import os
import sys

import pymupdf as fitz
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "paths.local.json")
ART_MAP = os.path.join(ROOT, "config", "art-map.json")
TEAMS_DIR = os.path.join(ROOT, "data", "teams")
SITE_TEAMS = os.path.join(ROOT, "config", "site-teams.json")

DPI = 320
CORNER_W = 112.0   # pt（官方徽记只占左上角约 100x120pt，收窄避免把卡面图标带进来）
CORNER_H = 130.0   # pt


def load_json(path: str):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def find_en_pdf(cfg: dict, en_pdf: str) -> str:
    root = cfg.get("en_team_dir") or ""
    if not root:
        return ""
    for name in (en_pdf, os.path.splitext(en_pdf)[0] + ".pdf"):
        path = os.path.join(root, name)
        if os.path.isfile(path):
            return path
    return os.path.join(root, en_pdf)


def is_orange(r: int, g: int, b: int) -> bool:
    return r > 150 and (r - b) > 70 and (r - g) > 40 and g < 190


def cut_emblem(page) -> tuple[Image.Image, dict] | None:
    """裁出页面左上角的阵营徽记（透明底 RGBA）。"""
    rect = page.rect
    clip = fitz.Rect(0, 0, min(CORNER_W, rect.width * 0.36), min(CORNER_H, rect.height * 0.30))
    pix = page.get_pixmap(clip=clip, dpi=DPI, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    px = img.load()
    W, H = img.size
    mask = [[False] * W for _ in range(H)]
    for y in range(H):
        row = mask[y]
        for x in range(W):
            r, g, b = px[x, y]
            row[x] = is_orange(r, g, b)
    # 左上角裁切区内所有橙色笔画合起来就是徽记（官方徽记由多个不相连笔画组成）；
    # 裁切区已收窄到不含卡面图标，不会把旁边的橙色元素带进来。
    xs = [x for y in range(H) for x in range(W) if mask[y][x]]
    ys = [y for y in range(H) for x in range(W) if mask[y][x]]
    if not xs:
        return None
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    if (x1 - x0) < 60 or (y1 - y0) < 60:
        return None
    pad = 8
    x0 = max(0, x0 - pad)
    y0 = max(0, y0 - pad)
    x1 = min(W - 1, x1 + pad)
    y1 = min(H - 1, y1 + pad)
    out = Image.new("RGBA", (x1 - x0 + 1, y1 - y0 + 1), (0, 0, 0, 0))
    op = out.load()
    rr = gg = bb = 0
    n = 0
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            r, g, b = px[x, y]
            alpha = int(max(0.0, min(255.0, (r - max(g, b)) * 3.2)))
            if alpha < 40:
                continue
            op[x - x0, y - y0] = (r, g, b, alpha)
            if alpha > 200:
                rr += r
                gg += g
                bb += b
                n += 1
    if n == 0:
        return None
    color = "#%02x%02x%02x" % (rr // n, gg // n, bb // n)
    return out, {"bbox_px": [x0, y0, x1, y1], "size_px": out.size, "color": color}


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    try:
        cfg = load_json(CONFIG)
    except (OSError, ValueError):
        raise SystemExit("缺少 config/paths.local.json（需要 en_team_dir）")
    art = load_json(ART_MAP)
    try:
        registered = [str(t["slug"]) for t in load_json(SITE_TEAMS).get("teams", []) if t.get("slug")]
    except (OSError, ValueError):
        registered = []
    slugs = [s for s in registered if not args or any(a in s for a in args)]
    ok = 0
    skipped: list[str] = []
    for slug in slugs:
        info = art.get(slug) if isinstance(art, dict) else None
        en_pdf = str((info or {}).get("en_pdf") or "")
        if not en_pdf:
            skipped.append(slug + "（art-map 没有 en_pdf）")
            continue
        pdf = find_en_pdf(cfg, en_pdf)
        if not os.path.isfile(pdf):
            skipped.append(slug + "（找不到英文 PDF）")
            continue
        doc = fitz.open(pdf)
        found = None
        page_no = 0
        for page_index in range(min(8, doc.page_count)):
            res = cut_emblem(doc[page_index])
            if res:
                found = res
                page_no = page_index + 1
                break
        doc.close()
        if not found:
            skipped.append(slug + "（左上角没找到橙色徽记）")
            continue
        img, meta = found
        out_dir = os.path.join(TEAMS_DIR, slug, "assets")
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, "faction-emblem.png")
        img.save(out_path, "PNG", optimize=True)
        meta.update({"source_file": os.path.basename(pdf), "page": page_no})
        with open(os.path.join(out_dir, "faction-emblem.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=1)
        ok += 1
        print("  %-18s p%-2d %s %s（%d bytes）" % (slug, page_no, "x".join(map(str, img.size)), meta["color"], os.path.getsize(out_path)))
    print("官方徽记：成功 %d / %d" % (ok, len(slugs)))
    for s in skipped:
        print("  ! 跳过", s)
    if ok == 0:
        print("提示：没有抽到任何徽记；页面会退回单字徽记（不影响构建）。")


if __name__ == "__main__":
    main()
