# AGENTS.md · 接手手册（工具优先）

> 这是**工具/工厂**项目：7 支登记队伍都是测试夹具，不要批量生产，不要为了页面好看而重写规则文字。

---

## 0. 三条铁律

1. **正文逐字来自人工汉化 PDF**；不中译中、不总结、不补写、不删减。
2. **英文官方 PDF 用于全身图、特工属性条与可选武器文字版**。武器数值读取 GW PDF 文字层并标明页码。文字版的武器名、模式与规则组合逐项对照精校中文卡面，中文字段写入队伍自己的对照表。
3. **展示层可以设计，内容必须可回溯 PDF**：全身图、悬浮词条、编队、打印都是我方的呈现方式；页面上的每句规则都要能在 PDF 原文找到。

用户明确要求保留：全身图 + 关键词悬浮查询 + 编队；**比赛记录表不要做**。当前阅读体验还要求：**板块/规则组/条目/特工卡均可折叠**、字号层级清晰、编队按每队 PDF 阵营规则适配（数量上限、战团战术、混沌印记等）、特工区可一键切换数据卡。

---

## 1. 首次接手

**如果是 AI 协作者（零基础接手），请先读 `docs/10-零基础接手指南.md`**。这份指南假设你完全不了解项目背景，只有一份 PDF 文件和一台能运行 Python 的电脑。

如果你已经读过零基础指南，或者你是熟悉本项目的开发者：

在仓库根目录先运行 `python -X utf8 tools/tests/test_data.py`。此项只用标准库，无需 PDF、素材或本机配置（总规逐字数据 `data/core/` 与悬浮词条的可复现性也在其中校验）。安装依赖后，用 `python tools/tests/run_all.py` 跑渲染与数据契约，再用 `python tools/build.py raveners` 预览单队。缺图预览和完整验收的区别见 [README](README.md)。

### 完整抽取环境

```bash
# Python 3.10+，安装依赖
python -m pip install -r requirements.txt
```

`config/paths.local.json`（不入库，从 `paths.example.json` 复制后填写）：
- `zh_team_dir`：中文人工汉化小队 PDF 所在目录
- `en_team_dir`：官方英文 PDF 目录（全身图、特工属性、武器表）
- `site_dir`：站点仓库目录（GitHub Pages 克隆，`--push` 时用）
- `core_rules_pdf`：人工汉化总规 PDF（**只有总规出新版、重建悬浮词条时才需要**；日常构建用仓库里的 `data/core/core-rules.json`）

Windows 控制台乱码：`$env:PYTHONIOENCODING='utf-8'`。

---

## 2. 主流程

```powershell
python tools/make_site.py              # 单测 → 中文抽取 → 全身图 → 英文武器表 → 构建 → 自检（--push 发布）
python tools/make_site.py --core       # 总规出新版：在中文抽取后追加总规逐字数据 + 悬浮词条重建，再走后续步骤
```

单独跑：

```powershell
python tools/tests/run_all.py          # 渲染 + 数据契约测试（改 build.py / 数据后必跑）
python tools/extract_zh.py            # PDF -> team.json（含审计 + 本队词条）
python tools/extract_core.py          # 总规 PDF -> data/core/core-rules.json（逐页审计，异常页 0 才通过）
python tools/build_core_terms.py      # 总规逐字数据 -> data/glossary/core-terms.json（悬浮词条，禁止手改）
python tools/extract_art.py           # 英文 PDF -> assets/art-NN.png，写 operatives[].art
python tools/extract_gw_weapons.py    # 英文 PDF 文字层 -> gw-weapons.json
python tools/build.py --all           # -> dist/site
python tools/verify.py                # 核对本次网页、素材与 PDF
python tools/verify.py --quick --team 队名片段   # 试做陌生 PDF：只查这一支，缺图/编队只算警告
python tools/extract_zh.py --force-fallback 队名片段   # 在实验副本执行，会写入队伍数据
```

**任何一步失败就停下修，不带错误继续。改了 build.py 的渲染逻辑，先跑 ① 单测再继续。**

---

## 3. 当前范围

`config/site-teams.json` 登记的 **7 支样例**：raveners / angels-of-death / legionaries / exaction-squad / plague-marines / nemesis-claw / hand-of-the-archon。
**总规数据在范围内**：`data/core/core-rules.json`（总规 v12.1 逐字数据）与 `data/glossary/core-terms.json`（88 条悬浮词条）只服务队伍页的悬浮词条，均由工具生成。
**总规页面仍不在范围**：不生成总规阅读页；总规正文只作词条来源。
不在范围：全部小队、比赛记录表、骰子计分、规则裁决。编队只做 PDF 写明的名单、数量上限、选项与必选关键词适配（含“条件触发的全队必选”和“跨特工某类选项总量上限”两类显式约束）；不做计谋联动/计分等深层合法性校验。

---

## 4. 目录与数据

```
data/teams/<slug>/team.json     正文（逐字）+ 卡图 + overview + 6 板块 + audit + glossary
data/teams/<slug>/builder.json  编队数据（PDF 记录表逐字：特工/选项/装备；v2 加 max/阵营规则选择/特工选择）
data/teams/<slug>/assets/       卡图、插图、art-NN.png（不入库，可重建）
data/teams/_fallback-demo/      版式兜底演示（不入 index）
data/glossary/core-terms.json   悬浮词条（build_core_terms.py 从 core-rules.json 生成，禁止手改）
data/core/core-rules.json       总规 v12.1 逐字数据（extract_core.py 生成；词条原文与页码依据）
data/core/assets/               总规插图导出（不入库，可重建）
config/art-map.json             当前特工名 -> 英文全身图 slug（新增队伍补这里）
config/team-themes.json         官方卡册风视觉主题（每队 accent 强调色 + glyph 徽记字；纯视觉层）
config/paths.local.json         本机路径（core_rules_pdf = 人工汉化总规 PDF；不入库）
```

生成关系：总规 PDF → `tools/extract_core.py` → `data/core/core-rules.json` → `tools/build_core_terms.py` → `data/glossary/core-terms.json` → 页面悬浮词条。总规正文只作词条来源，不生成总规页面。

**官方卡册风（CODEX）**：阵营规则 / 阵营装备 / 战略计谋 / 交战计谋 四个板块**按官方队规 PDF 的牌面规格**做「小卡片」——黑卡头（阵营名橙字 + 板块名白色大字）、灰底卡名条、正文、大阵营纹章水印、虚线卡边；装备/计谋 3 列、规则 2 列，同行等高；规则卡默认收起时卡头显示卡名 chip 作索引。样式集中在 `template/site.css` 末尾的 CODEX 段（v1 基础 + v2 小卡片 + v1.11 可读性修复），章节头有「收起卡片/展开卡片」总开关（`site.js` 绑定 `.codex-fold-all`）。每队强调色/单字徽记在 `config/team-themes.json`（缺省走 default）。

**省力原则（重要）**：视觉优先复用官方现成素材，不手搓——① 阵营徽记从官方 PDF 抽（透明 PNG）；② 卡面材质（卡头黑纸、卡身纸面颗粒）从官方 PDF 抽成小贴图，CSS 直接 `--tex-head` / `--tex-paper` 复用；③ 卡面比例/结构（卡头、卡名条、纸面、虚线切边）按官方牌面来。只有官方 PDF 不可用时才退回 CSS 兜底。工具：`tools/extract_faction_emblem.py`、`tools/extract_card_texture.py`。

**纸面材质质量闸门**：纸面贴图会平铺，抽取块里混进任何深色图案都会变成满卡片重复黑斑。`tools/texture_guard.py` 要求纸面无深色像素、足够亮、亮度波动小；`extract_card_texture.py` 在挑选候选块时拒绝脏块，`build.py` 注入前再验一次，旧脏素材自动忽略并退回 CSS 纸面（`--tex-*` 默认 `none`）。

**深浅色与悬停约定（v1.11）**：深色模式下官方卡面仍是浅纸，卡内文字/注释/行内语义色必须使用纸面调色板（在 `.rule-group-body` / `.item > .fold-body` 上重置变量），不能继承页面的浅色 `--ink`；`--codex-faction-ink` 专供浅纸上的强调文字。通用 `.kt-js` 悬停规则会冲掉卡册深色标题带，改悬停样式后必须确认章节头、规则卡头、条目卡头悬停时仍是深底浅字。水印保持低透明度，只做压纹。

**编队不是“把记录表抄完”就结束（2026-12-21 固化）**：正文、特工卡、关键词、编队是四份独立呈现；必须回看每张特工卡的能力开头、阵营规则和 roster 的“除了……”“最多只能包含……”句子。新增可选字段：`team_choices` 负责条件触发的全队单选（如酏剂师入队→战斗药剂三选一，`required:true` + `show_if_operative`），`limits` 负责跨特工计数上限（如暗光武器最多 2 件，`choices` 列计入的精确装备名）。`tools/builder_audit.py` 会扫描这些原文义务并与 builder 对账；缺声明时 `test_data.py` / `verify.py` 直接报漏项。详见 `docs/07-编队契约与漏项审计.md`。可选自由目标（无固定选项列表）不伪造成下拉项；如未建模必须在交付中说明，不能把“满编人数够了”当成全部规则已完成。

**来源声明必须条件化**：队伍页的页眉、打印页眉、页脚和总目录文案由 `team_source_copy()` / `scan_teams()` 按实际附带的英文素材生成。没有 `art` 与 `gw-weapons.json` 时，禁止写“英文武器表来自 GW 队规”“全身模型图与可切换的武器文字版来自 GW 英文队规”；必须如实写“本页未附 GW 英文素材”。补英文 PDF 后重新跑素材/武器抽取，再让声明恢复。不能补造素材或把中文原卡图冒充官方全身图。

**官方小队模板皮**：`tools/extract_faction_emblem.py` 从各队官方英文队规 PDF 左上角抽取**专属阵营徽记**（透明 PNG → `data/teams/<slug>/assets/faction-emblem.png`，不入库可重建），章节徽记、章节/卡面水印优先用它（官方纹章），缺图自动退回 `team-themes.json` 的单字徽记。徽记配色/来源写在 `faction-emblem.json`（PDF/页码/主色）便于回溯。

**板块与卡片折叠**：进入小队页时**所有顶层板块（含概览）默认全部收起**，`site.js` 不再读取/写入板块折叠缓存；只有用户当次点板块头、导航、搜索或深链时才展开对应板块。`CODEX_FOLD_DEFAULT`（build.py）只控制卡册板块内部各卡片的初始折叠——当前「阵营规则」默认收起（先给新手看卡名索引，点开再读），装备/计谋保持展开速查；章节头「展开卡片/收起卡片」一键全开/全收。打印与无 JS 一律强制展开，内容不丢。

`split_rule_groups()` 按章卡切分，**不要改回「每个标题一张卡」**：h2 是章（「FAQ 与勘误汇总」「标识/指示物」整章一张卡）；`_merge_rule_chapters()` 再把三类「章标题 + 子条目」合成章卡——①章后连续编号条目（战团战术 → 1.猛攻…8.攻城战专家）；②同族标题（钻地 → 钻地1AP）；③关键词章（混沌印记 → 恐虐/狂怒攻势…，章正文含「关键词」且 ≥3 组「关键词+能力」标题）。章卡整行展示、宽屏正文两栏、小节不跨栏；折叠时卡头 chip 显示章名当索引。只改视觉，不改任何规则文字；卡内标题/页码/折叠/悬浮/打印契约保持原样。

块类型：`h2/h3/p/li/note/faq/update/warn/ref/img`。
- `ref` = PDF 条目下的规则解释；模板必须 inline 显示（打印用）。
- `glossary` = 本队 ref 抽出的悬浮词条；与 `data/glossary/core-terms.json` 合并注入页面。
- `art` = 全身图，`extract_art.py` 生成；缺图不致命但要在 verify 警告里看到。

---

## 5. 新增一队

> 只是试做/预览一支陌生 PDF 不必登记，直接按 `docs/10` §6.6 单队命令走；登记进 `site-teams.json` 是「发布整站范围」的意思。

1. PDF 放 `zh_team_dir`，在 `config/site-teams.json` 加一行；
2. 在 `config/art-map.json` 补该队英文 PDF 名 + 特工名→全身图 slug（可先跑 `extract_art.py` 看抽取报告）；
3. `python tools/make_site.py --team <文件名片段>`（只筛选中文抽取，后续步骤仍需全量输入）；
4. 六关：抽取审计 0 异常 → `builder_audit` 编队义务无漏项 → verify 全绿（逐条读警告）→ 名称/词条/全身图核对 → 真实浏览器实测条件必选、上限、存档与复制 → A4 纵/横打印不跨页；
5. 全过再留；队数保持小规模（当前 7 支）。若只有中文 PDF、没有英文官方队规，页面正常生成且页脚/打印/目录必须如实标注“仅中文素材/本页未附 GW 英文素材”，verify 的缺全身图警告不能压掉；补齐英文 PDF 并抽出数据后再恢复完整声明。

**版式不一样**：先看是否触发 fallback（页面会按页呈现），再改 `extract_zh.py` 的版式规则；不要在 JSON/网页手写规则文字。

---

## 6. 验收/常见坑

- 抽取审计异常：改抽取器；禁止手改 team.json 正文。
- 全身图抽错/缺失：`config/art-map.json` 映射或 `extract_art.py` 的选人页匹配；卡图本身才是权威。
- 悬浮词条过多/过少：词条来自 PDF ref 与总规词库；`priority=1` 的通用词建议每节只标一次。
- **总规词条禁止手改**：`data/glossary/core-terms.json` 只能由 `build_core_terms.py` 从 `data/core/core-rules.json` 生成；`test_data.py` 会重建比对，手改必红。要改词条范围/合并规则，改生成器再重跑。
- **总规出新版**：放新 PDF → 改 `config/paths.local.json` 的 `core_rules_pdf` → `python tools/extract_core.py`（看逐页审计 0 异常、版本号自动识别）→ `python tools/build_core_terms.py`（看词条数/分组/priority）→ 单测/`verify.py` → 提交 `core-rules.json` + `core-terms.json`；或直接 `python tools/make_site.py --core`。
- **sha 与页码核对**：`core-rules.json.source.sha256` 是抽取时 PDF 指纹，`verify.py` 会核对配置的 `core_rules_pdf` 是不是同一份；词条 `source.page` 是总规 PDF 实物页码（含封面），新版页码会整体后移，别沿用旧页码。
- 打印发虚：打印必须强制浅色（深色主题变量会把打印变成浅底浅字）。
- 打印跨页：卡片/图/表格/ref 组 `break-inside: avoid`。
- 编队选项对不上：builder 的选项/装备必须来自记录表逐字行；阵营规则选择（战团战术/混沌印记）的选项必须来自阵营规则标题/正文，构建会校验。新队还要人工逐条检查特工卡能力里的全队规则、roster 的跨特工上限；`builder_audit.py` 能发现常见“如果此特工被选择…选择以下…之一”和“最多只能包含 N 件…”措辞，但同义改写、自由文本目标、规则内条件仍须人工走查。UI 拒绝超限选择、必选未完成不显示“已满编”；改这些交互必须用真实浏览器测，不要只测 JSON。
- 新版 PDF 的「FAQ 与勘误汇总」在文末：`extract_zh.py` 已把它从记录表拆到 `sections.rules.blocks` 末尾（页面可读、打印可读）；如果新队看不到 FAQ，检查 `split_faq_from_record` 的触发标题是否仍是「FAQ 与勘误汇总」。
- **打印系统（自适应输出）**：方向用 `data-print-orient`、输出目标用 `data-print-target`（`pdf` 彩色 / `paper` 省墨）驱动打印 CSS；改 `site.css` 打印规则或打印菜单后，必须生成 A4 纵/横各一份，检查跨页截断、近空白页（尤其横向概览）、深色主题打印、无 JS 打印（details 在 HTML 默认 `open`、JS 初始化再收起），以及「纸/PDF」两种模式的底色差异。
- **折叠交互回归**：改 build.py / site.js / site.css 后，必须过手机 390 与桌面 1440 截图，检查板块折叠、特工切换条、编队示例。
- **卡册风视觉回归**：改 CODEX 段 CSS / 章节头 / 卡片结构后，必须看：① 桌面 1440 + 手机 390 四板块展开态（2 列 / 1 列）；② 浅色、深色、跟随系统深色下正文/标题/行内标注/校注/规则说明都清晰可读，卡片纸面无平铺黑斑；③ 每队强调色（章节徽记与烫线）；④ 悬停章节头、规则卡头、条目卡头时仍为深底浅字；⑤ 「收起卡片/展开卡片」总开关与单卡折叠；⑥ 悬浮词条浮层不被卡片样式遮住；⑦ A4 纵/横打印必须压成浅色（黑底章节带打印成白底深字），不跨页、无空白页；⑧ `tools/tests/test_data.py` 校验 `config/team-themes.json`（accent 合法 HEX、glyph 非空）。
- **首屏加载反馈**：进度条真不真取决于构建期写入的 `window.KT_BOOT`（`<img>` 在 gzip 传输流里的位置）。改模板/图片内联逻辑后，必须在 DevTools Slow 3G 下看：百分比单调上涨、阶段文案从「连接/接收/解析」走到 100%、无 JS 不显示、打印不出现。`tools/verify.py` 会核对 `KT_BOOT.imgs` 与实际图片数，缺了会报错/警告。
- **图像 OCR 不是硬依赖**：卡名/关键词条 OCR 使用 Windows WinRT；WinRT 绑定或中文识别语言缺失时只能得到空 OCR。`ocr_image()` 必须返回空文本继续抽取，不能把整支正常文本 PDF 误判为版式兜底；卡名识别失败时，在卡数与完整 roster 名单数一致的情况下按同一 PDF 编成清单顺序回填。**名称冲突**：同一 PDF 的 roster/正文/FAQ/卡面关键词相互吻合时，不让人工记录表里的异体字用模糊匹配覆盖卡面原名；记录表原行保留在 `record.tables` 不回写，页面/编队采用卡名核对后的名字。回归测试见 `test_extract.py`。
- **换版式兜底**：`extract_zh.py --force-fallback` 可生成演示；页面应有提示条、按页渲染、不丢字**也不丢图**（文字块与 `fig-*.png` 插图按页序保留，构建时统一压成 WebP）。兜底 slug 由文件名 ascii 化：撞正式队伍加 `-fallback`，两份不同兜底 PDF 撞名加来源短哈希（`tools/fallback_slug.py`，绝不静默覆盖；同一 PDF 重抽幂等）；页面显示名会去掉文件名前导 ASCII 前缀。改这里跑 `tools/tests/test_extract.py`。

---

## 7. 出成品前

- [ ] `tools/verify.py` 全绿（0 错误；警告逐条看过）
- [ ] 6 板块（概览含编队工具），战略/交战略独立
- [ ] 折叠：进入小队页所有顶层板块（含概览）默认全部收起、不恢复上次状态；导航「展开/收起」、深链/搜索跳转自动展开；打印内容完整
- [ ] 官方卡册风：四板块桌面/手机/深色截图看过，强调色生效，收起卡片总开关正常，打印强制浅色
- [ ] 所有有英文 PDF 映射的登记特工全身图全部显示、无破图、手机不溢出；中文-only 队伍的缺图已在 verify 逐条说明
- [ ] 首屏加载反馈：慢网下有百分比/阶段/已载入图片数，进度不倒退，解析完才 100% 并淡出；无 JS 不显示、打印隐藏
- [ ] 悬浮词条：抽 10 条与 JSON/PDF 原文一致；打印时不影响排版
- [ ] 总规数据：`extract_core.py` 审计 0 异常；`core-terms.json` 由 `build_core_terms.py` 重新生成无差异（单测重建比对）；`verify.py` 无 `[总规]` 错误
- [ ] 编队：可满编、数量上限/可重复、战团战术/混沌印记、选项互斥、条件必选的显示/清除/必选标记、跨特工上限的计数/拒绝/读档清理、复制与打印摘要、刷新保留；旧六队编队行为无回归
- [ ] 来源声明：`team_source_copy` 与实际 art/gw-weapons 一致；仅中文素材队伍页脚、打印页眉、总目录均有如实说明/标记
- [ ] 特工区：切换条吸顶、上一张/下一张、手风琴一次一张、深链展开正确
- [ ] A4 纵向/横向各打一份：无跨页截断、无空白页；打印到纸/保存为 PDF 两种输出目标都试；无 JS 打印内容完整
- [ ] fallback 演示页能渲染、有提示条、文字与插图都在
- [ ] 陌生 PDF 试做：按 docs/10 §6.6 走一遍「放 PDF → extract → build → 打开」，识别成功出六板块版，识别失败出按页版（都不白屏）
- [ ] 页面不再出现「比赛记录表」
- [ ] 仓库无旧文件/无生成物
