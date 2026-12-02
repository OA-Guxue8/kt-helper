# -*- coding: utf-8 -*-
"""生成多队总目录页（dist/site/index.html）。

用法：
    python tools/build_index.py [--out dist/site/index.html]

读取 data/teams/*/team.json，列出已完成的队伍，链接到同目录下的 <slug>.html。
用于静态托管（GitHub Pages / Cloudflare Pages）与本地总入口。
"""
from __future__ import annotations

import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CSS = """
:root{--bg:#100e12;--bg2:#17151a;--paper:#e1e2e4;--ink:#08070a;--accent:#f25b21;--accent2:#ff8a5c;--text:#ece9e4;--dim:#a9a39b;--line:rgba(255,255,255,.1);
--sans:"PingFang SC","Microsoft YaHei","Noto Sans SC",system-ui,sans-serif;--mono:"Cascadia Mono",Consolas,monospace}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.65 var(--sans)}
.wrap{width:min(100% - 1.6rem,1080px);margin-inline:auto}
header{border-bottom:2px solid var(--accent);background:linear-gradient(180deg,#0b0a0d,#08070a);padding:2.2rem 0 1.4rem}
h1{margin:0;font-size:1.7rem;letter-spacing:.06em;display:flex;align-items:baseline;gap:.7rem;flex-wrap:wrap}
h1 .en{font-size:.78rem;letter-spacing:.24em;color:var(--accent);text-transform:uppercase}
.lead{margin:.5rem 0 0;color:var(--dim);font-size:.86rem}
.chips{display:flex;gap:.4rem;flex-wrap:wrap;margin-top:.9rem}
.chip{font-size:.7rem;letter-spacing:.04em;padding:.18rem .55rem;border:1px solid var(--line);border-radius:999px;color:var(--dim)}
.chip.a{color:var(--accent2);border-color:rgba(242,91,33,.45);background:rgba(242,91,33,.1)}
main{padding:2rem 0 3rem}
h2{font-size:.78rem;letter-spacing:.16em;color:var(--accent2);text-transform:uppercase;margin:0 0 .9rem;display:flex;align-items:center;gap:.6rem}
h2::after{content:"";flex:1;height:1px;background:var(--line)}
.grid{display:grid;gap:.9rem}
@media(min-width:720px){.grid{grid-template-columns:1fr 1fr}}
.team{display:block;text-decoration:none;color:inherit;background:linear-gradient(160deg,#1b1519,#141118);border:1px solid var(--line);border-left:3px solid var(--accent);padding:1rem 1.1rem;transition:transform .15s,border-color .15s}
.team:hover{transform:translateY(-2px);border-color:rgba(242,91,33,.55)}
.team .top{display:flex;align-items:baseline;gap:.5rem;flex-wrap:wrap}
.team b{font-size:1.15rem;letter-spacing:.04em}
.team .en{font-size:.64rem;letter-spacing:.16em;color:var(--accent);text-transform:uppercase}
.team .ver{margin-left:auto;font-size:.64rem;color:var(--dim);border:1px solid var(--line);padding:.1rem .4rem;border-radius:2px}
.team p{margin:.4rem 0 0;color:var(--dim);font-size:.8rem}
.stats{display:flex;gap:.9rem;margin-top:.7rem;font-size:.72rem;color:var(--dim);flex-wrap:wrap}
.stats b{color:#fff;font-weight:600}
.go{margin-top:.8rem;font-size:.74rem;color:var(--accent2);letter-spacing:.08em}
.empty{border:1px dashed var(--line);padding:1.4rem;color:var(--dim);font-size:.84rem;text-align:center}
footer{border-top:1px solid var(--line);background:#0a090c;padding:1.3rem 0 2rem;color:var(--dim);font-size:.74rem}
footer code{font-family:var(--mono);color:#cfcabf}.legal{margin-bottom:.9rem;max-width:60rem}.legal h3{font-size:.72rem;letter-spacing:.14em;color:var(--accent2);font-weight:700;margin:0 0 .4rem}.legal p{margin:.25rem 0}.legal b{color:#fff}.src{opacity:.75}
"""


def main() -> None:
    out_path = os.path.join(ROOT, "dist", "site", "index.html")
    for i, a in enumerate(sys.argv):
        if a == "--out" and i + 1 < len(sys.argv):
            out_path = sys.argv[i + 1]

    teams = []
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "teams", "*", "team.json"))):
        with open(path, encoding="utf-8") as f:
            team = json.load(f)
        meta = team["meta"]
        teams.append({
            "slug": meta["slug"],
            "name_zh": meta["name_zh"],
            "name_en": meta["name_en"],
            "subtitle": meta.get("subtitle_zh", ""),
            "ver_zh": meta["version_zh"]["label"],
            "ver_en": (meta.get("version_en") or {}).get("updated", ""),
            "prototype": meta.get("prototype", []),
            "ops": len(team.get("operatives", [])),
            "ploys": len(team["ploys"]["strategic"]) + len(team["ploys"]["firefight"]),
            "eq": len(team["equipment"]["faction"]) + len(team["equipment"]["common"]),
            "errata": len(team.get("errata", [])),
        })

    cards = []
    for t in teams:
        chips = "".join(f'<span class="chip a">{p}</span>' for p in t["prototype"])
        cards.append(f"""
      <a class="team" href="./{t['slug']}.html">
        <div class="top"><b>{t['name_zh']}</b><span class="en">{t['name_en']}</span><span class="ver">汉化 {t['ver_zh']}</span></div>
        <p>{t['subtitle']}</p>
        <div class="stats">
          <span>特工 <b>{t['ops']}</b></span><span>计谋 <b>{t['ploys']}</b></span>
          <span>装备 <b>{t['eq']}</b></span><span>更新 <b>{t['errata']}</b></span>
        </div>
        <div class="chips">{chips}</div>
        <div class="go">打开队伍页 →</div>
      </a>""")

    empty = '<div class="empty">还没有已生成的队伍。先运行 <code>python tools/build.py &lt;slug&gt; --no-art</code>。</div>'
    html = f"""<!DOCTYPE html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<meta name="description" content="Kill Team 第三版队伍数据卡与编队辅助（非官方，自建工具）">
<title>Kill Team 队伍辅助 · 总目录</title>
<style>{CSS}</style>
</head>
<body>
<header><div class="wrap">
  <h1>杀戮小队 队伍辅助<span class="en">Kill Team 3E · Team Helper</span></h1>
  <p class="lead">选人 / 选装 / 配装 / 关键词速查。不是规则引擎，不算骰、不计分；所有内容据人工汉化版规则整理，遇到歧义以官方为准。</p>
  <div class="chips">
    <span class="chip a">非官方 · 自建</span>
    <span class="chip">手机 / 电脑</span>
    <span class="chip">断网可用</span>
    <span class="chip">公开版不含官方美术</span>
  </div>
</div></header>
<main><div class="wrap">
  <h2>已完成的队伍</h2>
  <div class="grid">{''.join(cards) or empty}</div>
</div></main>
<footer><div class="wrap">
  <div class="legal">
    <h3>免责声明</h3>
    <p>本页是玩家自建的《战锤 40,000：杀戮小队》第三版辅助工具，<b>非官方产品</b>，<b>不盈利、不带广告、不售卖</b>，仅供个人对局查阅使用。</p>
    <p>页面内出现的规则文本整理自社区人工汉化版规则与官方英文规则；模型照片、徽记等美术资源版权归 <b>Games Workshop</b> 所有，此处仅作规则识别与教学参考之用。如版权方认为不妥，请联系删除，我们会立即下架相关内容。</p>
    <p>数据可能存在版本差异或笔误；正式比赛请以官方最新规则书、任务包与官方 FAQ 为准，并与裁判确认。</p>
  </div>
  <p class="src">数据来源：各队「人工汉化版小队规则」+ GW 官方英文小队规则 + 中文 AI 精校总规。</p>
  <p>生成时间 <code>2026-12-03</code> · 由 kt-helper 自动生成</p>
</div></footer>
</body>
</html>"""

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"总目录：{os.path.relpath(out_path, ROOT)}（{len(teams)} 支队伍，{os.path.getsize(out_path) / 1024:.0f} KB）")


if __name__ == "__main__":
    main()
