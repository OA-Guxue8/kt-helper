# -*- coding: utf-8 -*-
"""生成美化管理版总目录 dist/site/index.html。

真正的渲染逻辑在 tools/build.py（build_index 函数），本文件只是命令行包装：
    python tools/build_index.py

总目录扫描 data/teams/*/team.json（data/teams/index.json 只是排序参考，
缺失或过期都不影响），列出当前登记的队伍并链接到 <slug>.html。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build as kb  # noqa: E402  (放在 sys.path 调整之后)


if __name__ == "__main__":
    sys.exit(kb.build_index_only())
