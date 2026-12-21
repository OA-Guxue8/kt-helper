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
# v1 已迁移到 v2（unique -> max）；/1 保留兼容，v2 专项校验见 test_builder_v2_contract。
BUILDER_SCHEMAS = {"kt-zh-builder/1", "kt-zh-builder/2"}


def _registered_slugs():
    """config/site-teams.json 登记的发布范围；未登记的试做队伍不强制 builder。"""
    path = os.path.join(ROOT, "config", "site-teams.json")
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return set()
    return {str(t["slug"]) for t in data.get("teams", []) if t.get("slug")}


REGISTERED_SLUGS = _registered_slugs()

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def _schema(slug):
    path = os.path.join(TEAMS, slug, "team.json")
    try:
        return json.load(open(path, encoding="utf-8")).get("schema") or ""
    except (OSError, ValueError):
        return ""


def team_slugs():
    """按六板块数据契约检查的队伍：跳过 _ 演示目录与 kt-zh-team-fallback/1 按页兜底数据。"""
    return [s for s in sorted(os.listdir(TEAMS))
            if not s.startswith("_") and os.path.isdir(os.path.join(TEAMS, s))
            and _schema(s) == "kt-zh-team/1"]


def test_team_json_structure():
    for slug in team_slugs():
        path = os.path.join(TEAMS, slug, "team.json")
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
    for slug in team_slugs():
        path = os.path.join(TEAMS, slug, "builder.json")
        if not os.path.isfile(path):
            if slug in REGISTERED_SLUGS:
                failures.append(f"{slug}: 缺少 builder.json")
            continue
        b = json.load(open(path, encoding="utf-8"))
        check(b.get("schema") in BUILDER_SCHEMAS, f"{slug}: builder schema 错误（{b.get('schema')}）")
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


def _rules_heading_texts(team: dict) -> set:
    """阵营规则里所有 h2/h3 标题原文（faction_choices 选项必须逐字相等）。"""
    return {b.get("text", "") for b in team["sections"]["rules"].get("blocks", [])
            if isinstance(b, dict) and b.get("k") in ("h2", "h3") and b.get("text")}


def _rules_full_text(team: dict) -> str:
    """阵营规则全部文字（含标题），用于回溯 rule_ref / operative_choices 选项。"""
    return "".join(b.get("text", "") for b in team["sections"]["rules"].get("blocks", [])
                   if isinstance(b, dict) and b.get("text"))


def _operative_ability_names(team: dict) -> set:
    """本队特工能力名（用 tools/operative_abilities 的同一套识别规则）。"""
    tools_dir = os.path.join(ROOT, "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    from operative_abilities import ability_heading, split_ability_blocks
    names = set()
    for op in team["sections"]["operatives"].get("items", []):
        for block in split_ability_blocks(op.get("blocks", [])):
            heading = ability_heading(block)
            if heading:
                names.add(heading[0])
    return names


def test_builder_v2_contract():
    """builder v2：max 正整数、faction_choices / operative_choices 可回溯 team.json。"""
    for slug in team_slugs():
        path = os.path.join(TEAMS, slug, "builder.json")
        if not os.path.isfile(path):
            continue
        b = json.load(open(path, encoding="utf-8"))
        if b.get("schema") != "kt-zh-builder/2":
            continue
        team = json.load(open(os.path.join(TEAMS, slug, "team.json"), encoding="utf-8"))
        headings = _rules_heading_texts(team)
        rules_text = _rules_full_text(team)
        op_names = {o["name"] for o in team["sections"]["operatives"].get("items", [])}
        ability_names = _operative_ability_names(team)

        # max：v2 必填正整数；1 = 唯一（unique 字段已删除）
        for op in b.get("operatives", []):
            name = op.get("name")
            check("unique" not in op, f"{slug}: v2 特工 {name} 仍带 unique（应改用 max）")
            mx = op.get("max")
            check(isinstance(mx, int) and not isinstance(mx, bool) and mx >= 1,
                  f"{slug}: 特工 {name} 的 max 必须是正整数（当前 {mx!r}）")
            if "option_distinct" in op:
                check(isinstance(op["option_distinct"], bool),
                      f"{slug}: 特工 {name} 的 option_distinct 必须是 bool")
            for g in op.get("groups", []):
                if "exclusive" in g:
                    check(isinstance(g["exclusive"], bool),
                          f"{slug}: 特工 {name} 分组 {g.get('label')} 的 exclusive 必须是 bool")

        # faction_choices：options 逐字等于阵营规则 h2/h3 标题；rule_ref 可回溯
        factions = b.get("faction_choices")
        if factions is not None:
            check(isinstance(factions, list) and bool(factions),
                  f"{slug}: faction_choices 必须是非空数组")
            for choice in factions if isinstance(factions, list) else []:
                cid = choice.get("id")
                check(bool(cid) and bool(choice.get("label")),
                      f"{slug}: faction_choices 项缺 id/label")
                options = choice.get("options")
                check(isinstance(options, list) and bool(options),
                      f"{slug}: faction_choices[{cid}] 的 options 必须是非空数组")
                for opt in options if isinstance(options, list) else []:
                    check(isinstance(opt, str) and opt in headings,
                          f"{slug}: faction_choices[{cid}] 选项 {opt!r} 不是阵营规则 h2/h3 标题原文")
                ref = choice.get("rule_ref")
                check(isinstance(ref, str) and ref in rules_text,
                      f"{slug}: faction_choices[{cid}] 的 rule_ref {ref!r} 不在阵营规则标题/正文")
                show = choice.get("show_if_leader_ability")
                if show is not None:
                    check(isinstance(show, str) and show in ability_names,
                          f"{slug}: faction_choices[{cid}] 的 show_if_leader_ability {show!r} 不是本队特工能力名")

        # operative_choices：options/rule_ref 在阵营规则正文；exclude 是 options 子集
        choices = b.get("operative_choices")
        if choices is not None:
            check(isinstance(choices, list) and bool(choices),
                  f"{slug}: operative_choices 必须是非空数组")
            for choice in choices if isinstance(choices, list) else []:
                cid = choice.get("id")
                check(bool(cid) and bool(choice.get("label")),
                      f"{slug}: operative_choices 项缺 id/label")
                options = choice.get("options")
                check(isinstance(options, list) and bool(options),
                      f"{slug}: operative_choices[{cid}] 的 options 必须是非空数组")
                options = options if isinstance(options, list) else []
                for opt in options:
                    check(isinstance(opt, str) and opt in rules_text,
                          f"{slug}: operative_choices[{cid}] 选项 {opt!r} 不在阵营规则正文")
                check(isinstance(choice.get("required"), bool),
                      f"{slug}: operative_choices[{cid}] 的 required 必须是 bool")
                ref = choice.get("rule_ref")
                check(isinstance(ref, str) and ref in rules_text,
                      f"{slug}: operative_choices[{cid}] 的 rule_ref {ref!r} 不在阵营规则正文")
                exclude = choice.get("exclude")
                if exclude is not None:
                    check(isinstance(exclude, dict), f"{slug}: operative_choices[{cid}] 的 exclude 必须是对象")
                    for op_name, values in (exclude if isinstance(exclude, dict) else {}).items():
                        check(op_name in op_names,
                              f"{slug}: operative_choices[{cid}] exclude 的键 {op_name!r} 不是本队特工名")
                        check(isinstance(values, list),
                              f"{slug}: operative_choices[{cid}] exclude[{op_name!r}] 必须是数组")
                        for value in values if isinstance(values, list) else []:
                            check(value in options,
                                  f"{slug}: operative_choices[{cid}] exclude[{op_name!r}] 的值 {value!r} 不是 options 子集")
        # v2 增量契约：PDF 明示的全队必选/跨特工上限必须在 builder 中有对应声明。
        tools_dir = os.path.join(ROOT, "tools")
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        from builder_audit import audit_builder_rules  # noqa: E402
        for issue in audit_builder_rules(team, b):
            failures.append(f"{slug}: 编队契约审计：{issue}")


CORE_PATH = os.path.join(ROOT, "data", "core", "core-rules.json")
CORE_TERMS_PATH = os.path.join(ROOT, "data", "glossary", "core-terms.json")
CORE_GROUPS = {"规则", "规则/武器规则", "武器规则", "通用装备"}


def _load_json_checked(path, label):
    if not os.path.isfile(path):
        failures.append(f"缺少 {label}")
        return None
    try:
        return json.load(open(path, encoding="utf-8"))
    except ValueError as exc:
        failures.append(f"{label} 不是合法 JSON：{exc}")
        return None


def test_core_rules_data():
    """总规逐字数据：结构、页码、逐页审计必须干净（词条的来源与依据）。"""
    d = _load_json_checked(CORE_PATH, "data/core/core-rules.json")
    if d is None:
        return
    check(d.get("schema") == "kt-zh-core/1", "core-rules schema 错误")
    src = d.get("source") or {}
    for key in ("file", "version", "sha256", "pages"):
        check(bool(src.get(key)), f"core-rules source 缺 {key}")
    audit = d.get("audit") or {}
    check(not (audit.get("page_char_mismatch") or []),
          f"core-rules 逐页审计异常（{len(audit.get('page_char_mismatch') or [])} 页）")
    check(int(audit.get("text_chars") or 0) > 10000, "core-rules 正文字数过少，疑似抽取失败")
    sections = d.get("sections") or []
    check(len(sections) >= 100, f"core-rules 板块过少（{len(sections)}）")
    pages = int(src.get("pages") or 0)
    for sec in sections:
        check(bool(sec.get("title")), "core-rules 有板块缺标题")
        page = sec.get("page")
        check(isinstance(page, int) and 1 <= page <= pages, f"core-rules 板块「{sec.get('title')}」页码异常：{page}")
        blocks = sec.get("blocks") or []
        for b in blocks:
            check(b.get("k") in BLOCK_KINDS, f"core-rules 块类型未知：{b.get('k')}")
            if b.get("k") != "img":
                check(bool(b.get("text")), f"core-rules 文字块为空（{sec.get('title')}）")


def test_glossary_core():
    d = _load_json_checked(CORE_TERMS_PATH, "data/glossary/core-terms.json")
    if d is None:
        return
    check(d.get("schema") == "kt-zh-glossary/1", "core-terms schema 错误")
    src = d.get("source") or {}
    for key in ("file", "version", "sha256", "pages"):
        check(bool(src.get(key)), f"core-terms source 缺 {key}（应由 tools/build_core_terms.py 生成）")
    terms = d.get("terms") or []
    check(len(terms) >= 80, f"总规词条过少（{len(terms)}）")
    pages = int(src.get("pages") or 0)
    seen = set()
    seen_ids = set()
    for t in terms:
        key = (t.get("term"), t.get("group"))
        check(key not in seen, f"词条重复：{key}")
        seen.add(key)
        tid = t.get("id") or ""
        check(bool(re.fullmatch(r"core-\d{3}", tid)), f"词条 {t.get('term')} 的 id 不合法：{tid!r}")
        check(tid not in seen_ids, f"词条 id 重复：{tid}")
        seen_ids.add(tid)
        check(bool(t.get("full")), f"词条 {t.get('term')} 缺 full")
        check(t.get("group") in CORE_GROUPS, f"词条 {t.get('term')} 分组未知：{t.get('group')}")
        check(t.get("priority") in (0, 1), f"词条 {t.get('term')} priority 必须是 0/1")
        check(t.get("teams") == ["all"], f"词条 {t.get('term')} teams 必须是 [\"all\"]")
        check(isinstance(t.get("aliases"), list) and all(isinstance(a, str) and a for a in t["aliases"]),
              f"词条 {t.get('term')} aliases 必须是非空字符串数组")
        s = t.get("source") or {}
        page = s.get("page")
        check(bool(s.get("file")), f"词条 {t.get('term')} 缺来源文件")
        check(isinstance(page, int) and 1 <= page <= pages, f"词条 {t.get('term')} 页码异常：{page}")
    # 与 core-rules 来源必须一致
    core = _load_json_checked(CORE_PATH, "data/core/core-rules.json")
    if core:
        cs = core.get("source") or {}
        cm = core.get("meta") or {}
        check(src.get("version") == cm.get("version"),
              f"core-terms 版本 {src.get('version')} 与 core-rules {cm.get('version')} 不一致（未重跑 build_core_terms？）")
        check(src.get("sha256") == cs.get("sha256"), "core-terms 与 core-rules 的 PDF sha256 不一致")
        check(src.get("pages") == cs.get("pages"), "core-terms 与 core-rules 的页数不一致")


def test_team_themes_config():
    """官方卡册风主题：强调色是合法 HEX、徽记字非空；登记队伍可选覆盖，缺省不算错。"""
    path = os.path.join(ROOT, "config", "team-themes.json")
    if not os.path.isfile(path):
        return
    try:
        data = json.load(open(path, encoding="utf-8"))
    except ValueError as exc:
        failures.append(f"config/team-themes.json 不是合法 JSON：{exc}")
        return
    check(isinstance(data, dict), "config/team-themes.json 顶层必须是对象")
    for slug, theme in (data or {}).items():
        if slug.startswith("_"):
            continue
        check(isinstance(theme, dict), f"主题 {slug} 必须是对象")
        if not isinstance(theme, dict):
            continue
        accent = str(theme.get("accent") or "")
        check(bool(re.fullmatch(r"#[0-9a-fA-F]{6}", accent)),
              f"主题 {slug} 的 accent 不是 6 位 HEX：{accent!r}")
        glyph = str(theme.get("glyph") or "")
        check(0 < len(glyph) <= 2, f"主题 {slug} 的 glyph 应为 1-2 个字符：{glyph!r}")
    for slug in _registered_slugs():
        if slug in data:
            continue
        # 没写主题的登记队伍会走 default，允许；但提示式校验 config 里至少要有 default
    check(isinstance(data.get("default"), dict), "config/team-themes.json 缺少 default 主题")


def test_core_terms_reproducible():
    """core-terms.json 必须能由 tools/build_core_terms.py 从 core-rules.json 确定性重建（禁止手改词条）。"""
    if not (os.path.isfile(CORE_PATH) and os.path.isfile(CORE_TERMS_PATH)):
        return
    tools_dir = os.path.join(ROOT, "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import build_core_terms  # noqa: E402
    core = json.load(open(CORE_PATH, encoding="utf-8"))
    header, stats = build_core_terms.build(core)
    check(not stats.get("problems"), f"词条重建自检失败：{stats.get('problems')}")
    committed = json.load(open(CORE_TERMS_PATH, encoding="utf-8"))
    check(header == committed, "core-terms.json 与 build_core_terms.py 重建结果不一致（词条禁止手改，请重跑工具）")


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


def test_faq_not_left_in_record():
    """新版 PDF 文末 FAQ 必须拆进阵营规则（可渲染），不能只留在 record 表里。"""
    for slug in sorted(os.listdir(TEAMS)):
        if slug.startswith("_"):
            continue
        path = os.path.join(TEAMS, slug, "team.json")
        if not os.path.isfile(path):
            continue
        d = json.load(open(path, encoding="utf-8"))
        if d.get("schema") != "kt-zh-team/1":
            continue
        record = d["sections"].get("record") or {}
        in_record = [row.get("text", "") for table in record.get("tables", [])
                     for row in table.get("rows", []) if row.get("text", "") == "FAQ 与勘误汇总"]
        check(not in_record, f"{slug}: FAQ 与勘误汇总仍留在不可渲染的 record 表里")
        rules = d["sections"]["rules"].get("blocks", [])
        if any("FAQ 与勘误汇总" in (b.get("text") or "") for b in rules):
            check(any(b.get("k") == "h2" and b.get("text") == "FAQ 与勘误汇总" for b in rules),
                  f"{slug}: 阵营规则里有 FAQ 文字但缺少 h2 标题")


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
