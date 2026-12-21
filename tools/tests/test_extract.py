# -*- coding: utf-8 -*-
"""兜底页目录命名/显示名规则测试：不同 PDF 撞名绝不互相覆盖（纯标准库，CI 可跑）。"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from unittest.mock import patch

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


def test_optional_windows_ocr_missing_does_not_abort():
    """WinRT OCR 缺失时应跳过图像 OCR，不把整支文字 PDF 打成 fallback。"""
    from extract_zh import ocr_image

    real_import = __import__

    def no_winrt(name, *args, **kwargs):
        if name == "winrt" or name.startswith("winrt."):
            raise ModuleNotFoundError("No module named 'winrt'")
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=no_winrt):
        result = ocr_image("not-opened-because-winrt-is-missing.png")
    check(result == "", "缺少可选 WinRT OCR 时必须返回空结果而不是抛异常")


def test_operative_names_fall_back_to_complete_roster_text():
    """卡图 OCR 空结果时，按同一 PDF 的完整 roster 顺序命名，不留“特工卡 N”。"""
    from extract_zh import operative_names_from_roster, refine_operative_names

    roster = [
        {"k": "p", "text": "1 名执政官之手·大享乐者特工，装备有以下一种选项："},
        {"k": "li", "text": "爆能手枪; 毒刃"},
        {"k": "p", "text": "8 名执政官之手·特工，从以下列表中进行选择"},
        {"k": "li", "text": "特使"},
        {"k": "li", "text": "猩红决斗者"},
        {"k": "li", "text": "叶琳德拉信徒"},
        {"k": "li", "text": "酏剂师"},
        {"k": "li", "text": "剥皮者"},
        {"k": "li", "text": "炮手，装备有以下一种选项："},
        {"k": "p", "text": "o 爆能枪；成套刀具"},
        {"k": "li", "text": "重炮手，装备有以下一种选项："},
        {"k": "p", "text": "o 暗黑光矛；成套刀具"},
        {"k": "li", "text": "天裂刺客"},
        {"k": "p", "text": "除了特使特工以外，上述特工只能被纳入一次。"},
    ]
    expected = ["大享乐者", "特使", "猩红决斗者", "叶琳德拉信徒", "酏剂师",
                "剥皮者", "炮手", "重炮手", "天裂刺客"]
    check(operative_names_from_roster(roster) == expected,
          "roster 名称抽取错位：" + repr(operative_names_from_roster(roster)))
    ops = [{"name": f"特工卡 {i + 1}", "keywords_img": None} for i in range(len(expected))]
    refine_operative_names(ops, {"tables": []}, ".", roster)
    actual = [op["name"] for op in ops]
    check(actual == expected, "OCR 空结果时卡名回退失败：" + repr(actual))
    check(all(op.get("name_source") == "roster" for op in ops),
          "回退后的 name_source 未标记 roster")


def test_ocr_name_confirmed_by_roster_is_not_overwritten_by_record_variant():
    """卡名/关键词读出“决斗者”且与 roster 一致时，不被记录表异体字“决斗家”模糊改写。"""
    from extract_zh import refine_operative_names

    roster = [
        {"k": "p", "text": "1 名执政官之手·大享乐者特工"},
        {"k": "p", "text": "2 名执政官之手·特工，从以下列表中进行选择"},
        {"k": "li", "text": "猩红决斗者"},
        {"k": "li", "text": "天裂刺客"},
    ]
    record = {"tables": [{"rows": [
        {"k": "row", "text": "阴谋团猩红决斗家，装备毒晶手枪；剃刀链枷"},
        {"k": "row", "text": "阴谋团天裂刺客"},
    ]}]}
    ops = [
        {"name": "阴谋团大享乐者", "keywords_img": None, "blocks": []},
        {"name": "阴谋团猩红决斗者", "keywords_img": None, "blocks": []},
        {"name": "阴谋团天裂刺客", "keywords_img": None, "blocks": []},
    ]
    refine_operative_names(ops, record, ".", roster)
    check(ops[1]["name"] == "阴谋团猩红决斗者", "roster 已确认的卡面名被记录表异体字改写：" + repr(ops[1]))
    check(ops[1]["name_source"] == "ocr_card", "卡面 OCR 名称的来源应保留为 ocr_card")
    check(ops[2]["name"] == "阴谋团天裂刺客", "其他特工名称不应被改动")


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
