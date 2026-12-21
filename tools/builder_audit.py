# -*- coding: utf-8 -*-
"""编队契约审计：把 PDF 里明确写出的必选规则/全队限量变成可自动检查的漏项。

背景：只把正文与记录表搬进 JSON，并不等于“编队工具做完了”。如果某条规则要求
“选了此特工后必须从 N 项里选一项”，或“全队某类武器最多 N 件”，而 builder 里没有
相应字段，页面仍会显示“已满编”，这就是工具的真实漏项。本模块只做静态、可回溯的
规则信号识别与契约一致性校验；不裁定游戏规则，也不补写规则正文。
"""
from __future__ import annotations

import json
import os
import re

CN_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _norm(text) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def _num(text: str) -> int | None:
    text = str(text or "").strip()
    if text.isdigit():
        return int(text)
    if text in CN_NUM:
        return CN_NUM[text]
    if len(text) == 2 and text[0] == "十" and text[1] in CN_NUM:
        return 10 + CN_NUM[text[1]]
    if len(text) == 2 and text.endswith("十") and text[0] in CN_NUM:
        return CN_NUM[text[0]] * 10
    return None


def choice_items(choice) -> list[str]:
    if isinstance(choice, (list, tuple)):
        return [str(x).strip() for x in choice if str(x).strip()]
    text = str(choice).strip()
    return [text] if text else []


def required_team_choices(team: dict) -> list[dict]:
    """识别特工正文里的『选入此特工后，从下列规则/效果中选一项』强制选择。"""
    out = []
    ops = ((team.get("sections") or {}).get("operatives") or {}).get("items") or []
    for op in ops:
        if not isinstance(op, dict):
            continue
        blocks = op.get("blocks") or []
        joined = _norm("".join(str(b.get("text") or "") for b in blocks if isinstance(b, dict)))
        if not (re.search(r"(?:如果|当).{0,8}(?:此特工|该特工)被选择", joined)
                and re.search(r"选择以下.{0,16}(?:中的一个|之一)", joined)):
            continue
        label = ""
        for b in blocks:
            if isinstance(b, dict) and _norm(b.get("text")):
                m = re.match(r"^\s*([^：:，。]{2,16})[：:]", str(b.get("text") or ""))
                if m:
                    label = m.group(1).strip()
                break
        options = []
        started = False
        for b in blocks:
            if not isinstance(b, dict):
                continue
            text = str(b.get("text") or "")
            if not started:
                if re.search(r"选择以下.{0,16}(?:中的一个|之一)", _norm(text)):
                    started = True
                continue
            if b.get("k") in ("h2", "h3", "ref"):
                break
            if b.get("k") == "li":
                m = re.match(r"^\s*([^：:，。]{2,12})[：:]", text)
                if m:
                    options.append(m.group(1).strip())
        out.append({"operative": str(op.get("name") or ""), "rule_ref": label,
                    "options": options, "required": True})
    return out


def required_limits(team: dict) -> list[dict]:
    """识别 roster 原文『最多只能包含 <数量><量词><名称>（a、b、c 都属于<名称>）』。"""
    out = []
    roster = ((team.get("overview") or {}).get("roster") or {}).get("blocks") or []
    for b in roster:
        if not isinstance(b, dict):
            continue
        text = str(b.get("text") or "")
        m = re.search(r"最多只能包含\s*([零一二两三四五六七八九十\d]+)\s*([件个名把张支套])\s*([^（(。；;\s]+)", text)
        if not m:
            continue
        cap = _num(m.group(1))
        label = m.group(3).strip()
        if cap is None:
            continue
        choices = []
        pm = re.search(r"[（(]([^）)]+)[）)]", text[m.end():])
        if pm and "都属于" in pm.group(1):
            part = pm.group(1).split("都属于", 1)[0]
            choices = [x.strip() for x in re.split(r"[、,，]|以及|和", part) if x.strip()]
        out.append({"id": "roster_max_" + label, "label": label, "max": cap, "choices": choices})
    return out


def audit_builder_rules(team: dict, builder: dict | None) -> list[str]:
    """返回遗漏/不一致项列表。空列表 = PDF 中检测到的明确义务均已在 builder 建模。"""
    if not isinstance(builder, dict):
        return ["缺少 builder.json，无法审计规则义务"]
    issues = []
    declared_team = [x for x in (builder.get("team_choices") or []) if isinstance(x, dict)]
    detected_team = required_team_choices(team)
    op_names = {str(o.get("name") or "") for o in (((team.get("sections") or {}).get("operatives") or {}).get("items") or []) if isinstance(o, dict)}
    ops_source = {}
    for op in (((team.get("sections") or {}).get("operatives") or {}).get("items") or []):
        if isinstance(op, dict):
            ops_source[str(op.get("name") or "")] = _norm("".join(str(b.get("text") or "") for b in op.get("blocks") or [] if isinstance(b, dict)))
    for req in detected_team:
        match = [x for x in declared_team if x.get("show_if_operative") == req["operative"] and x.get("rule_ref") == req["rule_ref"]]
        if not match:
            issues.append(f"漏建模：特工「{req['operative']}」的“{req['rule_ref']}”强制选择（PDF 列出：{'、'.join(req['options'])}）；请补 team_choices")
        else:
            dec = match[0]
            if not dec.get("required"):
                issues.append(f"必选标记缺失：team_choices「{req['rule_ref']}」应设 required=true")
            if set(req["options"]) and set(req["options"]) - set(dec.get("options") or []):
                issues.append(f"选项不全：team_choices「{req['rule_ref']}」缺少 {'、'.join(sorted(set(req['options']) - set(dec.get('options') or [])))}")
    seen_ids = set()
    for dec in declared_team:
        did = str(dec.get("id") or "")
        label = str(dec.get("label") or "")
        ref = str(dec.get("rule_ref") or "")
        if not did or not label or not ref or not dec.get("options"):
            issues.append("team_choices 条目缺 id/label/rule_ref/options")
            continue
        if did in seen_ids:
            issues.append(f"team_choices id 重复：{did}")
        seen_ids.add(did)
        owner = str(dec.get("show_if_operative") or "")
        if owner and owner not in op_names:
            issues.append(f"team_choices「{label}」show_if_operative 不在特工列表：{owner}")
        if owner and owner in ops_source:
            src = ops_source[owner]
            if _norm(ref) not in src:
                issues.append(f"team_choices「{label}」rule_ref「{ref}」不在「{owner}」正文")
            for opt in dec.get("options") or []:
                if _norm(opt) not in src:
                    issues.append(f"team_choices「{label}」选项「{opt}」不在「{owner}」正文")

    declared_limits = [x for x in (builder.get("limits") or []) if isinstance(x, dict)]
    detected_limits = required_limits(team)
    selectable = set()
    for op in builder.get("operatives") or []:
        if not isinstance(op, dict):
            continue
        for group in op.get("groups") or []:
            if not isinstance(group, dict):
                continue
            for choice in group.get("choices") or []:
                selectable.update(choice_items(choice))
    observed = set()
    for lim in declared_limits:
        lid = str(lim.get("id") or "")
        label = str(lim.get("label") or "")
        try:
            cap = int(lim.get("max") or 0)
        except (TypeError, ValueError):
            cap = 0
        choices = [str(x).strip() for x in (lim.get("choices") or []) if str(x).strip()]
        if not lid or not label or cap <= 0 or not choices:
            issues.append("limits 条目缺 id/label/max>0/choices")
            continue
        if lid in observed:
            issues.append(f"limits id 重复：{lid}")
        observed.add(lid)
        missing_choice = [x for x in choices if x not in selectable]
        if missing_choice:
            issues.append(f"limits「{label}」包含不在任何装备选项中的名字：{'、'.join(missing_choice)}")
    for req in detected_limits:
        match = [x for x in declared_limits if str(x.get("label") or "") == req["label"]]
        if not match:
            issues.append(f"漏建模：roster 要求「{req['label']}」最多 {req['max']} 件；请补 limits")
            continue
        dec = match[0]
        try:
            dec_cap = int(dec.get("max") or 0)
        except (TypeError, ValueError):
            dec_cap = 0
        if dec_cap != req["max"]:
            issues.append(f"上限不一致：limits「{req['label']}」配置 {dec_cap}，roster 原文为 {req['max']}")
        declared_choices = {str(x).strip() for x in (dec.get("choices") or [])}
        for name in req["choices"]:
            if name not in declared_choices:
                issues.append(f"limits「{req['label']}」未计入 roster 明示的「{name}」")
    return issues


def load_builder(team_dir: str) -> dict | None:
    path = os.path.join(team_dir, "builder.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None
