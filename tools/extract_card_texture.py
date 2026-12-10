#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从官方英文队规 PDF 抽「卡面材质贴图」（黑卡头 / 纸面），供页面直接复用。

官方 PDF 的每张牌面本身就是图片底板（卡头 + 卡身），本工具在去除文字后裁出小块
无文字材质，构建时作为 CSS 背景贴图复用（比手写渐变更接近官方质感）。
产物（不入库，可重建）：
  data/teams/<slug>/assets/card-tex-head.png    卡头黑纸纹理
  data/teams/<slug>/assets/card-tex-band.png    卡名灰条纹理
  data/teams/<slug>/assets/card-tex-paper.png   卡身纸面纹理
  data/teams/<slug>/assets/card-tex.json        来源页/bbox（回溯用）
没有官方 PDF 时构建自动退回原 CSS，不影响任何页面。
"""
from __future__ import annotations

import json
import os
import sys

import pymupdf as fitz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "paths.local.json")
ART_MAP = os.path.join(ROOT, "config", "art-map.json")
SITE_TEAMS = os.path.join(ROOT, "config", "site-teams.json")
TEAMS_DIR = os.path.join(ROOT, "data", "teams")
DPI = 240
CARD_W = (200.0, 245.0)
CARD_H = (330.0, 400.0)


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def find_en_pdf(cfg, en_pdf):
    root = cfg.get("en_team_dir") or ""
    if not root:
        return ""
    return os.path.join(root, en_pdf)


def redact_text(page, rect):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                r = fitz.Rect(span["bbox"])
                if r.intersects(rect):
                    page.add_redact_annot(r)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)


def find_card_boxes(page):
    """返回 (card_rect, header_rect)；card_rect 取卡身大图，header 取其顶部卡头条图。"""
    body = None
    header = None
    for info in page.get_image_info():
        b = fitz.Rect(info["bbox"])
        if CARD_W[0] <= b.width <= CARD_W[1] and CARD_H[0] <= b.height <= CARD_H[1] and body is None:
            body = b
        if CARD_W[0] <= b.width <= CARD_W[1] and 40 <= b.height <= 75 and header is None:
            header = b
    if body is None or header is None:
        return None, None
    return body, header


def save_crop(page, rect, out_path):
    pix = page.get_pixmap(clip=rect, dpi=DPI, alpha=False)
    pix.save(out_path)
    return pix.width, pix.height


def patch_stats(pix):
    """返回 (平均亮度, 平均饱和度)；用于挑干净的材质块。"""
    data = pix.samples
    n = pix.width * pix.height
    if not n:
        return 255.0, 255.0
    luma = 0
    sat = 0
    step = pix.n
    for i in range(0, min(len(data), n * step), step):
        r, g, b = data[i], data[i + 1], data[i + 2]
        luma += (r * 299 + g * 587 + b * 114) // 1000
        sat += max(r, g, b) - min(r, g, b)
    return luma / n, sat / n


def render_pix(page, rect):
    return page.get_pixmap(clip=rect, dpi=DPI, alpha=False)


def dark_ratio(pix):
    """暗像素占比；纸面材质要求几乎全亮（<2%），避免把卡头边缘/深色装饰带进来。"""
    data = pix.samples
    step = pix.n
    n = pix.width * pix.height
    if not n:
        return 1.0
    dark = 0
    for i in range(0, min(len(data), n * step), step):
        if (data[i] * 299 + data[i + 1] * 587 + data[i + 2] * 114) // 1000 < 185:
            dark += 1
    return dark / n


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    cfg = load_json(CONFIG)
    art = load_json(ART_MAP)
    registered = [str(t["slug"]) for t in load_json(SITE_TEAMS).get("teams", []) if t.get("slug")]
    slugs = [s for s in registered if not args or any(a in s for a in args)]
    ok = 0
    for slug in slugs:
        info = art.get(slug) if isinstance(art, dict) else None
        en_pdf = str((info or {}).get("en_pdf") or "")
        if not en_pdf:
            continue
        pdf = find_en_pdf(cfg, en_pdf)
        if not os.path.isfile(pdf):
            print("  ! 跳过", slug, "（找不到英文 PDF）")
            continue
        doc = fitz.open(pdf)
        out_dir = os.path.join(TEAMS_DIR, slug, "assets")
        os.makedirs(out_dir, exist_ok=True)
        # 先清掉旧材质，避免跳过时留下过期文件被构建误用
        for stale in ("card-tex-head.png", "card-tex-paper.png", "card-tex-band.png", "card-tex.json"):
            path = os.path.join(out_dir, stale)
            if os.path.isfile(path):
                os.remove(path)
        found = None
        for page_index in range(min(12, doc.page_count)):
            page = doc[page_index]
            body, header = find_card_boxes(page)
            if body is None:
                continue
            redact_text(page, body)
            # 抽卡头黑纸纹理：在卡头里多试几个内缩位置，只接受平均亮度<80 的暗块
            head_rect = None
            best = None
            for gx in (0.10, 0.22, 0.42, 0.62):
                for gy in (0.45, 0.55, 0.65):
                    rect = fitz.Rect(header.x0 + header.width * gx, header.y0 + header.height * gy,
                                     header.x0 + header.width * (gx + 0.20), header.y0 + header.height * (gy + 0.22))
                    luma, sat = patch_stats(render_pix(page, rect))
                    if luma < 80 and (best is None or sat < best[0]):
                        best = (sat, rect)
            if best is None:
                continue
            head_rect = best[1]
            # 抽纸面纹理：在卡身扫候选小方块，挑饱和度/亮度最均匀的
            paper_rect = None
            paper_best = None
            for gx in (0.04, 0.10, 0.16, 0.72, 0.82):
                for gy in (0.55, 0.68, 0.80, 0.90):
                    rect = fitz.Rect(body.x0 + body.width * gx, body.y0 + body.height * gy,
                                     body.x0 + body.width * (gx + 0.10), body.y0 + body.height * (gy + 0.07))
                    pix = render_pix(page, rect)
                    luma, sat = patch_stats(pix)
                    if dark_ratio(pix) > 0.02:
                        continue
                    score = sat + abs(luma - 232) * 0.5
                    if paper_best is None or score < paper_best[0]:
                        paper_best = (score, rect)
            if paper_best is None:
                continue
            paper_rect = paper_best[1]
            found = (page_index, page, body, header, head_rect, paper_rect)
            break
        if not found:
            doc.close()
            print("  ! 跳过", slug, "（没找到干净牌面材质）")
            continue
        page_index, page, body, header, head_rect, paper_rect = found
        save_crop(page, head_rect, os.path.join(out_dir, "card-tex-head.png"))
        save_crop(page, paper_rect, os.path.join(out_dir, "card-tex-paper.png"))
        for stale in ("card-tex-band.png",):
            path = os.path.join(out_dir, stale)
            if os.path.isfile(path):
                os.remove(path)
        with open(os.path.join(out_dir, "card-tex.json"), "w", encoding="utf-8") as f:
            json.dump({"source_file": os.path.basename(pdf), "page": page_index + 1,
                       "body_bbox": [round(v, 1) for v in body],
                       "header_bbox": [round(v, 1) for v in header],
                       "head_patch": [round(v, 1) for v in head_rect],
                       "paper_patch": [round(v, 1) for v in paper_rect]}, f, ensure_ascii=False, indent=1)
        doc.close()
        ok += 1
        print("  %-18s p%-2d 卡头/灰条/纸面纹理已抽取" % (slug, page_index + 1))
    print("卡面材质：成功 %d / %d" % (ok, len(slugs)))


if __name__ == "__main__":
    main()
