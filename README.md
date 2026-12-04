# 人工汉化规则 · 美化工具（kt-helper）

> **输入**：人工汉化小队规则 PDF（汉化组精校，文字唯一来源）。
> **输出**：好看、好查、可交互、可打印的单文件网页阅读版。
> **定位**：工具/工厂本身是产品；5 支样例队伍只是测试夹具，不批量铺产。

## 快速开始（克隆后 3 步）

```bash
# ① 安装依赖（Python 3.10+）
pip install -r requirements.txt

# ② 配置本机路径
cp config/paths.example.json config/paths.local.json
#    编辑 paths.local.json：zh_team_dir = 中文人工汉化 PDF 所在目录
#    （en_team_dir 可选，用于从官方英文 PDF 抽全身模型图）

# ③ 构建
python tools/make_site.py
```

构建完成看 `dist/site/index.html`（浏览器直接打开，断网可用）。

**发布线上**：`python tools/make_site.py --push`（需要 `site_dir` 指向一个 git 仓库，如 GitHub Pages）。

---

## 给 AI 协作者（先读 AGENTS.md）

**如果你是 AI 接手这个项目**：读 `AGENTS.md`（操作手册，含铁律/流程/验收清单）→ 读 `docs/00-定位与红线.md`（为什么这样设计）→ 跑 `python tools/tests/run_all.py` 确认环境正常。

三条铁律（违反任何一条 = 返工）：
1. **正文逐字来自人工汉化 PDF**，不中译中、不总结、不补写、不删减。
2. **英文官方 PDF 只取全身美术**，规则文字一律禁止来自英文版。
3. 展示层可以设计（全身图/悬浮/编队/打印），但页面规则内容必须能回溯到 PDF 原文。

---

## 新增一队（唯一需要人工的事）

1. PDF 放进 `zh_team_dir`
2. `config/site-teams.json` 加一行 `{"slug": "新队-slug", "pdf": "文件名.pdf"}`
3. `config/art-map.json` 补该队英文 PDF 名 + 特工名映射（可选，用于全身图）
4. `python tools/make_site.py --team 文件名片段`
5. 过四关：审计 0 异常 → verify 全绿 → 抽查（悬浮/全身图/编队）→ 打印 A4 纵/横不跨页
6. `python tools/make_site.py` 全量重建

**加队伍不需要改任何 Python 代码**（slug 映射从 site-teams.json 动态读取）。

---

## 功能（不是 PDF 复刻）

| 功能 | 说明 |
| --- | --- |
| 全身模型图 | 每名特工大幅官方立绘（英文 PDF 只取美术，规则文字 100% 中文） |
| 关键词悬浮 | 正文规则关键词悬停/点按出逐字原文 + 来源页码；不写"人话总结" |
| 规则说明 inline | 条目下方逐字规则解释，打印也保留 |
| 编队 | 领袖+队员、武器选项、装备勾选、复制摘要、本机保存 |
| 打印 | A4 纵/横可选，整卡/图/表格不跨页 |
| 版式兜底 | 新 PDF 版式识别失败 → 按页呈现全部文字 + 提示，不崩溃 |
| 逐字审计 | 逐页 Counter 比对，page_char_mismatch = 0 |
| 单测 | 13 项渲染回归 + 5 组数据契约（含历史 bug 用例） |

比赛记录表已按用户要求移除（数据仅作编队/校验来源）。

---

## 当前样例（5 支夹具）

| slug | 队伍 | 版式 |
| --- | --- | --- |
| raveners | 蛇虫 | 常规 |
| angels-of-death | 死亡天使 | 常规 + 多领袖 |
| legionaries | 军团 | 常规 + 多领袖 |
| exaction-squad | 强征小队 | 大卡版式 |
| plague-marines | 瘟疫战士 | 常规 |

---

## 命令速查

```bash
python tools/make_site.py                  # 全管道：单测→抽取→全身图→自检→构建
python tools/make_site.py --push          # 同步并推送站点仓库
python tools/make_site.py --skip-extract  # PDF 未更新，只重建
python tools/make_site.py --team 瘟疫战士   # 只处理一队
python tools/tests/run_all.py             # 只跑测试（13 渲染 + 5 数据契约）
python tools/verify.py                    # 只跑数据自检（--quick 跳过 PDF 比对）
python tools/extract_zh.py --force-fallback 队名  # 生成版式兜底演示
```

---

## 目录

```
config/    paths.local.json（本机路径，不入库）· site-teams.json（队伍清单）· art-map.json（全身图映射）
data/      teams/<slug>/team.json + builder.json + assets/ · glossary/core-terms.json
tools/     make_site.py（总管道）· extract_zh.py · extract_art.py · verify.py · build.py · publish_site.py · tests/
template/  site.css · site.js · overlays.html · team.html.tpl · index.html.tpl
docs/      00 定位 / 01 数据规范 / 02 抽取校验 / 03 关键词打印 / 04 验收清单 / 05 构建发布 / 06 版式兼容
```

## 数据契约（详见 docs/01）

- `team.json`：逐字正文 + 7 板块 + audit + glossary（本队词条）
- `builder.json`：编队数据（记录表逐字：特工/选项/装备）
- `core-terms.json`：总规词条 86 条（悬浮查询）
- `art-NN.png`：全身图 44 张（新增队伍跑 extract_art.py）

## 质量闸门

1. 逐字：审计 0 异常 + verify 独立核对
2. 结构：7 板块齐全（编队替代记录表）
3. 新功能：全身图无破图 / 悬浮词条逐字 / 编队与 PDF 记录表一致
4. 打印：A4 纵/横无跨页截断
5. 兜底：fallback 渲染 + 提示条
6. 干净：无旧文件/生成物

## 红线

1. 正文逐字来自人工汉化 PDF；不中译中、不总结、不补写、不删减。
2. 英文官方 PDF 只用于全身美术。
3. 战略/交战计谋分开。
4. 悬浮和 inline 规则说明都不能编造。
5. 展示可设计，内容必须回溯 PDF。

## 版权

官方规则与美术版权归 Games Workshop；人工汉化文本版权归原汉化校对者。非官方、个人学习用途；正式比赛以官方规则为准。仓库不存原始 PDF（`assets/` 为构建生成物，可重建）。
