# -*- coding: utf-8 -*-
"""把 raw/ 里的抽取产物整理成页面可用的 assets/，并记录来源与哈希。

用法：
    python tools/prepare_assets.py raveners

输入：data/teams/<slug>/assets-map.json + raw/
输出：data/teams/<slug>/assets/（已被 .gitignore 忽略，可随时重建）
      assets/manifest.json  每个文件的来源（页码/来源文件）与 sha256

注意：assets 不入库。任何人拿到原始 PDF 都能用本脚本重建同样素材。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys

import pymupdf
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "paths.local.json")


def load_config() -> dict:
    with open(CONFIG, encoding="utf-8-sig") as f:
        return json.load(f)


def resolve(cfg: dict, name: str) -> str:
    for key in ("zh_team_dir", "en_team_dir"):
        base = cfg.get(key)
        if base and os.path.exists(os.path.join(base, name)):
            return os.path.join(base, name)
    raise SystemExit(f"找不到 {name}")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("用法: python tools/prepare_assets.py <slug>")
    slug = sys.argv[1]
    team_dir = os.path.join(ROOT, "data", "teams", slug)
    raw_dir = os.path.join(team_dir, "raw")
    out_dir = os.path.join(team_dir, "assets")
    os.makedirs(out_dir, exist_ok=True)

    with open(os.path.join(team_dir, "source.json"), encoding="utf-8") as f:
        source = json.load(f)
    with open(os.path.join(team_dir, "assets-map.json"), encoding="utf-8") as f:
        amap = json.load(f)

    manifest: dict[str, dict] = {}

    def copy(src_rel: str, dest_name: str, kind: str, extra: dict | None = None) -> None:
        src = os.path.join(team_dir, src_rel)
        if not os.path.exists(src):
            print(f"  !! 缺少 {src_rel}")
            return
        dest = os.path.join(out_dir, dest_name)
        shutil.copyfile(src, dest)
        entry = {"kind": kind, "source": src_rel, "bytes": os.path.getsize(dest), "sha256": sha256(dest)}
        if extra:
            entry.update(extra)
        manifest[dest_name] = entry

    for oper_id, rel in amap.get("art", {}).items():
        copy(rel, f"art-{oper_id}{os.path.splitext(rel)[1]}", "art", {"operative": oper_id,
             "note": "官方英文 PDF 卡头立绘（原生分辨率，约 500×150）"})
    for oper_id, rel in amap.get("fullbody", {}).items():
        src = os.path.join(team_dir, rel)
        if not os.path.exists(src):
            print(f"  !! 缺少 {rel}")
            continue
        im = Image.open(src).convert("RGBA")
        bbox = im.getbbox()  # 按 alpha 裁掉透明边
        if bbox:
            pad = 10
            im = im.crop((max(0, bbox[0] - pad), max(0, bbox[1] - pad),
                          min(im.width, bbox[2] + pad), min(im.height, bbox[3] + pad)))
        if im.height > 1000:
            w = round(im.width * 1000 / im.height)
            im = im.resize((w, 1000), Image.LANCZOS)
        dest = os.path.join(out_dir, f"fullbody-{oper_id}.webp")
        im.save(dest, "WEBP", quality=82, method=6)
        manifest[f"fullbody-{oper_id}.webp"] = {
            "kind": "fullbody", "operative": oper_id, "source": rel,
            "bytes": os.path.getsize(dest), "sha256": sha256(dest),
            "width": im.width, "height": im.height,
            "note": "官方选人页全身模型图（裁边 + WebP 压缩）",
        }
    for oper_id, rel in amap.get("card", {}).items():
        copy(rel, f"card-{oper_id}{os.path.splitext(rel)[1]}", "official_card", {"operative": oper_id,
             "note": "汉化版内嵌的官方中文卡头，用于『官方原卡』对照"})
    for name, rel in amap.get("diagrams", {}).items():
        copy(rel, f"diagram-{name}{os.path.splitext(rel)[1]}", "diagram", {"note": name})

    emblem = amap.get("emblem")
    if emblem:
        try:
            cfg = load_config()
            en_path = resolve(cfg, source["en_pdf"])
            with pymupdf.open(en_path) as doc:
                page = doc[emblem["page"] - 1]
                pix = page.get_pixmap(clip=pymupdf.Rect(*emblem["clip"]), dpi=emblem.get("dpi", 300), alpha=True)
                dest = os.path.join(out_dir, "emblem.png")
                pix.save(dest)
                manifest["emblem.png"] = {"kind": "emblem", "source": f"en:p{emblem['page']} clip",
                                          "bytes": os.path.getsize(dest), "sha256": sha256(dest),
                                          "width": pix.width, "height": pix.height}
        except (SystemExit, KeyError, FileNotFoundError, OSError) as exc:
            # 只有中文 PDF 时没有英文封面可裁徽记——不是致命错误，页面会自动用占位徽记。
            print(f"  · 跳过徽记裁切（{exc}）；页面会用内置占位徽记。")

    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    total = sum(v["bytes"] for v in manifest.values())
    print(f"{slug}: {len(manifest)} 个素材，合计 {total / 1024:.0f} KB -> {os.path.relpath(out_dir, ROOT)}")
    for name, meta in manifest.items():
        print(f"  {name:<34} {meta['bytes'] / 1024:7.1f} KB  {meta.get('width', '')}x{meta.get('height', '')}")


if __name__ == "__main__":
    main()
