# -*- coding: utf-8 -*-
"""把 team.json + 词典 + 素材 + 模板渲染成一个单文件离线 HTML。

用法：
    python tools/build.py raveners [--out dist/raveners.html]

输入：
    data/teams/<slug>/team.json           队伍数据（入库）
    data/teams/<slug>/assets/             图片素材（不入库，由 prepare_assets.py 生成）
    glossary/*.json                       共享关键词词典
    template/index.html.tpl, app.css, app.js

输出：
    dist/<slug>.html                      单文件（图片内联 base64，零外链）
"""
from __future__ import annotations

import base64
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "template")

SEARCH_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.4 15.4 5.1 5.1"/></svg>'
UP_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5"/><path d="m5 12 7-7 7 7"/></svg>'
THEME_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="5"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4"/></svg>'
FONT_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20 10 4h2l6 16"/><path d="M6.5 14h9"/></svg>'
PRINT_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 8V3h10v5"/><rect x="4" y="8" width="16" height="8" rx="1.5"/><path d="M7 16h10v5H7z"/></svg>'

# 公开版（--no-art）用的自绘占位徽记：六边形 + 折线，不含任何官方美术
PLACEHOLDER_EMBLEM = (
    "data:image/svg+xml;charset=utf-8,"
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 40'>"
    "<polygon points='20,2.5 37,11.5 37,28.5 20,37.5 3,28.5 3,11.5' fill='none' stroke='%23f25b21' stroke-width='2.4'/>"
    "<path d='M13 26.5V14l7 6.2 7-6.2v12.5' fill='none' stroke='%23f25b21' stroke-width='2.6' stroke-linejoin='round'/>"
    "</svg>"
)

MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml"}


def read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def js_json(obj) -> str:
    """注入 <script> 的 JSON：转义 </ 防止提前闭合。"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def load_glossary(slug: str, faction_stem: str | None) -> list[dict]:
    """加载公共与阵营词典；不存在证据状态的旧条目默认待核。"""
    terms: list[dict] = []
    for name in ("weapon-rules.json", "core-terms.json"):
        path = os.path.join(ROOT, "glossary", name)
        if os.path.exists(path):
            terms.extend(json.loads(read(path)).get("terms", []))
    if faction_stem:
        path = os.path.join(ROOT, "glossary", f"faction-{faction_stem}.json")
        if os.path.exists(path):
            terms.extend(json.loads(read(path)).get("terms", []))
    # 缺失证据字段不得默认为 GW 已核；兼容旧数据但采用 fail-closed。
    for term in terms:
        if "evidence_status" not in term:
            term["evidence_status"] = "pending_official_source_review"
            term["evidence_note"] = "旧词条没有可机器核验的 GW 英文文件/版本/页码记录，不能宣称已由GW原文核证。"
    return terms


def load_assets(team_dir: str) -> dict[str, str]:
    assets_dir = os.path.join(team_dir, "assets")
    manifest_path = os.path.join(assets_dir, "manifest.json")
    if not os.path.exists(manifest_path):
        raise SystemExit("缺少 assets/manifest.json，请先运行 tools/prepare_assets.py")
    manifest = json.loads(read(manifest_path))
    out: dict[str, str] = {}
    total = 0
    for name in manifest:
        path = os.path.join(assets_dir, name)
        if not os.path.exists(path):
            raise SystemExit(f"缺少素材文件 {name}")
        mime = MIME.get(os.path.splitext(name)[1].lower(), "application/octet-stream")
        with open(path, "rb") as f:
            raw = f.read()
        total += len(raw)
        out[name] = f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")
    print(f"  素材 {len(out)} 个，原始 {total / 1024:.0f} KB")
    return out


def load_missions() -> str:
    """共享次要任务包（与队伍无关）。"""
    path = os.path.join(ROOT, "data", "missions", "approved-ops-2025.json")
    if not os.path.exists(path):
        return "null"
    data = json.loads(read(path))
    groups = data.get("groups", [])
    n = sum(len(g.get("items", [])) for g in groups)
    print(f"  任务包 {data.get('pack', '')}：{n} 条次要任务")
    # Current known official December 2026 update: Dominate threshold 12 -> 13.
    # Don't silently mutate stale card text: preserve old snapshot, display a visible conflict/pending note.
    data["current_gw_update"] = {
        "status": "conflict",
        "authority": "GW official rules update",
        "version": "2026-12-01",
        "url": "https://www.warhammer-community.com/en-gb/articles/nvmk1oyg/the-kill-team-rules-update-december-2026/",
        "note": "Dominate bonus threshold changed from Wounds stat 12 to 13. Full current card wording is not yet imported; this data snapshot is not tournament-authoritative."
    }
    return js_json(data)


def load_modules(team: dict) -> str:
    """拼接本队 features.modules 指定的专属交互模块。"""
    ids = ((team.get("features") or {}).get("modules") or [])
    chunks = []
    for mid in ids:
        path = os.path.join(TEMPLATE, "modules", f"{mid}.js")
        if not os.path.exists(path):
            raise SystemExit(f"缺少模块文件 template/modules/{mid}.js")
        chunks.append(f"/* module: {mid} */\n" + read(path))
    if chunks:
        print(f"  队伍特色模块 {len(chunks)} 个：{', '.join(ids)}")
    return "\n".join(chunks)


def validate(team: dict) -> None:
    schema_path = os.path.join(ROOT, "schema", "team.schema.json")
    try:
        import jsonschema
    except ImportError:
        print("  ! 未安装 jsonschema，跳过 schema 校验")
        return
    schema = json.loads(read(schema_path))
    jsonschema.Draft202012Validator(schema).validate(team)
    print("  schema 校验通过")


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit("用法: python tools/build.py <slug> [--no-art] [--out <path>]")
    slug = args[0]
    no_art = "--no-art" in sys.argv
    out_path = None
    for i, a in enumerate(sys.argv):
        if a == "--out" and i + 1 < len(sys.argv):
            out_path = sys.argv[i + 1]

    team_dir = os.path.join(ROOT, "data", "teams", slug)
    team = json.loads(read(os.path.join(team_dir, "team.json")))
    validate(team)
    review = (team.get("meta") or {}).get("rule_review") or {}
    if review.get("status") != "verified_snapshot":
        print("  ! 规则审查状态：" + str(review.get("status", "missing")) + "（本地英文快照不能保证在线当前版；正文仅按已记录证据显示）")

    with open(os.path.join(team_dir, "source.json"), encoding="utf-8") as f:
        source = json.load(f)
    glossary = load_glossary(slug, source.get("glossary_stem", slug))
    print(f"  词典 {len(glossary)} 条")

    if no_art:
        assets: dict[str, str] = {}
        emblem = PLACEHOLDER_EMBLEM
        print("  公开版：不含官方美术（立绘/原卡/示意图全部省略）")
    else:
        manifest_path = os.path.join(team_dir, "assets", "manifest.json")
        if not os.path.exists(manifest_path):
            # 零基础流程里最常见的卡点：忘了跑 prepare_assets。这里不硬停，
            # 降级成无美术版先把页面生成出来，并明确告诉他补哪一步。
            assets = {}
            emblem = PLACEHOLDER_EMBLEM
            print("  ! 没有 assets/manifest.json —— 本次按无美术版生成。")
            print(f"    补立绘请先运行：python tools/prepare_assets.py {slug}")
        else:
            assets = load_assets(team_dir)
            emblem = assets.get("emblem.png", "") or PLACEHOLDER_EMBLEM

    meta = team["meta"]

    html = read(os.path.join(TEMPLATE, "index.html.tpl"))
    values = {
        "HOME_HREF": "../",
        "TITLE": f"{meta['name_zh']} · {meta['name_en']}｜Kill Team 队伍辅助",
        "DESCRIPTION": f"{meta['name_zh']}（{meta['name_en']}）小队数据卡、计谋、装备与编队工具（不是官方产品）",
        "NAME_ZH": meta["name_zh"],
        "NAME_EN": meta["name_en"],
        "SUBTITLE": meta.get("subtitle_zh", ""),
        "VERSION_ZH": f"汉化 {meta['version_zh']['label']}",
        "EMBLEM": emblem,
        "NO_ART": "true" if no_art else "false",
        "SEARCH_ICON": SEARCH_ICON,
        "UP_ICON": UP_ICON,
        "THEME_ICON": THEME_ICON,
        "FONT_ICON": FONT_ICON,
        "PRINT_ICON": PRINT_ICON,
        "CSS": read(os.path.join(TEMPLATE, "app.css")),
        "MISSIONS_JSON": load_missions(),
        "JS": read(os.path.join(TEMPLATE, "app.js")) + "\n" + load_modules(team),
        "TEAM_JSON": js_json(team),
        "GLOSSARY_JSON": js_json(glossary),
        "ASSETS_JSON": js_json(assets),
    }
    for key, val in values.items():
        html = html.replace("{{" + key + "}}", val)

    if out_path is None:
        out_path = os.path.join(ROOT, "dist", "site" if no_art else "", f"{slug}.html")
        out_path = os.path.normpath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    size = os.path.getsize(out_path)
    try:
        shown = os.path.relpath(out_path, ROOT)
    except ValueError:
        shown = out_path  # --out 指到别的盘符时 relpath 会抛错，直接显示绝对路径
    print(f"  输出 {shown}  {size / 1024:.0f} KB")
    print(f"  特工 {len(team['operatives'])} 张｜计谋 {len(team['ploys']['strategic']) + len(team['ploys']['firefight'])} 个"
          f"｜装备 {len(team['equipment']['faction'])} + {len(team['equipment']['common'])}｜更新 {len(team.get('errata', []))} 条")


if __name__ == "__main__":
    main()
