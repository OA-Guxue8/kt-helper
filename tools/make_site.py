# -*- coding: utf-8 -*-
"""一条命令把「人工汉化小队 PDF」变成美化阅读站（工厂模式）。

默认只处理 config/site-teams.json 里登记的样例队伍；新增队伍 = 放 PDF +
在 site-teams.json 加一行，再跑本脚本。

用法：
    python tools/make_site.py                 # 抽取(登记队伍) -> 自检 -> 构建 6 队 + 总目录
    python tools/make_site.py --push          # 再同步并推送到站点仓库
    python tools/make_site.py --skip-extract  # 只自检+构建（PDF 没更新时）
    python tools/make_site.py --core          # 先重建总规逐字数据 + 悬浮词条（总规出新版时）
    python tools/make_site.py --team 瘟疫战士   # 只处理某队（文件名片段，可多个）

每一步失败都会立刻停下并给出原因；不会带着错误继续生产。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def run(title: str, args: list[str]) -> None:
    print(f"\n=== {title} ===")
    print("$ " + " ".join(args))
    rc = subprocess.call(args, cwd=ROOT)
    if rc != 0:
        raise SystemExit(f"!! 步骤失败（{title}），退出码 {rc}；已停止，不会带着错误继续生产。")


def main() -> None:
    push = "--push" in sys.argv
    skip_extract = "--skip-extract" in sys.argv
    rebuild_core = "--core" in sys.argv
    teams: list[str] = []
    argv = sys.argv[1:]
    i = 0
    while i < len(argv):
        if argv[i] == "--team" and i + 1 < len(argv):
            teams.append(argv[i + 1])
            i += 2
            continue
        i += 1

    run("① 工具链单元测试（渲染 + 数据契约）",
        [PY, os.path.join(ROOT, "tools", "tests", "run_all.py")])

    if not skip_extract:
        args = [PY, os.path.join(ROOT, "tools", "extract_zh.py")] + teams
        run("② PDF -> 逐字数据（含逐页文本审计）", args)

    if rebuild_core:
        # 总规出新版时才需要：PDF -> 逐字数据（逐页审计） -> 悬浮词条
        run("②b 总规 PDF -> 逐字数据（含逐页文本审计）",
            [PY, os.path.join(ROOT, "tools", "extract_core.py")])
        run("②c 总规数据 -> 悬浮词条 core-terms.json",
            [PY, os.path.join(ROOT, "tools", "build_core_terms.py")])

    run("③ 全身模型图",
        [PY, os.path.join(ROOT, "tools", "extract_art.py")])
    run("③b 官方阵营徽记（卡册模板皮；缺英文 PDF 时自动跳过）",
        [PY, os.path.join(ROOT, "tools", "extract_faction_emblem.py")])
    run("③c 官方卡面材质贴图（卡头黑纸/纸面纹理；缺英文 PDF 时自动跳过）",
        [PY, os.path.join(ROOT, "tools", "extract_card_texture.py")])
    run("④ GW 英文特工卡武器表", [PY, os.path.join(ROOT, "tools", "extract_gw_weapons.py")])
    run("⑤ 构建网页（单文件离线 + 总目录）",
        [PY, os.path.join(ROOT, "tools", "build.py"), "--all"])
    run("校验本次生成的网页、PDF 正文与素材",
        [PY, os.path.join(ROOT, "tools", "verify.py")])

    if push:
        run("⑥ 发布到站点仓库", [PY, os.path.join(ROOT, "tools", "publish_site.py"), "--push", "--skip-build"])

    print("\n✓ 完成。产物在 dist/site/；线上发布用 --push。")
    print("  新增队伍：把 PDF 放进资料目录，在 config/site-teams.json 加一行，再跑本命令。")


if __name__ == "__main__":
    main()
