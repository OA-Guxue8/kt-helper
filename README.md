# 人工汉化规则 · 美化版（kt-helper v2）

> 把《人工汉化小队规则大全》（48 支小队）和《杀戮小队 三版 官中修订版 v12.0》这些**人工汉化 PDF**，做成好看、好查、离线可用的网页阅读版。

**这不是规则助手，也不是二次翻译。** 正文逐字来自 PDF，页面只负责版式与阅读体验（排版、配色、导航、搜索、打印、记录表），不改写、不解释、不补写、不做规则裁决。

---

## 交付物

| 产物 | 位置 | 说明 |
| --- | --- | --- |
| 队伍页 | `dist/site/<slug>.html` | 单文件、断网可用；板块：概览 / 阵营规则 / 阵营装备 / 战略计谋 / 交战计谋 / 特工 / 比赛记录表 |
| 核心规则页 | `dist/site/core-rules.html` | 总规 v12.0 逐字美化版，带书签目录 |
| 总目录 | `dist/site/index.html` | 48 支队伍入口 |
| 队伍数据 | `data/teams/<slug>/team.json` | 由 PDF 自动抽取（逐字）；唯一可信源 |
| 核心规则数据 | `data/core/core-rules.json` | 由总规 PDF 自动抽取（逐字） |
| 抽取脚本 | `tools/extract_zh.py` / `tools/extract_core.py` | PDF → JSON（含逐页文本完整性审计） |
| 构建脚本 | `tools/build.py` | JSON + 模板 + 图片 → 静态站 |

---

## 一条命令重建

```powershell
$py = "G:/文档/ai/202610/KT/kt-assistant-build/.venv/Scripts/python.exe"

& $py tools/extract_zh.py --all      # 48 支队伍 PDF → data/teams/*/team.json
& $py tools/extract_core.py         # 总规 PDF → data/core/core-rules.json
& $py tools/build.py --all          # 全部页面 → dist/site/
& $py tools/verify.py               # 逐页文本完整性 + 结构 + 站点自检
```

发布到站点仓库：

```powershell
& $py tools/publish_site.py --push
```

---

## 红线（踩了就是废品）

1. **只美化，不改写。** 网页上的规则文字必须能在原 PDF 里逐字找到。禁止二次翻译、禁止"新手人话"、禁止 AI 总结/解释/补写。
2. **只用两份来源。** `人工汉化小队规则大全/` 的队伍 PDF 与 `人工汉化总规/杀戮小队 三版 官中修订版 v12.0.pdf`。不引入英文版、不引入网络资料、不引入旧版 AI 结论。
3. **颜色语义照原文件。** 绿=校对者校注，红=官方 FAQ / 勘误 / 版本更新，紫=WCW 更新，橙=术语强调。不要自行改词义。
4. **战略计谋与交战计谋是两个独立板块。** 不许合并成"计谋"再分两栏。
5. **每页必须通过文本完整性审计。** 抽取器逐页比对 PDF 文本层与 JSON，差异必须为零（页码等版式噪音单独记录）。

---

## 目录

```
kt-helper/
├─ AGENTS.md                 接手手册
├─ README.md                 本文件
├─ config/paths.local.json   本机路径（不入库）
├─ docs/                     定位 / 数据规范 / 抽取校验 / 验收 / 部署
├─ data/
│   ├─ teams/<slug>/team.json   队伍数据（入库）
│   ├─ teams/<slug>/assets/     卡图与插图（不入库，可由 PDF 重建）
│   ├─ teams/index.json         总目录索引
│   └─ core/core-rules.json     核心规则数据（入库）
├─ tools/                    抽取 / 构建 / 校验 / 发布
├─ template/                 页面模板（CSS/JS/HTML）
└─ dist/site/                成品（不入库，发布到站点仓库）
```

---

## 来源与版权

- 规则正文与美术版权归 **Games Workshop**；人工汉化文本由原汉化校对者整理。
- 本站为个人学习用途的**非官方**阅读版，不盈利；正式比赛以官方规则与当值裁判为准。
- 仓库不保存原始 PDF（体积与版权原因），本机 `config/paths.local.json` 指向资料目录。
