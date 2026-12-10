# -*- coding: utf-8 -*-
"""兜底页目录命名/显示名规则测试：不同 PDF 撞名绝不互相覆盖（纯标准库，CI 可跑）。"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import fallback_slug  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


SHA_A = "a" * 64
SHA_B = "b" * 64


def write_team(out_base, slug, schema, sha, file_name):
    d = os.path.join(out_base, slug)
    os.makedirs(d, exist_ok=True)
    data = {"schema": schema, "slug": slug,
            "source": {"file": file_name, "sha256": sha}}
    with open(os.path.join(d, "team.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def test_display_name():
    check(fallback_slug.display_name("凯恩之刃 官中修订版 v11.1.pdf") == "凯恩之刃",
          "凯恩之刃 display_name 错误")
    check(fallback_slug.display_name("异版式测试小队 其他汉化组 v1.0.pdf") == "异版式测试小队 其他汉化组",
          "异版式 display_name 错误")
    check(fallback_slug.display_name("yiban-one 异版式测试小队 其他汉化组 v1.0.pdf") == "异版式测试小队 其他汉化组",
          "带 ASCII 前缀的 display_name 错误")
    check(fallback_slug.display_name("yiban-one-异版式测试小队 其他汉化组 v1.0.pdf") == "异版式测试小队 其他汉化组",
          "带连字符 ASCII 前缀的 display_name 错误")
    check(fallback_slug.display_name("异版式 v1.0.pdf") == "异版式", "无汉化组后缀的 display_name 错误")


def test_choose_slug_free():
    tmp = tempfile.mkdtemp()
    try:
        slug, note = fallback_slug.choose_slug(tmp, "异版式测试小队 其他汉化组 v1.0.pdf", SHA_A)
        check(slug == "v1-0-pdf", "全新目录 slug 应为基础 ascii slug，实际：" + slug)
        check(note == "", "全新目录不应有提示，实际：" + note)
    finally:
        shutil.rmtree(tmp)


def test_choose_slug_idempotent_same_pdf():
    tmp = tempfile.mkdtemp()
    try:
        write_team(tmp, "v1-0-pdf", "kt-zh-team-fallback/1", SHA_A, "同版式.pdf")
        slug, note = fallback_slug.choose_slug(tmp, "异版式测试小队 其他汉化组 v1.0.pdf", SHA_A)
        check(slug == "v1-0-pdf", "同一份 PDF 重抽应沿用原目录，实际：" + slug)
        check(note == "", "同一份 PDF 重抽不应提示撞名，实际：" + note)
    finally:
        shutil.rmtree(tmp)


def test_choose_slug_fallback_collision():
    """两份异版式 PDF 都是 v1.0：必须各自保留，不能静默覆盖。"""
    tmp = tempfile.mkdtemp()
    try:
        write_team(tmp, "v1-0-pdf", "kt-zh-team-fallback/1", SHA_B, "另一版.pdf")
        slug, note = fallback_slug.choose_slug(tmp, "异版式测试小队二 其他汉化组 v1.0.pdf", SHA_A)
        check(slug != "v1-0-pdf", "撞名时不能复用另一份 PDF 的目录")
        check(slug.endswith(SHA_A[:8]), "撞名时应加来源短哈希后缀，实际：" + slug)
        check(bool(note), "撞名时必须给出提示")
        write_team(tmp, slug, "kt-zh-team-fallback/1", SHA_A, "异版式二.pdf")
        slug2, note2 = fallback_slug.choose_slug(tmp, "异版式测试小队二 其他汉化组 v1.0.pdf", SHA_A)
        check(slug2 == slug and note2 == "", "加过哈希的目录重抽应幂等，实际：" + slug2)
    finally:
        shutil.rmtree(tmp)


def test_choose_slug_formal_team_collision():
    tmp = tempfile.mkdtemp()
    try:
        write_team(tmp, "v1-0-pdf", "kt-zh-team/1", SHA_B, "正式队伍.pdf")
        slug, note = fallback_slug.choose_slug(tmp, "异版式测试小队 其他汉化组 v1.0.pdf", SHA_A)
        check(slug == "v1-0-pdf-fallback", "撞正式队伍应加 -fallback 后缀，实际：" + slug)
        check(bool(note), "撞正式队伍时必须给出提示")
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"  ✓ {name}")
            except Exception as e:
                failures.append(f"{name} 异常：{e}")
                print(f"  ✗ {name}: {e}")
    if failures:
        print(f"\n✗ {len(failures)} 个问题：")
        for item in failures[:20]:
            print("  -", item)
        sys.exit(1)
    print("\n✓ 兜底命名测试全部通过")
