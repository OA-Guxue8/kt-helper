# -*- coding: utf-8 -*-
"""生成已收录小队的静态站并同步到站点仓库（默认完整图文）。

用法：
    python tools/publish_site.py            # 只生成并同步到本地站点目录
    python tools/publish_site.py --push     # 另外在站点仓库 commit + push
    python tools/publish_site.py --push --no-art   # 生成不含官方美术的公开版

步骤：
    1. 对 data/teams/* 逐队执行 build.py（默认含美术；--no-art 则不含）→ dist/site/<slug>.html
    2. build_index.py → dist/site/index.html（总目录）
    3. 同步 dist/site → config/paths.local.json 里的 site_dir（保留 README.md / .nojekyll）
    4. --push：在站点仓库 git add/commit/push（GitHub Pages 自动重建）
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "paths.local.json")
OUT = os.path.join(ROOT, "dist", "site")


def load_config() -> dict:
    with open(CONFIG, encoding="utf-8-sig") as f:
        return json.load(f)


def run(args: list[str]) -> None:
    print("$ " + " ".join(args))
    subprocess.run(args, cwd=ROOT, check=True)


def main() -> None:
    push = "--push" in sys.argv
    no_art = "--no-art" in sys.argv
    cfg = load_config()
    site_dir = cfg.get("site_dir")
    if not site_dir:
        raise SystemExit("config/paths.local.json 缺少 site_dir（站点仓库目录）")
    if not os.path.isdir(site_dir):
        raise SystemExit(f"站点目录不存在：{site_dir}")

    os.makedirs(OUT, exist_ok=True)
    for name in os.listdir(OUT):  # 清掉上一次的产物，避免旧文件残留
        fp = os.path.join(OUT, name)
        if os.path.isfile(fp):
            os.remove(fp)
    teams = sorted(glob.glob(os.path.join(ROOT, "data", "teams", "*", "team.json")))
    if not teams:
        raise SystemExit("data/teams 下没有队伍")
    for path in teams:
        slug = os.path.basename(os.path.dirname(path))
        args = [sys.executable, os.path.join(ROOT, "tools", "build.py"), slug,
                "--out", os.path.join(OUT, f"{slug}.html")]
        if no_art:
            args.append("--no-art")
        run(args)
    run([sys.executable, os.path.join(ROOT, "tools", "build_index.py")])

    keep = {"README.md"}
    for name in os.listdir(site_dir):
        if name in keep:
            continue
        p = os.path.join(site_dir, name)
        if os.path.isfile(p):
            os.remove(p)
    for name in os.listdir(OUT):
        shutil.copy2(os.path.join(OUT, name), os.path.join(site_dir, name))
    nojekyll = os.path.join(site_dir, ".nojekyll")
    if not os.path.exists(nojekyll):
        open(nojekyll, "w").close()
    print(f"已同步到 {site_dir}")

    if push:
        stamp = time.strftime("%Y-%m-%d %H:%M")
        run(["git", "-C", site_dir, "add", "-A"])
        dirty = subprocess.run(["git", "-C", site_dir, "status", "--porcelain"],
                               capture_output=True, text=True).stdout.strip()
        if not dirty:
            print("站点无变化，跳过提交")
            return
        run(["git", "-C", site_dir, "commit", "-m", f"重新生成公开站（{stamp}）"])
        run(["git", "-C", site_dir, "push", "origin", "main"])
        print("已推送，GitHub Pages 约 1 分钟后更新")


if __name__ == "__main__":
    main()
