# -*- coding: utf-8 -*-
"""填表自检：team.json 到底够不够出成品。

用法：
    python tools/check_ready.py <slug> [--no-art]

和 tools/validate.py 的区别：
    schema 只保证"格式合法"，一个数值全填 0 的 team.json 也能过。
    本脚本检查的是"内容够不够出页面"，并且每条错误都带怎么修。

退出码：0 = 可以出图，1 = 还有必填项没填。
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PLACEHOLDER_IDS = re.compile(r"^(leader|trooper-\d+)$")
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

errors: list[str] = []
warns: list[str] = []


def err(msg: str, fix: str = "") -> None:
    errors.append(msg + (f"\n      → 怎么修：{fix}" if fix else ""))


def warn(msg: str) -> None:
    warns.append(msg)


def load(path: str):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def load_glossary() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for path in glob.glob(os.path.join(ROOT, "glossary", "*.json")):
        if os.path.basename(path).lower().startswith("readme"):
            continue
        try:
            for t in load(path).get("terms", []):
                if t.get("id"):
                    out[t["id"]] = t
        except Exception as exc:
            err(f"词典解析失败 {os.path.basename(path)}: {exc}", "修好 JSON 语法")
    return out


def check_source_ref(obj: dict, where: str) -> None:
    src = obj.get("source")
    if not isinstance(src, dict) or not src.get("ref"):
        err(f"{where} 缺 source.ref", '加 {"kind":"rule","ref":"zh:p7"} 指明出处页')
    elif not re.match(r"^(zh|en):p\d+", str(src.get("ref"))):
        warn(f"{where} 的 source.ref 不是页码形式：{src.get('ref')}")


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit("用法: python tools/check_ready.py <slug> [--no-art]")
    slug = args[0]
    no_art = "--no-art" in sys.argv

    team_dir = os.path.join(ROOT, "data", "teams", slug)
    team_path = os.path.join(team_dir, "team.json")
    if not os.path.exists(team_path):
        raise SystemExit(f"没有 {team_path}；先跑 python tools/scaffold_team.py <pdf>")

    try:
        team = load(team_path)
    except Exception as exc:
        raise SystemExit(f"team.json 解析失败：{exc}")

    # 1. schema
    try:
        import jsonschema
        schema = load(os.path.join(ROOT, "schema", "team.schema.json"))
        jsonschema.Draft202012Validator(schema).validate(team)
    except ImportError:
        warn("未安装 jsonschema，跳过 schema 校验（pip install jsonschema）")
    except Exception as exc:
        err(f"schema 校验失败：{exc.message if hasattr(exc, 'message') else exc}", "对照 schema/team.schema.json 改字段名/类型")

    glossary = load_glossary()

    # 2. meta
    meta = team.get("meta") or {}
    if meta.get("slug") != slug:
        err(f"meta.slug={meta.get('slug')!r} 与目录名 {slug!r} 不一致", "改成同一个 slug")
    for field, label in (("name_zh", "中文队名"), ("name_en", "英文队名")):
        if not (meta.get(field) or "").strip():
            err(f"meta.{field} 空着（{label}）", "从 PDF 封面抄")
    if not meta.get("prototype"):
        err("meta.prototype 空着（小队原型）", '从封面"原型"抄，如 ["安全保护","搜索与摧毁"]')
    ver = (meta.get("version_zh") or {}).get("label") or ""
    if ver in ("", "?"):
        err("meta.version_zh.label 没填（汉化版版本号）", "封面上的 v11.5 这类")
    if not meta.get("base_keywords"):
        warn("meta.base_keywords 空着（卡页脚关键词，如 瘟疫战士/混沌）")

    # 3. 编成
    sel = team.get("selection") or {}
    comp = sel.get("composition") or {}
    leaders = comp.get("leaders") or 0
    troopers = comp.get("troopers") or 0
    if leaders + troopers <= 0:
        err("selection.composition 没填人数", "从封面「1 名 X 特工 + 5 名特工」抄")

    # 4. 特工
    ops = team.get("operatives") or []
    if not ops:
        err("operatives 是空的", "每个特工一条记录；数值看卡图")
    # 注意：operatives 是"可选特工图鉴"，通常多于编成人数
    # （例：1 领袖三选一 + 5 队员从六种里挑 → 图鉴 9 条，编成 6 人）。
    # 所以只拦"图鉴比编成还少"这种明显漏填，不要求两者相等。
    if leaders + troopers and len(ops) < leaders + troopers:
        err(f"特工图鉴只有 {len(ops)} 条，少于编成 {leaders}+{troopers}={leaders + troopers} 人",
            "把 PDF 里全部可选特工都列进 operatives（含各领袖人选）")

    ids = set()
    for op in ops:
        oid = op.get("id") or "?"
        where = f"特工 {oid}"
        if not SLUG_RE.match(oid or ""):
            err(f"{where}: id 不合规（只能小写字母/数字/短横线）", "改成英文名派生，如 pm-champion")
        if PLACEHOLDER_IDS.match(oid):
            err(f"{where}: id 还是占位的 leader/trooper-N", "按卡图里的英文名改成 pm-champion 这种，并同步改 assets-map.json 的 key")
        if oid in ids:
            err(f"{where}: id 重复", "每个特工 id 唯一")
        ids.add(oid)

        if not (op.get("name_en") or "").strip():
            err(f"{where}: name_en 空着", "看卡图的英文名")

        st = op.get("stats") or {}
        if not st.get("apl"):
            err(f"{where}: stats.apl=0", "看卡图 APL")
        if not st.get("wounds"):
            err(f"{where}: stats.wounds=0", "看卡图 WOUNDS")
        if str(st.get("move", "")).startswith("0"):
            err(f"{where}: stats.move 没填", '看卡图 MOVE，如 5"')
        if str(st.get("save", "")).startswith("0"):
            err(f"{where}: stats.save 没填", "看卡图 SAVE，如 3+")
        if not (op.get("keywords") or []):
            err(f"{where}: keywords 空着", "抄卡页脚关键词行")

        weapons = op.get("weapons") or []
        if not weapons:
            err(f"{where}: 没有武器", "按卡图的武器表抄，每把武器一个 entry")
        for w in weapons:
            wid = w.get("id") or "?"
            if not SLUG_RE.match(wid or ""):
                err(f"{where} 武器 {wid}: id 不合规", "ASCII 小写短横线")
            if not w.get("name_zh"):
                err(f"{where} 武器 {wid}: 缺 name_zh", "抄卡图武器名")
            if w.get("kind") not in ("ranged", "melee"):
                err(f"{where} 武器 {wid}: kind 必须是 ranged 或 melee", "远程填 ranged，近战填 melee")
            profiles = w.get("profiles") or []
            if not profiles:
                err(f"{where} 武器 {wid}: 没有 profiles", "至少一条（标准/过载这种模式各一条）")
            for pi, p in enumerate(profiles):
                tag = f"{where} 武器 {wid} profile{pi + 1}"
                if not isinstance(p.get("atk"), int) or p.get("atk") <= 0:
                    err(f"{tag}: atk 非法", "看卡图的 ATK 数字")
                if not re.match(r"^\d\+$", str(p.get("hit", ""))):
                    err(f"{tag}: hit 要写成 3+ 这种", "看卡图 HIT")
                if not re.match(r"^\d+/\d+$", str(p.get("dmg", ""))):
                    err(f"{tag}: dmg 要写成 3/4 这种（普通/关键）", "看卡图 DMG")
                # 远程武器的射程在 KT3 里由「Range x」武器规则表达；
                # 有些远程武器（爆矢枪等）本来就没有 Range 规则，属正常，不能报错。
                if w.get("kind") == "ranged" and not p.get("range"):
                    has_range_rule = any(
                        "Range" in str(link.get("text", "")) or "范围" in str(link.get("term", ""))
                        for link in (p.get("rules") or [])
                    )
                    if not has_range_rule:
                        warn(f"{tag}: 远程武器没有 range 字段（卡面若本来就没有 Range 规则，可忽略）")
                for link in p.get("rules") or []:
                    gid = link.get("glossary_id")
                    term = link.get("term") or link.get("text") or "?"
                    if not link.get("text"):
                        err(f"{tag}: 规则「{term}」缺 text（卡面原文必须照抄）", "把卡图那格文字抄进 text")
                    if gid and gid not in glossary:
                        err(f"{tag}: glossary_id {gid} 在词典里不存在", "改用 glossary/ 里已有的 id，或新建词条")
                    if not gid:
                        warn(f"{tag}: 规则「{term}」没有 glossary_id（页面不会有浮层）")

        # 特工自身出处
        check_source_ref(op, where)

    # 5. 阵营规则 / 计谋 / 装备
    if not (team.get("faction_rules") or []):
        err("faction_rules 是空的", "把「阵营规则」那页的内容抄进来（如 阿斯塔特 / 毒素）")
    for r in team.get("faction_rules") or []:
        if not r.get("text"):
            err(f"阵营规则 {r.get('name_zh') or r.get('id')}: text 空着", "照抄原文")
        check_source_ref(r, f"阵营规则 {r.get('name_zh') or r.get('id')}")

    ploys = team.get("ploys") or {}
    for key, label in (("strategic", "战略计谋"), ("firefight", "交战计谋")):
        arr = ploys.get(key) or []
        if not arr:
            err(f"ploys.{key} 是空的（{label}）", "每队通常各 4 条，抄正文")
        for p in arr:
            w = f"{label} {p.get('name_zh') or p.get('id')}"
            if not p.get("cp"):
                err(f"{w}: cp 空着", '计谋通常 1CP；汉化版没写时填 "1CP" 并在 notes 说明')
            if not p.get("text"):
                err(f"{w}: text 空着", "照抄原文")
            check_source_ref(p, w)

    eq = (team.get("equipment") or {}).get("faction") or []
    if not eq:
        err("equipment.faction 是空的（阵营专属装备）", "抄「阵营装备」那页")
    for e in eq:
        if not e.get("name_zh"):
            err(f"装备 {e.get('id')}: 缺 name_zh", "抄原文")
        if not e.get("text"):
            warn(f"装备 {e.get('name_zh') or e.get('id')}: text 空着（页面只有名字）")

    # 6. errata 有没有把校注/更新/FAQ 收进去
    txt_all = json.dumps(team, ensure_ascii=False)
    for mark in ("<G>", "<P>", "<R>"):
        if mark in txt_all:
            err(f"team.json 里残留颜色标记 {mark}", "那是抽取用的标记，抄进正文时要去掉，并把语义写进 errata")

    # 7. 素材
    if no_art:
        warn("--no-art 模式：跳过素材检查")
    else:
        amap_path = os.path.join(team_dir, "assets-map.json")
        if not os.path.exists(amap_path):
            err("缺 assets-map.json", "跑 python tools/scaffold_team.py 生成草稿")
        else:
            amap = load(amap_path)
            for op in ops:
                oid = op.get("id") or "?"
                rel = (amap.get("fullbody") or {}).get(oid) or (amap.get("art") or {}).get(oid)
                if not rel:
                    err(f"特工 {oid}: assets-map 里没有立绘", "在 art 或 fullbody 段补一条指向 raw/ 下图片")
                elif not os.path.exists(os.path.join(team_dir, rel)):
                    err(f"特工 {oid}: assets-map 指向的图不存在：{rel}", "确认 raw/ 下有这个文件，或改路径")
        man = os.path.join(team_dir, "assets", "manifest.json")
        if not os.path.exists(man):
            warn("还没有 assets/manifest.json —— 出图前要跑 python tools/prepare_assets.py")

    # ── 输出 ──────────────────────────────────────────────────────────
    print(f"== check_ready: {slug} ==")
    for w in warns:
        print(f"[warn] {w}")
    for e in errors:
        print(f"[FAIL] {e}")
    print()
    if errors:
        print(f"未就绪：{len(errors)} 个必填项没填好，{len(warns)} 个提醒。")
        print(f"对照 data/teams/{slug}/TODO.md 逐条修。")
        sys.exit(1)
    print(f"就绪：0 个必填项问题，{len(warns)} 个提醒。")
    print("下一步：")
    print(f"  python tools/prepare_assets.py {slug}")
    print(f"  python tools/build.py {slug}")


if __name__ == "__main__":
    main()
