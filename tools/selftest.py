# -*- coding: utf-8 -*-
"""流水线自检：证明"新队能开工 + 老队能出页面"。

用法：
    python tools/selftest.py                       # 用仓库里默认的样例 PDF 跑全套
    python tools/selftest.py --pdf "D:/某队.pdf"    # 换一份 PDF 验证解析器
    python tools/selftest.py --keep                # 保留临时队伍目录便于排查

它检查两件事，任一件失败就退出码 1：
  A. 开新队：scaffold 能不能从这份 PDF 里正确认出队名/版本/编成/卡页/各类规则页
  B. 出成品：已完成的队伍能不能通过 check_ready 并真正构建出页面

注意：自检只验证"流水线通不通"，不验证"规则对不对"。
规则正确性只能靠人对着 PDF 逐条核对——这是项目的红线，机器替代不了。
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

ok_count = 0
fail_count = 0


def check(label: str, cond: bool, detail: str = "") -> None:
    global ok_count, fail_count
    if cond:
        ok_count += 1
        print(f"  [ ok ] {label}")
    else:
        fail_count += 1
        print(f"  [FAIL] {label}" + (f"  —— {detail}" if detail else ""))


def run(args: list[str], cwd: str = ROOT) -> tuple[int, str]:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def find_sample_pdf() -> str:
    """找一份仓库外的汉化版 PDF 做解析测试；找不到就跳过 A 部分。"""
    cands = glob.glob(os.path.join(ROOT, "..", "人工汉化小队规则大全", "*.pdf"))
    cands += glob.glob(os.path.join(ROOT, "samples", "*.pdf"))
    for c in cands:
        if os.path.basename(c).startswith("蛇虫"):
            continue  # 跳过已经在库里的队，避免和现有目录混淆
    return cands[0] if cands else ""


def part_a(pdf: str, keep: bool) -> None:
    print("\n[A] 开新队：scaffold 解析能力")
    if not pdf:
        print("  [skip] 找不到测试用 PDF（放到 ../人工汉化小队规则大全/ 或 samples/）")
        return
    print(f"  测试样本：{os.path.basename(pdf)}")
    tmp_slug = "_selftest"
    team_dir = os.path.join(ROOT, "data", "teams", tmp_slug)
    if os.path.isdir(team_dir):
        shutil.rmtree(team_dir, ignore_errors=True)

    code, out = run([PY, os.path.join(ROOT, "tools", "scaffold_team.py"), pdf,
                     "--slug", tmp_slug, "--name-en", "Selftest Team", "--force"])
    check("scaffold 正常退出", code == 0, out.strip().splitlines()[-1] if out.strip() else "")

    pm_path = os.path.join(team_dir, "raw", "page-map.json")
    team_path = os.path.join(team_dir, "team.json")
    check("生成了 page-map.json", os.path.exists(pm_path))
    check("生成了 team.json", os.path.exists(team_path))
    check("生成了 TODO.md", os.path.exists(os.path.join(team_dir, "TODO.md")))

    if os.path.exists(pm_path):
        pm = json.load(open(pm_path, encoding="utf-8"))
        check("识别出特工卡页 ≥1", len(pm.get("card_pages") or []) >= 1, f"card_pages={pm.get('card_pages')}")
        secs = pm.get("section_pages") or {}
        check("识别出阵营规则页", "faction_rules" in secs, f"section_pages={secs}")
        check("识别出装备页", "equipment" in secs, f"section_pages={secs}")
        check("识别出至少一类计谋页",
              "ploys_strategic" in secs or "ploys_firefight" in secs, f"section_pages={secs}")
        kinds = {p["kind"] for p in pm.get("pages", [])}
        check("没有整页落到 unknown 之外的全空页", "cover" in kinds, f"kinds={sorted(kinds)}")
        check("抽到了图", any(p["images"] for p in pm.get("pages", [])))

    if os.path.exists(team_path):
        t = json.load(open(team_path, encoding="utf-8"))
        meta = t.get("meta") or {}
        comp = (t.get("selection") or {}).get("composition") or {}
        check("队名非空", bool((meta.get("name_zh") or "").strip()))
        check("英文名非空", bool((meta.get("name_en") or "").strip()))
        check("版本号识别", (meta.get("version_zh") or {}).get("label") not in ("", "?", None),
              str((meta.get("version_zh") or {}).get("label")))
        check("编成人数 >0", (comp.get("leaders") or 0) + (comp.get("trojers") or comp.get("troopers") or 0) > 0,
              f"composition={comp}")
        check("特工骨架数量 ≥2", len(t.get("operatives") or []) >= 2)

    # 空骨架必须让 check_ready 报错（说明闸门有效）
    code, out = run([PY, os.path.join(ROOT, "tools", "check_ready.py"), tmp_slug])
    check("空骨架被自检拦下（退出码非 0）", code != 0, f"exit={code}")
    check("自检报错里带「怎么修」", "怎么修" in out, out.strip().splitlines()[:1])

    if not keep:
        shutil.rmtree(team_dir, ignore_errors=True)
        print("  （已清理临时队伍目录）")
    else:
        print(f"  （保留 {team_dir} 供排查）")


def part_b() -> None:
    print("\n[B] 出成品：已完成队伍能否通过自检并构建")
    teams = sorted(
        os.path.basename(os.path.dirname(p))
        for p in glob.glob(os.path.join(ROOT, "data", "teams", "*", "team.json"))
        if not os.path.basename(os.path.dirname(p)).startswith("_")
    )
    check("仓库里有已完成队伍", len(teams) >= 1, f"teams={teams}")

    tmp_out = tempfile.mkdtemp(prefix="kt-selftest-")
    try:
        for slug in teams:
            code, out = run([PY, os.path.join(ROOT, "tools", "check_ready.py"), slug])
            check(f"{slug}: check_ready 通过", code == 0,
                  next((l for l in out.splitlines() if "[FAIL]" in l), ""))

            html_path = os.path.join(tmp_out, f"{slug}.html")
            code, out = run([PY, os.path.join(ROOT, "tools", "build.py"), slug, "--out", html_path])
            if code != 0:
                check(f"{slug}: build 成功", False, out.strip().splitlines()[-1] if out.strip() else "")
                continue
            check(f"{slug}: build 成功", True)

            if not os.path.exists(html_path):
                check(f"{slug}: 产出 HTML", False)
                continue
            html = open(html_path, encoding="utf-8").read()
            check(f"{slug}: HTML 体积合理（>200KB）", len(html) > 200_000, f"{len(html)} bytes")
            check(f"{slug}: 注入了 TEAM 数据", "window.TEAM" in html)
            check(f"{slug}: 注入了词典", "window.GLOSSARY" in html)

            t = json.load(open(os.path.join(ROOT, "data", "teams", slug, "team.json"), encoding="utf-8"))
            first = (t.get("operatives") or [{}])[0].get("name_zh") or ""
            check(f"{slug}: 首个特工出现在页面里", bool(first) and first in html, first)
            ploy = ((t.get("ploys") or {}).get("strategic") or [{}])[0].get("name_zh") or ""
            check(f"{slug}: 首个战略计谋出现在页面里", bool(ploy) and ploy in html, ploy)
    finally:
        shutil.rmtree(tmp_out, ignore_errors=True)


def main() -> None:
    print("== kt-helper 流水线自检 ==")
    print("说明：本脚本只验证流水线是否可用，不验证规则正确性。")

    pdf = ""
    for i, a in enumerate(sys.argv):
        if a == "--pdf" and i + 1 < len(sys.argv):
            pdf = sys.argv[i + 1]
    if not pdf:
        pdf = find_sample_pdf()

    part_a(pdf, keep="--keep" in sys.argv)
    part_b()

    print(f"\n结果：{ok_count} 项通过，{fail_count} 项失败")
    if fail_count:
        print("流水线有问题，先修上面 [FAIL] 的项，再交给别人用。")
        sys.exit(1)
    print("流水线可用。")
    print("下一步（给别人用时他们只需跑）：")
    print("  1) python tools/scaffold_team.py \"<汉化版PDF>\"")
    print("  2) 按 data/teams/<slug>/TODO.md 填 team.json")
    print("  3) python tools/check_ready.py <slug>  直到就绪")
    print("  4) python tools/prepare_assets.py <slug> && python tools/build.py <slug>")


if __name__ == "__main__":
    main()
