# KT 队伍辅助生成体系 · kt-helper

> 以 GW 官方英文规则为审校基准，结合玩家提供的中文资料作为翻译参考，生成可查阅、可选人配装的 Kill Team 队伍指南。中文原文无可核英文依据时不自行中译中、不猜补；按可追溯来源展示并标明版本。

**本项目是一套可审计的队伍指南制作体系。** 先保证完整、清晰地阅读小队资料；GW 英文是审校依据，中文资料是翻译参考。无证据的规则文本不猜、不改写成另一个中文解释。模板复用的是交互骨架，不代表各队规则已经核验或可一键套用。

---

## 1. 交付什么

| 产物 | 说明 |
| --- | --- |
| `data/teams/<slug>/team.json` | 一支小队的结构化数据与来源状态（中文只能标注原来源，不冒充GW核证） |
| `dist/<slug>.html` | 生成的单文件离线页：手机/电脑直接打开，可发给朋友 |
| `glossary/` | 与队伍无关的关键词词典（武器规则、通用规则、行动、状态） |
| `template/` | 唯一的页面模板，数据换、模板不动 |
| `tools/` | 抽取、校验、渲染脚本 |

## 2. 功能边界（写死，不扩项）

只做五件事：

1. **选人**：编成合法性（领袖/队员数量、唯一 vs 可重复、版本变化带来的限制）
2. **选装**：每个特工的武器与选项互斥组，含固定组合
3. **配装**：装备选择、首要/次要战术、编队摘要（可复制/可打印）
4. **查询跳转**：搜索、锚点、卡与规则互链
5. **关键词浮层**：炉石/守望先锋式 —— 悬停或点按 → 人话解释 → 完整条文 → 来源

明确不做：骰子、伤害结算、VP 计分、对局流程状态机、规则自动裁决、联网。

> 新增需求先对照本节。不在白名单里的，一律另立项目，不塞进这里。

## 3. 工作流

```
人工汉化版小队 PDF
  → tools/extract_*.py      拆页 / 抽文本 / 抽颜色语义 / 抽内嵌卡图
  → AI 按 schema 填 team.json
  → tools/validate.py       schema 校验 + 完整性检查 + 中英差异清单
  → 人工只校对差异清单
  → tools/build.py          team.json + template → dist/<slug>.html
  → docs/04-验收清单.md 逐条打勾
```

**"自动"的边界是半自动。** PDF 进、成品出、零校对的全自动不现实也不安全：数值错一位比没做更糟。

## 4. 目录

```
kt-helper/
├─ README.md
├─ .gitignore
├─ config/
│   ├─ paths.example.json        本机路径模板（复制为 paths.local.json，不入库）
│   └─ paths.local.json          你的路径（已忽略）
├─ docs/
│   ├─ 00-需求与边界.md          需求规格、决策记录、失败原因复盘
│   ├─ 01-数据规范.md            team.json 字段字典与约定
│   └─ 04-验收清单.md            每支队必须过的检查项
├─ schema/
│   └─ team.schema.json          数据规范（JSON Schema，v0.1 草案）
├─ glossary/                     共享词典（与队伍无关）
├─ template/                     页面模板（唯一的）
├─ tools/                        脚本
├─ data/teams/<slug>/            team.json（入库）；assets/raw（忽略）
└─ dist/                         生成成品（含官方美术，忽略）
```

## 5. 怎么分享

**线上地址：https://oa-guxue8.github.io/kt-helper-site/**（完整版，含模型全身图；页脚有免责声明）

| 对象 | 给什么 | 怎么给 |
| --- | --- | --- |
| 新手朋友 | `dist/<slug>.html` 单文件（约 2 MB，含全身模型图） | 微信/网盘直接发，双击即开，断网可用 |
| 不想传文件 | 公开站链接 | 微信里直接点开，手机/电脑都适配 |
| 会折腾的朋友 | 本仓库 | 他们按 `docs/01` + `docs/03` 自己做下一支队 |

```powershell
# 完整版（含全身模型图，默认）
python tools/build.py raveners

# 轻量版（无美术，仅当需要极小体积时）
python tools/build.py raveners --no-art

# 一条命令：重建所有队 + 总目录 + 同步 + 推送
python tools/publish_site.py --push
```

完整部署/微信注意事项见 [docs/05-分享与部署](docs/05-分享与部署.md)。

## 6. 版权边界

官方美术与官方文本版权归 Games Workshop。

- 本仓库**不存原画**：`assets/` 与 `dist/` 已 gitignore，可随时用 `tools/` 从原始 PDF 重新抽取
- 个人与本地桌面使用没有问题
- **公开站默认含官方美术**，页面内嵌免责声明：非官方、不盈利、版权归 GW、侵权即删；正式比赛以官方规则为准
- 如需完全稳妥，可用 `--no-art` 生成无美术版

## 7. 当前状态

| 阶段 | 产物 | 状态 |
| --- | --- | --- |
| 需求与边界 | `docs/00-需求与边界.md` | ✅ 已定稿 v1 |
| 数据规范 | `schema/team.schema.json`、`docs/01-数据规范.md` | 🟡 草案 v0.1（已用蛇虫验证） |
| 验收清单 | `docs/04-验收清单.md` | ✅ 已定稿 |
| 页面模板 | `template/` | ✅ v0.1（官方设计语言，手机/桌面自适应） |
| 抽取流程 | `docs/03-抽取流程.md`、`tools/extract_team.py` | ✅ v0.1 已跑通 |
| 素材管线 | `tools/prepare_assets.py` | ✅ 立绘 / 官方原卡 / 示意图 + 哈希清单 |
| 渲染器 | `tools/build.py` | ✅ schema 校验 + 单文件输出 |
| 队伍：蛇虫 Raveners | `data/teams/raveners/team.json` → `dist/raveners.html` | ✅ 6 特工 / 8 计谋 / 19 装备 / 14 条更新 |
| 队伍：死亡天使 Angels of Death | `data/teams/angels-of-death/team.json` → `dist/angels-of-death.html` | ✅ 9 特工（3 领袖）/ 8 计谋 / 8 战术 / 8 选项组 / 29 条更新 |
| 全身图抽取工具 | `tools/extract_fullbody.py` | ✅ 从官方选人页批量抽取（含 mask 异常兜底） |
| 数据卡版式 | 全身模型图（选人页抽取）+ 武器表 + 能力 | ✅ 已替换原卡头半身图 |
| 编队工具 | 领袖多选一 + 武器选项组 + 装备 + 摘要 | ✅ 支持选项组（死亡天使的军士配装） |
| 关键词词典 | `glossary/` 26 条 | 🟡 覆盖蛇虫，待随队伍扩展 |
| 公开站 | `dist/site` + `tools/publish_site.py` | ✅ https://oa-guxue8.github.io/kt-helper-site/（含美术 + 免责声明） |
| 武器选项组 | `selection.option_groups` + 编队「配装」区 | ✅ 死亡天使 8 组（含固定组合） |
| 第三支队验证 | 探路者 / 军团（多形态或载具） | ⬜ 下一步 |
| 批量 48 队 | — | ⬜ |

## 8. 快速开始

```powershell
# 1. 复制本机路径配置（不入库）
Copy-Item config/paths.example.json config/paths.local.json

# 2. 抽取一支队（PDF → raw/，保留颜色语义与内嵌图）
python tools/extract_team.py raveners

# 3. 整理素材（raw/ → assets/ + manifest.json）
python tools/prepare_assets.py raveners

# 4. 校验并渲染单文件成品
python tools/build.py raveners      # -> dist/raveners.html
```

模板与数据分离：改样式只动 `template/`，重新 build 即可，不必重抽数据。

## 9. 外部资料（不入库）

原始 PDF、官方 APP 截图、总规 md 都放在仓库外，由 `config/paths.local.json` 指向：

| 资料 | 位置 | 说明 |
| --- | --- | --- |
| 人工汉化版小队规则 | `人工汉化小队规则大全/` | 48 份，14 页/份；纯文字 + 内嵌官方中文卡图 |
| 官方英文小队 PDF | `kt-assistant-build/official-team-pdfs/` | 48 份；全套插画 + 可复制数值 |
| 总规（中） | `人工汉化总规/中文AI精校KT总规纯文字版本.md` | 关键词词典主来源 |
| 官方 APP 截图 | `官方APP小队模板/` | 视觉目标参考（目前仅死亡天使） |
