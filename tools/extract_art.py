# -*- coding: utf-8 -*-
"""从官方英文队伍 PDF 的「KILL TEAM SELECTION」页抽取特工全身模型图（只取美术，不取任何规则文字）。

英文 PDF 只用来提供**美术素材**；页面规则文字仍然 100% 来自人工汉化中文 PDF。

用法：
    python tools/extract_art.py                # 处理 config/site-teams.json 里登记的队伍
    python tools/extract_art.py --team 瘟疫战士

映射表：config/art-map.json（当前特工名 -> 英文版全身图文件名 slug），
由 v1 assets-map 整理而来；新增队伍时补这张表即可。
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
ART_MAP = os.path.join(ROOT, "config", "art-map.json")
TEAMS_DIR = os.path.join(ROOT, "data", "teams")

NAME_RE = re.compile(r"^[A-Z][A-Z0-9 '’&.\-]{4,}$")
NAME_KEYS = {"PRIME", "SERGEANT", "WARRIOR", "GUNNER", "SNIPER", "CAPTAIN", "MARINE", "GRENADIER",
             "TREMORSCYTHE", "VENOMSPITTER", "FELLTALON", "WRECKER", "ACOLYTE", "LEADER", "CHIEF",
             "BOMBARDIER", "CHAMPION", "FIGHTER", "BEARER", "PLAGUECASTER", "HEAVY", "MEDIC",
             "COMMS", "VETERAN", "TROOPER", "SPECIALIST", "DEMOLITIONIST", "MARKSMAN",
             "MASTIFF", "CHIRURGANT", "CASTIGATOR", "LEASHMASTER", "MALOCATOR", "REVELATUM",
             "SUBDUCTOR", "VIGILANT", "SIGNIFIER", "PLAGUE", "CHOSEN", "ANOINTED", "BUTCHER",
             "SHRIVETALON", "BALEFIRE", "ASPIRING", "INTERCESSOR", "ELIMINATOR", "ASSAULT",
             "RAVENER", "OMNICIDE", "ASSASSIN", "MORTAL", "SORCERER"}


def load_config() -> dict:
    with open(CONFIG, encoding="utf-8-sig") as f:
        return json.load(f)


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def composite(doc, xref: int, smask: int) -> Image.Image:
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


BANNED_NAME_WORDS = {"OPERATIVES", "ARCHETYPES", "KILL", "TEAM", "SELECTION", "SQUAD", "SECURITY",
                     "SEEK", "DESTROY", "FORTIFY", "INFILTRATE", "RECON", "SECURE", "STRIKE"}


def _name_groups(page) -> list[dict]:
    """收集选人页上的特工名字（全大写、12pt+），把跨行的名字合并成一组。"""
    lines = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block["lines"]:
            t = "".join(s["text"] for s in line["spans"]).strip()
            size = max((s["size"] for s in line["spans"]), default=0)
            if not (12 <= size <= 24) or not NAME_RE.match(t):
                continue
            if len(t) > 30 or "." in t or "," in t or "?" in t or len(t.split()) > 4:
                continue
            if t.split() and set(t.replace("-", " ").split()) <= BANNED_NAME_WORDS:
                continue
            if not (set(t.replace("-", " ").split()) - BANNED_NAME_WORDS):
                continue
            x0, y0, x1, y1 = line["bbox"]
            if x1 - x0 < 20 or y1 - y0 > 40:
                continue
            lines.append({"text": t, "bbox": [x0, y0, x1, y1]})
    lines.sort(key=lambda n: (round(n["bbox"][1] / 4), n["bbox"][0]))
    groups: list[dict] = []
    for n in lines:
        placed = False
        for g in groups:
            gb = g["bbox"]
            ov = min(gb[2], n["bbox"][2]) - max(gb[0], n["bbox"][0])
            wmin = min(gb[2] - gb[0], n["bbox"][2] - n["bbox"][0])
            vgap = n["bbox"][1] - gb[3]
            if ov > 0.6 * wmin and -3 <= vgap <= 8:
                g["text"] += " " + n["text"]
                g["bbox"] = [min(gb[0], n["bbox"][0]), min(gb[1], n["bbox"][1]),
                             max(gb[2], n["bbox"][2]), max(gb[3], n["bbox"][3])]
                placed = True
                break
        if not placed:
            groups.append({"text": n["text"], "bbox": list(n["bbox"])})
    return groups


def _match_image(groups: list[dict], ibox: list[float]) -> dict | None:
    best, best_score = None, None
    for g in groups:
        gb = g["bbox"]
        ov = min(gb[2], ibox[2]) - max(gb[0], ibox[0])
        wmin = min(gb[2] - gb[0], ibox[2] - ibox[0])
        if ov < 0.25 * max(wmin, 1):
            continue
        above_gap = ibox[1] - gb[3]      # 名字在图上方的间距
        below_gap = gb[1] - ibox[3]      # 名字在图下方的间距
        if above_gap >= -4:
            category = 0 if above_gap <= 90 else 2
            dy = max(above_gap, 0)
        elif below_gap >= -4:
            category = 3
            dy = max(below_gap, 0)
        else:
            category = 4
            dy = 0
        if dy > 160:
            continue
        dx = abs((gb[0] + gb[2]) / 2 - (ibox[0] + ibox[2]) / 2)
        score = (category, round(dy / 10), dx)
        if best_score is None or score < best_score:
            best, best_score = g, score
    return best


def _page_cost(g: dict, ibox: list[float]) -> float:
    gb = g["bbox"]
    ov = min(gb[2], ibox[2]) - max(gb[0], ibox[0])
    wmin = min(gb[2] - gb[0], ibox[2] - ibox[0])
    dx = abs((gb[0] + gb[2]) / 2 - (ibox[0] + ibox[2]) / 2)
    if ov < 0 and dx > 150:
        return 1e9
    if ov < 0.2 * max(wmin, 1) and dx > 220:
        return 1e9
    gap = max(gb[1] - ibox[3], ibox[1] - gb[3], 0)
    if gap > 160 or dx > 260:
        return 1e9
    penalty = 0.0 if gb[3] <= ibox[1] + 6 else (12.0 if gb[1] >= ibox[3] - 6 else 50.0)
    return gap + dx * 0.35 + penalty


def _assign_page(groups: list[dict], imgs: list[dict]) -> list[tuple[dict, dict]]:
    """一张选人页内，把名字与模型图做最优配对（避免“上一排名字配到下一排图”）。"""
    import itertools
    n, m = len(groups), len(imgs)
    if n == 0 or m == 0:
        return []
    cost = [[_page_cost(g, im["box"]) for im in imgs] for g in groups]
    pairs: list[tuple[dict, dict]] = []
    if n == m and n <= 8:
        best_perm, best_cost = None, None
        for perm in itertools.permutations(range(m)):
            c = 0.0
            for i, j in enumerate(perm):
                c += cost[i][j]
                if c > 1e8:
                    break
            if best_cost is None or c < best_cost:
                best_perm, best_cost = perm, c
        if best_perm is not None and best_cost < 1e8:
            for i, j in enumerate(best_perm):
                pairs.append((groups[i], imgs[j]))
            return pairs
    used = set()
    for i, g in enumerate(groups):
        order = sorted(range(m), key=lambda j: cost[i][j])
        for j in order:
            if j in used or cost[i][j] > 1e8:
                continue
            used.add(j)
            pairs.append((g, imgs[j]))
            break
    return pairs


def extract_fullbody(pdf_path: str) -> dict[str, dict]:
    """返回 {英文名 slug: {image, page, name}}"""
    found: dict[str, dict] = {}
    with pymupdf.open(pdf_path) as doc:
        for pno in range(doc.page_count):
            page = doc[pno]
            if "KILL TEAM SELECTION" not in page.get_text().upper():
                continue
            groups = _name_groups(page)
            imgs: list[dict] = []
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
                    continue
                box = page.get_image_bbox(im)
                ibox = list(box)
                if (ibox[2] - ibox[0]) < 70 or (ibox[3] - ibox[1]) < 90:
                    continue
                mpix = pymupdf.Pixmap(doc, smask)
                if mpix.n != 1:
                    mpix = pymupdf.Pixmap(pymupdf.csGRAY, mpix)
                opaque = sum(mpix.samples) / (255.0 * len(mpix.samples))
                if opaque > 0.985:
                    continue
                imgs.append({"xref": xref, "smask": smask, "box": ibox})
            for g, im in _assign_page(groups, imgs):
                if g["bbox"][3] - g["bbox"][1] > 40:
                    continue
                img = composite(doc, im["xref"], im["smask"])
                abox = img.getbbox()
                if abox:
                    pad = 10
                    img = img.crop((max(0, abox[0] - pad), max(0, abox[1] - pad),
                                    min(img.width, abox[2] + pad), min(img.height, abox[3] + pad)))
                key = slugify(g["text"])
                if key not in found:
                    found[key] = {"image": img, "page": pno + 1, "name": g["text"]}
    return found


def _tokens(name: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", name.lower()) if t]


def match_target(target: str, found: dict[str, dict]) -> tuple[str, dict] | tuple[None, None]:
    """把 config/art-map.json 里的英文文件 slug 对到抽取出来的名字；容忍 fullbody- 前缀与行内多词。"""
    tt = _tokens(target.replace("fullbody-", ""))
    tt = [t for t in tt if t not in ("fullbody", "raw", "png")]
    best, best_score = None, -1.0
    for key, info in found.items():
        kt = _tokens(key)
        if not kt:
            continue
        inter = len(set(tt) & set(kt))
        if inter == 0:
            continue
        # 目标词全部命中 或 名字词全部命中，得分最高
        if set(tt) <= set(kt) or set(kt) <= set(tt):
            score = inter / max(len(set(tt) | set(kt)), 1) + 1.0
        else:
            score = inter / max(len(set(tt) | set(kt)), 1)
        if score > best_score:
            best, best_score = (key, info), score
    return best if best else (None, None)


def main() -> None:
    cfg = load_config()
    en_dir = cfg.get("en_team_dir")
    if not en_dir or not os.path.isdir(en_dir):
        raise SystemExit("config/paths.local.json 缺 en_team_dir（官方英文 PDF 目录）")
    with open(ART_MAP, encoding="utf-8-sig") as f:
        art_map = json.load(f)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    slugs = list(art_map.keys())
    if args:
        slugs = [s for s in slugs if any(a in s for a in args)]
    for slug in slugs:
        entry = art_map[slug]
        pdf_path = os.path.join(en_dir, entry["en_pdf"])
        if not os.path.exists(pdf_path):
            print(f"!! {slug}: 找不到英文 PDF {entry['en_pdf']}，跳过")
            continue
        team_json = os.path.join(TEAMS_DIR, slug, "team.json")
        assets = os.path.join(TEAMS_DIR, slug, "assets")
        with open(team_json, encoding="utf-8") as f:
            team = json.load(f)
        found = extract_fullbody(pdf_path)
        import re as _re
        def norm(s):
            return _re.sub(r"[\s·•]", "", s or "")
        by_name = {norm(op["name"]): op for op in team["sections"]["operatives"]["items"]}
        missing = []
        for current_name, target in entry["operatives"].items():
            op = by_name.get(norm(current_name))
            if op is None:
                missing.append(current_name + "（数据里没这个名字）")
                continue
            _, img_info = match_target(target, found)
            if img_info is None:
                missing.append(current_name + "（英文版没抽到）")
                continue
            idx = team["sections"]["operatives"]["items"].index(op) + 1
            os.makedirs(assets, exist_ok=True)
            fn = f"art-{idx:02d}.png"
            img_info["image"].save(os.path.join(assets, fn))
            op["art"] = {"file": fn, "page": img_info["page"],
                         "w": img_info["image"].width, "h": img_info["image"].height}
            # 官方英文选人页上的特工名（仅作显示副标题；规则文字仍全部来自中文 PDF）
            en_name = str(img_info.get("name") or "").strip()
            if en_name:
                op["name_en"] = en_name
        # 同名英文校正：同队里两名特工拿到相同英文名，说明选人页配对串了。
        # 只保留「英文名的词全部落在 art-map 目标 slug 里」的那一个，其余丢掉（宁缺勿错）。
        import re as _re2
        from collections import Counter as _Counter
        ops_list = team["sections"]["operatives"]["items"]
        en_cnt = _Counter(op.get("name_en") for op in ops_list if op.get("name_en"))
        for op in ops_list:
            en = op.get("name_en")
            if not en or en_cnt[en] <= 1:
                continue
            target = (entry.get("operatives") or {}).get(op.get("name") or "") or ""
            tt = {t for t in _re2.split(r"[^a-z0-9]+", target.lower()) if t and t not in ("fullbody", "raw", "png")}
            nt = {t for t in _re2.split(r"[^a-z0-9]+", en.lower()) if t}
            if not (nt and nt <= tt):
                op.pop("name_en", None)

        with open(team_json, "w", encoding="utf-8") as f:
            json.dump(team, f, ensure_ascii=False, separators=(",", ":"))
        got = sum(1 for op in team["sections"]["operatives"]["items"] if op.get("art"))
        print(f"{slug}: 全身图 {got}/{len(team['sections']['operatives']['items'])} 张" +
              (f"；缺失：{missing}" if missing else ""))


if __name__ == "__main__":
    main()
