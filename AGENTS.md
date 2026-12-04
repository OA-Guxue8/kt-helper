# AGENTS.md · 接手手册（工厂模式）

> 记住一句话：**这是工厂，不是批量生产车间。**
> 先把流水线做对、做干净；生成出来的页面自然就正确。

---

## 0. 项目是什么

**输入**：一份已由汉化组**人工精校**的小队规则 PDF（`人工汉化小队规则大全/<队名> 官中修订版 vX.Y.pdf`）。
**输出**：单文件、断网可用的美化阅读页（A4 可打印）。

**当前维护范围**：`config/site-teams.json` 里登记的 **5 支样例队伍**。
**不预生成、不批量铺开**：每加一支队伍都要走完"抽取→审计→抽查→打印"四关再加下一支。

**已明确不做**：
- 规则解释/新手人话/中译中/英文版比对（正文只逐字搬 PDF）
- 总规（核心规则）页面（当前不在范围；先保证队伍流水线质量）
- 骰子、计分、对局状态机、规则裁决、编队合法性

---

## 1. 环境

```powershell
$py = "G:/文档/ai/202610/KT/kt-assistant-build/.venv/Scripts/python.exe"
& $py -m pip install pymupdf pillow
```

本机路径在 `config/paths.local.json`（不入库）：`zh_team_dir`=PDF 资料目录，`site_dir`=站点仓库。
控制台中文乱码：`$env:PYTHONIOENCODING='utf-8'`。

---

## 2. 主流程（一条命令）

```powershell
& $py tools/make_site.py                     # 抽取登记的队伍 → 自检 → 构建
& $py tools/make_site.py --team 瘟疫战士      # 只处理一队
& $py tools/make_site.py --skip-extract      # 只重新排版/构建
& $py tools/make_site.py --push              # 构建后发布
```

内部等价于：

```powershell
& $py tools/extract_zh.py        # config/site-teams.json 登记的 PDF → data/teams/*/team.json
& $py tools/verify.py            # 逐字核对 + 结构 + 素材 + 站点
& $py tools/build.py --all       # → dist/site/
```

**任何一步失败就停下修，不许带着错误继续生产。**

---

## 3. 红线

1. **逐字**：页面每句规则都能在对应 PDF 原文里找到；审计异常必须为 0。
2. **不改写**：不中译中、不新手人话、不总结、不补写、不删减。
3. **不用英文版**：不比对、不覆盖、不"校正"中文。
4. **计谋分开**：战略计谋、交战计谋是两个独立板块。
5. **关键词说明要落地**：每条计谋/装备/特工卡/规则条目下面的 ref 说明必须**正常字号完整显示、打印可见**（不要 tooltip/折叠）。
6. **打印不截断**：卡片、图片、记录表、标注块不能被分页切成两半。
7. **项目要干净**：不用的旧文件立即删；生成物（assets/dist/ocr 缓存/_probe）不入库。

---

## 4. 目录

```
kt-helper/
├─ AGENTS.md / README.md
├─ config/paths.local.json      本机路径（不入库）
├─ config/site-teams.json       ★ 当前维护的样例队伍（slug + PDF 文件名）
├─ docs/                        00 定位 / 01 数据 / 02 抽取校验 / 03 关键词与打印 / 04 验收 / 05 构建发布
├─ data/teams/<slug>/team.json  逐字数据（入库）
├─ data/teams/<slug>/assets/    卡图/插图原图（不入库，可由 PDF 重建）
├─ tools/
│   ├─ make_site.py             ★ 一条命令
│   ├─ extract_zh.py            ★ PDF → JSON（逐页审计）
│   ├─ verify.py                ★ 与 PDF 逐字核对 + 站点自检
│   ├─ build.py                 ★ JSON + template → dist/site
│   └─ publish_site.py          同步/推送站点仓库
├─ template/                    页面模板（HTML/CSS/JS）
└─ dist/site/                   成品（不入库）
```

---

## 5. 数据结构（详见 docs/01）

`team.json`：`meta / source / overview / sections{rules,equipment,strategic,firefight,operatives,record} / audit`。

块：`{k,text,runs,page}` 或 `{k:"img",role,file,page,w,h}`；`k ∈ h2,h3,p,li,note,faq,update,warn,ref,img`。
- `ref` = 该条目用到的**武器规则/关键词解释**（PDF 原文），模板必须把它们放在条目屁股底下完整显示。
- `runs` = 行内样式区间：n 绿校注 / r 红 / u 紫 / a 橙 / b 粗 / i 斜。

---

## 6. 新增一支队伍

1. 把 PDF 放进 `zh_team_dir`；
2. 在 `config/site-teams.json` 加一行 `{"slug":"...","pdf":"文件名.pdf"}`；
3. `& $py tools/make_site.py --team <文件名片段>`；
4. 看审计：`异常页 0`；核对 特工卡 / 计谋 / 装备 数量；
5. `& $py tools/verify.py` 全绿；
6. 打开页面抽查规则原文，再打一份 A4（纵向+横向）确认不跨页截断；
7. 四关都过，再考虑把它留在 site-teams.json 里。

**版式差异大时改 `extract_zh.py` 的版式规则，不要在网页或 JSON 里手写规则文字。**

---

## 7. 常见坑

| 现象 | 原因 / 处理 |
| --- | --- |
| 审计有异常页 | 特殊字形/页码/双栏；改抽取器，别手改 JSON |
| 卡名识别错 | 卡名只在图片里，用 OCR 定标签；删 `data/ocr-cache.json` 重跑；卡图本身才是权威 |
| 大卡版式（强征/恐惧突袭等）卡头被裁 | 页面渲染裁图逻辑：按深色姓名条定位、下边界留到能力文字上方；改完对比卡图 |
| 图片缺失 | 先跑 extract（assets 由它导出）；构建会自动找同 stem 的 .png/.jpeg |
| 打印跨页截断 | 检查是否给卡片/图片/表格加了 break-inside: avoid，见 docs/03 |
| 关键词说明没显示 | 检查 ref 块是否被模板折叠/隐藏；必须完整可见 |

---

## 8. 出成品前最后一眼

- [ ] `tools/verify.py` 全绿
- [ ] 5 支队伍都开了：7 板块齐全，战略/交战略两个独立板块
- [ ] 每条计谋/装备/特工下面能看到「规则说明」（ref 原文）
- [ ] 随机抽 3 条和 PDF 原文逐字比对
- [ ] A4 纵向、横向各打一份：无卡片/图片/表格跨页切断、无空白页
- [ ] 手机宽度不横向溢出；浅色主题可读
- [ ] 记录表可填写、刷新保留
- [ ] 页脚免责：非官方 / 版权 GW / 以官方规则为准
- [ ] 仓库里没有不用的旧文件、没有生成物
