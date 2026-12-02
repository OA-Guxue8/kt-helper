# -*- coding: utf-8 -*-
"""从「人工汉化版小队规则 PDF」与「官方英文 PDF」抽取队伍原始资料。

用法：
    python tools/extract_team.py raveners

输入：
    config/paths.local.json         本机路径配置（不入库）
    data/teams/<slug>/source.json   该队的中英文 PDF 相对路径与版本

输出（全部在 data/teams/<slug>/raw/ 下，已被 .gitignore 忽略）：
    zh-page-*.json / en-page-*.json     分页文本（汉化版保留颜色语义标记）
    zh-text.md / en-text.txt            可读文本，便于人工校对
    images.json                          内嵌图片清单（页码 / xref / 尺寸 / bbox）
    zhimg/ enimg/                       抽出的内嵌图片
    cards.json                          英文版数据卡定位结果（卡名 → 立绘图片）

设计原则：
    只做"机械抽取"，不做规则解释。规则语义由 AI 按 schema 填写 team.json，
    人工只校对差异清单（见 docs/01-数据规范.md）。
"""
from __future__ import annotations

import io
import json
import os
import re
import sys

import pymupdf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "paths.local.json")

# 汉化版 PDF 的颜色语义（封面说明：绿色=校注，紫色=WCW 更新，红色=官方 FAQ）
COLOR_TAGS = {
    "translator_note": re.compile(r"^#(?:[0-9a-f]{2})?(?:0[0-9a-f]|1[0-9a-f]|2[0-9a-f]|3[0-9a-f]|4[0-9a-f])\d{2}$"),
}


def color_tag(color: int) -> str:
    r, g, b = (color >> 16) & 255, (color >> 8) & 255, color & 255
    if r > 170 and g < 110 and b < 110:
        return "R"      # 官方 FAQ / 勘误（红）
    if g > 100 and r < 110 and b < 120:
        return "G"      # 校注（绿）
    if b > 130 and (r > 90 or g > 90) and g < 110:
        return "P"      # WCW/版本更新（紫）
    if r > 200 and 60 < g < 150 and b < 90:
        return "A"      # 阵营强调色（橙）
    if r < 90 and g < 90 and b < 90:
        return "K"      # 正文（黑）
    if r > 230 and g > 230 and b > 230:
        return "W"      # 白字（表格/页脚）
    return "?"


def load_config() -> dict:
    if not os.path.exists(CONFIG):
        raise SystemExit("缺少 config/paths.local.json，请先从 paths.example.json 复制")
    with open(CONFIG, encoding="utf-8-sig") as f:
        return json.load(f)


def resolve(cfg: dict, rel: str) -> str:
    """source.json 里的路径相对某个根基目录；这里按文件名在各根基目录里找。"""
    if os.path.isabs(rel) and os.path.exists(rel):
        return rel
    name = os.path.basename(rel)
    for key in ("zh_team_dir", "en_team_dir"):
        base = cfg.get(key)
        if not base:
            continue
        cand = os.path.join(base, name)
        if os.path.exists(cand):
            return cand
    raise SystemExit(f"找不到文件：{rel}")


def dump_page_text(doc: pymupdf.Document) -> list[dict]:
    pages = []
    for i, page in enumerate(doc):
        blocks = []
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            parts = []
            for line in b["lines"]:
                for span in line["spans"]:
                    if span["text"].strip():
                        parts.append([color_tag(span["color"]), span["text"]])
            if parts:
                blocks.append({"bbox": [round(v) for v in b["bbox"]], "parts": parts})
        pages.append({"page": i + 1, "blocks": blocks})
    return pages


def text_of(blocks: list[dict]) -> str:
    out = []
    for b in blocks:
        s = ""
        for tag, txt in b["parts"]:
            t = txt.strip()
            if not t:
                continue
            s += t if tag in ("K", "W", "A") else f"<{tag}>{t}</{tag}>"
        if s.strip():
            out.append(s)
    return "\n".join(out)


def extract_images(doc: pymupdf.Document, outdir: str, min_bytes: int) -> list[dict]:
    os.makedirs(outdir, exist_ok=True)
    images = []
    for pno in range(doc.page_count):
        page = doc[pno]
        for im in page.get_images(full=True):
            xref = im[0]
            try:
                info = doc.extract_image(xref)
            except Exception:
                continue
            if len(info["image"]) < min_bytes:
                continue
            bbox = page.get_image_bbox(im)
            fn = f"p{pno + 1:02d}_x{xref}_{info['width']}x{info['height']}.{info['ext']}"
            path = os.path.join(outdir, fn)
            if not os.path.exists(path):
                with open(path, "wb") as f:
                    f.write(info["image"])
            images.append({
                "page": pno + 1,
                "xref": xref,
                "file": os.path.relpath(path, ROOT).replace("\\", "/"),
                "width": info["width"],
                "height": info["height"],
                "bytes": len(info["image"]),
                "bbox": [round(v, 1) for v in bbox],
            })
    return images


def detect_cards(doc: pymupdf.Document, images: list[dict]) -> list[dict]:
    """英文版数据卡：卡名是页内大号文字，立绘是卡头内的图片对象。

    只在"卡名所在纵向区间"内找宽度 > 300、高度 < 400 的图片（排除整页背景图）。
    """
    cards = []
    by_page: dict[int, list[dict]] = {}
    for img in images:
        by_page.setdefault(img["page"], []).append(img)

    for pno in range(doc.page_count):
        page = doc[pno]
        names = []
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            for line in b["lines"]:
                for span in line["spans"]:
                    if span["size"] >= 11 and re.match(r"^[A-Z][A-Z0-9 ’'&-]{5,}$", span["text"].strip()):
                        names.append({
                            "name": span["text"].strip(),
                            "x0": b["bbox"][0],
                            "y": b["bbox"][1],
                        })
        names.sort(key=lambda n: n["y"])
        if not names:
            continue
        bands = []
        for i, n in enumerate(names):
            y0 = n["y"] - 4
            y1 = names[i + 1]["y"] - 4 if i + 1 < len(names) else page.rect.height
            bands.append((n["name"], y0, y1))

        for name, y0, y1 in bands:
            best = None
            for img in by_page.get(pno + 1, []):
                bx0, by0, bx1, by1 = img["bbox"]
                cy = (by0 + by1) / 2
                if not (y0 <= cy <= y1):
                    continue
                if img["width"] < 300 or img["width"] > 900:
                    continue
                if img["height"] > 400:
                    continue
                area = img["width"] * img["height"]
                if best is None or area > best[1]:
                    best = (img, area)
            if best:
                cards.append({"page": pno + 1, "name": name, "art": best[0]["file"],
                              "art_w": best[0]["width"], "art_h": best[0]["height"]})
    return cards


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("用法: python tools/extract_team.py <slug>")
    slug = sys.argv[1]
    cfg = load_config()

    src_path = os.path.join(ROOT, "data", "teams", slug, "source.json")
    if not os.path.exists(src_path):
        raise SystemExit(f"缺少 {src_path}")
    with open(src_path, encoding="utf-8") as f:
        source = json.load(f)

    zh_path = resolve(cfg, source["zh_pdf"])
    en_path = resolve(cfg, source["en_pdf"])
    outdir = os.path.join(ROOT, "data", "teams", slug, "raw")
    os.makedirs(outdir, exist_ok=True)

    report = {"slug": slug, "zh_pdf": zh_path, "en_pdf": en_path}
    with pymupdf.open(zh_path) as zh, pymupdf.open(en_path) as en:
        zh_pages = dump_page_text(zh)
        en_pages = dump_page_text(en)
        zh_imgs = extract_images(zh, os.path.join(outdir, "zhimg"), 8000)
        en_imgs = extract_images(en, os.path.join(outdir, "enimg"), 30000)
        cards = detect_cards(en, en_imgs)

    with open(os.path.join(outdir, "zh-text.md"), "w", encoding="utf-8") as f:
        f.write(f"# {source['name_zh']} 汉化版正文（颜色标记：<G>=校注 <P>=更新 <R>=官方FAQ）\n\n")
        for pg in zh_pages:
            f.write(f"\n## zh:p{pg['page']}\n\n{text_of(pg['blocks'])}\n")
    with open(os.path.join(outdir, "en-text.txt"), "w", encoding="utf-8") as f:
        for pg in en_pages:
            f.write(f"\n### en:p{pg['page']}\n{text_of(pg['blocks'])}\n")

    with open(os.path.join(outdir, "images.json"), "w", encoding="utf-8") as f:
        json.dump({"zh": zh_imgs, "en": en_imgs}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(outdir, "cards.json"), "w", encoding="utf-8") as f:
        json.dump(cards, f, ensure_ascii=False, indent=1)

    report["zh_pages"] = len(zh_pages)
    report["en_pages"] = len(en_pages)
    report["zh_images"] = len(zh_imgs)
    report["en_images"] = len(en_imgs)
    report["cards_detected"] = len(cards)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    for c in cards:
        print(f"  en:p{c['page']} {c['name']:<34} art={c['art']} ({c['art_w']}x{c['art_h']})")


if __name__ == "__main__":
    main()
