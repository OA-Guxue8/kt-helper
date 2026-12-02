# -*- coding: utf-8 -*-
"""一条命令把「一份汉化版小队 PDF」变成可以开工的数据骨架。

用法：
    python tools/scaffold_team.py "<PDF 路径>" [--slug slug] [--name-en "English Name"] [--force]

它做的事（全部机械抽取，不做规则解释）：
    1. 建 data/teams/<slug>/ 目录，写 source.json（只需中文 PDF）
    2. 抽正文 → raw/zh-text.md（保留 <G>校注 / <P>版本更新 / <R>官方FAQ 颜色语义）
    3. 抽内嵌图 → raw/zhimg/pNN_xXX_WxH.ext
    4. 写 raw/page-map.json：每页的正文 + 图片清单 + 页面分类，供填表时对照
    5. 从封面解析编成名单/原型，生成 team.json 骨架（数值留空等着填）
    6. 生成 assets-map.json 草稿（卡图先按出现顺序对上特工，可手工改）
    7. 写 TODO.md —— 明确列出「还差什么、去哪看、怎么填」

后续：
    python tools/check_ready.py <slug>      # 自检，逐条修到 PASS
    python tools/prepare_assets.py <slug>   # 立绘/原卡转成页面素材
    python tools/build.py <slug>            # 出单文件 HTML

设计原则：本脚本只搬运、不判断。规则语义一律由填表者按 docs/01-数据规范.md 写入。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys

import pymupdf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 汉化版 PDF 的颜色语义（封面通常写明：绿色=校注，紫色=更新，红色=官方FAQ）
def color_tag(color: int) -> str:
    r, g, b = (color >> 16) & 255, (color >> 8) & 255, color & 255
    if r > 170 and g < 110 and b < 110:
        return "R"                      # 官方 FAQ / 勘误
    if g > 100 and r < 110 and b < 120:
        return "G"                      # 校者补充说明
    if b > 130 and (r > 90 or g > 90) and g < 110:
        return "P"                      # 版本更新
    if r > 200 and 60 < g < 150 and b < 90:
        return "A"                      # 强调色（标题/关键字）
    if r < 90 and g < 90 and b < 90:
        return "K"                      # 正文
    if r > 230 and g > 230 and b > 230:
        return "W"                      # 白字
    return "?"


# 页面分类：只看页首标题行。
# 早期版本扫全文关键词，结果卡片页里出现"参见阵营和通用装备"就被判成装备页，
# 所以这里改成"标题行必须命中"。各家汉化版标题用词略有差异，命中不了会自动落到
# unknown/operative_card，让人从 raw/page-map.json 里人工确认。
SECTION_HINTS = [
    ("faction_rules", ("阵营规则", "族规", "FACTION RULE")),
    ("equipment", ("阵营装备", "专属装备", "FACTION EQUIPMENT")),
    ("ploys_strategic", ("战略计谋", "STRATEGY PLOY")),
    ("ploys_firefight", ("交战计谋", "FIREFIGHT PLOY")),
    ("record", ("记录表", "对战局数", "计分表")),
]


def page_heading(text: str) -> str:
    """取页首第一行当作标题。只认第一行，避免正文里顺嘴提到的词造成误判。"""
    for l in text.split("\n"):
        t = l.strip()
        if t:
            return t
    return ""


def heading_matches(head: str, keywords) -> bool:
    """标题命中规则：必须是"标题式"命中，不是"正文里出现过"。

    - 以关键词开头  → 是真标题（如 "阵营规则" / "战略计谋"）
    - 关键词出现在一个很短的首行里 → 也算（如 "XV26隐形战斗服比赛记录表"）
    - 长句子（正文段落）里出现关键词 → 不算
    """
    if not head:
        return False
    for w in keywords:
        if head.startswith(w):
            return True
        if w in head and len(head) <= 24:
            return True
    return False


def looks_like_cover(text: str) -> bool:
    return "版本" in text and ("校对" in text or "译" in text) and "特工" in text


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return re.sub(r"-{2,}", "-", s)


def page_blocks(page: pymupdf.Page) -> list[dict]:
    """按块抽文字，每个 span 带颜色标签，供人工/AI 判断哪句是校注、哪句是 FAQ。"""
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
    return blocks


def blocks_to_text(blocks: list[dict]) -> str:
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


def plain_text(blocks: list[dict]) -> str:
    """去掉颜色标记的纯文本，用于关键词判断。"""
    return "\n".join("".join(t for _, t in b["parts"]) for b in blocks)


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
            fn = f"p{pno + 1:02d}_x{xref}_{info['width']}x{info['height']}.{info['ext']}"
            path = os.path.join(outdir, fn)
            if not os.path.exists(path):
                with open(path, "wb") as f:
                    f.write(info["image"])
            try:
                bbox = page.get_image_bbox(im)
                bbox = [round(v, 1) for v in bbox]
            except Exception:
                bbox = None
            images.append({
                "page": pno + 1,
                "xref": xref,
                "file": "raw/zhimg/" + fn,
                "width": info["width"],
                "height": info["height"],
                "bytes": len(info["image"]),
                "bbox": bbox,
            })
    return images


def parse_cover(lines: list[str]) -> dict:
    """从封面抓：中文名/英文名/副标题/版本/编成/原型。

    汉化版封面格式各家略有差异（例如曼德拉的领袖行写作「1 名曼德拉·暗夜恶魔」，
    没有「特工」二字），所以这里只做"能抓就抓"，抓不到的留给 TODO.md 人工确认。
    """
    info = {
        "name_zh": "", "name_en": "", "subtitle_zh": "",
        "version": "", "version_updated": "",
        "leaders": None, "leader_name": "",
        "troopers": None, "trooper_names": [],
        "archetypes": [], "unique_note": False,
    }
    clean = [l.strip() for l in lines if l.strip()]

    # 中文名 / 英文名 / 副标题：通常是最前面几行
    if clean:
        info["name_zh"] = clean[0]
    for l in clean[:6]:
        if re.fullmatch(r"[A-Z][A-Z0-9 '’\-]{2,}", l):
            info["name_en"] = l
            break
    for l in clean[:6]:
        if l in (info["name_zh"], info["name_en"]):
            continue
        if re.search(r"[\u4e00-\u9fff]", l) and not re.match(r"^版本|^校对", l):
            info["subtitle_zh"] = l
            break

    for l in clean:
        m = re.match(r"^版本[:：]\s*[vV]?([\d.]+)", l)
        if m:
            info["version"] = "v" + m.group(1).rstrip(".")
            d = re.search(r"(2\d\.\d{1,2}\.\d{1,2})", l)
            if d:
                info["version_updated"] = d.group(1)
            break

    # 编成：形如
    #   1 名曼德拉·暗夜恶魔
    #   8 名曼德拉·特工，从以下列表进行选择:
    #   <选项若干行>
    # 「从以下列表」可能写作 选择/进行选择；领袖行可能没有「特工」后缀。
    roster_re = re.compile(r"^(\d+)\s*名\s*(.+?)\s*(?:特工)?\s*(?:[，,]?\s*从以下列表中?(?:进行)?选择)?\s*[：:]?\s*$")
    trooper_line_idx = None
    for i, l in enumerate(clean):
        m = roster_re.match(l)
        if not m:
            continue
        n, label = int(m.group(1)), m.group(2).strip("· 　")
        is_choice_list = ("从以下列表" in l) or ("选择" in l and l.rstrip().endswith((":", "：", "择")))
        if info["leaders"] is None and not is_choice_list:
            info["leaders"] = n
            info["leader_name"] = label
            continue
        if is_choice_list:
            info["troopers"] = n
            trooper_line_idx = i
            break

    # 领袖行如果本身就带「从以下列表」，说明这队没有单列领袖 —— 退回第一条当领袖
    if info["leaders"] is None and info["troopers"] is not None:
        info["leaders"] = 1

    # 选项名：短、无标点，遇到长句/终止词就停。
    # 各家排版差异很大（有的用「•」、有的用「o」缩进、有的带「（注释1）」），
    # 所以这里只求"尽量抓到"，抓全与否不影响后续 —— 特工名最终以卡图为准。
    STOP = re.compile(r"^(您的|你的|除|每一名|原型|下方|特工$)")
    BULLET = re.compile(r"^[•·▪◦\-o]\s*")
    if trooper_line_idx is not None:
        for raw in clean[trooper_line_idx + 1:]:
            nxt = BULLET.sub("", raw).strip()
            if not nxt:
                continue
            if STOP.match(nxt):
                break
            # 带完整句子标点 / 括号注释 / 过长 → 认为名单区结束
            if re.search(r"[，。；;]", nxt) or re.match(r"^[（(]", nxt) or len(nxt) > 16:
                break
            info["trooper_names"].append(nxt)

    for i, l in enumerate(clean):
        if re.fullmatch(r"原型", l):
            for nxt in clean[i + 1:i + 5]:
                if re.match(r"^(安全保护|安全防护|搜索与摧毁|侦察|侦查|渗透)", nxt):
                    info["archetypes"].append(nxt)
                else:
                    break
            break

    info["unique_note"] = any("只能被纳入您的杀戮小队一次" in l or "只能包含上述每种特工一次" in l for l in clean)
    return info


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(
            "用法: python tools/scaffold_team.py \"<汉化版小队 PDF>\" [--slug slug] [--name-en \"English Name\"] [--force]"
        )
    pdf_arg = args[0]
    if not os.path.exists(pdf_arg):
        raise SystemExit(f"找不到 PDF：{pdf_arg}")
    pdf_path = os.path.abspath(pdf_arg)

    force = "--force" in sys.argv
    slug_arg = None
    name_en_arg = None
    for i, a in enumerate(sys.argv):
        if a == "--slug" and i + 1 < len(sys.argv):
            slug_arg = sys.argv[i + 1]
        if a == "--name-en" and i + 1 < len(sys.argv):
            name_en_arg = sys.argv[i + 1]

    doc = pymupdf.open(pdf_path)
    pages_text = []
    pages_plain = []
    for page in doc:
        b = page_blocks(page)
        pages_text.append(blocks_to_text(b))
        pages_plain.append(plain_text(b))
    images = extract_images(doc, os.path.join(ROOT, "data", "teams", "_tmp_imgs"), 8000)
    page_count = doc.page_count
    doc.close()

    cover = parse_cover(pages_plain[0].split("\n"))
    name_en = name_en_arg or cover["name_en"]
    slug = slug_arg or slugify(name_en) or slugify(os.path.splitext(os.path.basename(pdf_path))[0])
    if not slug:
        raise SystemExit(
            "无法从文件名/英文队名推断 slug。请显式指定：--slug plague-marines --name-en \"Plague Marines\""
        )

    team_dir = os.path.join(ROOT, "data", "teams", slug)
    if os.path.exists(os.path.join(team_dir, "team.json")) and not force:
        raise SystemExit(
            f"{slug} 已存在（data/teams/{slug}/team.json）。确认要重建骨架请加 --force（不会删你已填的 raw/）"
        )
    os.makedirs(os.path.join(team_dir, "raw"), exist_ok=True)

    # 图片先抽到临时目录，再按 team 目录归位（slug 要等封面解析完才知道）
    raw_img_dir = os.path.join(team_dir, "raw", "zhimg")
    os.makedirs(raw_img_dir, exist_ok=True)
    tmp_img_dir = os.path.join(ROOT, "data", "teams", "_tmp_imgs")
    if os.path.isdir(tmp_img_dir):
        for fn in os.listdir(tmp_img_dir):
            src = os.path.join(tmp_img_dir, fn)
            dst = os.path.join(raw_img_dir, fn)
            if not os.path.exists(dst):
                os.replace(src, dst)
        try:
            os.rmdir(tmp_img_dir)
        except OSError:
            pass

    # ── source.json ────────────────────────────────────────────────────
    source = {
        "slug": slug,
        "name_zh": cover["name_zh"],
        "name_en": name_en,
        "zh_pdf": pdf_path,
        "en_pdf": "",
        "zh_version": cover["version"],
        "zh_updated": cover["version_updated"],
        "en_version": "",
        "glossary_stem": slug,
        "note": "由 tools/scaffold_team.py 生成。zh_pdf 为绝对路径；如需跨机复现，请把 PDF 放进 config 指定的目录并在下面改成文件名。",
        "_sha256": sha256(pdf_path),
        "_page_count": page_count,
    }
    with open(os.path.join(team_dir, "source.json"), "w", encoding="utf-8") as f:
        json.dump(source, f, ensure_ascii=False, indent=2)

    # ── raw/zh-text.md ────────────────────────────────────────────────
    md = [f"# {cover['name_zh'] or slug} 汉化版正文", "",
          "颜色标记：`<G>`=校注　`<P>`=版本更新　`<R>`=官方FAQ/勘误", ""]
    for i, t in enumerate(pages_text):
        md.append(f"\n## zh:p{i + 1}\n")
        md.append(t or "（本页没有可复制文字；内容在卡图里，需要看图）")
    with open(os.path.join(team_dir, "raw", "zh-text.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))

    # ── raw/page-map.json：每页有什么，填表时的对照表 ────────────────
    by_page: dict[int, list[dict]] = {}
    for im in images:
        by_page.setdefault(im["page"], []).append(im)

    page_map = []
    card_pages = []
    section_pages: dict[str, list[int]] = {}
    for i in range(page_count):
        pno = i + 1
        txt = pages_plain[i]
        head = page_heading(txt)
        imgs = by_page.get(pno, [])

        if pno == 1 and looks_like_cover(txt):
            kind = "cover"
        else:
            kind = ""
            up = head.upper()
            for key, words in SECTION_HINTS:
                if any(w.upper() in up for w in words):
                    kind = key
                    break

        # 卡页特征（两条任一命中）：
        #   a) 有"宽而扁"的卡头图（宽 ≥1000、宽高比 ≥2）
        #   b) 正文里出现"攻击/命中/伤害"数字表——说明这家 PDF 的卡是可复制文字版
        wide = [im for im in imgs if im["width"] >= 600 and im["width"] / max(im["height"], 1) >= 2.2]
        stat_rows = len(re.findall(r"\b\d+\s+\d\+\s+\d+/\d+", txt or ""))
        if not kind and (wide or stat_rows >= 2):
            kind = "operative_card"
        elif not kind and not txt.strip() and imgs:
            kind = "diagram"        # 无文字只有图：多半是示意图/标识页
        elif not kind:
            kind = "unknown"

        if kind == "operative_card":
            card_pages.append(pno)
        if kind not in ("cover", "operative_card", "diagram", "unknown"):
            section_pages.setdefault(kind, []).append(pno)

        entry = {
            "page": pno,
            "kind": kind,
            "heading": head.replace("\n", " / "),
            "chars": len(txt.strip()),
            "images": [{"file": im["file"], "width": im["width"], "height": im["height"]} for im in imgs],
        }
        if kind == "operative_card":
            entry["note"] = "卡图里含 名称/APL/移动/豁免/耐伤/武器表，必须看图填；本页文字通常是能力与武器规则图例。"
        page_map.append(entry)

    with open(os.path.join(team_dir, "raw", "page-map.json"), "w", encoding="utf-8") as f:
        json.dump({
            "slug": slug,
            "page_count": page_count,
            "pages": page_map,
            "card_pages": card_pages,
            "section_pages": section_pages,
        }, f, ensure_ascii=False, indent=1)

    # ── team.json 骨架 ────────────────────────────────────────────────
    def blank_op(op_id, name_zh, role):
        return {
            "id": op_id,
            "name_zh": name_zh or ("待填" + op_id),
            "name_en": "",
            "role": role,
            "unique": role != "trooper" or True,
            "base_mm": 32,
            "stats": {"apl": 0, "move": "0\"", "save": "0+", "wounds": 0},
            "weapons": [],
            "abilities": [],
            "keywords": [],
            "source": {"kind": "rule", "ref": "zh:p1"},
        }

    ops = [blank_op("leader", cover["leader_name"], "leader")]
    for i, nm in enumerate(cover["trooper_names"], start=1):
        ops.append(blank_op(f"trooper-{i}", nm, "trooper"))
    if not cover["trooper_names"]:
        for i in range(cover["troopers"] or 5):
            ops.append(blank_op(f"trooper-{i + 1}", "", "trooper"))

    team = {
        "schema_version": "0.1",
        "meta": {
            "slug": slug,
            "name_zh": cover["name_zh"] or slug,
            "name_en": name_en or "",
            "subtitle_zh": cover["subtitle_zh"],
            "faction_group": "",
            "prototype": cover["archetypes"] or [],
            "base_keywords": [],
            "version_zh": {"label": cover["version"] or "?", "updated": cover["version_updated"] or ""},
            "version_en": {"label": "", "updated": ""},
            "notes": "由 scaffold_team.py 生成的骨架，数值与规则需按 PDF 填完。",
            "rule_review": {"status": "pending_current_gw", "checked_at": "", "note": "填完后再更新此处。"},
        },
        "selection": {
            "composition": {
                "leaders": cover["leaders"] or 1,
                "troopers": cover["troopers"] or 5,
                "note": "",
            },
            "option_groups": [],
            "restrictions": [],
        },
        "operatives": ops,
        "faction_rules": [],
        "tactics": [],
        "ploys": {"strategic": [], "firefight": []},
        "equipment": {"faction": [], "common": []},
        "errata": [],
        "sources": {
            "zh": {"file": os.path.basename(pdf_path), "version": cover["version"] or "", "pdf_pages": page_count,
                    "sha256": source["_sha256"]},
            "en": {"file": "", "version": "", "pdf_pages": 0, "checked_at": "",
                    "status": "local_gw_snapshot_read", "live_current_verified": False},
            "core_rules": {"file": "", "version": ""},
            "extracted_at": "",
            "extractor": "tools/scaffold_team.py",
        },
    }
    with open(os.path.join(team_dir, "team.json"), "w", encoding="utf-8") as f:
        json.dump(team, f, ensure_ascii=False, indent=1)

    # ── assets-map.json 草稿 ──────────────────────────────────────────
    # 只有中文 PDF 时，唯一的图就是卡头（含立绘+数据）。先按卡页顺序对上特工，
    # 顺序可能和实际卡页不一致，填表时要打开图核对并改正。
    card_like = [im for im in images if im["page"] in card_pages and im["width"] >= 900]
    art_map, card_map = {}, {}
    for idx, op in enumerate(ops):
        picks = [im for im in card_like if im["page"] == (card_pages[idx] if idx < len(card_pages) else -1)]
        if picks:
            picks.sort(key=lambda x: -x["width"] * x["height"])
            art_map[op["id"]] = picks[0]["file"]
            card_map[op["id"]] = picks[0]["file"]
    assets_map = {
        "_comment": "卡图草稿映射：art 与 card 先都指向同一张卡头图；有英文版 PDF 时可另抽高清立绘覆盖 art，"
                    "并用 tools/extract_fullbody.py 补 fullbody。顺序可能与实际卡页不一致，务必打开图核对。",
        "art": art_map,
        "card": card_map,
        "fullbody": {},
        "diagrams": {},
        "emblem": {},
    }
    with open(os.path.join(team_dir, "assets-map.json"), "w", encoding="utf-8") as f:
        json.dump(assets_map, f, ensure_ascii=False, indent=2)

    # ── TODO.md ───────────────────────────────────────────────────────
    sec = {k: v[0] for k, v in section_pages.items()}
    todo = [
        f"# {cover['name_zh'] or slug} · 填表清单",
        "",
        f"骨架已生成。slug = `{slug}`，共 {page_count} 页，识别到 {len(card_pages)} 个特工卡页。",
        "",
        "## 材料在哪",
        "",
        "- `raw/zh-text.md` —— 全文（`<G>`校注 / `<P>`版本更新 / `<R>`官方FAQ）",
        "- `raw/page-map.json` —— 每页分类 + 图片清单（**先看这个**）",
        "- `raw/zhimg/` —— 抽出的图。**特工卡的数值/武器表在卡图里，必须看图**",
        "",
        "## 页面识别结果",
        "",
    ]
    for p in page_map:
        todo.append(f"- p{p['page']}: {p['kind']}" + ("（卡页，需看图）" if p["kind"] == "operative_card" else ""))
    todo += [
        "",
        "## 要填什么（按顺序）",
        "",
        "1. **每个特工卡的数值**：打开对应卡图，读出 名称 / APL / 移动 / 豁免 / 耐伤 / 底座 mm / 武器表，",
        "   填进 `team.json` 的 `operatives[]`。武器规则那列用 `glossary/weapon-rules.json` 里的 id 挂 `glossary_id`。",
        "2. **特工 id 改成英文名派生**：现在是 `leader` / `trooper-1..N`，按卡图里的英文名改成",
        "   `pm-champion` 这种形式，然后**同步改 `assets-map.json` 的 key**。",
        "3. **阵营规则 / 装备 / 计谋**：",
    ]
    for key, label in (("faction_rules", "阵营规则"), ("equipment", "阵营装备"),
                       ("ploys_strategic", "战略计谋"), ("ploys_firefight", "交战计谋")):
        if key in section_pages:
            todo.append(f"   - {label} → p{'、p'.join(map(str, section_pages[key]))}")
        else:
            todo.append(f"   - {label} → **没识别到页面，请在 raw/page-map.json 里自己找**")
    todo += [
        "4. **队伍专属关键词**：卡页下方的图例块（如 `毒素` `剧毒` 这类）建 `glossary/faction-<slug>.json`，",
        "   正文里就能自动出浮层。通用武器规则已在 `glossary/weapon-rules.json`，不要重复建。",
        "5. **校注/更新/FAQ**：正文里 `<G>` `<P>` `<R>` 的句子抄进 `errata[]`，",
        "   `kind` 分别用 `translator_note` / `update` / `official_faq`。",
        "6. **数值只从卡图读**。读不清就在 TODO 里记一笔，不要猜。",
        "",
        "## 自检",
        "",
        "```",
        f"python tools/check_ready.py {slug}",
        "```",
        "",
        "按输出逐条修，直到 PASS。然后：",
        "",
        "```",
        f"python tools/prepare_assets.py {slug}",
        f"python tools/build.py {slug}",
        "```",
        "",
        "## 红线（不看会出错）",
        "",
        "- 只写这份 PDF 里有的内容；没有的不许补、不许用总规糊上去。",
        "- 中文原文照抄，不做二次翻译或\"人话改写\"。",
        "- 数值不许猜。",
        "- 每条规则都要带 `source.ref`（如 `zh:p7`）。",
    ]
    with open(os.path.join(team_dir, "TODO.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(todo) + "\n")

    print(f"slug            : {slug}")
    print(f"目录            : data/teams/{slug}/")
    print(f"PDF             : {os.path.basename(pdf_path)}（{page_count} 页）")
    print(f"中文名/英文名   : {cover['name_zh'] or '?'} / {name_en or '?'}")
    print(f"版本            : {cover['version'] or '未识别'}")
    print(f"编成            : {cover['leaders']} 领袖 + {cover['troopers']} 队员")
    print(f"队员候选名      : {'、'.join(cover['trooper_names']) or '未识别'}（自动识别，可能不全；特工名最终以卡图为准）")
    print(f"原型            : {', '.join(cover['archetypes']) or '未识别'}")
    print(f"抽到图片        : {len(images)} 张 → raw/zhimg/")
    print(f"识别到卡页      : {card_pages or '无（请手工看 page-map.json）'}")
    print(f"页面分类        : " + (", ".join(f"{k}=p{'/'.join(map(str, v))}" for k, v in section_pages.items()) or "未识别，见 raw/page-map.json"))
    print()
    print("下一步：")
    print(f"  1. 打开 data/teams/{slug}/TODO.md 按清单填 team.json")
    print(f"  2. python tools/check_ready.py {slug}")
    print(f"  3. python tools/prepare_assets.py {slug} && python tools/build.py {slug}")


if __name__ == "__main__":
    main()
