# -*- coding: utf-8 -*-
"""运行全部工具链测试，CI 或 make_site.py --test 时调用。

退出码 0 = 全部通过；非 0 = 有失败。
用法：python tools/tests/run_all.py
"""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def run(label: str, script: str) -> bool:
    r = subprocess.run([PY, script], capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0
    for line in (r.stdout + r.stderr).splitlines():
        print("  " + line)
    if not ok:
        print(f"  !! {label} 失败（exit {r.returncode}）")
    return ok


if __name__ == "__main__":
    tests = [
        ("渲染单元测试", os.path.join(HERE, "test_render.py")),
        ("特工能力识别", os.path.join(HERE, "test_operative_abilities.py")),
        ("数据契约测试", os.path.join(HERE, "test_data.py")),
        ("兜底命名/显示名", os.path.join(HERE, "test_extract.py")),
        ("主题可读性/默认折叠/材质闸门", os.path.join(HERE, "test_theme_fold.py")),
    ]
    results = []
    for label, path in tests:
        print(f"\n=== {label} ===")
        results.append((label, run(label, path)))
    print("\n")
    passed = sum(1 for _, ok in results if ok)
    print(f"{'✓' if passed == len(results) else '✗'} {passed}/{len(results)} 组测试通过")
    if passed < len(results):
        sys.exit(1)
