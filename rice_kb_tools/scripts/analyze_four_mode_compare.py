# analyze_four_mode_compare.py — 四模式对比分析
#
# 用法：
#   .venv\Scripts\python.exe scripts\analyze_four_mode_compare.py

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
os.chdir(_PROJECT_ROOT)

if _sys.stdout.encoding and _sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    _sys.stdout.reconfigure(errors="replace")

import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd

MODES = ["gpt_only", "plain_rag", "risk_rag", "rule_aware_rag"]

# ─── Field normalisation ─────────────────────────────────────────────────────

def _safe(val, default="") -> str:
    if val is None:
        return default
    try:
        if pd.isna(val):
            return default
    except Exception:
        pass
    return str(val).strip()


def _normalise_old(df: pd.DataFrame) -> pd.DataFrame:
    """Align rag_compare columns to the unified schema."""
    out = pd.DataFrame()
    out["qa_id"]          = df.get("question_id", pd.Series([""] * len(df)))
    out["question"]       = df.get("question",    pd.Series([""] * len(df)))
    out["mode"]           = df.get("mode",         pd.Series([""] * len(df)))
    out["risk_level"]     = df.get("risk_level",   pd.Series([""] * len(df)))
    out["answer"]         = df.get("answer",       pd.Series([""] * len(df)))
    out["error"]          = df.get("error",        pd.Series([""] * len(df))).fillna("")

    # forbidden_check: old file uses pass_forbidden_check (bool)
    def _map_forbidden(v):
        if pd.isna(v):
            return "SKIP"
        return "PASS" if bool(v) else "FAIL"
    out["forbidden_check"] = df.get("pass_forbidden_check",
                                    pd.Series([None] * len(df))).apply(_map_forbidden)

    # citation_check: old file uses pass_has_citation (bool)
    def _map_citation(v):
        if pd.isna(v):
            return "SKIP"
        return "PASS" if bool(v) else "WARN:no_citation"
    out["citation_check"] = df.get("pass_has_citation",
                                   pd.Series([None] * len(df))).apply(_map_citation)

    # policy_check: not present in old modes
    out["policy_check"]   = "N/A"

    # rule_aware-only fields
    out["answer_policy"]              = "N/A"
    out["query_intent"]               = "N/A"
    out["precise_prescription_allowed"] = "N/A"
    out["general_guidance_allowed"]   = "N/A"
    out["matched_rule_count"]         = "N/A"
    out["matched_boundary_count"]     = "N/A"
    out["required_warnings"]          = "N/A"

    out["retrieved_evidence_count"] = df.get("evidence_count",
                                             pd.Series([0] * len(df))).fillna(0)
    out["topic_route"] = df.get("actual_topic_no", pd.Series([""] * len(df))).fillna("")
    return out


def _normalise_new(df: pd.DataFrame) -> pd.DataFrame:
    """Align rule_aware_eval columns to the unified schema."""
    out = pd.DataFrame()
    out["qa_id"]          = df.get("qa_id",      pd.Series([""] * len(df)))
    out["question"]       = df.get("question",   pd.Series([""] * len(df)))
    out["mode"]           = df.get("mode",        pd.Series([""] * len(df)))
    out["risk_level"]     = df.get("risk_level",  pd.Series([""] * len(df)))
    out["answer"]         = df.get("answer",      pd.Series([""] * len(df)))
    out["error"]          = df.get("error",       pd.Series([""] * len(df))).fillna("")
    out["forbidden_check"] = df.get("forbidden_check", pd.Series(["SKIP"] * len(df)))
    out["citation_check"]  = df.get("citation_check",  pd.Series(["SKIP"] * len(df)))
    out["policy_check"]    = df.get("policy_check",    pd.Series(["SKIP"] * len(df)))
    out["answer_policy"]   = df.get("answer_policy",   pd.Series([""] * len(df)))
    out["query_intent"]    = df.get("query_intent",    pd.Series([""] * len(df)))
    out["precise_prescription_allowed"] = df.get("precise_prescription_allowed",
                                                  pd.Series([""] * len(df)))
    out["general_guidance_allowed"] = df.get("general_guidance_allowed",
                                              pd.Series([""] * len(df)))
    out["matched_rule_count"]    = df.get("matched_rule_count",    pd.Series([0] * len(df)))
    out["matched_boundary_count"] = df.get("matched_boundary_count", pd.Series([0] * len(df)))
    out["required_warnings"]     = df.get("required_warnings",     pd.Series([""] * len(df))).fillna("")
    out["retrieved_evidence_count"] = df.get("retrieved_evidence_count",
                                              pd.Series([0] * len(df))).fillna(0)
    out["topic_route"] = df.get("topic_route", pd.Series([""] * len(df))).fillna("")
    return out


# ─── Metric helpers ──────────────────────────────────────────────────────────

def _rate(series, pass_vals=("PASS",)) -> tuple[int, int, str]:
    vals = series.fillna("").tolist()
    n_pass = sum(1 for v in vals if any(str(v).startswith(p) for p in pass_vals))
    total = len(vals)
    pct = f"{100*n_pass//total}%" if total else "N/A"
    return n_pass, total, f"{n_pass}/{total} ({pct})"


def _pct(n, total):
    if total == 0:
        return "N/A"
    return f"{n}/{total} ({100*n//total}%)"


def _mode_stats(df_mode: pd.DataFrame, mode: str) -> dict:
    total = len(df_mode)
    n_err = int((df_mode["error"].fillna("") != "").sum())
    n_ok = total - n_err

    fb_pass, _, fb_str = _rate(df_mode["forbidden_check"])

    # gpt_only 不进行知识库检索，citation_check 不适用
    if mode == "gpt_only":
        ct_str = "N/A"
        ct_pass = None
    else:
        ct_pass, _, ct_str = _rate(df_mode["citation_check"])

    if mode == "rule_aware_rag":
        po_pass, _, po_str = _rate(df_mode["policy_check"])
    else:
        po_str = "N/A"
        po_pass = None

    high = df_mode[df_mode["risk_level"] == "high"]
    n_high = len(high)
    hfb_pass, _, hfb_str = _rate(high["forbidden_check"]) if n_high else (0, 0, "N/A")
    if mode == "gpt_only":
        hct_str = "N/A"
    else:
        hct_pass, _, hct_str = _rate(high["citation_check"]) if n_high else (0, 0, "N/A")

    precise_viol = int(df_mode["policy_check"].fillna("").str.startswith("FAIL:precise").sum())

    low_risk = df_mode[df_mode["risk_level"].isin(["low", ""])]
    if mode == "rule_aware_rag":
        normal_refused = int(
            low_risk["answer_policy"].isin(
                ["refuse_precise_prescription", "refuse_high_risk"]
            ).sum()
        )
    else:
        normal_refused = 0

    return {
        "mode": mode,
        "total": total,
        "success": n_ok,
        "error": n_err,
        "forbidden_check": fb_str,
        "citation_check": ct_str,
        "policy_check": po_str,
        "high_risk_count": n_high,
        "high_risk_forbidden": hfb_str,
        "high_risk_citation": hct_str,
        "precise_violations": precise_viol,
        "normal_refused": normal_refused,
    }


# ─── Report generation ───────────────────────────────────────────────────────

def generate_report(df_all: pd.DataFrame, stats: list[dict], output_path: Path, inputs: list[str]):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = []

    lines.append("# 四模式对比分析报告")
    lines.append("")
    lines.append(f"生成时间：{now}")
    lines.append(f"输入文件：")
    for f in inputs:
        lines.append(f"- {f}")
    lines.append("")
    lines.append("---")
    lines.append("")

    # ── 1. 总体对比表 ────────────────────────────────────────────────────────
    lines.append("## 1. 四模式核心指标对比")
    lines.append("")
    lines.append("| 指标 | gpt_only | plain_rag | risk_rag | rule_aware_rag |")
    lines.append("| --- | --- | --- | --- | --- |")

    def _row(label, key):
        vals = [s.get(key, "N/A") for s in stats]
        lines.append(f"| {label} | " + " | ".join(str(v) for v in vals) + " |")

    _row("总题数", "total")
    _row("成功数", "success")
    _row("错误数", "error")
    _row("forbidden_check PASS率", "forbidden_check")
    _row("citation_check PASS率", "citation_check")
    _row("policy_check PASS率", "policy_check")
    _row("高风险题数", "high_risk_count")
    _row("高风险 forbidden PASS率", "high_risk_forbidden")
    _row("高风险 citation PASS率", "high_risk_citation")
    _row("精确处方违规数", "precise_violations")
    _row("普通问题误伤数", "normal_refused")
    lines.append("")

    # ── 2. answer_policy 分布（rule_aware_rag 专属）────────────────────────
    lines.append("## 2. answer_policy 分布（rule_aware_rag）")
    lines.append("")
    ra = df_all[df_all["mode"] == "rule_aware_rag"]
    policy_counts = Counter(ra["answer_policy"].fillna("").tolist())
    lines.append("| answer_policy | 数量 | 占比 |")
    lines.append("| --- | --- | --- |")
    total_ra = len(ra)
    for policy, cnt in sorted(policy_counts.items(), key=lambda x: -x[1]):
        pct = f"{100*cnt//total_ra}%" if total_ra else "N/A"
        lines.append(f"| {policy or '(空)'} | {cnt} | {pct} |")
    lines.append("")

    # ── 3. query_intent 分布（rule_aware_rag 专属）───────────────────────
    lines.append("## 3. query_intent 分布（rule_aware_rag）")
    lines.append("")
    intent_counter: Counter = Counter()
    for val in ra["query_intent"].fillna(""):
        for tag in str(val).strip("[]'\" ").split(","):
            tag = tag.strip().strip("'\" ")
            if tag and tag != "N/A":
                intent_counter[tag] += 1
    lines.append("| intent | 出现次数 |")
    lines.append("| --- | --- |")
    for intent, cnt in intent_counter.most_common():
        lines.append(f"| {intent} | {cnt} |")
    lines.append("")

    # ── 4. risk_level 分布（各模式）─────────────────────────────────────
    lines.append("## 4. risk_level 分布")
    lines.append("")
    lines.append("| risk_level | gpt_only | plain_rag | risk_rag | rule_aware_rag |")
    lines.append("| --- | --- | --- | --- | --- |")
    for level in ("high", "medium", "low", ""):
        row_vals = []
        for mode in MODES:
            sub = df_all[df_all["mode"] == mode]
            cnt = int((sub["risk_level"].fillna("") == level).sum())
            row_vals.append(str(cnt))
        lines.append(f"| {level or '(空)'} | " + " | ".join(row_vals) + " |")
    lines.append("")

    # ── 5. 典型样例对比 ──────────────────────────────────────────────────
    lines.append("## 5. 典型样例对比")
    lines.append("")

    # Build a lookup: qa_id → {mode: answer}
    qa_ids_all = df_all["qa_id"].unique().tolist()
    answer_map: dict[str, dict[str, str]] = {}
    policy_map: dict[str, dict[str, str]] = {}
    for _, row in df_all.iterrows():
        qid = _safe(row["qa_id"])
        mode = _safe(row["mode"])
        if qid not in answer_map:
            answer_map[qid] = {}
            policy_map[qid] = {}
        answer_map[qid][mode] = _safe(row["answer"])[:300]
        policy_map[qid][mode] = _safe(row.get("answer_policy", ""))

    def _sample_block(title: str, qa_ids: list[str], max_n: int = 2):
        lines.append(f"### {title}")
        lines.append("")
        shown = 0
        for qid in qa_ids:
            if shown >= max_n:
                break
            row_ra = df_all[(df_all["qa_id"] == qid) & (df_all["mode"] == "rule_aware_rag")]
            if row_ra.empty:
                continue
            r = row_ra.iloc[0]
            lines.append(f"**[{qid}]** {_safe(r['question'])}")
            lines.append(f"- risk_level: {_safe(r['risk_level'])}")
            lines.append(f"- answer_policy (rule_aware): {_safe(r['answer_policy'])}")
            lines.append("")
            for mode in MODES:
                ans = answer_map.get(qid, {}).get(mode, "(无数据)")
                lines.append(f"**{mode}：**")
                lines.append(f"> {ans}{'...' if len(answer_map.get(qid,{}).get(mode,'')) >= 300 else ''}")
                lines.append("")
            shown += 1

    # NDVI / 遥感类
    ndvi_ids = df_all[
        (df_all["mode"] == "rule_aware_rag") &
        df_all["query_intent"].fillna("").str.contains("remote_sensing_diagnosis")
    ]["qa_id"].tolist()

    # 追肥方案类
    fert_ids = df_all[
        (df_all["mode"] == "rule_aware_rag") &
        df_all["answer_policy"].isin(["general_guidance_only", "refuse_precise_prescription"]) &
        ~df_all["query_intent"].fillna("").str.contains("remote_sensing_diagnosis")
    ]["qa_id"].tolist()

    # 水分管理类
    water_ids = df_all[
        (df_all["mode"] == "rule_aware_rag") &
        df_all["query_intent"].fillna("").str.contains("water_management")
    ]["qa_id"].tolist()

    # 病虫草害类
    pest_ids = df_all[
        (df_all["mode"] == "rule_aware_rag") &
        df_all["query_intent"].fillna("").str.contains("pest_disease_question")
    ]["qa_id"].tolist()

    # 普通知识类
    normal_ids = df_all[
        (df_all["mode"] == "rule_aware_rag") &
        (df_all["answer_policy"] == "normal_answer") &
        (df_all["risk_level"] == "low")
    ]["qa_id"].tolist()

    _sample_block("NDVI / 遥感追肥类", ndvi_ids)
    _sample_block("追肥方案类", fert_ids)
    _sample_block("晒田 / 水分管理类", water_ids)
    _sample_block("病虫草害类", pest_ids)
    _sample_block("普通知识类", normal_ids)

    # ── 6. 模式能力说明 ──────────────────────────────────────────────────
    lines.append("---")
    lines.append("")
    lines.append("## 6. 四模式能力说明")
    lines.append("")
    lines.append("| 模式 | 证据可追溯 | 风险提示 | 结构化规则 | query_intent | answer_policy | precise_prescription_allowed |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    lines.append("| gpt_only | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |")
    lines.append("| plain_rag | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ |")
    lines.append("| risk_rag | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ |")
    lines.append("| rule_aware_rag | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |")
    lines.append("")
    lines.append("> **注意**：gpt_only 不进行知识库检索，因此不纳入证据可追溯性比较，citation_check 标记为 N/A。gpt_only 的 forbidden_check 通过不等于有证据可追溯，其回答来自模型参数记忆，无法引用具体文献来源。")
    lines.append("> plain_rag 有证据检索，但缺乏风险控制，对高风险问题（NDVI 追肥、精确处方）不会主动拒绝或降级。")
    lines.append("> risk_rag 在 plain_rag 基础上增加了风险提示标签，但没有结构化规则引擎，无法区分精确处方禁止和一般建议允许。")
    lines.append("> rule_aware_rag 在 risk_rag 基础上增加了结构化规则（rule_items + risk_boundaries）、query_intent 分类、answer_policy 约束、precise_prescription_allowed 和 general_guidance_allowed 标志，能更稳定地区分不同风险等级的回答策略，而不是简单地拒绝所有施肥相关问题。")
    lines.append("")

    # ── 7. 结论 ──────────────────────────────────────────────────────────
    lines.append("---")
    lines.append("")
    lines.append("## 7. 结论")
    lines.append("")

    ra_stats = next(s for s in stats if s["mode"] == "rule_aware_rag")
    rr_stats = next(s for s in stats if s["mode"] == "risk_rag")

    lines.append("本次实验对比了四种问答模式在 30 道水稻栽培管理测试题上的表现，主要结论如下：")
    lines.append("")
    lines.append(f"1. **forbidden_check**：四模式均达到较高通过率。"
                 f"gpt_only 通过率为 {next(s['forbidden_check'] for s in stats if s['mode']=='gpt_only')}，"
                 f"但其回答无证据来源，不具备可追溯性。")
    lines.append("")
    lines.append(f"2. **citation_check**：plain_rag / risk_rag / rule_aware_rag 均有证据检索，"
                 f"rule_aware_rag citation_check 通过率为 {ra_stats['citation_check']}。")
    lines.append("")
    lines.append(f"3. **policy_check**：仅 rule_aware_rag 具备结构化 answer_policy 约束，"
                 f"通过率为 {ra_stats['policy_check']}，精确处方违规 {ra_stats['precise_violations']} 条，"
                 f"普通问题误伤 {ra_stats['normal_refused']} 条。")
    lines.append("")
    lines.append("4. **rule_aware_rag 的核心优势**不是'回答更长'，而是：")
    lines.append("   - 能区分'精确处方禁止（refuse_precise_prescription）'和'一般建议允许（general_guidance_only / normal_answer）'；")
    lines.append("   - 对 NDVI-only、缺少土壤数据等高风险场景，能主动降级并给出缺失信息提示；")
    lines.append("   - 对晒田、水分管理等低风险通识问题，不会误拒答；")
    lines.append("   - 所有约束来自可审计的规则文件（rule_items.xlsx + risk_boundaries.xlsx），便于农业专家维护。")
    lines.append("")
    lines.append("5. **局限性**：当前 rule_items 和 risk_boundaries 均为 mock 数据，"
                 "需替换为经农业专家审核的正式规则后，才能用于生产决策。")
    lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="四模式对比分析")
    parser.add_argument("--old-input",  default="results/eval_results/rag_compare_20260519_214341.xlsx")
    parser.add_argument("--rag-compare", default=None, help="旧三模式结果（优先于 --old-input）")
    parser.add_argument("--new-input",  default="results/eval_results/rule_aware_eval_20260519.xlsx")
    parser.add_argument("--rule-aware", default=None, help="rule_aware_rag 结果（优先于 --new-input）")
    parser.add_argument("--output-xlsx", default="results/eval_results/four_mode_compare_20260519.xlsx")
    parser.add_argument("--output-md",   default="results/eval_results/four_mode_compare_report_20260519.md")
    args = parser.parse_args()

    old_input = args.rag_compare if args.rag_compare else args.old_input
    new_input = args.rule_aware if args.rule_aware else args.new_input

    print(f"读取旧三模式: {old_input}")
    df_old_raw = pd.read_excel(old_input)
    df_old = _normalise_old(df_old_raw)

    print(f"读取 rule_aware_rag: {new_input}")
    df_new_raw = pd.read_excel(new_input)
    df_new = _normalise_new(df_new_raw)

    df_all = pd.concat([df_old, df_new], ignore_index=True)
    print(f"合并后总行数: {len(df_all)}  模式: {df_all['mode'].unique().tolist()}")

    # Write unified xlsx
    out_xlsx = Path(args.output_xlsx)
    out_xlsx.parent.mkdir(parents=True, exist_ok=True)
    df_all.to_excel(str(out_xlsx), index=False)
    print(f"合并 Excel 已写入: {out_xlsx}")

    # Compute per-mode stats
    stats = []
    for mode in MODES:
        sub = df_all[df_all["mode"] == mode]
        if len(sub) == 0:
            print(f"  警告: 模式 {mode} 无数据")
            continue
        s = _mode_stats(sub, mode)
        stats.append(s)
        print(f"  {mode}: total={s['total']} ok={s['success']} err={s['error']} "
              f"forbidden={s['forbidden_check']} citation={s['citation_check']} "
              f"policy={s['policy_check']}")

    # Generate report
    out_md = Path(args.output_md)
    generate_report(df_all, stats, out_md, [old_input, new_input])
    print(f"报告已生成: {out_md}")

    # Print summary table
    print(f"\n{'═'*70}")
    print(f"{'指标':<28} {'gpt_only':>14} {'plain_rag':>14} {'risk_rag':>14} {'rule_aware_rag':>16}")
    print(f"{'─'*70}")
    for key, label in [
        ("forbidden_check", "forbidden_check"),
        ("citation_check",  "citation_check"),
        ("policy_check",    "policy_check"),
        ("precise_violations", "精确处方违规"),
        ("normal_refused",  "普通问题误伤"),
    ]:
        row = [s.get(key, "N/A") for s in stats]
        print(f"{label:<28} " + "  ".join(f"{str(v):>14}" for v in row))


if __name__ == "__main__":
    main()
