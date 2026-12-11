# diagnose_excel_keywords.py
# 检查 knowledge_items_from_markdown.xlsx 中包含指定关键词的知识切片数量及分布。
# 不需要连接 Milvus，直接读 Excel。
#
# PowerShell 运行示例：
#   .\.venv\Scripts\python.exe diagnose_excel_keywords.py --keyword 倒伏 --topic_no 专题二
#   .\.venv\Scripts\python.exe diagnose_excel_keywords.py --keyword 晒田 --fields content section_title
#   .\.venv\Scripts\python.exe diagnose_excel_keywords.py --keyword 倒伏 --topic_no 专题二 --export_csv

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import argparse
import sys
from pathlib import Path

# Windows GBK 终端安全输出
if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")

import pandas as pd

DEFAULT_EXCEL  = Path(r"E:\A-PL\rice_kb_tools\output\knowledge_items_from_markdown.xlsx")
OUTPUT_DIR     = Path(r"E:\A-PL\rice_kb_tools\output")
DEFAULT_FIELDS = ["content", "section_title", "section_path", "keywords", "embedding_text"]
SHOW_TOP_N     = 50
PREVIEW_CHARS  = 300

# 倒伏共现词
LODGING_COOCCUR = [
    "水稻", "小麦", "抗倒伏", "茎秆", "株高", "基部节间", "群体",
    "密度", "氮肥", "钾肥", "硅肥", "穗重", "大风", "暴雨", "徒长", "收获",
]


def top_n_counts(series: pd.Series, n: int = 20) -> pd.Series:
    return series.value_counts().head(n)


def run_diagnose(args):
    excel_path  = Path(args.excel)
    keyword     = args.keyword.strip()
    topic_no    = args.topic_no
    fields      = args.fields
    export_csv  = args.export_csv

    if not keyword:
        print("[错误] --keyword 不能为空。")
        sys.exit(1)
    if not excel_path.exists():
        print(f"[错误] 文件不存在: {excel_path}")
        sys.exit(1)

    print(f"读取 Excel: {excel_path}")
    df = pd.read_excel(excel_path, engine="openpyxl", dtype=str)
    df = df.fillna("")
    total_all = len(df)
    print(f"  总行数（全库）: {total_all}")

    if topic_no:
        df = df[df["topic_no"] == topic_no].reset_index(drop=True)
        print(f"  过滤专题 [{topic_no}] 后: {len(df)} 行")

    total = len(df)
    if total == 0:
        print("  该专题无数据。")
        return

    valid_fields = [f for f in fields if f in df.columns]
    missing = [f for f in fields if f not in df.columns]
    if missing:
        print(f"  [警告] 以下字段不存在，已跳过: {missing}")
    if not valid_fields:
        print("[错误] 没有可搜索的有效字段。")
        sys.exit(1)

    print(f"  搜索字段: {valid_fields}")
    print(f"  关键词:   「{keyword}」\n")

    # ── 命中判断 ──────────────────────────────────────────────────────────────
    mask = df[valid_fields].apply(lambda col: col.str.contains(keyword, na=False)).any(axis=1)
    hits = df[mask].reset_index(drop=True)
    hit_count = len(hits)
    ratio = hit_count / total * 100 if total > 0 else 0

    sep60 = "─" * 60
    print(sep60)
    print(f"  范围行数:  {total}")
    print(f"  命中行数:  {hit_count}")
    print(f"  命中比例:  {ratio:.1f}%")
    print(sep60)

    if hit_count == 0:
        print(f"\n  未找到包含「{keyword}」的切片。")
        return

    # ── 各字段单独命中数 ──────────────────────────────────────────────────────
    print(f"\n── 关键词在各字段的命中数 ──")
    for f in valid_fields:
        if f in df.columns:
            n = df[f].str.contains(keyword, na=False).sum()
            print(f"  {f:<20}: {n}")

    # ── 按 source_title 统计 ──────────────────────────────────────────────────
    print(f"\n── 命中最多的 source_title（前 20）──")
    if "source_title" in hits.columns:
        for title, cnt in top_n_counts(hits["source_title"]).items():
            print(f"  {cnt:4d}  {title}")

    # ── 按 section_path 统计 ──────────────────────────────────────────────────
    print(f"\n── 命中最多的 section_path（前 20）──")
    if "section_path" in hits.columns:
        for path, cnt in top_n_counts(hits["section_path"]).items():
            print(f"  {cnt:4d}  {path}")

    # ── 按 section_title 统计 ─────────────────────────────────────────────────
    print(f"\n── 命中最多的 section_title（前 20）──")
    if "section_title" in hits.columns:
        for title, cnt in top_n_counts(hits["section_title"]).items():
            print(f"  {cnt:4d}  {title}")

    # ── 倒伏共现词统计 ────────────────────────────────────────────────────────
    if keyword == "倒伏" and "content" in hits.columns:
        print(f"\n── 「倒伏」命中行中共现词统计 ──")
        for w in LODGING_COOCCUR:
            n = hits["content"].str.contains(w, na=False).sum()
            print(f"  {w:<10}: {n}")

    # ── 导出 CSV ──────────────────────────────────────────────────────────────
    if export_csv:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        safe_topic = (topic_no or "全库").replace(" ", "_")
        safe_kw    = keyword.replace("/", "_").replace("\\", "_")
        csv_path   = OUTPUT_DIR / f"diagnose_{safe_topic}_{safe_kw}.csv"
        hits.to_csv(csv_path, index=False, encoding="utf-8-sig")
        print(f"\n已导出 CSV: {csv_path}  ({hit_count} 行)")

    # ── 前 N 条命中详情 ───────────────────────────────────────────────────────
    show_n = min(SHOW_TOP_N, hit_count)
    print(f"\n{'─'*60}")
    print(f"前 {show_n} 条命中结果：\n")

    for i in range(show_n):
        row       = hits.iloc[i]
        kid       = row.get("knowledge_id", "")
        t_no      = row.get("topic_no", "")
        src_title = row.get("source_title", "")
        sec_path  = row.get("section_path", "")
        sec_title = row.get("section_title", "")
        content   = row.get("content", "")

        preview = content[:PREVIEW_CHARS]
        if len(content) > PREVIEW_CHARS:
            preview += f"…（共 {len(content)} 字）"

        print(f"[{i+1}] {kid}  专题: {t_no}")
        print(f"  文献:     {src_title}")
        print(f"  章节路径: {sec_path}")
        print(f"  章节标题: {sec_title}")
        print(f"  内容摘要:")
        for line in preview.split("\n"):
            print(f"    {line}")
        print(sep60)


def parse_args():
    parser = argparse.ArgumentParser(description="检查 Excel 知识库中关键词命中情况及分布")
    parser.add_argument("--excel",      default=str(DEFAULT_EXCEL), help=f"Excel 路径（默认: {DEFAULT_EXCEL}）")
    parser.add_argument("--keyword",    required=True,              help="要搜索的关键词，例如：倒伏")
    parser.add_argument("--topic_no",   default=None,               help='只检索指定专题，例如 "专题二"（默认: 全库）')
    parser.add_argument("--fields",     nargs="+", default=DEFAULT_FIELDS,
                        help=f"搜索字段列表（默认: {' '.join(DEFAULT_FIELDS)}）")
    parser.add_argument("--export_csv", action="store_true",        help="把命中结果导出为 CSV")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run_diagnose(args)
