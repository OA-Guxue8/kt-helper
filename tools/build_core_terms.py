#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从逐字总规数据 data/core/core-rules.json 生成悬浮词条 data/glossary/core-terms.json。

词条只用于队伍页正文里的关键词悬浮查询（总规逐字原文 + 页码来源），不做总结/改写。
数据来自提取器 tools/extract_core.py；总规更新时：先跑 extract_core.py，再跑本脚本。

词条范围（与历史版本保持一致，另有明确说明）：
  * 规则：通用行动 8、重要概念 21、地形与移动 3、地形类型（含 2026 新增「通电」）、
    各杀戮区里的具名规则（同名规则按首次出现合并，如「操作舱门」「戒备」跨杀戮区共名）。
  * 武器规则：主表 22 条（含「致命x+」；「重型」与地形类型合并为一条）。
  * 通用装备：15 条。

已知取舍（脚本里都有对应注释）：
  * 地形类型「遮挡」与重要概念「遮挡」同名：词条按名字唯一（build.py 用 dict 合并），
    保留概念版；地形类型版的原文见总规 p35，不另立词条。
  * 通用装备下的「V10.0 FAQ」之类 FAQ 标题不是装备词条，不收录。
  * priority=1 为通用词，页面上每个板块只标第一次出现（名单沿用历史配置）。

用法：
  python tools/build_core_terms.py
  python tools/build_core_terms.py --core 其他路径/core-rules.json --out 其他路径/core-terms.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE_PATH = os.path.join(ROOT, "data", "core", "core-rules.json")
OUT_PATH = os.path.join(ROOT, "data", "glossary", "core-terms.json")

SCHEMA = "kt-zh-glossary/1"
SOURCE_KIND = "人工汉化总规"
NOTE = ("逐字摘录自总规 PDF 的规则条目，仅用于关键词悬浮查询；不做总结/改写。"
        "priority=1 的通用词建议每节只标第一次出现。")

# priority=1：高频通用词，页面上每个板块只标第一次出现（沿用 v12.0 的历史配置）
PRIORITY_1 = {
    "底座", "控制范围", "掩护", "伤害", "骰子(D6、D3)", "距离", "装备", "关键词",
    "杀戮区地面", "标识", "遮挡", "特工", "命令", "计谋", "规则优先级", "拼骰",
    "指示物", "有效目标", "可见", "重型", "轻型",
}

# 杀戮区地图/地形件/推荐地图页：是地图资料，不是规则词条
KILLZONE_SKIP_EXACT = {"推荐地形（2026）：6 张任务地图", "任务地图"}
KILLZONE_SKIP_RE = re.compile(r"（[A-M、]+）$")
# 通用装备里混入的 FAQ/更新标题不是装备词条
GEAR_SKIP_RE = re.compile(r"(?:FAQ|勘误|更新)|^V?\d+(?:\.\d+)?$")

AP_RE = re.compile(r"\s*([12])\s*AP\s*$")
WEAPON_DEF_RE = re.compile(r"^([\u4e00-\u9fff]{1,8})(x\+?|x|\+)?\s*[：:]")


def load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def section_text(sec: dict) -> str:
    """一个板块的逐字正文：按 PDF 顺序拼接所有非图片块（含条目、FAQ、校注）。"""
    parts = [b.get("text", "") for b in sec.get("blocks", [])
             if b.get("k") != "img" and b.get("text")]
    return "\n".join(parts)


def ap_title(title: str) -> tuple[str, str | None]:
    """「转移 1AP」→（转移, 转移 1AP）；无 AP 后缀时别名返回 None。"""
    m = AP_RE.search(title)
    if not m:
        return title.strip(), None
    return title[: m.start()].strip(), title.strip()


def children_between(sections: list[dict], start_title: str, stops: set[str]) -> list[dict]:
    """取 start_title 板块之后、遇到 stops 之前的板块（书签顺序即 PDF 顺序）。"""
    titles = [s["title"] for s in sections]
    if start_title not in titles:
        raise SystemExit("core-rules.json 缺少板块：" + start_title)
    idx = titles.index(start_title)
    out = []
    for sec in sections[idx + 1:]:
        if sec["title"] in stops:
            break
        out.append(sec)
    return out


def make_entry(term: str, full: str, page, group: str, kind: str, aliases=None) -> dict:
    return {
        "term": term,
        "aliases": list(aliases or []),
        "full": full,
        "page": page,
        "group": group,
        "priority": 1 if term in PRIORITY_1 else 0,
        "kind": kind,
    }


def collect_rule_sections(sections: list[dict]) -> list[dict]:
    entries: list[dict] = []

    # 1) 通用行动（行动 → 重要概念 之间）
    for sec in children_between(sections, "行动", {"重要概念"}):
        term, alias = ap_title(sec["title"])
        entries.append(make_entry(term, section_text(sec), sec["page"], "规则", "action",
                                  [alias] if alias else []))

    # 2) 重要概念（重要概念 → 杀戮区 之间）
    for sec in children_between(sections, "重要概念", {"杀戮区"}):
        entries.append(make_entry(sec["title"], section_text(sec), sec["page"], "规则", "concept"))

    # 3) 地形与移动（地形与移动 → 地形类型 之间）
    for sec in children_between(sections, "地形与移动", {"地形类型"}):
        entries.append(make_entry(sec["title"], section_text(sec), sec["page"], "规则", "terrain-move"))

    # 4) 地形类型（地形类型 → 第一个杀戮区 之间）
    stop_prefix = "杀戮区："
    titles = [s["title"] for s in sections]
    start = titles.index("地形类型")
    terrain = []
    for sec in sections[start + 1:]:
        if sec["title"].startswith(stop_prefix):
            break
        terrain.append(sec)
    seen = set()
    for sec in terrain:
        if sec["title"] in seen:
            continue
        seen.add(sec["title"])
        entries.append(make_entry(sec["title"], section_text(sec), sec["page"], "规则", "terrain-type"))

    # 5) 杀戮区具名规则：每个「杀戮区：X」之后到下一个杀戮区/武器规则之前
    #    同名规则（如绞架暗渊与墓穴世界都有「操作舱门」「戒备」「舱门争斗」）按首次出现合并：
    #    正文按 PDF 顺序用空行连接，page 取首次出现页——与 v12.0 词条行为一致。
    merged: dict[str, dict] = {}
    order: list[str] = []
    for i, sec in enumerate(sections):
        if not sec["title"].startswith(stop_prefix):
            continue
        for nxt in sections[i + 1:]:
            title = nxt["title"]
            if title.startswith(stop_prefix) or title == "武器规则":
                break
            if title in KILLZONE_SKIP_EXACT or KILLZONE_SKIP_RE.search(title):
                continue
            term, alias = ap_title(title)
            text = section_text(nxt)
            if not text:
                continue
            if term in merged:
                merged[term]["full"] = merged[term]["full"] + "\n\n" + text
                if alias and alias not in merged[term]["aliases"]:
                    merged[term]["aliases"].append(alias)
            else:
                merged[term] = make_entry(term, text, nxt["page"], "规则", "killzone-rule",
                                          [alias] if alias else [])
                order.append(term)
    for term in order:
        entries.append(merged[term])

    # 6) 武器规则：主表里每条以「名字(x/x+)：」开头的正文块
    wsec = next((s for s in sections if s["title"] == "武器规则"), None)
    if wsec is None:
        raise SystemExit("core-rules.json 缺少板块：武器规则")
    weapons: list[dict] = []
    for b in wsec.get("blocks", []):
        if b.get("k") != "p":
            continue
        text = b.get("text", "")
        m = WEAPON_DEF_RE.match(text)
        if not m:
            continue
        term, suffix = m.group(1), m.group(2) or ""
        alias = term + suffix if suffix else None
        weapons.append(make_entry(term, text, b.get("page") or wsec["page"], "武器规则", "weapon-rule",
                                  [alias] if alias else []))

    # 7) 「重型」：地形类型 + 武器规则合并成一条（历史词条行为）
    heavy_terrain = next((e for e in entries if e["kind"] == "terrain-type" and e["term"] == "重型"), None)
    heavy_weapon = next((e for e in weapons if e["term"] == "重型"), None)
    if heavy_terrain and heavy_weapon:
        heavy_terrain["full"] = heavy_terrain["full"] + "\n\n" + heavy_weapon["full"]
        heavy_terrain["group"] = "规则/武器规则"
        heavy_terrain["priority"] = 1
        weapons = [w for w in weapons if w is not heavy_weapon]
    entries.extend(weapons)

    # 8) 通用装备：通用装备板块里的 h2 条目，正文到下一个 h2 为止
    gsec = next((s for s in sections if s["title"] == "通用装备"), None)
    if gsec is None:
        raise SystemExit("core-rules.json 缺少板块：通用装备")
    gear: list[dict] = []
    cur: dict | None = None
    skipped_gear: list[str] = []
    for b in gsec.get("blocks", []):
        if b.get("k") == "h2":
            if cur:
                gear.append(cur)
            title = (b.get("text") or "").strip()
            if GEAR_SKIP_RE.search(title):
                skipped_gear.append(title)
                cur = None
            else:
                cur = make_entry(title, "", b.get("page") or gsec["page"], "通用装备", "gear")
        elif cur is not None and b.get("k") != "img" and b.get("text"):
            cur["full"] = (cur["full"] + "\n" + b["text"]) if cur["full"] else b["text"]
    if cur:
        gear.append(cur)
    entries.extend(gear)

    # 同名去重：地形类型「遮挡」与概念「遮挡」重名，保留先出现的概念版
    final: list[dict] = []
    dupes: list[str] = []
    seen_terms: set[str] = set()
    for e in entries:
        if e["term"] in seen_terms:
            dupes.append(e["term"])
            continue
        seen_terms.add(e["term"])
        final.append(e)
    for idx, e in enumerate(final, 1):
        e["id"] = "core-%03d" % idx
    return final, {"dupes": dupes, "gear_skipped": skipped_gear}


def build(core: dict) -> tuple[list[dict], dict]:
    sections = core.get("sections") or []
    audit = core.get("audit") or {}
    src = core.get("source") or {}
    meta = core.get("meta") or {}
    entries, notes = collect_rule_sections(sections)

    problems: list[str] = []
    for e in entries:
        if not e["full"].strip():
            problems.append("空正文：" + e["term"])
        if not e["page"]:
            problems.append("缺页码：" + e["term"])
        # 武器规则的正文以「名字x：」开头；其他词条的名字在 PDF 标题里，不在正文块里
        if e["kind"] == "weapon-rule" and e["term"] not in e["full"]:
            problems.append("武器规则名不在正文中：" + e["term"])
    names = [e["term"] for e in entries]
    for name, n in Counter(names).items():
        if n > 1:
            problems.append("词条重名：" + name)

    source = {
        "kind": SOURCE_KIND,
        "file": src.get("file"),
        "version": meta.get("version"),
        "sha256": src.get("sha256"),
        "pages": src.get("pages"),
    }
    header = {
        "schema": SCHEMA,
        "source": source,
        "note": NOTE,
        "terms": [
            {
                "term": e["term"],
                "aliases": e["aliases"],
                "full": e["full"],
                "source": {"file": src.get("file"), "page": e["page"]},
                "group": e["group"],
                "priority": e["priority"],
                "teams": ["all"],
                "id": e["id"],
            }
            for e in entries
        ],
    }
    stats = {
        "version": meta.get("version"),
        "pages": src.get("pages"),
        "sha256": src.get("sha256"),
        "terms": len(entries),
        "groups": dict(Counter(e["group"] for e in entries)),
        "priority1": sum(1 for e in entries if e["priority"] == 1),
        "audit_bad_pages": len(audit.get("page_char_mismatch") or []),
        "dupes_skipped": notes["dupes"],
        "gear_skipped": notes["gear_skipped"],
        "problems": problems,
    }
    return header, stats


def main() -> None:
    ap = argparse.ArgumentParser(description="总规逐字数据 → 悬浮词条 core-terms.json")
    ap.add_argument("--core", default=CORE_PATH, help="输入 core-rules.json（默认 data/core/core-rules.json）")
    ap.add_argument("--out", default=OUT_PATH, help="输出 core-terms.json（默认 data/glossary/core-terms.json）")
    args = ap.parse_args()

    if not os.path.isfile(args.core):
        raise SystemExit("找不到 core-rules.json：" + args.core + "\n请先运行 python tools/extract_core.py")
    core = load_json(args.core)
    header, stats = build(core)
    if stats["audit_bad_pages"]:
        raise SystemExit("逐字审计异常页 %d，拒绝生成词条（先修抽取器）" % stats["audit_bad_pages"])
    if stats["problems"]:
        for p in stats["problems"]:
            print("  !!", p)
        raise SystemExit("词条自检失败，拒绝写入")

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(header, f, ensure_ascii=False, indent=1)
        f.write("\n")

    print("总规版本:", stats["version"], "| 页数:", stats["pages"], "| sha256:", str(stats["sha256"])[:12])
    print("词条:", stats["terms"], "| 分组:", stats["groups"], "| priority=1:", stats["priority1"])
    if stats["dupes_skipped"]:
        print("提醒: 同名保留先出现者，跳过:", stats["dupes_skipped"])
    if stats["gear_skipped"]:
        print("提醒: 通用装备里跳过的 FAQ/更新标题:", stats["gear_skipped"])
    print("OK", args.out)


if __name__ == "__main__":
    main()
