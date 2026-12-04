"""Run directly with python tools/tests/test_operative_abilities.py."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from operative_abilities import ability_heading, split_ability_blocks


class OperativeHeadings(unittest.TestCase):
    def test_source_prefix(self):
        for kind, text, expected in [
            ("h3", "R-VR 指令 0AP", ("R-VR 指令 0AP", "action")),
            ("h3", "血腥标记2AP", ("血腥标记2AP", "action")),
            ("p", "医务兵！：在每个转折点中", ("医务兵！", "ability")),
            ("p", "毁灭性猛攻：", ("毁灭性猛攻", "ability")),
        ]:
            with self.subTest(text=text):
                self.assertEqual(ability_heading({"k": kind, "text": text}), expected)
                self.assertTrue(text.startswith(expected[0]))

    def test_non_headings(self):
        for kind, text in [("p", "F 范围 x：只有位于活跃特工x 寸内"),
                           ("p", "1AP。"), ("p", "0AP 执行放置标识行动"),
                           ("li", "迅捷：它的移动属性增加2寸。"), ("h3", "征兆1APL"),
                           ("p", "若使用："), ("ref", "*中毒：在结算攻击骰步骤中"),
                           ("note", "医务兵！：此处指的是"), ("update", "征兆1AP"),
                           ("faq", "持徽手："), ("warn", "突击盾："), ("img", "")]:
            with self.subTest(kind=kind, text=text):
                self.assertIsNone(ability_heading({"k": kind, "text": text}))

    def test_split_fused_reference_and_rebase_styles(self):
        text = "*隐匿位置：正文。瞄准镜 1AP▶直到此特工"
        start = text.index("瞄准镜")
        end = text.index("▶")
        block = {"k": "ref", "text": text, "page": 7,
                 "runs": [[0, start+1, ""], [start+1, len(text), "u"]]}
        original = deepcopy(block)
        ref, title, body = split_ability_blocks([block])
        self.assertEqual(original, block)
        self.assertEqual([p["k"] for p in (ref, title, body)], ["ref", "h3", "p"])
        self.assertEqual(title["runs"], [[0, 1, ""], [1, end-start, "u"]])
        self.assertEqual(body["runs"], [[0, len(text)-end, "u"]])
        self.assertEqual(ability_heading(title), ("瞄准镜 1AP", "action"))
        self.assertIsNone(ability_heading(ref))
        self.assertIsNone(ability_heading(body))

    def test_merge_requires_supporting_evidence(self):
        for blocks in [
            [{"k": "ref", "text": "*中毒：正文。剧毒扑袭1AP"}],
            [{"k": "note", "text": "校注：正文。剧毒扑袭1AP▶说明。"}],
            [{"k": "p", "text": "攻击模式：正文。若使用："}],
        ]:
            self.assertEqual(split_ability_blocks(blocks), blocks)

    def test_six_team_text_and_classifications(self):
        for slug, expected in {
            "angels-of-death": (8, 1), "exaction-squad": (13, 8), "legionaries": (10, 1),
            "nemesis-claw": (8, 3), "plague-marines": (5, 3), "raveners": (6, 2),
        }.items():
            with self.subTest(slug=slug):
                path = TOOLS.parent / "data" / "teams" / slug / "team.json"
                team = json.loads(path.read_text(encoding="utf-8"))
                counts = Counter()
                for op in team["sections"]["operatives"]["items"]:
                    original = op["blocks"]
                    parts = split_ability_blocks(original)
                    self.assertEqual(split_ability_blocks(parts), parts)
                    for transform in (lambda b: b.get("text", ""),
                                      lambda b: [(b["page"], c) for c in b.get("text", "")],
                                      lambda b: [b["k"]] if b["k"] == "ref" else []):
                        self.assertEqual([v for b in original for v in transform(b)],
                                         [v for b in parts for v in transform(b)])
                    counts.update(h[1] for b in parts if (h := ability_heading(b)))
                self.assertEqual((counts["ability"], counts["action"]), expected)


if __name__ == "__main__":
    unittest.main()
