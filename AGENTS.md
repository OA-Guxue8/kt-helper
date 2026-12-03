# AGENTS.md · 给接手这个仓库的 AI / 新人的操作手册

> 你不需要懂 Kill Team，也不需要读过之前的对话。
> 按本文做完，你会得到一份**仿官方 App 风格的离线单页 HTML 队伍指南**。

---

## 0. 这个仓库是干什么的

**输入**：一份《人工汉化小队规则》PDF（中文，通常 10–16 页，带一两位校对者的整合说明）。
**输出**：`dist/<slug>.html` —— 单文件、零外链、断网可用、手机/桌面自适应的队伍页。

它不是"一个网页"，是**一条把 PDF 变成网页的流水线**。已经跑通过 5 支队伍
（`data/teams/` 下）：蛇虫、死亡天使、军团、强征小队、瘟疫战士。
**把这 5 个目录当范例照抄，是最快的上手方式。**

---

## 1. 环境（Windows）

```powershell
$py = "G:/文档/ai/202610/KT/kt-assistant-build/.venv/Scripts/python.exe"   # 换成你的 python
& $py -m pip install pymupdf pillow jsonschema
```

脚本统一带 `$py` 前缀调用，或用 `config/paths.local.json` 里的 `python` 字段。

**控制台中文乱码**就先设一次：`$env:PYTHONIOENCODING='utf-8'`

---

## 2. 五分钟主流程

```powershell
# ① 从 PDF 生成数据骨架（复制下面一行，把路径换成你的 PDF）
& $py tools/scaffold_team.py "G:/某处/某队 官中修订版 v11.5.pdf"

# ② 按提示打开 data/teams/<slug>/TODO.md，把 team.json 填完
#    （这一步是唯一需要人/AI 判断的地方，见第 3 节）

# ③ 自检，反复修到 PASS
& $py tools/check_ready.py <slug>

# ④ 出素材 + 出页面
& $py tools/prepare_assets.py <slug>
& $py tools/build.py <slug>

# ⑤ 打开 dist/<slug>.html 自己看一遍
```

改过工具/模板之后，先跑一次流水线自检，确认没把别人的路堵死：

```powershell
& $py tools/selftest.py          # 或 --pdf "某队.pdf" 换样本
```

它验证「新队能开工」+「老队能出页面」两类共 50 多项，全绿再交付。

`scaffold_team.py` 会打印 slug。若文件名推不出英文 slug，显式给：

```powershell
& $py tools/scaffold_team.py "<pdf>" --slug plague-marines --name-en "Plague Marines"
```

### ⚠️ 一个必须先确认的前提：卡图数值需要"看图"

汉化版 PDF 里，**特工的 APL / 移动 / 豁免 / 耐伤 / 武器表是图片**，不是文字层。
所以：

- **模型能读图** → 直接用 `scaffold` 抽出来的卡图（`raw/zhimg/`）读数值，只给中文 PDF 就够了。
- **模型不能读图** → 必须再给一份 **GW 官方英文版队伍 PDF**。英文版卡面是文字层，数值可直接抽：

  ```powershell
  # 把英文 PDF 放进 config 指定的 en_team_dir，然后在 source.json 填 en_pdf 文件名
  & $py tools/extract_team.py <slug>        # 抽英文正文与卡头
  & $py tools/extract_fullbody.py <slug>    # 抽选人页全身立绘（页面优先用它）
  ```

`scaffold_team.py` 抽出的**队员候选名单**是尽力而为的（各家排版差异大），
可能多抓或漏抓——**特工名最终以卡图为准**，别直接信列表。

想要总目录 + 发布到 GitHub Pages（可选）：

```powershell
& $py tools/build_index.py
& $py tools/publish_site.py --push
```

---

## 3. 填 `team.json` 是唯一需要动脑的步骤

**先读这三处，再动手：**

| 材料 | 看什么 |
| --- | --- |
| `data/teams/<slug>/raw/page-map.json` | 每页是什么类型、有哪些图。**先看这个** |
| `data/teams/<slug>/raw/zh-text.md` | 全文。`<G>`=校注 `<P>`=版本更新 `<R>`=官方FAQ |
| `data/teams/<slug>/raw/zhimg/` | 抽出的图。**特工卡的数值和武器表在卡图里，必须看图** |

字段字典：`docs/01-数据规范.md`　机器约束：`schema/team.schema.json`
**照着 `data/teams/plague-marines/team.json` 抄结构最省事**（它就是最新的标准样例）。

### 填法要点

- **特工数值只能从卡图读**：名称 / APL / 移动 / 豁免 / 耐伤 / 底座 mm / 武器表。
- **武器规则**那列（如 `穿刺1`、`严重`、`毒素`）要在 `glossary/weapon-rules.json` 找 id 填进
  `glossary_id`；页面靠它出浮层。查不到就留空并记 TODO，别编 id。
- **队伍专属关键词**（如瘟疫战士的 `毒素`/`剧毒`）建
  `glossary/faction-<slug>.json`，格式照抄 `glossary/faction-plague-marines.json`。
- **校注/更新/FAQ** 抄进 `errata[]`，`kind` 分别用
  `translator_note` / `update` / `official_faq`；中英不一致用 `en_diff`。
- **特工 id 改成英文名派生**（`pm-champion`），同时改 `assets-map.json` 的 key。
- **有英文版 PDF 时**（可选但强烈建议）：
  1. 把文件名填进 `source.json` 的 `en_pdf`，`source.json` 的 `en_version` 填官网日期；
  2. 用英文版交叉校验数值，差异写进 `errata`（`kind: en_diff`）；
  3. `& $py tools/extract_team.py <slug>` 抽英文文本与卡头；
  4. `& $py tools/extract_fullbody.py <slug>` 抽选人页全身模型图（页面会优先用它当立绘）。

---

## 4. 红线（踩了就是废品）

1. **只写这份 PDF 里有的内容。** 没有的规则不许补，不许拿总规、别的队、网上资料糊上去。
2. **中文原文照抄。** 不做二次翻译、不做"新手人话改写"、不改写成另一种说法。
   （只允许统一术语：同一概念前后用词一致。）
3. **数值不许猜。** 卡图读不清就留 TODO 记一笔，宁可空着。
4. **每条规则都要有 `source.ref`**（`zh:p7` 这种），页面靠它显示出处。
5. **不许给未经原文支持的"战术保证"**：不要写"这样就能躲掉一整轮火力"这类话。

> 规则写错比没有更糟。这是本项目最初返工三次的原因。

---

## 5. 目录说明书

```
kt-helper/
├─ AGENTS.md                  ← 你正在读的这份
├─ data/teams/<slug>/
│   ├─ team.json              唯一可信源：特工/规则/计谋/装备/更新日志
│   ├─ source.json            PDF 路径与版本
│   ├─ assets-map.json        图片映射：art / card / fullbody / emblem
│   ├─ TODO.md               scaffold 生成的填表清单
│   ├─ raw/                  抽取产物（不入库，可随时重建）
│   └─ assets/               页面素材（不入库，prepare_assets 生成）
├─ glossary/
│   ├─ weapon-rules.json      通用武器规则（KT-WE-###），跨队共用
│   ├─ core-terms.json        通用概念/行动（KT-CORE-###）
│   └─ faction-<slug>.json    队伍专属关键词
├─ template/                  唯一模板：数据换、模板不动
│   ├─ index.html.tpl         页面骨架（注入 CSS/JS/JSON）
│   ├─ app.css                样式（含浅色/深色/字号三档/打印）
│   ├─ app.js                 渲染逻辑
│   └─ modules/<id>.js        队伍特色模块（可选）
├─ schema/team.schema.json    数据约束
├─ tools/
│   ├─ scaffold_team.py       ★ 一份 PDF → 数据骨架
│   ├─ check_ready.py         ★ 填表自检（够不够出页面）
│   ├─ extract_team.py        抽正文/内嵌图（有英文 PDF 时用）
│   ├─ extract_fullbody.py    抽选人页全身模型图
│   ├─ prepare_assets.py      raw/ → assets/（裁边 + WebP 压）
│   ├─ build.py               team.json + template → 单文件 HTML
│   ├─ build_index.py         总目录
│   └─ publish_site.py        同步并推送到站点仓库
└─ dist/<slug>.html           成品
```

---

## 6. 队伍特色模块（可选，别硬做）

有些队伍有独特机制（蛇虫的隧道、军团的混沌印记、强征的审判标记）。
模板提供 `modules` 钩子，但**只有确实需要交互记录时才做**：

```js
// template/modules/<id>.js
window.KT_MODULES["<id>"] = {
  title: "模块标题",
  hint: "一句话说明",
  html: function (team) { return "<div>…</div>"; },
  bind: function (root, team) { /* 交互，必须 try/catch */ }
};
```

然后在 `team.json` 的 `features.modules` 里声明 id。
照抄 `template/modules/rav-tunnel.js`（最简单）或 `legion-marks.js`。

---

## 7. 常见坑（都是真踩过的）

| 现象 | 原因 / 处理 |
| --- | --- |
| 关键词浮层不弹 | `glossary_id` 在 `glossary/` 里不存在，或词条没有 `short`/`full` |
| 页面空白 | `build.py` 报 schema 失败；先跑 `check_ready.py` 看具体哪条 |
| 特工卡没有立绘 | `assets-map.json` 没映射，或没跑 `prepare_assets.py` |
| 立绘张冠李戴 | 选人页左右两栏标题在同一 y；`extract_fullbody.py` 已按"先垂直后水平"匹配，仍有疑义就人工核对 |
| 术语被拆成空标签 | 已修：`app.js` 的 `linkify` 用单次最长匹配，不要再改回 split/join |
| 中文引号 `"…"` 塞进 JSON | 用 `「」` 或转义，否则 JSON 解析失败 |
| 构建体积过大 | 默认内联 base64 美术；要轻量版加 `--no-art` |

---

## 8. 出成品前最后一眼

- [ ] `check_ready.py <slug>` 输出"就绪"
- [ ] `dist/<slug>.html` 打开后：特工卡有图、武器表有数值、能力有文字
- [ ] 点几个虚线词，浮层能弹出「人话 + 完整条文 + 来源」
- [ ] **切到浅色主题**再点关键词：浮层里的文字仍然看得清（不许白字白底）
- [ ] **点顶栏打印按钮**：面板能勾选板块；只勾「特工」时打印预览里没有其他板块
- [ ] 编队能选满编、能复制摘要
- [ ] 手机宽度（≤680px）下不横向溢出
- [ ] 更新日志里有本队版本的校注/更新/FAQ

全部打勾 → 这就是一份可以发出去的成品。

### 打印是怎么实现的

- 顶栏打印机按钮 → 弹出 `#print-menu`，勾选结果存 `localStorage["kt-print-sections"]`。
- 打印时给**未勾选**的 `<section>` 加 `.print-skip`，由 `.css` 里的 `@media print` 隐藏；
  当前第一块可见板块加 `.print-first`，避免开头多出空白页。
- `beforeprint` / `afterprint` 里会重新套用/还原，所以 `Ctrl+P` 也遵守同一份勾选。
- 打印页眉 `#print-head` 由 JS 生成（队名/原型/版本/打印范围/免责），
  位置必须在 `<main>` **之前**——放后面会打到整份文档末尾。
