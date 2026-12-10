# -*- coding: utf-8 -*-
"""render_runs / render_text / normalize_runs 的回归测试。

历史上出过的 bug：
  * 逐字 span：kw_at.get(j,(None,None)) != kw 恒为真，导致每字 break —— 已修复
  * runs 相邻同类未合并 —— 已修复
任何一次改动 build.py 的渲染逻辑后，必须先跑：
  python -m pytest tools/tests/ -v
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import build  # noqa: E402


# ---------------------------------------------------------------- render_runs

def test_render_runs_plain():
    assert build.render_runs("普通文本", None) == "普通文本"
    assert build.render_runs("", [[0, 5, "a"]]) == ""


def test_render_runs_single_range():
    out = build.render_runs("1 名瘟疫战士·勇士特工", [[3, 8, "a"]])
    assert out == '1 名<span class="ra">瘟疫战士·</span>勇士特工'


def test_render_runs_merges_adjacent_same_class():
    # 修复前的 bug 输入：相邻同类 runs
    runs = [[3, 4, "a"], [4, 5, "a"], [5, 8, "a"]]
    out = build.render_runs("1 名瘟疫战士·勇士特工", runs)
    assert out == '1 名<span class="ra">瘟疫战士·</span>勇士特工'
    assert out.count("<span") == 1


def test_render_runs_multiple_classes():
    out = build.render_runs("abcde", [[0, 2, "r"], [2, 4, "b"]])
    assert '<span class="rr">ab</span>' in out
    assert '<span class="rb">cd</span>' in out


def test_render_runs_out_of_range():
    # 越界 runs 不崩溃
    out = build.render_runs("abc", [[0, 99, "a"]])
    assert "abc" in out


# ---------------------------------------------------------------- render_text

def _RendererFixture(terms, tmpdir=None):
    """构造最小可用 Renderer（不依赖页面数据，不需要真实资源目录）。"""
    import tempfile
    if tmpdir is None:
        tmpdir = tempfile.mkdtemp(prefix="kt-test-")
    r = build.Renderer(tmpdir)
    r.glossary_entries = terms
    r.glossary_first = {}
    r.glossary_used = {}
    for t in terms:
        for label in [t.get("term", "")] + (t.get("aliases") or []):
            label = str(label).strip()
            if not label:
                continue
            ch = label[0]
            if ch not in r.glossary_first:
                r.glossary_first[ch] = []
            r.glossary_first[ch].append((label, t))
    for k in r.glossary_first:
        r.glossary_first[k].sort(key=lambda x: -len(x[0]))
    return r


def _mk_terms():
    return [
        {"id": "t1", "term": "特工", "full": "特工指的是……", "priority": 1, "aliases": []},
        {"id": "t2", "term": "严重", "full": "Y 严重：……", "priority": 0, "aliases": []},
        {"id": "t3", "term": "转移", "full": "▲将该活跃特工……", "priority": 0, "aliases": ["转移 1AP"]},
    ]


def test_render_text_no_kw_in_runs():
    r = _RendererFixture(_mk_terms())
    out = r.render_text("1 名瘟疫战士·勇士特工", [[3, 8, "a"]], "sec1")
    # 瘟疫战士· 是一个连续 span（历史 bug：会变成逐字 span）
    assert '<span class="ra">瘟疫战士·</span>' in out
    assert out.count("<span") == 2  # ra + kw


def test_render_text_kw_span():
    r = _RendererFixture(_mk_terms())
    out = r.render_text("勇士特工，从列表选择", None, "sec1")
    assert 'data-term="特工"' in out
    assert "<span" in out


def test_render_text_priority_once_per_section():
    r = _RendererFixture(_mk_terms())
    text = "特工甲看特工乙，特工丙"
    r.render_text(text, None, "secA")
    # priority=1 的特工只标一次
    hits = r.glossary_used.get("secA", set())
    assert "t1" in hits


def test_render_text_longest_match():
    r = _RendererFixture(_mk_terms())
    # "转移 1AP" 和 "转移" 同时存在，最长优先
    out = r.render_text("执行转移 1AP 行动", None, "secB")
    assert "转移" in out


def test_render_text_no_false_kw_in_color_runs():
    # 关键词不能打断颜色分组合并
    r = _RendererFixture(_mk_terms())
    text = "严重"
    out = r.render_text(text, [[0, 2, "r"]], "secC")
    # 整个词是红色 + 也是关键词：一个 span 同时有 rr 和 kw
    assert "kw" in out and "rr" in out


# ---------------------------------------------------------------- keyword_hits

def test_keyword_hits_empty_glossary():
    r = _RendererFixture([])
    assert r._keyword_hits("任意文本", "s") == []


def test_keyword_hits_finds_term():
    r = _RendererFixture(_mk_terms())
    hits = r._keyword_hits("特工在此", "s1")
    assert any(h[2].get("term") == "特工" for h in hits)


# ---------------------------------------------------------------- esc

def test_esc_html():
    assert build.esc("<b>&") == "&lt;b&gt;&amp;"


def test_original_card_and_official_profile():
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "sample.png").write_bytes(b"card fixture")
        r = build.Renderer(tmp)
        card = {"file": "sample.png"}
        row = dict(name="Weapon <example>", atk="4", hit="3+", dmg="3/5", rules="Piercing 1")
        labels = {"names": {row["name"]: "等离子手枪（标准）"}, "rules": {row["rules"]: "穿刺1"}}
        profile = {"page": 3, "rows": [row]}
        html = build.render_weapon_card(r, card, profile, "https://example.org/pdf", labels)
        assert "等离子手枪（标准）" in html and "穿刺1" in html and "#page=3" in html and "3/5" in html
        assert "Weapon" not in html and "Piercing" not in html
        try:
            build.render_weapon_card(r, card, profile, "", {})
        except build.BuildError:
            pass
        else:
            raise AssertionError("缺失中文对照时应报告待校对条目")
        assert "<details open" not in html and html.count("<img ") == 1
        assert "武器文字版" not in build.render_weapon_card(r, card, {}, "", {})


def test_in_place_ability_hierarchy_preserves_rules_and_source_runs():
    r = build.Renderer(".")
    blocks = [{"k": "p", "text": "钢铁光环：每场战斗限一次。", "runs": [[5, 11, "r"]]},
              {"k": "h3", "text": "征兆1AP"},
              {"k": "p", "text": "▶灵能。获得1CP。"},
              {"k": "ref", "text": "穿刺x：规则原文。"}]
    body = build.render_operative_abilities(blocks, r, "operatives")
    assert '<nav' not in body and '<span class="op-skill-cost">1AP</span>' in body
    assert body.index('钢铁光环') < body.index('征兆') < body.index('穿刺')
    assert body.count('class="op-skill"') == 2 and '专属行动' in body
    assert 'class="rr"' in body and body.count('▶灵能。获得1CP。') == 1
    assert body.index('规则原文') > body.rindex('</section>')
    assert r.refs == 1 and r.total == len(blocks)


# ---------------------------------------------------------------- 折叠与编队

def test_section_shell_fold_markup():
    closed = build.section_shell("sec-rules", "02", "阵营规则",
                                 '<span class="sec-page">PDF p.2</span>', "<p>x</p>", "FACTION RULES")
    assert '<section class="sec is-folded" id="sec-rules"' in closed
    assert 'aria-expanded="false"' in closed and 'aria-controls="sec-rules-body"' in closed
    assert '<div class="sec-body" id="sec-rules-body">' in closed
    opened = build.section_shell("sec-overview", "01", "概览", "", "<p>x</p>", open_=True)
    assert '<section class="sec" id="sec-overview"' in opened
    assert 'is-folded' not in opened and 'aria-expanded="true"' in opened


def test_nav_markup_has_fold_button():
    html = build.nav_markup([("sec-overview", "01", "概览"), ("sec-rules", "02", "阵营规则")])
    assert "nav-row" in html and 'id="nav-fold"' in html
    assert 'data-target="sec-rules"' in html and "阵营规则" in html


def test_render_rules_groups_preserve_blocks_and_refs():
    import tempfile
    r = build.Renderer(tempfile.mkdtemp())
    blocks = [
        {"k": "h3", "text": "混沌印记", "page": 2},
        {"k": "p", "text": "选择关键词。", "page": 2},
        {"k": "h3", "text": "恐虐"},
        {"k": "h3", "text": "狂怒攻势"},
        {"k": "p", "text": "此特工的近战武器拥有严重规则。"},
        {"k": "ref", "text": "严重：规则原文。"},
        {"k": "h2", "text": "标识/指示物"},
        {"k": "p", "text": "说明。"},
    ]
    html = build.render_rules({"blocks": blocks}, r, "rules", "阵营规则")
    assert r.total == len(blocks)          # 每个块只渲染一次
    assert r.refs == 1
    # h2 是章（「标识/指示物」整章一张卡），h3 规则项各自成卡，共 3 张
    assert html.count('<section class="rule-group') == 3
    assert 'class="rule-group is-chapter"' in html
    assert 'data-rule-names="恐虐|狂怒攻势"' in html
    assert 'class="rg-eyebrow"' in html and "恐虐" in html
    assert 'data-kind="ref"' in html
    # 章卡内正文留在卡内，不被拆出去
    chapter = html[html.index("is-chapter"):]
    assert "标识/指示物" in chapter and "说明。" in chapter


def test_render_rules_chapter_grouping():
    """h2 章（FAQ/标识）整章一张卡；章下编号小节标注所属章名。"""
    import tempfile
    r = build.Renderer(tempfile.mkdtemp())
    blocks = [
        {"k": "h3", "text": "战团战术", "page": 2},
        {"k": "p", "text": "选择战团战术。", "page": 2},
        {"k": "h3", "text": "1.猛攻", "page": 2},
        {"k": "p", "text": "撕裂。", "page": 2},
        {"k": "h3", "text": "2.决斗家", "page": 2},
        {"k": "p", "text": "残暴。", "page": 2},
        {"k": "h2", "text": "FAQ 与勘误汇总", "page": 15},
        {"k": "p", "text": "汇总说明。", "page": 15},
        {"k": "h3", "text": "26.8 勘误", "page": 15},
        {"k": "p", "text": "勘误正文。", "page": 15},
        {"k": "h3", "text": "1.6 更新", "page": 15},
        {"k": "p", "text": "更新正文。", "page": 15},
    ]
    html = build.render_rules({"blocks": blocks}, r, "rules", "阵营规则")
    assert r.total == len(blocks)
    # 战团战术 + 1/2 战术合成一张章卡；FAQ 章卡 → 共 2 张
    assert html.count('<section class="rule-group') == 2
    assert html.count('<section class="rule-group is-chapter') == 2
    # 战术作为章卡内的小节，仍按 PDF 顺序
    first_card = html[html.index("战团战术"):html.index("FAQ 与勘误汇总")]
    for needle in ("选择战团战术。", "1.猛攻", "撕裂。", "2.决斗家", "残暴。"):
        assert needle in first_card
    assert first_card.index("1.猛攻") < first_card.index("2.决斗家")
    # FAQ 章卡内的小节保留在同一张卡里（按出现顺序、不拆卡）
    faq_start = html.index("FAQ 与勘误汇总")
    faq_html = html[faq_start:]
    for needle in ("汇总说明。", "26.8 勘误", "勘误正文。", "1.6 更新", "更新正文。"):
        assert needle in faq_html
    assert faq_html.index("26.8 勘误") < faq_html.index("1.6 更新")


def test_render_rules_default_folded():
    """规则卡可默认收起：给新手先看卡名索引；打印/无 JS 仍会展开。"""
    import tempfile
    r = build.Renderer(tempfile.mkdtemp())
    blocks = [
        {"k": "h2", "text": "FAQ 与勘误汇总", "page": 15},
        {"k": "p", "text": "汇总说明。", "page": 15},
        {"k": "h3", "text": "26.8 勘误", "page": 15},
        {"k": "p", "text": "勘误正文。", "page": 15},
    ]
    html = build.render_rules({"blocks": blocks}, r, "rules", "阵营规则", folded=True)
    assert "is-folded" in html
    assert 'aria-expanded="false"' in html
    assert "展开规则" in html
    # 无 JS 时内容直接可见（只有 .kt-js 下才隐藏），ensure 正文仍在 HTML 里
    assert "勘误正文。" in html


def test_render_codex_official_emblem():
    """官方阵营徽记：章节徽记/水印用官方图；没有徽记时退回单字。"""
    import tempfile
    emblem = "data:image/png;base64,AAAA"
    sec = build.section_shell("sec-rules", "02", "阵营规则", "<span>p.2</span>", "<p>正文</p>",
                              "FACTION RULES", codex=True, glyph="蛇", faction="蛇虫", emblem=emblem)
    assert 'data-emblem="1"' in sec
    assert 'class="sec-crest-emblem"' in sec
    assert "codex-wm-section" in sec
    r = build.Renderer(tempfile.mkdtemp())
    html = build.render_rules({"blocks": [
        {"k": "h3", "text": "钻地", "page": 2},
        {"k": "p", "text": "正文。", "page": 2},
    ]}, r, "rules", "阵营规则", faction="蛇虫", emblem=emblem)
    assert "codex-wm-card" in html
    # 无徽记 → 单字徽记/单字水印
    sec2 = build.section_shell("sec-rules", "02", "阵营规则", "", "<p>正文</p>",
                               codex=True, glyph="蛇", faction="蛇虫", emblem="")
    assert 'class="sec-crest-glyph"' in sec2
    assert "codex-wm" not in sec2


def test_render_rules_keyword_chapter_marks():
    """混沌印记 + 关键词/能力小节 → 合成一张章卡，关键词作为小节眉标。"""
    import tempfile
    r = build.Renderer(tempfile.mkdtemp())
    blocks = [
        {"k": "h3", "text": "混沌印记", "page": 2},
        {"k": "p", "text": "您必须选择以下一个关键词。", "page": 2},
        {"k": "h3", "text": "恐虐"},
        {"k": "h3", "text": "狂怒攻势"},
        {"k": "p", "text": "严重武器。", "page": 2},
        {"k": "h3", "text": "纳垢"},
        {"k": "h3", "text": "恼人生命力"},
        {"k": "p", "text": "受伤减免。", "page": 2},
        {"k": "h3", "text": "色孽"},
        {"k": "h3", "text": "超凡敏捷"},
        {"k": "p", "text": "移动+1。", "page": 2},
        {"k": "h3", "text": "阿斯塔特"},
        {"k": "p", "text": "共享规则。", "page": 2},
    ]
    html = build.render_rules({"blocks": blocks}, r, "rules", "阵营规则")
    assert r.total == len(blocks)
    assert html.count('<section class="rule-group') == 2   # 混沌印记章卡 + 阿斯塔特
    assert html.count("is-chapter") == 1
    card = html[html.index("混沌印记"):html.index("阿斯塔特")]
    assert card.count('class="chapter-sub"') == 3
    for needle in ("恐虐", "狂怒攻势", "纳垢", "恼人生命力", "色孽", "超凡敏捷"):
        assert needle in card


def test_render_operatives_switcher_and_accordion():
    import tempfile
    r = build.Renderer(tempfile.mkdtemp())
    sec = {"items": [
        {"name": "甲", "name_en": "A", "blocks": [{"k": "p", "text": "能力。", "page": 1}]},
        {"name": "乙", "name_en": "B", "blocks": []},
    ]}
    html = build.render_operatives(sec, r, "operatives", {"甲": "leader", "乙": "trooper"})
    assert '<nav class="op-switch"' in html
    assert 'data-op-target="op-2"' in html and '<span class="op-chip-role">领袖</span>甲' in html
    assert 'class="op card is-folded"' in html and 'class="op-head-main"' in html
    assert 'aria-controls="op-1-body"' in html and 'class="op-fold-body" id="op-1-body"' in html
    assert '<span class="op-role">领袖</span>' in html


def test_render_builder_v2_instances_and_faction_choices():
    builder = {
        "schema": "kt-zh-builder/2",
        "composition": {"leaders": 1, "troopers": 2},
        "faction_choices": [
            {"id": "chapter_primary", "label": "主要战团战术",
             "options": ["1.猛攻", "2.决斗家"], "rule_ref": "战团战术"},
            {"id": "chapter_sergeant", "label": "士官额外战团战术",
             "options": ["1.猛攻"], "rule_ref": "战团战术",
             "show_if_leader_ability": "战团老兵"},
        ],
        "operative_choices": [
            {"id": "mark", "label": "混沌印记", "options": ["恐虐", "无分"],
             "required": True, "rule_ref": "混沌印记", "exclude": {"甲": ["恐虐"]}},
        ],
        "operatives": [
            {"name": "甲", "role": "leader", "max": 1, "groups": []},
            {"name": "乙", "role": "trooper", "max": 2, "option_distinct": True,
             "groups": [
                 {"label": "选项1", "mode": "pick_one", "choices": [["枪A"], ["枪B"]]},
                 {"label": "替代", "mode": "pick_one", "choices": [["子弹A"]], "exclusive": True},
             ]},
        ],
        "equipment": {"faction": [{"name": "装备A"}], "common": ["1X 弹药储备"]},
    }
    html, has = build.render_builder(builder, "demo", {"甲": ["战团老兵"]})
    assert has
    assert 'data-max="2"' in html and 'data-option-distinct="1"' in html
    assert 'data-exclusive="1"' in html
    assert 'data-abilities="战团老兵"' in html
    assert 'data-show-if-leader-ability="战团老兵"' in html
    assert 'data-choice-id="chapter_primary"' in html
    assert 'id="sec-builder"' in html and "builder-summary-card" in html
    assert "b-op-check" not in html
    # 被 exclude 的「恐虐」不能出现在甲的实例选择里
    idx = html.index('data-op-name="甲"')
    segment = html[idx:html.index('data-op-name="乙"')]
    assert ">恐虐<" not in segment and ">无分<" in segment
    assert 'data-required="1"' in segment


# ---------------------------------------------------------------- 首屏加载进度

def _boot_page(extra: str = "") -> str:
    return ('<html><body><div id="page-loader"></div>'
            '<script>window.KT_BOOT = __KT_BOOT_JSON__;</script>'
            '<p>' + "正文" * 200 + '</p>'
            '<img src="data:image/webp;base64,AAAA" alt="a">'
            '<p>' + "更多" * 300 + '</p>'
            '<img src="data:image/webp;base64,BBBB" alt="b">'
            + extra +
            '</body></html>')


def test_boot_config_milestones():
    # <template> 里的图片不会进入 document.images，进度里程碑必须跳过
    page = _boot_page('<template><img src="data:image/webp;base64,CCCC" alt="t"></template>')
    cfg = build.boot_config(page, "team")
    assert cfg["bytes"] == len(page.encode("utf-8"))
    assert cfg["gz"] > 0
    assert cfg["imgs"] == 2, cfg
    assert len(cfg["pct"]) == 2
    assert cfg["pct"][0] < cfg["pct"][1]
    assert all(0 < p <= 970 for p in cfg["pct"])


def test_inject_boot_replaces_placeholder():
    page = _boot_page()
    out = build.inject_boot(page)
    assert build.BOOT_JSON_TOKEN not in out
    m = re.search(r"window\.KT_BOOT = (\{.*?\});", out)
    assert m
    cfg = json.loads(m.group(1))
    assert cfg["kind"] == "team" and cfg["imgs"] == 2


def test_inject_boot_requires_placeholder():
    try:
        build.inject_boot("<html><body>没有占位符</body></html>")
    except build.BuildError:
        pass
    else:
        raise AssertionError("模板缺占位符时应报 BuildError")


# ---------------------------------------------------------------- 运行

if __name__ == "__main__":
    import inspect
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = failed = 0
    for fn in fns:
        try:
            fn()
            passed += 1
            print(f"  ✓ {fn.__name__}")
        except Exception as e:
            failed += 1
            print(f"  ✗ {fn.__name__}: {e}")
    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
