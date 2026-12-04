# AGENTS.md · 接手手册（v2：人工汉化规则的"美化"阅读版）

> 读完这份就能接手。**不需要懂 Kill Team，也不需要读旧对话。**
> 先记住一句话：**这个项目只做"美化"，不做"改写"。**

---

## 0. 这个仓库是干什么的

**输入**（两份，且只有这两份）：
1. `人工汉化小队规则大全/<队名> 官中修订版 vX.Y.pdf`（48 份）
2. `人工汉化总规/杀戮小队 三版 官中修订版 v12.0.pdf`

**输出**：`dist/site/` 下的离线静态站：
- 48 个队伍页：概览 / 阵营规则 / 阵营装备 / **战略计谋** / **交战计谋** / 特工 / 比赛记录表
- 1 个核心规则页（总规 v12.0，带书签目录）
- 1 个总目录

**定位**：这两批人工汉化 PDF 的"美化版"。正文逐字来自 PDF，网页只做版式、配色、导航、搜索、打印与记录表。

---

## 1. 环境（Windows）

```powershell
$py = "G:/文档/ai/202610/KT/kt-assistant-build/.venv/Scripts/python.exe"
& $py -m pip install pymupdf pillow jsonschema
```

路径配置在 `config/paths.local.json`（不入库）：`zh_team_dir` 指向 48 份队伍 PDF 目录，`core_rules_pdf` 指向总规 PDF，`site_dir` 指向站点仓库。

控制台中文乱码先设：`$env:PYTHONIOENCODING='utf-8'`。

---

## 2. 主流程

```powershell
# ① PDF → 逐字 JSON（含逐页文本完整性审计，异常页必须为 0）
& $py tools/extract_zh.py --all        # 队伍
& $py tools/extract_core.py           # 核心规则

# ② JSON + 模板 + 图片 → 静态页面
& $py tools/build.py --all

# ③ 自检（文本完整性 / 结构 / 站点）
& $py tools/verify.py

# ④ 发布（可选）
& $py tools/publish_site.py --push
```

单队重建：

```powershell
& $py tools/extract_zh.py 瘟疫战士
& $py tools/build.py plague-marines
```

---

## 3. 红线（比什么都重要）

1. **只写 PDF 里有的字。** 网页正文必须能逐字回到 PDF 原文。禁止二次翻译、禁止"新手人话"、禁止 AI 总结/解释/补写、禁止把英文版结论塞进中文。
2. **不写"战术保证"。** 不出现"这样就能躲掉一整轮火力"这类原文没有的判断。
3. **战略计谋、交战计谋分开。** 导航与页面都是两个独立板块。
4. **颜色语义照原 PDF。** 绿=校注、红=FAQ/勘误/更新、紫=WCW 更新、橙=术语强调；不要自创含义。
5. **抽取器必须通过逐页审计。** `audit.page_char_mismatch` 必须为空；页码等版式噪音单独登记，不能混进正文。
6. **卡面数值看原卡图。** 特工卡直接展示 PDF 内嵌的官方中文卡图（含 APL/移动/豁免/耐伤/武器表），不重新打字、不猜数值。

> 历史教训：之前用 AI 把中文规则"改写一遍"（中译中），导致瘟疫战士某条交战计谋整条写错。**规则写错比没有更糟。**

---

## 4. 目录说明

```
kt-helper/
├─ AGENTS.md / README.md
├─ config/paths.local.json       本机路径（不入库）
├─ docs/                         00 定位红线 / 01 数据规范 / 02 抽取校验 / 03 核心规则 / 04 验收 / 05 部署
├─ data/
│   ├─ teams/<slug>/team.json    队伍数据（逐字，入库）
│   ├─ teams/<slug>/assets/      卡图/插图原图（不入库，可由 PDF 重建）
│   ├─ teams/index.json          总目录
│   └─ core/core-rules.json      核心规则数据（逐字，入库）
├─ tools/
│   ├─ extract_zh.py             ★ 队伍 PDF → team.json（审计）
│   ├─ extract_core.py           ★ 总规 PDF → core-rules.json（审计）
│   ├─ build.py                  ★ JSON + template → dist/site
│   ├─ verify.py                 ★ 抽检：文本完整性/结构/站点
│   └─ publish_site.py           同步并推送站点仓库
├─ template/                     页面模板（HTML/CSS/JS）
└─ dist/site/                    成品（不入库）
```

---

## 5. 数据结构（详见 docs/01）

每支队伍 `team.json`：

- `overview.cover`：封面文字（版本、校对、校对说明…逐字）
- `overview.roster`：编成（逐字，含列表）
- `overview.prototypes`：原型（逐字）
- `sections.rules`：阵营规则（块数组）
- `sections.equipment` / `strategic` / `firefight`：`intro` + `items[{name, blocks}]`
- `sections.operatives`：`items[{name, card[], keywords_img, blocks[]}]`（card 为 PDF 内嵌官方卡图）
- `sections.record`：比赛记录表（`tables[].rows[]`，可渲染成可填写表格）

**块**：`{k, text, runs, page}` 或 `{k:"img", role, file, page, w, h}`；`k ∈ h2,h3,p,li,note,faq,update,warn,ref,img`。
**行内样式**：`runs:[[start,end,"nruabi"]]`——n 绿校注 / r 红 / u 紫 / a 橙 / b 粗 / i 斜。

---

## 6. 加一支新队伍

1. 把新 PDF 放进 `zh_team_dir`；
2. `& $py tools/extract_zh.py <文件名片段>`；
3. 看输出的审计行：`异常页 0`，并核对 特工卡/计谋/装备 数量；
4. `& $py tools/build.py <slug>`；
5. `& $py tools/verify.py`。

如果 PDF 版式与现有 48 份不同，改 `extract_zh.py` 的版式规则，**不要**在网页里手写规则文字。

---

## 7. 常见坑

| 现象 | 原因 / 处理 |
| --- | --- |
| 审计报告某页字数不对 | 该 PDF 用了特殊字形或页脚页码；在抽取器里处理，别手改 JSON |
| 特工卡名字识别错 | 卡名在图片里，抽取器用 OCR 识别；核对并清空 `data/ocr-cache.json` 重跑 |
| 图片没出来 | 先跑 `extract_zh.py`（assets 由它导出）；构建脚本会压缩内联 |
| 页面过大 | 单队页应 ≤2.5MB；构建时把卡图压到宽 ≤1100 WebP |
| 战略计谋/交战计谋被合并 | 违规，必须拆成两个板块 |

---

## 8. 出成品前最后一眼

- [ ] `tools/verify.py` 全绿（文本完整性 0 异常、结构完整、站点可打开）
- [ ] 随机打开 3 支队伍：概览/规则/装备/战略计谋/交战计谋/特工/记录表 都在
- [ ] 战略计谋与交战计谋是两个独立板块
- [ ] 抽查一条计谋/能力，和 PDF 原文逐字一致
- [ ] 浅色主题可读；手机宽度不横向溢出
- [ ] 打印菜单能只打某一板块；页眉带来源与免责
- [ ] 页脚免责：非官方 / 版权 GW / 以官方规则为准
