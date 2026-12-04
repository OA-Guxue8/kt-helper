# 人工汉化规则 · 美化工具（kt-helper）

> 输入：**人工汉化小队规则 PDF**（汉化组人工精校，文字唯一来源）。
> 输出：好看、好查、可交互、可打印的网页阅读版。
> 定位：**工具/工厂本身是产品**；当前只维护 **5 支样例队伍** 作为测试夹具，不批量铺产。

---

## 它比 PDF 多做什么（不是一比一复刻）

- **全身模型图**：每名特工配大幅官方立绘（美术取自官方英文 PDF，**仅美术**；规则文字 100% 来自中文人工汉化 PDF）。
- **关键词悬浮查询**：正文里的规则关键词/武器规则/装备/行动词条，桌面悬停、手机点按即出**逐字原文 + 来源页码**；不写"人话总结"。
- **规则说明落在条目屁股底下**：每条计谋/装备/特工卡末尾，把该条用到的规则解释逐字列成「规则说明」；打印也保留（没有悬浮时照样能读）。
- **编队（roster builder）**：选领袖 + 队员、武器选项、阵营装备与通用装备，满编校验、一键复制编队摘要、本机保存。
- **比赛记录表已移除**：按用户要求不再做填表；记录表数据只作为编队/校验来源。
- 打印：A4 纵向/横向可选，卡片/全身图/规则说明/表格不跨页。
- 逐字审计：抽取器逐页比对 PDF 文本层，`page_char_mismatch` 必须为 0。
- **版式兜底**：换一版 PDF 导致版式识别失败时，自动"按页阅读"呈现全部文字并提示，不崩溃、不丢内容。

---

## 一条命令

```powershell
$py = "G:/文档/ai/202610/KT/kt-assistant-build/.venv/Scripts/python.exe"

& $py tools/make_site.py            # 抽取 -> 全身图 -> 自检 -> 构建
& $py tools/make_site.py --push     # 再同步并推送到站点仓库
& $py tools/make_site.py --skip-extract   # PDF 没更新、只重建
& $py tools/make_site.py --team 瘟疫战士    # 只处理一队
```

汉化组更新流程：放新 PDF 到资料目录 → `config/site-teams.json` 改一行文件名 → `make_site.py` → 看审计/抽样/打印 → 发布。**一次只加一队。**

---

## 当前样例（5 支，测试夹具）

| slug | 队伍 | 版式 |
| --- | --- | --- |
| raveners | 蛇虫 | 常规 |
| angels-of-death | 死亡天使 | 常规 + 多领袖选项 |
| legionaries | 军团 | 常规 + 多领袖选项 |
| exaction-squad | 强征小队 | 大卡版式（页面渲染裁卡头） |
| plague-marines | 瘟疫战士 | 常规 |

---

## 数据契约

- `data/teams/<slug>/team.json`：逐字正文 + 卡图 + 本队关键词词条（`glossary`）。
- `data/teams/<slug>/assets/art-NN.png`：全身模型图（`operatives[].art` 引用）。
- `data/teams/<slug>/builder.json`：编队数据（PDF 记录表逐字选项、装备、通用装备）。
- `data/glossary/core-terms.json`：总规逐字词条（悬浮查询用；不做总规页面）。
- `data/teams/_fallback-demo/team.json`：版式兜底演示（不在总目录）。
- `config/art-map.json`：当前特工名 → 英文版全身图文件映射（新增队伍时补）。

---

## 质量闸门

1. **逐字**：抽取审计 0 异常；`verify.py` 与 PDF 全文独立核对；每块必须是对应页原文。
2. **结构**：7 板块齐全；战略/交战独立；特工卡/装备/计谋数量与 PDF 一致。
3. **新功能**：全身图 44/44 无破图；悬浮词条逐字且带来源；编队数据来自 PDF 记录表逐字；比赛记录表不出现。
4. **打印**：A4 纵/横各打一次，卡片/全身图/规则说明/表格不跨页。
5. **兜底**：fallback 页面可渲染、有提示条、不丢字。
6. **干净**：旧东西立即删；assets/dist/缓存/演示不入库。

---

## 红线

1. 正文**逐字**来自人工汉化 PDF；不中译中、不总结、不补写、不删减。
2. 英文官方 PDF **只用于全身美术**，任何规则文字不得取自英文版。
3. 战略计谋、交战计谋分开。
4. 关键词说明：屏幕有悬浮逐字原文，打印有 inline 规则说明，二者都不能编造。
5. 展示层可以设计（艺术图/悬浮/编队/打印），但页面出现的规则内容必须能回到 PDF 原文。

---

## 目录

```
config/  paths.local.json（本机路径）· site-teams.json（工厂订单）· art-map.json（全身图映射）
data/    teams/<slug>/team.json · builder.json · assets/art-*.png · glossary/core-terms.json
tools/   make_site.py · extract_zh.py · extract_art.py · verify.py · build.py · publish_site.py
template/  site.css/site.js/overlays.html/team.html.tpl/index.html.tpl
docs/    00 定位 / 01 数据 / 02 抽取 / 03 关键词与打印 / 04 验收 / 05 构建发布 / 06 版式兼容
```

---

## 版权

官方规则与美术版权归 Games Workshop；人工汉化文本版权归原汉化校对者。本项目非官方、个人学习用途，正式比赛以官方规则为准。仓库不存 PDF 与美术素材（`assets/` 入库仅本次生成，可重建）。
