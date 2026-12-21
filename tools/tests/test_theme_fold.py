# -*- coding: utf-8 -*-
"""可读性 / 默认折叠 / 纸面材质质量闸门的回归测试（无需浏览器、无需 PDF）。

覆盖 2026-12-19 的线上问题：
  * 深色模式下官方卡面仍是浅纸，但标题/校注/规则说明/行内语义色继承了浅色 ink；
  * 悬停标题带被通用 .kt-js 规则冲成浅底；
  * 蛇虫纸面贴图混入深色图案，平铺成满卡片黑斑；
  * 进入小队页概览默认展开、其他板块收起，且 localStorage 会恢复上次状态。
"""
from __future__ import annotations

import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

import build  # noqa: E402
import texture_guard  # noqa: E402
from PIL import Image  # noqa: E402


def _tile(blob: bool = False) -> Image.Image:
    im = Image.new("RGB", (74, 85), (228, 225, 218))
    px = im.load()
    for y in range(85):
        for x in range(74):
            v = ((x * 7 + y * 13) % 5) - 2
            px[x, y] = (228 + v, 225 + v, 218 + v)
    if blob:
        # 模拟蛇虫脏材质：右上角带入一小角深色牌面图案（只占约 1.5% 像素）
        for y in range(8):
            for x in range(52, 74):
                px[x, y] = (45, 30, 48)
    return im


def test_paper_texture_guard_rejects_dark_artifacts():
    clean = _tile()
    assert texture_guard.paper_texture_ok(clean.tobytes(), 3)
    dirty = _tile(blob=True)
    st = texture_guard.luma_stats(dirty.tobytes(), 3)
    assert st["dark"] > 0 and st["min"] < 80
    assert not texture_guard.paper_texture_ok(dirty.tobytes(), 3)
    # 哪怕只有一个深色杂点也不能放行（平铺后会被放大成满屏斑点）
    one = clean.copy()
    one.putpixel((10, 10), (40, 40, 45))
    assert not texture_guard.paper_texture_ok(one.tobytes(), 3)


def test_build_textures_ignores_dirty_paper_but_keeps_clean():
    old_teams = build.TEAMS_DIR
    with tempfile.TemporaryDirectory() as tmp:
        assets = os.path.join(tmp, "demo", "assets")
        os.makedirs(assets)
        _tile(blob=False).resize((20, 20)).save(os.path.join(assets, "card-tex-head.png"))
        try:
            build.TEAMS_DIR = tmp
            _tile(blob=True).save(os.path.join(assets, "card-tex-paper.png"))
            got = build.load_team_textures("demo")
            assert "head" in got and "paper" not in got
            _tile(blob=False).save(os.path.join(assets, "card-tex-paper.png"))
            got = build.load_team_textures("demo")
            assert "head" in got and "paper" in got
        finally:
            build.TEAMS_DIR = old_teams


def test_all_top_sections_render_folded_by_default():
    old_out = build.OUT_DIR
    with tempfile.TemporaryDirectory() as tmp:
        build.OUT_DIR = tmp
        try:
            build.build_team("raveners", quiet=True)
            page = open(os.path.join(tmp, "raveners.html"), encoding="utf-8").read()
        finally:
            build.OUT_DIR = old_out
    secs = re.findall(r'<section class="([^"]*)" id="(sec-[^"]+)"', page)
    assert len(secs) == 6, [sid for _, sid in secs]
    assert "sec-overview" in [sid for _, sid in secs]
    for cls, sid in secs:
        assert "is-folded" in cls.split(), sid + " 应在进入页面时默认收起"
    toggles = re.findall(r'<button class="sec-toggle"[^>]*>.*?</button>', page)
    assert len(toggles) == 6
    for btn in toggles:
        assert 'aria-expanded="false"' in btn and ">展开<" in btn, btn


def test_registered_hand_of_archon_data_and_pdf_image_inventory():
    """执政官之手新样例：14页 PDF 正文数据正式 schema，审计记录 19 张源图、9 名卡名与 1+8 编队。

    素材文件被 .gitignore 排除，干净检出没有 assets/；以入库的 team.json.audit 核对数量，
    本机存在 assets/ 时再做一次可选的文件清单集成检查。"""
    root = os.path.dirname(TOOLS)
    team_dir = os.path.join(root, "data", "teams", "hand-of-the-archon")
    team_path = os.path.join(team_dir, "team.json")
    builder_path = os.path.join(team_dir, "builder.json")
    assert os.path.isfile(team_path), "缺少执政官之手 team.json"
    assert os.path.isfile(builder_path), "缺少执政官之手 builder.json"
    with open(team_path, encoding="utf-8") as f:
        team = __import__("json").load(f)
    with open(builder_path, encoding="utf-8") as f:
        builder = __import__("json").load(f)
    assert team["schema"] == "kt-zh-team/1"
    assert team["source"]["file"] == "执政官之手 官中修订版 v11.1.pdf"
    assert team["source"]["pages"] == 14
    assert not (team.get("audit", {}).get("page_char_mismatch") or [])
    assert len(team["sections"]["rules"]["blocks"]) > 0
    assert len(team["sections"]["equipment"]["items"]) == 4
    assert len(team["sections"]["strategic"]["items"]) == 4
    assert len(team["sections"]["firefight"]["items"]) == 4
    ops = team["sections"]["operatives"]["items"]
    expected = ["阴谋团大享乐者", "阴谋团特使", "阴谋团猩红决斗者", "阴谋团叶琳德拉信徒",
                "阴谋团酏剂师", "阴谋团剥皮者", "阴谋团炮手", "阴谋团重炮手", "阴谋团天裂刺客"]
    assert [x["name"] for x in ops] == expected
    assert all(x.get("name_source") in ("keyword", "record", "roster", "ocr_card") for x in ops)
    # 18 卡图/关键词条裁切 + 1 张 rules figure，全部来自用户 PDF；入库数据记录保留数量。
    assert team["audit"]["images_kept"] == 19, team["audit"]
    assets_dir = os.path.join(team_dir, "assets")
    if os.path.isdir(assets_dir):  # 本机完整抽取后的可选集成核对；全新 clone 不会带此目录
        files = [x for x in os.listdir(assets_dir) if x.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
        assert len(files) == 19, len(files)
    comp = builder["composition"]
    assert comp["leaders"] == 1 and comp["troopers"] == 8
    assert len(builder["operatives"]) == 9
    leader = builder["operatives"][0]
    assert leader["role"] == "leader" and len(leader["groups"][0]["choices"]) == 5
    emissary = next(x for x in builder["operatives"] if x["name"] == "阴谋团特使")
    assert emissary["max"] == 8
    assert len(builder["equipment"]["faction"]) == 4
    tc = builder["team_choices"][0]
    assert tc["rule_ref"] == "战斗药剂" and tc["show_if_operative"] == "阴谋团酏剂师" and tc["required"] is True
    assert tc["options"] == ["痛苦使者", "肾上腺素", "激越药"]
    lm = builder["limits"][0]
    assert lm["label"] == "暗光武器" and lm["max"] == 2
    assert lm["choices"] == ["爆能手枪", "爆能枪", "暗黑光矛"]
    import builder_audit
    assert builder_audit.required_team_choices(team) == [{"operative": "阴谋团酏剂师", "rule_ref": "战斗药剂",
                                                          "options": tc["options"], "required": True}]
    assert builder_audit.required_limits(team)[0]["choices"] == lm["choices"]
    assert builder_audit.audit_builder_rules(team, builder) == []
    broken = __import__("copy").deepcopy(builder)
    broken.pop("team_choices")
    broken.pop("limits")
    gate = "\n".join(builder_audit.audit_builder_rules(team, broken))
    assert "战斗药剂" in gate and "暗光武器" in gate, gate


def test_hand_builder_markup_and_honest_source_copy():
    """Builder exposes conditional required choice + limit metadata; no English data => no GW claims."""
    import json
    old_out = build.OUT_DIR
    with tempfile.TemporaryDirectory() as tmp:
        build.OUT_DIR = tmp
        try:
            build.build_team("hand-of-the-archon", quiet=True)
            page = open(os.path.join(tmp, "hand-of-the-archon.html"), encoding="utf-8").read()
        finally:
            build.OUT_DIR = old_out
    assert 'data-show-if-operative="阴谋团酏剂师"' in page
    assert 'data-required="1"' in page and 'data-choice="battle_drug"' in page
    assert 'id="builder-limits"' in page and 'data-limits="[{' in page
    assert 'data-limit-counts="{&quot;darklight_weapons&quot;:1}"' in page
    assert "阴谋团猩红决斗者" in page and "阴谋团猩红决斗家" not in page
    assert "--faction:#b784e6" in page and 'data-glyph="诡"' in page
    assert "英文武器表来自 GW 队规" not in page
    assert "全身模型图与可切换的武器文字版来自 GW 英文队规" not in page
    assert "本页未附 GW 英文全身模型图或可切换的武器文字版" in page
    css, js, _ = build.load_css_js()
    for needle in ("data-show-if-operative", "data-limit-counts", "pruneExcessLimits", "missingRequiredFaction", "builder-limits"):
        assert needle in js or needle in css, needle


def test_js_does_not_restore_or_persist_section_folds():
    _css, js, _overlays = build.load_css_js()
    assert "kt2:fold:v1" not in js and "FOLD_KEY" not in js
    assert "sections.forEach(function (sec) { setToggle(sec, false); });" in js
    # 其他交互仍在：导航展开全部、点板块头切换、搜索/深链展开祖先
    assert "on(foldRoot, \"click\"" in js
    assert "revealTarget = function (el)" in js


def test_css_has_palette_hover_and_texture_fallback_guards():
    css, _js, _overlays = build.load_css_js()
    for needle in (
        "--tex-head:none;",
        "--tex-paper:none;",
        "--codex-faction-ink:",
        ":root[data-theme=\"dark\"] .sec--codex .item > .fold-body{",
        ".kt-js .sec--codex .sec-head:hover{",
        ".kt-js .sec--codex .rule-group-head:hover,",
        ".kt-js .sec--codex .item[data-type] .item-head:hover{",
    ):
        assert needle in css, needle
    for sel in (':root[data-theme="dark"] .sec--codex .item > .fold-body{',
                ':root[data-theme="auto"] .sec--codex .item > .fold-body{'):
        idx = css.rindex(sel)   # 取末尾 v1.11 纸面调色板块
        block = css[idx:css.index("}", idx)]
        for var in ("--ink:#26221c", "--ok:#256a32", "--red:#ae2b22", "--purple:#6440ad",
                    "--orange:#9c4d18", "--accent-2:#9a421d", "--ref-red:#b42318"):
            assert var in block, (sel, var)
    # 水印必须压淡，不能再以 .22 的透明度压在正文上
    wm_blocks = [m.group(0) for m in re.finditer(r"\.sec--codex \.codex-wm-card\{[^}]*\}", css)]
    assert any("opacity:.07" in b for b in wm_blocks), wm_blocks
    assert ':root[data-theme="dark"] .sec--codex .codex-wm-card{opacity:.07' in css
    assert ':root[data-theme="auto"] .sec--codex .codex-wm-card{opacity:.07' in css
    # 深色导语条不再用浅色半透明底配浅字
    assert 'background:rgba(255,255,255,.055)' in css


if __name__ == "__main__":
    import inspect
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = failed = 0
    for fn in fns:
        try:
            fn()
            passed += 1
            print("  ✓ " + fn.__name__)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("  ✗ %s: %s" % (fn.__name__, exc))
    print("\n%d passed, %d failed" % (passed, failed))
    sys.exit(1 if failed else 0)
