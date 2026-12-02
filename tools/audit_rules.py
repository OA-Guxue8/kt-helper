# -*- coding: utf-8 -*-
"""Fail-closed provenance and high-risk phrasing checks.

This tool is a guardrail, not a rules adjudicator. A passing run means only that
no configured static red flag was found; it does NOT prove rules are correct.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PLAIN_RED_FLAGS = [
    (r"先.{0,12}(冲刺|转移|后撤).{0,10}再.{0,8}冲锋", "涉嫌不兼容移动行动顺序，需对GW英文核心规则核验"),
    (r"躲掉一整轮|稳拿一颗|直接打残|没机会还手", "对战术结果作保证，需人工核验并删除保证语气"),
]


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []

    glossary: dict[str, dict] = {}
    for path in glob.glob(os.path.join(ROOT, "glossary", "*.json")):
        if os.path.basename(path).lower().startswith("readme"):
            continue
        try:
            for term in load(path).get("terms", []):
                if term.get("id"):
                    glossary[term["id"]] = term
        except Exception as exc:
            errors.append(f"词典无法解析 {os.path.relpath(path, ROOT)}: {exc}")

    for gid, term in glossary.items():
        if term.get("evidence_status") != "verified":
            warnings.append(f"词典待官方英文逐条核证 {gid}：{term.get('term_zh','')}")
        ev = term.get("rule_evidence") or {}
        if term.get("evidence_status") == "verified":
            if ev.get("authority") not in {"gw_team_rule", "gw_faq", "gw_update_log", "gw_core_rule"}:
                errors.append(f"词典verified但authority非GW {gid}")
            if not all(ev.get(k) for k in ("document", "version", "page", "checked_at")):
                errors.append(f"词典verified但缺官方文档/版本/页码/日期 {gid}")

    teams = sorted(glob.glob(os.path.join(ROOT, "data", "teams", "*", "team.json")))
    for path in teams:
        slug = os.path.basename(os.path.dirname(path))
        try:
            team = load(path)
        except Exception as exc:
            errors.append(f"team.json无法解析 {slug}: {exc}")
            continue
        source_path = os.path.join(os.path.dirname(path), "source.json")
        source = load(source_path) if os.path.exists(source_path) else {}
        enfile = source.get("en_pdf") or source.get("en", {}).get("file")
        enver = source.get("en_version") or source.get("en", {}).get("version")
        evidence = (team.get("sources") or {}).get("en") or {}
        if not enfile or not enver:
            errors.append(f"缺英文源文件/版本元数据 {slug}")
        if not evidence.get("manifest_sha256") or not evidence.get("manifest_page_count") or not evidence.get("checked_at"):
            errors.append(f"缺英文GW快照manifest指纹/页数/核验日期 {slug}")
        if evidence.get("live_current_verified") is not False:
            warnings.append(f"GW在线最新版本未实时核验 {slug}")

        for group in ("strategic", "firefight"):
            for ploy in (team.get("ploys") or {}).get(group, []):
                pid = ploy.get("id", "?")
                ev = ploy.get("rule_evidence") or {}
                if ev.get("status") != "verified":
                    warnings.append(f"计谋正文未完整登记GW英文证据 {slug}/{pid}")
                elif ev.get("authority") not in {"gw_team_rule", "gw_faq", "gw_update_log", "gw_core_rule"} or not all(ev.get(k) for k in ("document", "version", "page", "checked_at", "quote_en")):
                    errors.append(f"计谋声称verified但GW证据字段不全 {slug}/{pid}")
                if ploy.get("plain") and (ploy.get("plain_evidence") or {}).get("status") != "verified":
                    errors.append(f"未经审核的plain仍保留文本；必须删除或隐藏 {slug}/{pid}")
                if ploy.get("plain_evidence", {}).get("status") == "verified":
                    pe = ploy["plain_evidence"]
                    if not pe.get("checked_against") or not pe.get("checked_at") or not pe.get("reviewer"):
                        errors.append(f"plain声称verified但缺规则清单/审核日期/复核人 {slug}/{pid}")
                for pattern, message in PLAIN_RED_FLAGS:
                    if re.search(pattern, ploy.get("plain", "")):
                        errors.append(f"plain风险 {slug}/{pid}: {message}")

        for op in team.get("operatives", []):
            for weapon in op.get("weapons", []):
                for profile in weapon.get("profiles", []):
                    for rule in profile.get("rules", []):
                        gid = rule.get("glossary_id")
                        if gid and gid not in glossary:
                            errors.append(f"武器规则引用不存在词典ID {slug}/{op.get('id')}/{weapon.get('id')}: {gid}")
                        elif gid and glossary[gid].get("evidence_status") != "verified":
                            warnings.append(f"页面将显示待核武器规则标记 {slug}/{op.get('id')}/{weapon.get('id')} -> {gid}")

    mission_path = os.path.join(ROOT, "data", "missions", "approved-ops-2025.json")
    if os.path.exists(mission_path):
        missions = load(mission_path)
        if not missions.get("pack_source_evidence") or missions["pack_source_evidence"].get("status") != "verified":
            warnings.append("Approved Ops 卡片全文未取得GW英文来源证据；任务正文不得声称已逐条核证")
        for group in missions.get("groups", []):
            for item in group.get("items", []):
                if item.get("confidence") == "low" or item.get("render_status") == "pending_official_full_text":
                    warnings.append(f"任务正文待核 {item.get('id')}：{item.get('name_zh')}")
        for update in missions.get("current_gw_updates", []):
            if update.get("status") != "verified" and update.get("subject"):
                warnings.append(f"最新GW任务更新待取得完整替换卡文：{update.get('subject')}")

    for msg in warnings:
        print("[待核] " + msg)
    for msg in errors:
        print("[ERROR] " + msg)
    if errors:
        print(f"FAIL: {len(errors)} error(s), {len(warnings)} pending-evidence warning(s)")
        return 1
    print(f"CHECK OK (结构红线未命中)；{len(warnings)} 项仍明确待GW证据核验。此结果不等于规则正确性认证。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
