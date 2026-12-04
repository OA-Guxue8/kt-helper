# -*- coding: utf-8 -*-
"""数据契约测试：team.json / builder.json / glossary 的结构不变量。

跑法：python tools/tests/test_data.py（依赖 data/teams/*/ 的现有数据）
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEAMS = os.path.join(ROOT, "data", "teams")

REQUIRED_SECTIONS = ["rules", "equipment", "strategic", "firefight", "operatives", "record"]
BLOCK_KINDS = {"h2", "h3", "p", "li", "note", "faq", "update", "warn", "ref", "img"}

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def test_team_json_structure():
    for slug in sorted(os.listdir(TEAMS)):
        if slug.startswith("_"):
            continue
        path = os.path.join(TEAMS, slug, "team.json")
        if not os.path.isfile(path):
            continue
        d = json.load(open(path, encoding="utf-8"))
        check(d.get("schema") == "kt-zh-team/1", f"{slug}: schema 不是 kt-zh-team/1")
        for key in ("meta", "source", "overview", "sections", "audit"):
            check(key in d, f"{slug}: 缺少顶层 {key}")
        secs = d.get("sections", {})
        for key in REQUIRED_SECTIONS:
            check(key in secs, f"{slug}: 缺少 sections.{key}")
        # 特工卡
        ops = secs.get("operatives", {}).get("items", [])
        check(len(ops) >= 3, f"{slug}: 特工卡过少（{len(ops)}）")
        for op in ops:
            check(op.get("name"), f"{slug}: 特工缺 name")
            check(op.get("card"), f"{slug}: 特工 {op.get('name')} 缺卡图")
            if op.get("art"):
                check(isinstance(op["art"], dict) and op["art"].get("file"),
                      f"{slug}: {op.get('name')} art 结构错误")
        # 记录表数据仍保留（做编队来源）
        check(secs.get("record", {}).get("tables"), f"{slug}: record.tables 为空")
        # 词条
        gl = d.get("glossary") or []
        check(len(gl) >= 3, f"{slug}: 本队词条过少（{len(gl)}）")
        for g in gl:
            check(g.get("term") and g.get("full"), f"{slug}: 词条缺 term/full")
            check(g.get("source", {}).get("page"), f"{slug}: 词条 {g.get('term')} 缺页码")


def test_builder_json_structure():
    for slug in sorted(os.listdir(TEAMS)):
        if slug.startswith("_") or not os.path.isdir(os.path.join(TEAMS, slug)):
            continue
        path = os.path.join(TEAMS, slug, "builder.json")
        if not os.path.isfile(path):
            failures.append(f"{slug}: 缺少 builder.json")
            continue
        b = json.load(open(path, encoding="utf-8"))
        check(b.get("schema") == "kt-zh-builder/1", f"{slug}: builder schema 错误")
        comp = b.get("composition", {})
        check(1 <= comp.get("leaders", 0) <= 2, f"{slug}: composition.leaders 异常")
        check(3 <= comp.get("troopers", 0) <= 12, f"{slug}: composition.troopers 异常")
        ops = b.get("operatives", [])
        check(len(ops) >= 3, f"{slug}: builder operatives 过少")
        leaders = [o for o in ops if o.get("role") == "leader"]
        check(len(leaders) >= 1, f"{slug}: builder 无领袖")
        # 特工名必须与 team.json 一致
        team = json.load(open(os.path.join(TEAMS, slug, "team.json"), encoding="utf-8"))
        names = {o["name"] for o in team["sections"]["operatives"]["items"]}
        for o in ops:
            check(o["name"] in names, f"{slug}: builder 特工 {o['name']} 不在 team.json")
            for g in o.get("groups", []):
                check(g.get("mode") in ("pick_one", "fixed"), f"{slug}: {o['name']} group mode 无效")
                check(g.get("choices"), f"{slug}: {o['name']} group 无 choices")


def test_glossary_core():
    path = os.path.join(ROOT, "data", "glossary", "core-terms.json")
    if not os.path.isfile(path):
        failures.append("缺少 data/glossary/core-terms.json")
        return
    d = json.load(open(path, encoding="utf-8"))
    check(d.get("schema") == "kt-zh-glossary/1", "core-terms schema 错误")
    terms = d.get("terms", [])
    check(len(terms) >= 60, f"总规词条过少（{len(terms)}）")
    seen = set()
    for t in terms:
        key = (t.get("term"), t.get("group"))
        check(key not in seen, f"词条重复：{key}")
        seen.add(key)
        check(t.get("full"), f"词条 {t.get('term')} 缺 full")
        check(t.get("source", {}).get("page"), f"词条 {t.get('term')} 缺页码")


def test_weapon_text_chinese_coverage():
    """Every source profile has the complete Chinese card labels for this operative."""
    from pathlib import Path
    import re
    for path in Path(TEAMS).glob('*/gw-weapons.json'):
        if path.parent.name.startswith('_'):
            continue
        def load(filename):
            return json.loads((path.parent / filename).read_text(encoding='utf-8'))
        names = load('weapon-names-zh.json')
        rules = load('weapon-rules-zh.json')
        for op, data in load(path.name)['operatives'].items():
            for row in data['rows']:
                label = names.get(op, {}).get(row['name'], '')
                rule = rules.get(row['rules'], '')
                location = f"{path.parent.name}/{op}/{row['name']}"
                check(re.search(r'[一-龥]', label), f"{location} 缺中文武器名")
                check(rule and (re.search(r'[一-龥]', rule) or rule.strip() in ('-', '—', '–')), f"{location} 缺中文武器规则")


def test_index_consistency():
    idx_path = os.path.join(TEAMS, "index.json")
    idx = json.load(open(idx_path, encoding="utf-8"))
    idx_slugs = {r["slug"] for r in idx}
    disk = {s for s in os.listdir(TEAMS) if not s.startswith("_")
            and os.path.isfile(os.path.join(TEAMS, s, "team.json"))}
    disk = {s for s in disk
            if json.load(open(os.path.join(TEAMS, s, "team.json"), encoding="utf-8")).get("schema") == "kt-zh-team/1"}
    check(idx_slugs == disk, f"index 与磁盘不一致：index={idx_slugs} disk={disk}")


def test_runs_normalized():
    """runs 必须已合并：相邻同 class 区间不允许出现。"""
    for slug in sorted(os.listdir(TEAMS)):
        if slug.startswith("_"):
            continue
        path = os.path.join(TEAMS, slug, "team.json")
        if not os.path.isfile(path):
            continue
        d = json.load(open(path, encoding="utf-8"))
        def walk(blocks):
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                runs = b.get("runs") or []
                for a, c in zip(runs, runs[1:]):
                    if a[2] == c[2] and a[1] >= c[0]:
                        failures.append(f"{slug}: runs 未合并 {a} {c}")
        walk(d.get("overview", {}).get("cover", []))
        walk(d.get("overview", {}).get("roster", {}).get("blocks", []))
        for item in d.get("sections", {}).get("operatives", {}).get("items", []):
            walk(item.get("blocks", []))


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"  ✓ {name}")
            except Exception as e:
                failures.append(f"{name} 异常：{e}")
                print(f"  ✗ {name}: {e}")
    if failures:
        print(f"\n✗ {len(failures)} 个问题：")
        for f in failures[:20]:
            print("  -", f)
        sys.exit(1)
    print("\n✓ 数据契约测试全部通过")
