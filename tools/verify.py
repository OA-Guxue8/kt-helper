# -*- coding: utf-8 -*-
"""整站/整库自检：逐页文本完整性、结构完整、素材存在、站点产物、禁用话术。

用法：
  python tools/verify.py                      # 全量
  python tools/verify.py --quick              # 跳过与 PDF 的逐页重比对（只查 JSON 与站点）
  python tools/verify.py --quick --team 队名片段  # 只查一支（试做陌生 PDF 时用；样例缺素材算警告）

总规词条（data/core + data/glossary）每次都查：逐页审计、core-terms 与来源一致性、
配置的 core_rules_pdf 指纹是否就是抽取时那份（总规更新后要先 python tools/make_site.py --core）。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import unicodedata
from collections import Counter

import pymupdf as fitz

from builder_audit import audit_builder_rules

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config", "paths.local.json")
TEAMS = os.path.join(ROOT, "data", "teams")
DIST = os.path.join(ROOT, "dist", "site")

BANNED = ["新手人话", "中译中", "以英文版为准", "英文优先", "GW 英文优先"]
SECTION_KEYS = ["rules", "equipment", "strategic", "firefight", "operatives"]
SECTION_TITLES = ["概览", "阵营规则", "阵营装备", "战略计谋", "交战计谋", "特工"]

errors: list[str] = []
warnings: list[str] = []
# 发布范围（config/site-teams.json 登记的队伍）与本次校验范围（--team 片段筛选）
REGISTERED: set[str] = set()
SCOPE: set[str] = set()


def load_registered() -> set[str]:
    """发布范围：site-teams.json 里登记的 slug。未登记 = 试做/草稿队伍，要求可放宽。"""
    path = os.path.join(ROOT, "config", "site-teams.json")
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError:
        return set()
    return {str(t["slug"]) for t in data.get("teams", []) if t.get("slug")}


def load_config() -> dict:
    if not os.path.isfile(CONFIG):
        raise SystemExit(
            "找不到 config/paths.local.json\n"
            "请先复制 config/paths.example.json 为 paths.local.json，"
            "然后填写 zh_team_dir（中文人工汉化 PDF 所在目录）等路径。"
        )
    with open(CONFIG, encoding="utf-8-sig") as f:
        return json.load(f)


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_core(cfg: dict) -> None:
    """总规词条数据：审计干净、core-terms 与 core-rules 同源、与配置的 PDF 同一份。"""
    print("校验总规词条数据…")
    core_path = os.path.join(ROOT, "data", "core", "core-rules.json")
    terms_path = os.path.join(ROOT, "data", "glossary", "core-terms.json")
    if not os.path.isfile(core_path):
        errors.append("[总规] 缺少 data/core/core-rules.json（运行 python tools/extract_core.py）")
        return
    try:
        core = json.load(open(core_path, encoding="utf-8"))
    except ValueError as exc:
        errors.append(f"[总规] core-rules.json 解析失败：{exc}")
        return
    src = core.get("source") or {}
    audit = core.get("audit") or {}
    bad = [m for m in (audit.get("page_char_mismatch") or []) if m]
    if bad:
        errors.append(f"[总规] 逐页审计异常 {len(bad)} 页（可能丢字，重跑 tools/extract_core.py）")
    if not core.get("toc"):
        errors.append("[总规] core-rules.json 缺书签目录（toc）")
    if int(audit.get("text_chars") or 0) < 10000:
        errors.append("[总规] core-rules 正文字数异常偏少，疑似抽取失败")

    terms_doc: dict = {}
    terms: list = []
    tsrc: dict = {}
    if not os.path.isfile(terms_path):
        errors.append("[总规] 缺少 data/glossary/core-terms.json（运行 python tools/build_core_terms.py）")
    else:
        try:
            terms_doc = json.load(open(terms_path, encoding="utf-8"))
        except ValueError as exc:
            errors.append(f"[总规] core-terms.json 解析失败：{exc}")
            terms_doc = {}
        tsrc = terms_doc.get("source") or {}
        terms = terms_doc.get("terms") or []
        if tsrc.get("version") != (core.get("meta") or {}).get("version"):
            errors.append("[总规] core-terms 与 core-rules 的总规版本不一致（重跑 tools/build_core_terms.py）")
        if tsrc.get("sha256") != src.get("sha256"):
            errors.append("[总规] core-terms 与 core-rules 的来源 sha256 不一致")
        if tsrc.get("pages") != src.get("pages"):
            errors.append("[总规] core-terms 与 core-rules 的页数不一致")
        pages = int(src.get("pages") or 0)
        if len(terms) < 80:
            warnings.append(f"[总规] 词条偏少（{len(terms)}），确认是否符合预期")
        for t in terms:
            page = (t.get("source") or {}).get("page")
            if not isinstance(page, int) or not (1 <= page <= pages):
                errors.append(f"[总规] 词条「{t.get('term')}」页码异常：{page}")
            if not (t.get("full") or "").strip():
                errors.append(f"[总规] 词条「{t.get('term')}」正文为空")

    pdf = cfg.get("core_rules_pdf")
    if pdf and os.path.isfile(pdf):
        if src.get("sha256") and file_sha256(pdf) != src.get("sha256"):
            errors.append("[总规] 配置的 core_rules_pdf 与 core-rules.json 来源不是同一份（PDF 更新了？"
                          "请重跑 python tools/make_site.py --core）")
    elif pdf:
        errors.append(f"[总规] core_rules_pdf 指向的文件不存在：{pdf}")
    else:
        warnings.append("[总规] 未配置 core_rules_pdf，跳过 PDF 指纹校验（config/paths.local.json）")
    print(f"  总规 {tsrc.get('version') or (core.get('meta') or {}).get('version')} · "
          f"{len(terms)} 词条 · 审计异常 {len(bad)} 页")


def norm(text: str) -> str:
    for g in "\uf0b7\uf0a7\uf0d8\uf0fc\u2022\u2028\u2029":
        text = text.replace(g, "")
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs"))
    return re.sub(r"\s+", "", text)


def iter_blocks(team: dict):
    for b in team["overview"]["cover"]:
        yield b
    for b in team["overview"]["roster"]["blocks"]:
        yield b
    for b in team["overview"]["prototypes"]["blocks"]:
        yield b
    sec = team["sections"]
    for b in sec["rules"]["blocks"]:
        yield b
    for key in ("equipment", "strategic", "firefight"):
        for b in sec[key].get("intro", []):
            yield b
        for item in sec[key]["items"]:
            for b in item["blocks"]:
                yield b
    for b in sec["operatives"].get("intro", []):
        yield b
    for item in sec["operatives"]["items"]:
        for b in item["blocks"]:
            yield b
    for table in sec["record"].get("tables", []):
        for row in table["rows"]:
            if row.get("k") == "img":
                yield row


def verify_team(slug: str, cfg: dict, quick: bool) -> None:
    path = os.path.join(TEAMS, slug, "team.json")
    try:
        with open(path, encoding="utf-8") as f:
            team = json.load(f)
    except Exception as e:
        errors.append(f"[{slug}] team.json 解析失败：{e}")
        return
    meta = team.get("meta", {})
    for key in ("name_zh", "name_en", "version"):
        if not meta.get(key):
            errors.append(f"[{slug}] meta.{key} 缺失")
    if not meta.get("name_zh"):
        return
    sec = team.get("sections", {})
    for key in SECTION_KEYS:
        if key not in sec:
            errors.append(f"[{slug}] 缺少 sections.{key}")
    if sec.get("rules", {}).get("blocks") is None or not sec.get("rules", {}).get("blocks"):
        errors.append(f"[{slug}] 阵营规则为空")
    for key, label in (("equipment", "阵营装备"), ("strategic", "战略计谋"), ("firefight", "交战计谋")):
        items = sec.get(key, {}).get("items", [])
        if not items:
            errors.append(f"[{slug}] {label}为空")
        elif len(items) not in (3, 4, 5, 6):
            warnings.append(f"[{slug}] {label}条目数异常：{len(items)}")
        for item in items:
            if not item.get("name"):
                errors.append(f"[{slug}] {label}有条目缺名字")
            if not item.get("blocks"):
                warnings.append(f"[{slug}] {label}「{item.get('name')}」正文为空")
    ops = sec.get("operatives", {}).get("items", [])
    if not ops:
        errors.append(f"[{slug}] 特工卡为空")
    for i, op in enumerate(ops):
        if not op.get("name"):
            warnings.append(f"[{slug}] 第 {i + 1} 张卡没有名字")
        if not op.get("card"):
            errors.append(f"[{slug}] 特工卡 {op.get('name')} 缺卡图")
        if not op.get("blocks"):
            warnings.append(f"[{slug}] 特工卡 {op.get('name')} 没有能力文字")
    # 同页多张卡图（整卡 + 局部图）可能被拆成重复卡：重名时提示人工核对
    op_names = [str(op.get("name") or "") for op in ops]
    dup_names = sorted({n for n in op_names if n and op_names.count(n) > 1})
    if dup_names:
        warnings.append(f"[{slug}] 特工卡重名（疑似同页多张卡图拆出重复卡）：{'、'.join(dup_names[:5])}")
    # 素材存在性：整目录缺失 = 干净检出/还没抽取，只警告；目录在但引用文件缺 = 错误
    assets_dir = os.path.join(TEAMS, slug, "assets")
    if not os.path.isdir(assets_dir):
        warnings.append(f"[{slug}] 素材目录不存在（干净检出/未抽取时正常，跑 extract_zh.py 生成）")
    else:
        missing = 0
        for b in iter_blocks(team):
            if b.get("k") == "img":
                if not os.path.exists(os.path.join(assets_dir, b["file"])):
                    missing += 1
        for op in ops:
            for card in op.get("card", []):
                if not os.path.exists(os.path.join(assets_dir, card["file"])):
                    missing += 1
            kw = op.get("keywords_img")
            if kw and not os.path.exists(os.path.join(assets_dir, kw["file"])):
                missing += 1
        if missing:
            errors.append(f"[{slug}] 有 {missing} 个引用图片不存在（先跑 extract_zh.py）")
    # 全身模型图（抽不到不算致命，但要在警告里看到）
    art_missing = 0
    for op in ops:
        art = op.get("art")
        if not art:
            art_missing += 1
            continue
        if not os.path.exists(os.path.join(assets_dir, art["file"])):
            art_missing += 1
    if art_missing:
        warnings.append(f"[{slug}] 有 {art_missing}/{len(ops)} 张特工缺全身图（跑 extract_art.py）")
    # 编队数据：登记队伍必须有；试做/草稿队伍缺编队只算警告（一档交付）
    builder_path = os.path.join(TEAMS, slug, "builder.json")
    if not os.path.exists(builder_path):
        if slug in REGISTERED:
            errors.append(f"[{slug}] 缺少 builder.json（编队数据）")
        else:
            warnings.append(f"[{slug}] 缺少 builder.json（编队工具暂不显示；补齐后即二档成品）")
    else:
        try:
            b = json.load(open(builder_path, encoding="utf-8"))
            allowed = set()
            for b2 in iter_blocks(team):
                if b2.get("text"):
                    allowed.add(norm(b2["text"]))
            rec_text = norm("".join(r.get("text", "") for t in team["sections"].get("record", {}).get("tables", []) for r in t["rows"]))
            op_names = {o["name"] for o in ops}
            for o in b.get("operatives", []):
                if o["name"] not in op_names:
                    errors.append(f"[{slug}] builder 特工名不在特工列表：{o['name']}")
                for g in o.get("groups", []):
                    for ch in g.get("choices", []):
                        for n in ch:
                            if norm(n) not in rec_text and norm(n) not in allowed:
                                warnings.append(f"[{slug}] builder 选项名未在队 PDF 文字中找到：{n}")
            for e in b.get("equipment", {}).get("faction", []):
                if norm(e["name"]) not in rec_text and norm(e["name"]) not in allowed:
                    warnings.append(f"[{slug}] builder 装备名未在队 PDF 文字中找到：{e['name']}")
            # 阵营规则选择：选项必须是该队阵营规则里的标题原文
            rules_heads = {norm(b2.get("text", "")) for b2 in team["sections"].get("rules", {}).get("blocks", [])
                           if b2.get("k") in ("h2", "h3")}
            rules_text = norm("".join(b2.get("text", "") for b2 in team["sections"].get("rules", {}).get("blocks", [])))
            for choice in b.get("faction_choices") or []:
                for opt in choice.get("options") or []:
                    if norm(opt) not in rules_heads:
                        errors.append(f"[{slug}] builder 战团/规则选项不是阵营规则标题：{opt}")
            for choice in b.get("operative_choices") or []:
                for opt in choice.get("options") or []:
                    if norm(opt) not in rules_heads and norm(opt) not in rules_text:
                        warnings.append(f"[{slug}] builder 特工选项未在阵营规则中找到：{opt}")
                for op_name, values in (choice.get("exclude") or {}).items():
                    if op_name not in op_names:
                        errors.append(f"[{slug}] builder exclude 的特工不在特工列表：{op_name}")
                    for value in values:
                        if norm(value) not in {norm(x) for x in (choice.get("options") or [])}:
                            errors.append(f"[{slug}] builder exclude 值不在 options 内：{value}")
            if not b.get("operatives"):
                errors.append(f"[{slug}] builder.json 没有特工")
            for issue in audit_builder_rules(team, b):
                if slug in REGISTERED:
                    errors.append(f"[{slug}] 编队规则漏项：{issue}")
                else:
                    warnings.append(f"[{slug}] 编队规则漏项：{issue}")
        except Exception as e:
            errors.append(f"[{slug}] builder.json 解析失败：{e}")
    # 关键词词库（本队规则说明）
    gl = team.get("glossary") or []
    if len(gl) < 3:
        warnings.append(f"[{slug}] 本队关键词词条过少：{len(gl)}")
    # 审计
    audit = team.get("audit", {})
    bad_pages = audit.get("page_char_mismatch") or []
    if bad_pages:
        errors.append(f"[{slug}] 抽取审计有 {len(bad_pages)} 页文本不一致：{[p.get('page') for p in bad_pages[:6]]}")
    # 禁用话术
    for b in iter_blocks(team):
        text = b.get("text", "") or ""
        for word in BANNED:
            if word in text:
                errors.append(f"[{slug}] 正文出现禁用话术「{word}」：{text[:40]}")
    # 与 PDF 独立比对（--quick 跳过）
    #   A) 全文字符完整性：PDF 全文 == JSON 所有文字块 + 被结构化掉的板块标题（Counter 相等）
    #   B) 每个文字块必须是其标记页 PDF 原文的子串（逐字/页码双重保证）
    if not quick:
        pdf_name = team.get("source", {}).get("file")
        pdf_path = os.path.join(cfg.get("zh_team_dir", ""), pdf_name) if pdf_name else ""
        if not pdf_path or not os.path.exists(pdf_path):
            warnings.append(f"[{slug}] 找不到源 PDF，跳过与 PDF 的重比对：{pdf_name}")
        else:
            doc = fitz.open(pdf_path)
            pdf_pages = {i + 1: norm(page.get_text("text")) for i, page in enumerate(doc)}
            pdf_all = "".join(pdf_pages[p] for p in sorted(pdf_pages))
            json_parts: list[str] = []
            for b in iter_blocks(team):
                if b.get("k") != "img":
                    json_parts.append(norm(b.get("text", "")))
            for key in ("equipment", "strategic", "firefight"):
                for item in team["sections"][key].get("items", []):
                    json_parts.append(norm(item.get("name", "")))
            for table in team["sections"]["record"].get("tables", []):
                for row in table["rows"]:
                    if row.get("k") in ("group", "row"):
                        json_parts.append(norm(row.get("text", "")))
            # 记录表每张表都有一行"对战局数 / 1 / 2 / 3"表头，抽取时按结构消费掉
            for _ in range(pdf_all.count("对战局数")):
                json_parts.append("对战局数123")
            def drop_title(sec: dict, default: str = "") -> str:
                return sec.get("title_original") or sec.get("title") or default

            dropped = [drop_title(team["overview"]["roster"]), drop_title(team["overview"]["prototypes"]),
                       drop_title(team["sections"]["rules"]), drop_title(team["sections"]["equipment"]),
                       drop_title(team["sections"]["strategic"]), drop_title(team["sections"]["firefight"]),
                       team["sections"]["record"].get("title", "")]
            json_all = "".join(json_parts) + "".join(norm(t) for t in dropped)
            if Counter(pdf_all) != Counter(json_all):
                diff = (Counter(pdf_all) - Counter(json_all)) + (Counter(json_all) - Counter(pdf_all))
                errors.append(f"[{slug}] 全文与 PDF 字符不守恒：{dict(list(diff.items())[:10])}")
            bad = 0
            for b in iter_blocks(team):
                if b.get("k") == "img" or not b.get("text"):
                    continue
                page = b.get("page")
                if not page or page not in pdf_pages:
                    bad += 1
                    continue
                if norm(b["text"]) not in pdf_pages[page]:
                    bad += 1
                    if bad <= 3:
                        errors.append(f"[{slug}] 块不在 p{page} 原文中：{b['text'][:40]}")
            if bad > 3:
                errors.append(f"[{slug}] 共 {bad} 个文字块与所在页原文不匹配")
            # 关键词词条必须是 PDF 原文（词条 full 含于其标注页）
            bad_gl = 0
            for g in team.get("glossary") or []:
                pg = (g.get("source") or {}).get("page")
                if not pg or pg not in pdf_pages or norm(g.get("full", "")) not in pdf_pages[pg]:
                    bad_gl += 1
            if bad_gl:
                errors.append(f"[{slug}] 有 {bad_gl} 条关键词词条不是所在页 PDF 原文")


def html_text(path: str) -> tuple[str, str]:
    with open(path, encoding="utf-8") as f:
        html = f.read()
    text = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S)
    # Ability classification labels are UI chrome. Exclude only these labels
    # when checking contiguous PDF text across a recovered action heading.
    text = re.sub(r'<span class="op-skill-kind">(?:专属行动|特工能力)</span>', '', text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&quot;", '"').replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    return html, norm(text)


def _count_images_outside_templates(html: str) -> int:
    total = len(re.findall(r"<img\s[^>]*>", html))
    in_tpl = 0
    pos = 0
    while True:
        start = re.search(r"<template\b", html[pos:], re.I)
        if not start:
            break
        begin = pos + start.end()
        end = html.find("</template>", begin)
        if end < 0:
            break
        in_tpl += len(re.findall(r"<img\s[^>]*>", html[begin:end]))
        pos = end + len("</template>")
    return max(0, total - in_tpl)


def check_loader_feedback(html: str, label: str) -> None:
    """首屏加载反馈：结构、内联脚本与构建期真实里程碑（window.KT_BOOT）必须齐全。

    反馈层退化成“假动画”或整块缺失时，用户在慢网下又会以为页面卡死。
    """
    if 'id="page-loader"' not in html or 'id="loader-bar-fill"' not in html:
        errors.append(f"[站点] {label} 缺少首屏加载进度反馈（#page-loader / 进度条）")
        return
    if "[kt-loader]" not in html:
        errors.append(f"[站点] {label} 缺少内联加载进度脚本（template/loader.js 未注入）")
    m = re.search(r"window\.KT_BOOT\s*=\s*(\{.*?\});", html, re.S)
    if not m:
        errors.append(f"[站点] {label} 缺少 window.KT_BOOT（加载进度没有真实里程碑）")
        return
    try:
        boot = json.loads(m.group(1))
    except ValueError:
        errors.append(f"[站点] {label} 的 window.KT_BOOT 不是合法 JSON")
        return
    if not isinstance(boot.get("bytes"), int) or boot["bytes"] <= 0:
        errors.append(f"[站点] {label} 的 KT_BOOT.bytes 无效")
    imgs, pcts = boot.get("imgs"), boot.get("pct")
    if not isinstance(imgs, int) or not isinstance(pcts, list):
        errors.append(f"[站点] {label} 的 KT_BOOT 缺少 imgs/pct")
        return
    if len(pcts) != imgs:
        errors.append(f"[站点] {label} 的 KT_BOOT.pct 数量（{len(pcts)}）与 imgs（{imgs}）不一致")
    real = _count_images_outside_templates(html)
    if real != imgs:
        warnings.append(f"[站点] {label} 的加载里程碑图片数 {imgs} 与页面 <img> {real} 不一致")
    last = 0
    for i, pct in enumerate(pcts):
        if not isinstance(pct, int) or pct <= 0 or pct > 970:
            errors.append(f"[站点] {label} 的 KT_BOOT.pct 第 {i + 1} 项越界：{pct}")
            break
        if pct <= last:
            errors.append(f"[站点] {label} 的 KT_BOOT.pct 不是递增序列（第 {i + 1} 项 {pct}）")
            break
        last = pct


def verify_site() -> None:
    if not os.path.isdir(DIST):
        warnings.append("dist/site 不存在（还没构建；预览单队用 python tools/build.py <slug>）")
        return
    if not SCOPE:
        index = os.path.join(DIST, "index.html")
        if not os.path.exists(index):
            errors.append("缺少 dist/site/index.html")
        else:
            try:
                with open(index, encoding="utf-8") as f:
                    index_html = f.read()
                check_loader_feedback(index_html, "index.html")
            except OSError as e:
                errors.append(f"[站点] index.html 读取失败：{e}")
    with open(os.path.join(TEAMS, "index.json"), encoding="utf-8") as f:
        team_index = json.load(f)
    for row in team_index:
        slug = row["slug"]
        if SCOPE and slug not in SCOPE:
            continue
        path = os.path.join(DIST, f"{slug}.html")
        if not os.path.exists(path):
            errors.append(f"[站点] 缺少 {slug}.html")
            continue
        size = os.path.getsize(path)
        if size > 3.0 * 1024 * 1024:
            errors.append(f"[站点] {slug}.html 过大：{size / 1024 / 1024:.1f}MB")
        elif size > 2.5 * 1024 * 1024:
            warnings.append(f"[站点] {slug}.html 偏大：{size / 1024 / 1024:.1f}MB")
        html, text = html_text(path)
        check_loader_feedback(html, f"{slug}.html")
        for title in SECTION_TITLES:
            if title not in text:
                errors.append(f"[站点] {slug}.html 缺少板块文字「{title}」")
        # 折叠阅读版：6 个板块头 + 编队工具并入概览；编队摘要仍在打印中输出
        if 'id="builder"' not in html:
            if slug in REGISTERED:
                errors.append(f"[站点] {slug}.html 缺少编队工具（#builder）")
            else:
                warnings.append(f"[站点] {slug}.html 没有编队工具（草稿队伍缺 builder.json 时正常）")
        sec_count = len(re.findall(r'data-sec="sec-', html))
        if sec_count != 6:
            warnings.append(f"[站点] {slug}.html 板块数 {sec_count}（预期 6）")
        if 'class="sec-toggle"' not in html:
            warnings.append(f"[站点] {slug}.html 缺少板块折叠按钮")
        if 'op-switch' not in html:
            warnings.append(f"[站点] {slug}.html 缺少特工快速切换条")
        if 'rule-group' not in html and "阵营规则" in text:
            warnings.append(f"[站点] {slug}.html 阵营规则没有按标题分组")
        for word in BANNED:
            if word in text:
                errors.append(f"[站点] {slug}.html 出现禁用话术「{word}」")
        if "Games Workshop" not in html and "GW" not in html:
            warnings.append(f"[站点] {slug}.html 页脚缺少版权说明")
        # 战略/交战必须是独立板块（出现次数 >=2：导航 + 标题）
        for label in ("战略计谋", "交战计谋"):
            if text.count(label) < 2:
                errors.append(f"[站点] {slug}.html 「{label}」不像独立板块（出现 {text.count(label)} 次）")
        # 关键词说明（ref）：条目下的规则解释必须能做打印的正文里出现；数量与 JSON 一致
        try:
            team = json.load(open(os.path.join(TEAMS, slug, "team.json"), encoding="utf-8"))
            refs = []
            # 全部 ref（含 sections.rules 里原位保留的）都与页面的 data-kind="ref" 对齐
            for b in team["sections"]["rules"].get("blocks", []):
                if b.get("k") == "ref":
                    refs.append(b.get("text", ""))
            for key in ("equipment", "strategic", "firefight", "operatives"):
                for item in team["sections"][key].get("items", []):
                    for b in item.get("blocks", []):
                        if b.get("k") == "ref":
                            refs.append(b.get("text", ""))
            long_refs = [t for t in refs if len(t) >= 10]
            missing_refs = [t for t in long_refs if norm(t) not in text]
            if missing_refs:
                errors.append(f"[站点] {slug}.html 有 {len(missing_refs)} 条 ref 规则说明未显示：{missing_refs[0][:30]}")
            marker = html.count('data-kind="ref"')
            if marker:
                if marker != len(refs):
                    warnings.append(f"[站点] {slug}: data-kind=ref 标记 {marker} 个，JSON ref {len(refs)} 个")
            elif refs:
                warnings.append(f"[站点] {slug}: 模板没有 data-kind=ref 标记，无法自动核对 ref 数量")
            # 来源声明必须与实际附带的英文素材一致：没有素材就不能声称图/武器表来自 GW。
            team_dir_slug = os.path.join(TEAMS, slug)
            team_ops = team.get("sections", {}).get("operatives", {}).get("items", [])
            actual_art = any(isinstance(o, dict) and isinstance(o.get("art"), dict) and o["art"].get("file") for o in team_ops)
            gwp = os.path.join(team_dir_slug, "gw-weapons.json")
            gwd = json.load(open(gwp, encoding="utf-8")) if os.path.isfile(gwp) else {}
            gwops = gwd.get("operatives") if isinstance(gwd, dict) else {}
            actual_weapons = isinstance(gwops, dict) and any(isinstance(o, dict) and o.get("name") in gwops for o in team_ops)
            claimed_art = ("全身模型图来自 GW" in html) or ("全身模型图与可切换的武器文字版来自 GW" in html)
            claimed_weapons = ("英文武器表来自 GW 队规" in html) or ("武器文字版来自 GW" in html) or ("可切换的武器文字版来自 GW" in html)
            if claimed_art and not actual_art:
                errors.append(f"[站点] {slug}.html 声称有 GW 全身模型图，但数据里没有 art")
            if claimed_weapons and not actual_weapons:
                errors.append(f"[站点] {slug}.html 声称有 GW 武器文字版，但数据里没有 gw-weapons.json")
        except Exception as e:
            warnings.append(f"[站点] {slug}: ref 检查跳过（{e}）")
        # 编队工具（并入概览编成）必须存在；比赛记录表必须已移除
        if "编队" not in text:
            errors.append(f"[站点] {slug}.html 缺少「编队」工具文字")
        if "比赛记录表" in text:
            errors.append(f"[站点] {slug}.html 仍出现「比赛记录表」（用户要求移除）")
        # 全身图 / 悬浮词条标记（模板约定 data-art / data-term；没有标记时只警告）
        try:
            team = json.load(open(os.path.join(TEAMS, slug, "team.json"), encoding="utf-8"))
            ops = team["sections"]["operatives"]["items"]
            art_n = len(re.findall(r'data-kind="art"', html))
            if art_n:
                if art_n < len([o for o in ops if o.get("art")]):
                    warnings.append(f"[站点] {slug}: data-kind=art {art_n} 个，少于全身图 {len([o for o in ops if o.get('art')])} 张")
            else:
                warnings.append(f"[站点] {slug}: 未发现 data-kind=art 标记，无法自动核对全身图")
            # 悬浮词条：页面注入 window.KT_GLOSSARY（客户端做最长匹配高亮）
            m = re.search(r"window\.KT_GLOSSARY\s*=\s*(\[.*?\]);", html, re.S)
            if not m:
                warnings.append(f"[站点] {slug}: 未找到 window.KT_GLOSSARY，悬浮词条可能没注入")
            else:
                try:
                    gl = json.loads(m.group(1))
                    if len(gl) < 20:
                        warnings.append(f"[站点] {slug}: glossary 词条过少（{len(gl)}）")
                    team_terms = {g.get("term") for g in (team.get("glossary") or [])}
                    page_terms = {g.get("term") for g in gl}
                    miss_terms = sorted(team_terms - page_terms)
                    if miss_terms:
                        warnings.append(f"[站点] {slug}: 本队词条未注入 {len(miss_terms)} 个：{miss_terms[:5]}")
                    # 词条 full 必须与数据同文（取本队第一条核对）
                    data_full = {g.get("term"): g.get("full") for g in (team.get("glossary") or [])}
                    for g in gl:
                        if g.get("term") in data_full and data_full[g["term"]]:
                            if norm(data_full[g["term"]]) not in norm(g.get("full", "")):
                                warnings.append(f"[站点] {slug}: 词条「{g['term']}」与数据原文不一致")
                                break
                except Exception as e:
                    warnings.append(f"[站点] {slug}: KT_GLOSSARY 解析失败（{e}）")
        except Exception as e:
            warnings.append(f"[站点] {slug}: 全身图/词条检查跳过（{e}）")
        # 通用抽查：每队取前 2 条交战计谋，验证第 1 个超 30 字的 p/li 块原文出现在页面
        try:
            team_data = json.load(open(os.path.join(TEAMS, slug, "team.json"), encoding="utf-8"))
            for item in team_data["sections"].get("firefight", {}).get("items", [])[:2]:
                for b in item.get("blocks", []):
                    if b.get("k") in ("p", "li") and b.get("text") and len(b["text"]) > 30:
                        if norm(b["text"]) not in text:
                            errors.append(f"[站点] {slug}「{item['name']}」正文未逐字出现在页面")
                        break
        except Exception as e:
            warnings.append(f"[站点] {slug}: 交战计谋逐字抽查跳过（{e}）")



def _team_matches(slug: str, meta: dict, source: dict, filters: list[str]) -> bool:
    hay = " ".join([slug, str(meta.get("name_zh") or ""), str(meta.get("name_en") or ""),
                    str((source or {}).get("file") or "")])
    return any(f and f in hay for f in filters)


def _parse_team_filters(argv: list[str]) -> list[str]:
    filters = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--team" and i + 1 < len(argv):
            filters.append(argv[i + 1])
            i += 2
            continue
        if a.startswith("--team="):
            filters.append(a.split("=", 1)[1])
        i += 1
    return [f.strip() for f in filters if f.strip()]


def main() -> None:
    if "--help" in sys.argv or "-h" in sys.argv:
        print(__doc__ or "")
        print(
            "用法：\n"
            "  python tools/verify.py                      # 全量校验\n"
            "  python tools/verify.py --quick              # 跳过与 PDF 的逐页重比对\n"
            "  python tools/verify.py --quick --team 队名片段  # 只校验匹配的队伍（试做陌生 PDF 时用）\n"
            "\n"
            "说明：未在 config/site-teams.json 登记的队伍（试做/草稿）缺全身图、缺编队数据只算警告；\n"
            "      按页兜底队伍只核对页面可构建与逐页字符守恒，不做六板块校验。\n"
        )
        return
    quick = "--quick" in sys.argv
    cfg = load_config()
    with open(os.path.join(TEAMS, "index.json"), encoding="utf-8") as f:
        index = json.load(f)
    global REGISTERED, SCOPE
    REGISTERED = load_registered()
    filters = _parse_team_filters(sys.argv)
    if filters:
        SCOPE = {row["slug"] for row in index
                 if _team_matches(row["slug"], row, row, filters)}
        if not SCOPE:
            for name in sorted(os.listdir(TEAMS)):
                if name.startswith("_"):
                    continue
                team_json = os.path.join(TEAMS, name, "team.json")
                if not os.path.isfile(team_json):
                    continue
                try:
                    data = json.load(open(team_json, encoding="utf-8"))
                except Exception:
                    continue
                if _team_matches(name, data.get("meta") or {}, data.get("source") or {}, filters):
                    SCOPE.add(name)
        if not SCOPE:
            raise SystemExit("--team 没有匹配到队伍：" + " / ".join(filters))
        print(f"检查 {len(SCOPE)} 支队伍（--team {' / '.join(filters)}）…")
        covered = set()
        for row in index:
            if row["slug"] not in SCOPE:
                continue
            covered.add(row["slug"])
            verify_team(row["slug"], cfg, quick)
        for slug in sorted(SCOPE - covered):
            team_json = os.path.join(TEAMS, slug, "team.json")
            try:
                data = json.load(open(team_json, encoding="utf-8"))
            except Exception as e:
                errors.append(f"[{slug}] team.json 解析失败：{e}")
                continue
            if data.get("schema") == "kt-zh-team-fallback/1":
                audit = data.get("audit") or {}
                mismatch = [m for m in (audit.get("page_char_mismatch") or []) if m]
                if mismatch:
                    errors.append(f"[{slug}] 按页兜底有 {len(mismatch)} 页字符不守恒（可能丢字，见 team.json audit）")
                page_path = os.path.join(DIST, f"{slug}.html")
                if os.path.isfile(page_path):
                    page_html, _text = html_text(page_path)
                    check_loader_feedback(page_html, f"{slug}.html")
                    if "fallback-notice" not in page_html:
                        errors.append(f"[站点] {slug}.html 缺少按页兜底提示条")
                else:
                    warnings.append(f"[{slug}] 页面还没构建（python tools/build.py {slug}）")
                warnings.append(f"[{slug}] 按页兜底队伍：跳过六板块校验；逐页字符守恒 {audit.get('text_pages', 0)} 页"
                                f"（文字 {audit.get('text_chars', 0)} / 图 {audit.get('images_kept', 0)}）")
            else:
                verify_team(slug, cfg, quick)
    else:
        print(f"检查 {len(index)} 支队伍…")
        for row in index:
            verify_team(row["slug"], cfg, quick)
    verify_core(cfg)
    verify_site()
    print()
    if warnings:
        print(f"⚠ 警告 {len(warnings)} 条：")
        for w in warnings[:80]:
            print("  -", w)
        if len(warnings) > 80:
            print(f"  … 其余 {len(warnings) - 80} 条省略")
    if errors:
        print(f"\n✗ 错误 {len(errors)} 条：")
        for e in errors[:120]:
            print("  -", e)
        if len(errors) > 120:
            print(f"  … 其余 {len(errors) - 120} 条省略")
        raise SystemExit(1)
    label = len(SCOPE) if SCOPE else len(index)
    print(f"\n✓ 全部通过（{label} 队；警告 {len(warnings)} 条）")


if __name__ == "__main__":
    main()
