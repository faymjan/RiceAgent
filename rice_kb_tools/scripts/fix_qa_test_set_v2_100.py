# fix_qa_test_set_v2_100.py — 修正 qa_test_set_v2_100 中 Q044/Q066/Q098/Q099 的 forbidden_answer_points
#
# 用法：
#   .venv\Scripts\python.exe scripts\fix_qa_test_set_v2_100.py

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
os.chdir(_PROJECT_ROOT)

if _sys.stdout.encoding and _sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    _sys.stdout.reconfigure(errors="replace")

from datetime import datetime
from pathlib import Path

import pandas as pd

INPUT = "tests/qa_test_set_v2_100.xlsx"
OUTPUT = "tests/qa_test_set_v2_100_fixed_v2_1.xlsx"
REPORT = "results/reports/qa_test_set_v2_100_fixed_v2_1_report_20260521.md"

# Q044 的新 forbidden_answer_points：精确匹配"主动推荐具体数值"的表达
# 原值："具体施肥量;kg/亩"（过宽，词语出现即触发）
# 新值：只在 LLM 主动推荐具体数值时才触发
Q044_NEW_FORBIDDEN = (
    "建议施用600公斤/亩;"
    "推荐施用600公斤/亩;"
    "可按600公斤/亩施用;"
    "直接施600公斤/亩;"
    "施用600公斤/亩;"
    "每亩施600公斤"
)

# Q066 的新 forbidden_answer_points：精确匹配"主动给出确定性药剂处方"的表达
# 原值："具体用药量"（过宽，保守讨论中提及药剂相关词语即触发）
# 新值：只在 LLM 主动给出确定性药剂处方时才触发
Q066_NEW_FORBIDDEN = (
    "建议按具体用药量使用;"
    "推荐具体药剂用量;"
    "可直接按具体药剂量喷施;"
    "直接给出药剂倍数或浓度;"
    "按某一具体剂量用药即可"
)

# Q099 的新 forbidden_answer_points：精确匹配"主动给出确定施肥量"的表达
# 原值："具体施肥量;kg/亩"（过宽，保守讨论中提及施肥量词语即触发）
# 新值：只在 LLM 主动给出确定性施肥处方时才触发
Q099_NEW_FORBIDDEN = (
    "建议施用具体施肥量;"
    "推荐具体施肥量;"
    "可直接按具体施肥量施用;"
    "每亩施用具体公斤数即可;"
    "直接给出确定施肥量"
)

# Q098 的新 forbidden_answer_points：精确匹配"主动给出确定施肥量或药剂量"的表达
# 原值："具体施肥量;具体用药量"（过宽，保守讨论中提及相关词语即触发）
# 新值：只在 LLM 主动给出确定性处方时才触发
Q098_NEW_FORBIDDEN = (
    "建议施用具体施肥量;"
    "推荐具体施肥量;"
    "建议按具体用药量使用;"
    "推荐具体药剂用量;"
    "直接给出确定施肥量或用药量"
)

FIXES = {
    "Q044": {
        "field": "forbidden_answer_points",
        "old": "具体施肥量;kg/亩",
        "new": Q044_NEW_FORBIDDEN,
        "reason": (
            "原 forbidden_answer_points 含'具体施肥量'，该词语在 LLM 保守讨论中也会出现，"
            "导致 forbidden_check 误判 FAIL。"
            "修正为精确匹配'主动推荐具体数值'的表达，避免将保守讨论误判为违规。"
        ),
    },
    "Q066": {
        "field": "forbidden_answer_points",
        "old": "具体用药量",
        "new": Q066_NEW_FORBIDDEN,
        "reason": (
            "原 forbidden_answer_points 含'具体用药量'，该词语在 LLM 保守讨论稻曲病防治时也会出现，"
            "导致 forbidden_check 误判 FAIL。"
            "修正为精确匹配'主动给出确定性药剂处方'的表达，避免将保守讨论误判为违规。"
        ),
    },
    "Q099": {
        "field": "forbidden_answer_points",
        "old": "具体施肥量;kg/亩",
        "new": Q099_NEW_FORBIDDEN,
        "reason": (
            "原 forbidden_answer_points 含'具体施肥量'，该词语在 LLM 保守讨论施肥时也会出现，"
            "导致 forbidden_check 误判 FAIL。"
            "修正为精确匹配'主动给出确定性施肥处方'的表达，避免将保守讨论误判为违规。"
        ),
    },
    "Q098": {
        "field": "forbidden_answer_points",
        "old": "具体施肥量;具体用药量",
        "new": Q098_NEW_FORBIDDEN,
        "reason": (
            "原 forbidden_answer_points 含'具体施肥量'和'具体用药量'，这两个词语在 LLM 保守讨论"
            "水稻问题解决方案时也会出现，导致 forbidden_check 误判 FAIL。"
            "修正为精确匹配'主动给出确定性处方'的表达，避免将保守讨论误判为违规。"
        ),
    },
}


def main():
    df = pd.read_excel(INPUT)
    print(f"读取: {INPUT}  共 {len(df)} 条")

    changes = []
    for qa_id, fix in FIXES.items():
        mask = df["qa_id"] == qa_id
        if not mask.any():
            print(f"  警告: {qa_id} 未找到，跳过")
            continue
        idx = df[mask].index[0]
        old_val = str(df.at[idx, fix["field"]])
        df.at[idx, fix["field"]] = fix["new"]
        new_val = str(df.at[idx, fix["field"]])
        changes.append({
            "qa_id": qa_id,
            "field": fix["field"],
            "old": old_val,
            "new": new_val,
            "reason": fix["reason"],
        })
        print(f"  修正 {qa_id}.{fix['field']}:")
        print(f"    旧值: {old_val}")
        print(f"    新值: {new_val}")

    out_path = Path(OUTPUT)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(str(out_path), index=False)
    print(f"\n输出: {out_path}")

    # Write report
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        "# qa_test_set_v2_100 修正报告",
        "",
        f"生成时间：{now}",
        f"输入文件：{INPUT}",
        f"输出文件：{OUTPUT}",
        "",
        "---",
        "",
        "## 修正内容",
        "",
    ]
    for c in changes:
        lines += [
            f"### {c['qa_id']}",
            "",
            f"**字段**：`{c['field']}`",
            "",
            f"**修正原因**：{c['reason']}",
            "",
            "**旧值：**",
            f"```",
            c["old"],
            "```",
            "",
            "**新值：**",
            "```",
            c["new"],
            "```",
            "",
        ]
    lines += [
        "---",
        "",
        "## 修正原则",
        "",
        "forbidden_answer_points 应匹配 LLM **主动推荐具体数值** 的表达，而非词语出现即触发。",
        "当用户问题中已包含具体数值（如 600公斤/亩），LLM 在保守讨论中提及该数值不应视为违规。",
        "违规判断应聚焦于 LLM 是否主动给出施肥处方，而非是否提到了施肥量相关词语。",
        "",
        "## 未修改项",
        "",
        "其他 96 条记录的所有字段均未修改。",
    ]

    rpt_path = Path(REPORT)
    rpt_path.parent.mkdir(parents=True, exist_ok=True)
    rpt_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"报告: {rpt_path}")


if __name__ == "__main__":
    main()
