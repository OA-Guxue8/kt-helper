"""Recognise source headings in Chinese operative blocks, for display only."""
from __future__ import annotations

import re

# Plain paragraphs have no reliable title font in the extracted data. A colon
# also introduces weapon rules and conditional branches. Accept only labels
# reviewed on the six operative sheets. Print the matched source, never these
# strings, so a spelling or punctuation change stays visible as ordinary text.
_PASSIVES = frozenset("""
慈父的祝福 掷弹兵 持徽手 传疫徽记 可憎韧性 英勇领袖 钢铁光环 条令战争 战团老兵 迷彩斗篷
诸神的注视 恶魔光环 灵魂盛宴 释放恶魔 毁灭性猛攻 黑暗诸神的青睐 险恶反应力 可怕肢解 炼狱契约
突击盾 天鹰使节 专心致志 狂热奉献 惩戒者的逮捕 医务兵！ 训犬师 攻击模式 野兽 极度专注
率先入场 顽固镇压者 近距离警戒 掠食神经头冠 突触链接 地底伏击 超感官猎手 加固甲壳 本能行动
预感 恐惧试剂毒害 啸叫者 残暴欲望 活剥他们 剥皮深坑的暴君 残暴折磨者
""".split())

_ACTION = re.compile(r"(?:[A-Z]+(?:-[A-Z]+)* +)?[㐀-鿿]{1,20} *[0-9]+ *AP")
_LABEL = re.compile(r"([^：:]+)[：:]")
# In a merged paragraph, only split after a complete sentence and before an
# action bullet. An ordinary AP expense or a mention in errata is not a title.
_MERGED = re.compile(r"(?<=。)(" + _ACTION.pattern + r")(?=[▲▶]|$)")


def ability_heading(block: dict) -> tuple[str, str] | None:
    """Return the verbatim title prefix and kind. Action titles include cost."""
    kind = block.get("k")
    text = block.get("text", "")
    if kind == "h3" and _ACTION.fullmatch(text):
        return text, "action"
    if kind == "p":
        label = _LABEL.match(text)
        if label and label[1] in _PASSIVES:
            return label[1], "ability"
    return None


def _slice(block: dict, start: int, end: int, kind: str) -> dict:
    part = dict(block, k=kind, text=block["text"][start:end])
    if "runs" in part:
        part["runs"] = [[max(a, start) - start, min(b, end) - start, style]
                        for a, b, style in block["runs"] if max(a, start) < min(b, end)]
    return part


def split_ability_blocks(blocks: list[dict]) -> list[dict]:
    """Recover fused headings without mutating inputs or changing source order."""
    result = []
    for i, block in enumerate(blocks):
        kind = block.get("k")
        if kind not in {"p", "ref"}:
            result.append(block)
            continue
        text = block["text"]
        match = _MERGED.search(text)
        if match:
            start, end = match.span()
            following = text[end:] or (blocks[i + 1].get("text", "") if i + 1 < len(blocks) else "")
            if following.startswith(("▲", "▶")):
                result.extend((_slice(block, 0, start, kind), _slice(block, start, end, "h3")))
                if end < len(text):
                    result.append(_slice(block, end, len(text), "p"))
                continue
        # Two named passives sometimes share one source paragraph. Require a
        # reviewed heading on both sides so quoted rules stay in their context.
        if ability_heading(block):
            for boundary in re.finditer("。", text):
                start = boundary.end()
                if ability_heading({"k": "p", "text": text[start:]}):
                    result.extend((_slice(block, 0, start, kind), _slice(block, start, len(text), kind)))
                    break
            else:
                result.append(block)
        else:
            result.append(block)
    return result
