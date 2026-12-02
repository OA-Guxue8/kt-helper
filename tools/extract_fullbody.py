# -*- coding: utf-8 -*-
"""从官方英文队伍 PDF 的「KILL TEAM SELECTION」页抽取每名特工的全身模型图。

用法：
    python tools/extract_fullbody.py <slug>

原理：
    官方英文队伍 PDF 最后两页是选人页，每名特工一个图块：
      - 图块背景是深色网格（CMYK JPEG，无透明）
      - 模型本体是单独的 CMYK JPEG + 灰度 SMask（透明通道）
    本脚本把「CMYK JPEG + SMask」合成为 RGBA，按图块上方的名字归属特工，
    裁掉透明边后存到 data/teams/<slug>/raw/fullbody/。

输出：
    data/teams/<slug>/raw/fullbody/<english-name>.png
    data/teams/<slug>/raw/fullbody-report.json   （英文名 / 页码 / 尺寸 / 建议 id）

后续：
    - 把 report 里的英文名手动映射到 team.json 的 operative id，写进 assets-map.json 的 fullbody 段
    - python tools/prepare_assets.py <slug> 会自动裁边 + 转 WebP
"""
from __future__ import annotations

import io
import json
import os
import re
import sys

import pymupdf
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "paths.local.json")

# 选人页特征：标题里带 KILL TEAM SELECTION，或页面上有多张竖长透明图
NAME_RE = re.compile(r"^[A-Z][A-Z0-9 '’&.\-]{4,}$")
NAME_KEYS = {"PRIME", "SERGEANT", "WARRIOR", "GUNNER", "SNIPER", "CAPTAIN", "MARINE", "GRENADIER",
             "TREMORSCYTHE", "VENOMSPITTER", "FELLTALON", "WRECKER", "ACOLYTE", "LEADER", "CHIEF",
             # 通用特工职称（跨队复用；新增队伍若出现新职称请补在这里）
             "BOMBARDIER", "CHAMPION", "FIGHTER", "BEARER", "PLAGUECASTER", "HEAVY", "MEDIC",
             "COMMS", "VETERAN", "TROOPER", "SPECIALIST", "DEMOLITIONIST", "MARKSMAN"}


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s


def load_config() -> dict:
    with open(CONFIG, encoding="utf-8-sig") as f:
        return json.load(f)


def resolve(cfg: dict, name: str) -> str:
    for key in ("zh_team_dir", "en_team_dir"):
        base = cfg.get(key)
        if base and os.path.exists(os.path.join(base, name)):
            return os.path.join(base, name)
    raise SystemExit(f"找不到 {name}")


def composite(doc: pymupdf.Document, xref: int, smask: int) -> Image.Image:
    """CMYK/灰度底图 + SMask → RGBA。"""
    info = doc.extract_image(xref)
    img = Image.open(io.BytesIO(info["image"])).convert("RGB")
    mpix = pymupdf.Pixmap(doc, smask)
    if mpix.n != 1:
        mpix = pymupdf.Pixmap(pymupdf.csGRAY, mpix)
    mask = Image.frombytes("L", (mpix.width, mpix.height), mpix.samples)
    if mask.size != img.size:
        mask = mask.resize(img.size)
    img.putalpha(mask)
    return img


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("用法: python tools/extract_fullbody.py <slug>")
    slug = sys.argv[1]
    team_dir = os.path.join(ROOT, "data", "teams", slug)
    with open(os.path.join(team_dir, "source.json"), encoding="utf-8-sig") as f:
        source = json.load(f)
    cfg = load_config()
    pdf_path = resolve(cfg, source["en_pdf"])
    out_dir = os.path.join(team_dir, "raw", "fullbody")
    os.makedirs(out_dir, exist_ok=True)

    report = []
    with pymupdf.open(pdf_path) as doc:
        for pno in range(doc.page_count):
            page = doc[pno]
            if "KILL TEAM SELECTION" not in page.get_text().upper():
                continue  # 只在选人页上找全身图

            # 1. 收集候选名字（大号大写文字 + 含选人页常见词）
            names = []
            for block in page.get_text("dict")["blocks"]:
                if block.get("type") != 0:
                    continue
                for line in block["lines"]:
                    t = "".join(s["text"] for s in line["spans"]).strip()
                    size = max((s["size"] for s in line["spans"]), default=0)
                    if not NAME_RE.match(t) or not (12 <= size <= 19):
                        continue
                    words = set(t.split())
                    if not (words & NAME_KEYS):
                        continue
                    names.append({"text": t, "bbox": block["bbox"]})

            # 2. 找带透明通道的竖长图（模型本体）
            for im in page.get_images(full=True):
                xref, smask = im[0], im[1]
                if not smask:
                    continue
                try:
                    info = doc.extract_image(xref)
                except Exception:
                    continue
                w, h = info["width"], info["height"]
                if w < 300 or h < 400 or h / max(w, 1) < 0.85:
                    continue  # 全身图：允许接近方形（部分重甲/蹲姿模型），但排除宽幅横图
                bbox = page.get_image_bbox(im)
                if (bbox[2] - bbox[0]) < 90 or (bbox[3] - bbox[1]) < 120:
                    continue

                # 3. 归属：同名行可能并列在同一条 y 上（选人页左右两栏），
                #    所以先按「图块上方的垂直贴近度」，再按「水平左对齐距离」排序。
                best, best_key = None, None
                for n in names:
                    nb = n["bbox"]
                    dx = abs(nb[0] - bbox[0])
                    if dx > 260:
                        continue
                    d = bbox[1] - nb[3]
                    if not (-30 <= d < 120):
                        continue
                    key = (round(d / 10), dx)
                    if best_key is None or key < best_key:
                        best, best_key = n["text"], key
                if not best:
                    continue

                mpix = pymupdf.Pixmap(doc, smask)
                if mpix.n != 1:
                    mpix = pymupdf.Pixmap(pymupdf.csGRAY, mpix)
                opaque_ratio = sum(mpix.samples) / (255.0 * len(mpix.samples))
                if opaque_ratio > 0.985:
                    report.append({"name": best, "page": pno + 1, "xref": xref,
                                   "skip": f"mask 几乎全不透明 (opaque={opaque_ratio:.3f})，需改用页面裁切"})
                    continue

                img = composite(doc, xref, smask)
                abox = img.getbbox()
                if abox:
                    pad = 10
                    img = img.crop((max(0, abox[0] - pad), max(0, abox[1] - pad),
                                    min(img.width, abox[2] + pad), min(img.height, abox[3] + pad)))
                fn = f"{slugify(best)}.png"
                if os.path.exists(os.path.join(out_dir, fn)):
                    fn = f"{slugify(best)}-p{pno+1}-x{xref}.png"  # 重名不覆盖
                img.save(os.path.join(out_dir, fn))
                report.append({
                    "name": best,
                    "suggest_id": slugify(best),
                    "page": pno + 1,
                    "size": f"{img.width}x{img.height}",
                    "file": f"raw/fullbody/{fn}",
                })

    with open(os.path.join(team_dir, "raw", "fullbody-report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

    print(f"{slug}: 抽出 {len(report)} 张全身图 -> {os.path.relpath(out_dir, ROOT)}")
    for r in report:
        if r.get("skip"):
            print(f"  p{r['page']:02d} {r['name']:<34} 跳过：{r['skip']}")
        else:
            print(f"  p{r['page']:02d} {r['name']:<34} {r['size']:<12} -> {r['file']}")
    print("下一步：把英文名映射到 operative id，写进 assets-map.json 的 fullbody 段。")


if __name__ == "__main__":
    main()
