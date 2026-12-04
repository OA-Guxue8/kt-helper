# -*- coding: utf-8 -*-
"""构建静态站并同步到 config/paths.local.json 里的 site_dir（站点仓库）。

用法：
    python tools/publish_site.py                  # 构建全部 + 同步到本地站点目录
    python tools/publish_site.py --push           # 另外在站点仓库 git add/commit/push
    python tools/publish_site.py --skip-build     # 不重新构建，只同步 dist/site
    python tools/publish_site.py --site-dir PATH  # 临时覆盖站点目录（本地测试用）

站点内容由 tools/build.py --all 生成：当前登记的队伍页 + 总目录，
全部是单文件离线 HTML（图片内联，零外链）；同步时会清掉站点仓库里过期的 .html。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "paths.local.json")
OUT = os.path.join(ROOT, "dist", "site")
BUILD = os.path.join(ROOT, "tools", "build.py")


def load_config() -> dict:
    if not os.path.isfile(CONFIG):
        raise SystemExit("缺少 config/paths.local.json（复制 config/paths.local.json 模板并填路径）")
    with open(CONFIG, encoding="utf-8-sig") as f:
        return json.load(f)


def run(args: list[str]) -> None:
    print("$ " + " ".join(args))
    subprocess.run(args, cwd=ROOT, check=True)


def sync(site_dir: str) -> None:
    if not os.path.isdir(OUT):
        raise SystemExit("dist/site 不存在，请先运行 python tools/build.py --all")
    if not os.path.isdir(site_dir):
        raise SystemExit("站点目录不存在：" + site_dir)
    produced = sorted(n for n in os.listdir(OUT) if os.path.isfile(os.path.join(OUT, n)))
    keep = set(produced)
    # 只清理上一版的 html 成品，保留 README.md / .nojekyll / CNAME 等站点仓库文件
    removed = 0
    for name in os.listdir(site_dir):
        path = os.path.join(site_dir, name)
        if os.path.isfile(path) and name.endswith(".html") and name not in keep:
            os.remove(path)
            removed += 1
    copied = 0
    for name in produced:
        shutil.copy2(os.path.join(OUT, name), os.path.join(site_dir, name))
        copied += 1
    nojekyll = os.path.join(site_dir, ".nojekyll")
    if not os.path.exists(nojekyll):
        open(nojekyll, "w").close()
    print("已同步 " + str(copied) + " 个文件到 " + site_dir
          + (("，清理旧页面 " + str(removed) + " 个") if removed else ""))


def push(site_dir: str) -> None:
    stamp = time.strftime("%Y-%m-%d %H:%M")
    run(["git", "-C", site_dir, "add", "-A"])
    status = subprocess.run(["git", "-C", site_dir, "status", "--porcelain"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    if not status.stdout.strip():
        print("站点无变化，跳过提交")
        return
    branch = subprocess.run(["git", "-C", site_dir, "rev-parse", "--abbrev-ref", "HEAD"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    branch_name = (branch.stdout or "").strip() or "main"
    run(["git", "-C", site_dir, "commit", "-m", "重新生成人工汉化规则美化版站点（" + stamp + "）"])
    run(["git", "-C", site_dir, "push", "origin", branch_name])
    print("已推送到 origin/" + branch_name + "，GitHub Pages 约 1 分钟后更新")


def main() -> None:
    argv = sys.argv[1:]
    push_flag = "--push" in argv
    skip_build = "--skip-build" in argv
    site_dir = None
    for i, a in enumerate(argv):
        if a == "--site-dir" and i + 1 < len(argv):
            site_dir = argv[i + 1]
    cfg = load_config()
    if site_dir is None:
        site_dir = cfg.get("site_dir")
    if not site_dir:
        raise SystemExit("config/paths.local.json 缺少 site_dir（站点仓库目录）")
    if not skip_build:
        run([sys.executable, BUILD, "--all"])
    sync(site_dir)
    if push_flag:
        push(site_dir)


if __name__ == "__main__":
    main()
