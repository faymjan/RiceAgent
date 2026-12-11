# run_regression.py
# 通用回归测试脚本，支持任意 query 文件和专题。
#
# 运行示例：
#   .\.venv\Scripts\python.exe run_regression.py --query_file tests/test_queries_topic3.txt --topic_no 专题三 --keyword_recall --recall_k 100 --diversify
#   .\.venv\Scripts\python.exe run_regression.py --query_file tests/test_queries_topic5.txt --topic_no 专题五 --keyword_recall --recall_k 100 --diversify
#   .\.venv\Scripts\python.exe run_regression.py --query_file tests/test_queries_topic2.txt --topic_no 专题二 --keyword_recall --recall_k 100
#
# 结果输出到：results/regression_results/<stem>_YYYYMMDD_HHMMSS.txt

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")

OUTPUT_DIR    = _PROJECT_ROOT / "results" / "regression_results"
PYTHON        = sys.executable
SEARCH_SCRIPT = Path(__file__).parent / "search_milvus.py"


def parse_args():
    parser = argparse.ArgumentParser(description="通用回归测试")
    parser.add_argument("--query_file",      required=True,          help="查询文件路径（每行一条 query）")
    parser.add_argument("--topic_no",        default=None,           help='专题过滤，例如 "专题三"')
    parser.add_argument("--collection",      default="rice_knowledge")
    parser.add_argument("--top_k",           type=int, default=10)
    parser.add_argument("--recall_k",        type=int, default=100)
    parser.add_argument("--keyword_recall",  action="store_true")
    parser.add_argument("--keyword_recall_k",type=int, default=50)
    parser.add_argument("--diversify",       action="store_true")
    parser.add_argument("--max_per_source",  type=int, default=3)
    parser.add_argument("--max_per_section", type=int, default=2)
    parser.add_argument("--show_content_chars", type=int, default=200)
    parser.add_argument("--debug_raw",       action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    query_file = Path(args.query_file)
    if not query_file.exists():
        print(f"[错误] 查询文件不存在: {query_file}")
        sys.exit(1)

    queries = [
        line.strip()
        for line in query_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    if not queries:
        print(f"[错误] {query_file} 中没有有效查询。")
        sys.exit(1)

    OUTPUT_DIR.mkdir(exist_ok=True)
    timestamp   = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem        = query_file.stem   # e.g. "test_queries_topic3" → "test_queries_topic3"
    output_file = OUTPUT_DIR / f"{stem}_{timestamp}.txt"

    base_cmd = [
        PYTHON, str(SEARCH_SCRIPT),
        "--collection",      args.collection,
        "--top_k",           str(args.top_k),
        "--recall_k",        str(args.recall_k),
        "--show_content_chars", str(args.show_content_chars),
    ]
    if args.topic_no:
        base_cmd += ["--topic_no", args.topic_no]
    if args.keyword_recall:
        base_cmd += ["--keyword_recall", "--keyword_recall_k", str(args.keyword_recall_k)]
    if args.diversify:
        base_cmd += ["--diversify",
                     "--max_per_source",  str(args.max_per_source),
                     "--max_per_section", str(args.max_per_section)]
    if args.debug_raw:
        base_cmd += ["--debug_raw"]

    sep_thick = "═" * 72
    sep_thin  = "─" * 72
    header_lines = [
        sep_thick,
        f"回归测试  {timestamp}",
        f"query_file={query_file.name}  collection={args.collection}  topic_no={args.topic_no}",
        f"top_k={args.top_k}  recall_k={args.recall_k}  keyword_recall={args.keyword_recall}  diversify={args.diversify}",
        f"查询数: {len(queries)}",
        sep_thick,
        "",
    ]
    print("\n".join(header_lines))
    all_lines = header_lines[:]

    for i, query in enumerate(queries, 1):
        block_header = f"\n{sep_thin}\n[{i}/{len(queries)}] 查询: {query}\n{sep_thin}"
        print(block_header)
        all_lines.append(block_header)

        cmd = base_cmd + ["--query", query]
        # 强制子进程使用 UTF-8 输出（Windows 默认 GBK 会导致乱码）
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONLEGACYWINDOWSSTDIO"] = "0"
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
                env=env,
            )
            output = result.stdout
            if result.stderr:
                output += "\n[STDERR]\n" + result.stderr
        except subprocess.TimeoutExpired:
            output = "[超时] 该查询超过 180 秒未返回。\n"
        except Exception as e:
            output = f"[错误] 运行失败: {e}\n"

        print(output, end="")
        all_lines.append(output)

    output_file.write_text("\n".join(all_lines), encoding="utf-8")
    print(f"\n{sep_thick}")
    print(f"回归完成，结果已保存: {output_file}")


if __name__ == "__main__":
    main()
