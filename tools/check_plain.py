# -*- coding: utf-8 -*-
"""检查各队计谋 plain（新手人话）里的规则硬伤。

用法：python tools/check_plain.py
红线只覆盖「行动顺序类」高频错误；规则细节仍须人工核对总规。
"""
import glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATTERNS = [
    (r"冲刺[后以][^\n。；]{0,14}冲锋", "同一次激活里冲刺后不能冲锋（KT-CORE-026）"),
    (r"转移[后以][^\n。；]{0,14}冲锋", "同一次激活里转移后不能冲锋（KT-CORE-026）"),
    (r"后撤[后以][^\n。；]{0,14}冲锋", "同一次激活里后撤后不能冲锋（KT-CORE-026）"),
    (r"冲锋[后以][^\n。；]{0,14}(转移|冲刺|后撤)", "冲锋后同一次激活里不能再转移/冲刺/后撤（KT-CORE-026）"),
    (r"隐匿[^\n。；]{0,10}冲锋", "持隐匿命令不能冲锋（KT-CORE-026）"),
    (r"残废[^\n。；]{0,8}(仍|还|继续|可以)[^\n。；]{0,6}激活", "残废的特工不能再激活/反应（KT-CORE 伤害状态）"),
]

def main():
    bad = 0
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "teams", "*", "team.json"))):
        team = json.load(open(path, encoding="utf-8-sig"))
        for grp in ("strategic", "firefight"):
            for p in team["ploys"][grp]:
                text = p.get("plain") or ""
                for rx, why in PATTERNS:
                    m = re.search(rx, text)
                    if m:
                        bad += 1
                        print(f"[硬伤] {os.path.basename(os.path.dirname(path))} / {p['name_zh']}: “{m.group(0)}” → {why}")
    print(("FAIL: %d 处" % bad) if bad else "OK: 没有命中行动顺序红线")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
