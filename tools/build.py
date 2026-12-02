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

MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml"}


def read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def js_json(obj) -> str:
    """注入 <script> 的 JSON：转义 </ 防止提前闭合。"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def load_glossary(slug: str, faction_stem: str | None) -> list[dict]:
    terms: list[dict] = []
    for name in ("weapon-rules.json", "core-terms.json"):
        path = os.path.join(ROOT, "glossary", name)
        if os.path.exists(path):
            terms.extend(json.loads(read(path)).get("terms", []))
    if faction_stem:
        path = os.path.join(ROOT, "glossary", f"faction-{faction_stem}.json")
        if os.path.exists(path):
            terms.extend(json.loads(read(path)).get("terms", []))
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
        raise SystemExit("用法: python tools/build.py <slug> [--out <path>]")
    slug = args[0]
    out_path = None
    for i, a in enumerate(sys.argv):
        if a == "--out" and i + 1 < len(sys.argv):
            out_path = sys.argv[i + 1]

    team_dir = os.path.join(ROOT, "data", "teams", slug)
    team = json.loads(read(os.path.join(team_dir, "team.json")))
    validate(team)

    with open(os.path.join(team_dir, "source.json"), encoding="utf-8") as f:
        source = json.load(f)
    glossary = load_glossary(slug, source.get("glossary_stem", slug))
    print(f"  词典 {len(glossary)} 条")

    assets = load_assets(team_dir)
    meta = team["meta"]
    emblem = assets.get("emblem.png", "")

    html = read(os.path.join(TEMPLATE, "index.html.tpl"))
    values = {
        "TITLE": f"{meta['name_zh']} · {meta['name_en']}｜Kill Team 队伍辅助",
        "DESCRIPTION": f"{meta['name_zh']}（{meta['name_en']}）小队数据卡、计谋、装备与编队工具（不是官方产品）",
        "NAME_ZH": meta["name_zh"],
        "NAME_EN": meta["name_en"],
        "SUBTITLE": meta.get("subtitle_zh", ""),
        "VERSION_ZH": f"汉化 {meta['version_zh']['label']}",
        "EMBLEM": emblem,
        "SEARCH_ICON": SEARCH_ICON,
        "UP_ICON": UP_ICON,
        "CSS": read(os.path.join(TEMPLATE, "app.css")),
        "JS": read(os.path.join(TEMPLATE, "app.js")),
        "TEAM_JSON": js_json(team),
        "GLOSSARY_JSON": js_json(glossary),
        "ASSETS_JSON": js_json(assets),
    }
    for key, val in values.items():
        html = html.replace("{{" + key + "}}", val)

    if out_path is None:
        out_path = os.path.join(ROOT, "dist", f"{slug}.html")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    size = os.path.getsize(out_path)
    print(f"  输出 {os.path.relpath(out_path, ROOT)}  {size / 1024:.0f} KB")
    print(f"  特工 {len(team['operatives'])} 张｜计谋 {len(team['ploys']['strategic']) + len(team['ploys']['firefight'])} 个"
          f"｜装备 {len(team['equipment']['faction'])} + {len(team['equipment']['common'])}｜更新 {len(team.get('errata', []))} 条")


if __name__ == "__main__":
    main()
