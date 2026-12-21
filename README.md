# 人工汉化规则 · 美化工具（kt-helper）

把人工汉化小队规则 PDF 制成可离线打开的单文件网页，供查词、编队与 A4 打印。页面提供折叠阅读、字号层级、关键词悬浮、全身图、按每队 PDF 阵营规则适配的编队工具、特工区吸顶切换条，以及打印/导出 PDF 自适应（彩色 PDF / 省墨纸张两种输出目标，自动展开折叠、隐藏按钮、强制浅色）。阵营规则 / 阵营装备 / 战略计谋 / 交战计谋四个板块采用**仿官方规则卡册的牌面设计**：黑底烫字章节带、每队专属强调色与徽记字、纸面工程纹与阵营水印、两列牌面卡，并支持「收起卡片 / 展开卡片」一键切换（视觉主题在 `config/team-themes.json`，只影响外观、不改规则文字）。单文件页较大，首屏另有真实加载进度（百分比 + 正在加载什么 + 预计剩余时间），无 JS 与打印时自动隐藏。仓库当前登记七支队伍；原始 PDF、卡图和全身图由使用者在本机准备。

## 对 AI 协作者的零基础指南

如果这是你第一次接手本项目，**请先阅读 `docs/10-零基础接手指南.md`**。这份指南假设你完全不了解项目背景，只有一份 PDF 文件和一台能运行 Python 的电脑。它会带你从零开始，用最短路径做出第一个美化版网页。

---

## 克隆后的第一条命令

在仓库根目录，用 Python 3.10+ 运行：

```bash
python -X utf8 tools/tests/test_data.py
```

看到「数据契约测试全部通过」且退出码为 0，即可确认仓库中的队伍、编队、词条和索引数据通过结构检查。这一步只用 Python 标准库，无需联网、安装依赖、配置路径或提供 PDF。

---

## 对 AI 协作者的快速开始（3 步）

如果你是 AI 协作者，想快速验证项目能跑（仓库不含 PDF，示例文件名只是示意；手上有哪份汉化 PDF 就用哪份，异版式按[零基础指南 §6.6](docs/10-零基础接手指南.md) 走）：

1. **准备一份 PDF**（例如：`蛇虫 官中修订版 v11.3.pdf`）
2. **复制 `config/paths.example.json` → `config/paths.local.json`**，填写 `zh_team_dir` 指向 PDF 所在目录
3. **运行**：
   ```bash
   python tools/extract_zh.py "蛇虫 官中修订版 v11.3"
   python tools/build.py raveners
   ```
4. **打开** `dist/site/raveners.html` 预览网页

详细指南见 `docs/10-零基础接手指南.md`。

---

## 用样例预览一个网页

在 Python 虚拟环境中安装依赖并运行下列命令。Windows PowerShell 如遇子进程输出乱码，先运行 `$env:PYTHONIOENCODING='utf-8'`。

```bash
python -m pip install -r requirements.txt
python tools/tests/run_all.py
python tools/build.py raveners
```

用浏览器打开 `dist/site/raveners.html`，试试顶栏字号、板块折叠/展开全部、点按词条打开释义窗、特工区切换条与编队选项。未生成本地图片时，构建会列出缺少的素材；可预览文字与交互。逐字核对、卡图和打印质量须在准备好源 PDF 后另行验收。

## 只有一份新的汉化 PDF？

不用改代码：把 PDF 放进中文目录、填好 `config/paths.local.json` 的 `zh_team_dir`，然后

```bash
python tools/extract_zh.py "队名片段"   # 输出里会给出 <slug>
python tools/build.py <slug>            # -> dist/site/<slug>.html
```

版式能识别时直接出六板块美化版；认不出时自动转「按页阅读」美化版（文字 + 插图 + 词条浮层 + 折叠 + 打印都在，不会白屏）。完整判断标准与零基础提示词见[零基础接手指南 §6.6](docs/10-零基础接手指南.md)，兜底机制见[版式兼容与兜底](docs/06-版式兼容与兜底.md)。

## 从 PDF 重建完整站点

1. 准备与[队伍清单](config/site-teams.json)文件名相符的人工汉化 PDF，以及与[全身图映射](config/art-map.json)相符的 GW 官方英文 PDF。
2. 复制 [paths.example.json](config/paths.example.json) 为同目录的 `paths.local.json`，填写本机绝对路径。`zh_team_dir` 指向中文目录，`en_team_dir` 指向英文目录。发布时另填 `site_dir`，指向已克隆且有推送权限的站点仓库；总规出新版、要重建悬浮词条时，另填 `core_rules_pdf` 指向人工汉化总规 PDF。
3. 安装上节依赖后，运行 `python tools/make_site.py`。流程依次执行单测、中文抽取、全身图和英文武器表抽取、网页构建、PDF 与产物校验。通过后打开 `dist/site/index.html`。需要发布时再运行 `python tools/make_site.py --push`。

常用命令：

| 命令 | 作用 |
| --- | --- |
| `python tools/build.py <slug>` | 从现有 JSON 和本地素材渲染单队页 |
| `python tools/make_site.py --skip-extract` | 仅跳过中文数据抽取，后续英文抽取和 PDF 校验仍会执行 |
| `python tools/make_site.py --team 瘟疫战士` | 按文件名片段筛选**中文抽取**，后续步骤仍处理登记队伍 |
| `python tools/make_site.py --core` | 总规出新版：在中文抽取后追加总规逐字数据与悬浮词条重建，再走完整流程 |
| `python tools/extract_core.py` | 总规 PDF → `data/core/core-rules.json`（逐页审计，异常页必须为 0） |
| `python tools/build_core_terms.py` | 总规逐字数据 → `data/glossary/core-terms.json`（悬浮词条，禁止手改） |
| `python tools/verify.py --quick` | 在配置好的工作区检查数据、素材及站点，跳过逐页 PDF 重比对 |

## 内容来源与协作

- 中文正文、原卡和编队选项逐字取自人工汉化 PDF。战略计谋与交战计谋分开，规则说明随正文打印，比赛记录表只作编队数据来源。编队并入概览「编成」：数量上限/可重复、战团战术、混沌印记等选择都来自 PDF 原文；条件触发的全队必选与跨特工数量上限也建模并在界面执行，不做记分或深层规则裁决。规则清单与漏项检查见 [编队契约与漏项审计](docs/07-编队契约与漏项审计.md)。
- 来源声明按实际素材生成：仅有中文 PDF 的队伍不会在页眉、打印或目录中声称拥有 GW 全身模型图/武器文字版；原始 PDF 与素材由使用者提供，仓库不伪造或内嵌版权文件。
- 悬浮词条来自人工汉化总规 v12.1：`tools/extract_core.py` 逐字抽取 140 页到 `data/core/core-rules.json`（逐页审计异常 0 页），`tools/build_core_terms.py` 生成 88 条 `data/glossary/core-terms.json`（原文 + 页码）。总规正文只作词条来源，不生成总规页面；两份 JSON 均由工具生成，禁止手改。
- 武器默认显示中文原卡。展开文字版可阅读精校卡面的武器名、射击模式和规则，攻击、命中、伤害可通过 GW 原卡页码核对。新增武器配置时，在队伍目录的 `weapon-names-zh.json` 按特工和完整武器名登记对应中文，在 `weapon-rules-zh.json` 登记规则组合。构建会报告缺失的对照。
- 维护范围以[队伍清单](config/site-teams.json)为准。新增样例、抽取审计、版式兜底与发布前验收见[协作者手册](AGENTS.md)。

官方规则与美术版权归 Games Workshop，人工汉化文本版权归原汉化校对者。本项目为非官方个人学习工具，正式比赛以官方规则为准。
