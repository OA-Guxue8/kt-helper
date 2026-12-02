# KT 队伍辅助生成体系 · kt-helper

> 把一份《人工汉化小队规则》PDF 变成一份**仿官方 App 风格的离线单页 HTML 队伍指南**。

---

## 🚀 第一次来？先读 [AGENTS.md](AGENTS.md)

`AGENTS.md` 是给**零基础的人或 AI** 写的完整操作手册，按它做完就能产出成品。
本文只讲项目定位和地图。

最快一条路：

```powershell
& $py tools/scaffold_team.py "<汉化版小队PDF>"   # 生成数据骨架 + 填表清单
# 按 data/teams/<slug>/TODO.md 填 team.json
& $py tools/check_ready.py <slug>                # 自检，修到"就绪"
& $py tools/prepare_assets.py <slug>
& $py tools/build.py <slug>                      # → dist/<slug>.html
```

---

## 1. 交付什么

| 产物 | 说明 |
| --- | --- |
| `dist/<slug>.html` | 单文件离线页：手机/电脑直接打开，断网可用 |
| `data/teams/<slug>/team.json` | 一支小队的全部结构化数据，唯一可信源 |
| `glossary/` | 跨队共用的关键词词典（武器规则/通用行动/队伍专属） |
| `template/` | 唯一的页面模板：数据换、模板不动 |
| `tools/` | 流水线脚本：抽取 → 填表 → 自检 → 出图 → 构建 |

## 2. 功能边界（写死，不扩项）

只做五件事：

1. **选人**：编成合法性（领袖/队员数量、唯一 vs 可重复、版本限制）
2. **选装**：每名特工的武器与选项互斥组，含固定组合
3. **配装**：装备、战术/印记、编队摘要（可复制/可打印）
4. **查询跳转**：搜索、锚点、卡与规则互链
5. **关键词浮层**：悬停或点按 → 一句话人话 → 完整条文 → 来源

明确不做：骰子、伤害结算、VP 自动计分、对局流程状态机、规则自动裁决、联网。

> 新增需求先对照本节。不在白名单里的，一律另立项目，不塞进这里。

## 3. 流水线（"自动"的边界是半自动）

```
汉化版小队 PDF
  → tools/scaffold_team.py   抽正文/图/页面分类 + 生成 team.json 骨架与 TODO
  → 人/AI 按 schema 填 team.json（唯一需要判断的一步）
  → tools/check_ready.py     内容自检：不够出页面就报错并给"怎么修"
  → tools/prepare_assets.py  raw/ → assets/（裁边 + WebP）
  → tools/build.py           team.json + template → dist/<slug>.html
  → tools/selftest.py        改完工具后回归验证流水线没坏
```

**PDF 进、成品出、零校对的全自动不现实也不安全**：数值错一位比没做更糟。

## 4. 来源纪律

- GW 官方英文是**审校依据**；中文汉化版是**翻译参考**。
- 中文原文无可核英文依据时，忠实保留原文，不自行中译中、不猜补。
- 每条规则都带 `source.ref` 指向出处页，页面可查。
- 规则写错比没有更糟——这条踩过三次坑。

## 5. 目录地图

```
kt-helper/
├─ AGENTS.md                     ★ 零基础上手手册（先读这个）
├─ config/paths.local.json       本机路径（不入库）
├─ docs/                         需求边界 / 数据规范 / 抽取流程 / 验收清单 / 部署
├─ schema/team.schema.json       数据约束
├─ glossary/                     共享词典
├─ template/                     页面模板（index.html.tpl / app.css / app.js / modules/）
├─ tools/                        流水线脚本
├─ data/teams/<slug>/            team.json 入库；raw/ assets/ 忽略
└─ dist/                         生成的成品
```
---

## 6. 怎么分享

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
