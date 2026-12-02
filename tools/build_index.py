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
*{ -webkit-tap-highlight-color:transparent }
button,a{touch-action:manipulation}
:focus-visible{outline:3px solid rgba(165,72,34,.42);outline-offset:3px}
:root{--bg:#f2f2f7;--bg2:rgba(255,255,255,.82);--paper:#faf8f4;--ink:#1c1c1e;--accent:#a54822;--accent2:#9a421d;--text:#1c1c1e;--dim:#6e6e73;--line:rgba(60,60,67,.14);
--sans:"PingFang SC","Microsoft YaHei","Noto Sans SC",system-ui,sans-serif;--mono:"Cascadia Mono",Consolas,monospace}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.65 var(--sans);letter-spacing:-.012em;-webkit-font-smoothing:antialiased}
.wrap{width:min(100% - 1.6rem,1080px);margin-inline:auto}
header{border-bottom:1px solid var(--line);background:rgba(248,247,244,.91);backdrop-filter:saturate(180%) blur(22px);-webkit-backdrop-filter:saturate(180%) blur(22px);padding:2rem 0 1.4rem}
h1{margin:0;font-size:1.7rem;letter-spacing:-.035em;display:flex;align-items:baseline;gap:.7rem;flex-wrap:wrap}
h1 .en{font-size:.72rem;letter-spacing:.18em;color:var(--accent);text-transform:uppercase}
.lead{margin:.5rem 0 0;color:var(--dim);font-size:.86rem;max-width:58rem}
.chips{display:flex;gap:.4rem;flex-wrap:wrap;margin-top:.9rem}
.chip{font-size:.7rem;letter-spacing:.04em;padding:.18rem .55rem;border:1px solid var(--line);border-radius:999px;color:var(--dim);background:rgba(255,255,255,.54)}
.chip.a{color:var(--accent2);border-color:rgba(165,72,34,.25);background:rgba(165,72,34,.08)}
main{padding:1.5rem 0 2.5rem}
h2{font-size:.76rem;letter-spacing:.12em;color:var(--dim);text-transform:uppercase;margin:0 0 .8rem;display:flex;align-items:center;gap:.6rem}
h2::after{content:"";flex:1;height:1px;background:var(--line)}
.grid{display:grid;gap:.75rem}
@media(min-width:720px){.grid{grid-template-columns:1fr 1fr}}
.team{display:block;text-decoration:none;color:inherit;background:var(--bg2);border:1px solid var(--line);border-radius:18px;padding:1rem 1.1rem;box-shadow:0 7px 24px rgba(27,25,20,.055);transition:transform .15s,border-color .15s}
.team:hover{transform:translateY(-2px);border-color:rgba(165,72,34,.34)}
.team .top{display:flex;align-items:baseline;gap:.5rem;flex-wrap:wrap}
.team b{font-size:1.12rem;letter-spacing:-.02em}
.team .en{font-size:.62rem;letter-spacing:.15em;color:var(--accent);text-transform:uppercase}
.team .ver{margin-left:auto;font-size:.63rem;color:var(--dim);border:1px solid var(--line);padding:.1rem .4rem;border-radius:999px}
.team .source{margin-top:.35rem;color:var(--dim);font-size:.63rem;letter-spacing:.015em}
.team p{margin:.45rem 0 0;color:var(--dim);font-size:.8rem}
.stats{display:flex;gap:.75rem;margin-top:.62rem;font-size:.7rem;color:var(--dim);flex-wrap:wrap}
.stats b{color:var(--ink);font-weight:650}
.go{margin-top:.7rem;font-size:.72rem;color:var(--accent2);letter-spacing:.025em;font-weight:650}
.empty{border:1px dashed var(--line);border-radius:16px;padding:1.4rem;color:var(--dim);font-size:.84rem;text-align:center;background:var(--bg2)}
footer{border-top:1px solid var(--line);background:#282c28;padding:1.3rem 0 2rem;color:#e4e2dc;font-size:.72rem}
footer code{font-family:var(--mono);color:#cfcabf}.legal{margin-bottom:.9rem;max-width:60rem}.legal h3{font-size:.68rem;letter-spacing:.12em;color:#d6a589;font-weight:700;margin:0 0 .4rem}.legal p{margin:.25rem 0}.legal b{color:#fff}.src{opacity:.75}
@media(max-width:600px){header{padding:1.45rem 0 1rem}h1{font-size:1.36rem}.lead{font-size:.8rem}.team{padding:.85rem;border-radius:15px}.team .top{gap:.35rem}.team .ver{margin-left:0}.stats{gap:.55rem}footer{padding-bottom:calc(1.6rem + env(safe-area-inset-bottom))}}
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
        <div class="source">GW本地英文快照 · {t['ver_en']} · 当前线上版本待核</div>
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
  <p class="lead">Kill Team 队伍指南：卡片、武器、计谋、装备与编队。忠实呈现中文资料；有可回查 GW 英文依据的内容标注版本和来源，不自行补写缺失解释。</p>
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
