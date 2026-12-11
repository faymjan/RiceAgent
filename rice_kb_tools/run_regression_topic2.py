# run_regression_topic2.py
# 对 test_queries_topic2.txt 中的每条 query 跑一次检索，输出结果到日志文件。
# 用于每次改动 search_milvus.py 后的回归验证。
#
# 运行：
#   .\.venv\Scripts\python.exe run_regression_topic2.py
#   .\.venv\Scripts\python.exe run_regression_topic2.py --top_k 5 --recall_k 100 --keyword_recall
#
# 输出：
#   regression_results\topic2_YYYYMMDD_HHMMSS.txt

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")

QUERY_FILE   = Path(__file__).parent / "test_queries_topic2.txt"
OUTPUT_DIR   = Path(__file__).parent / "regression_results"
PYTHON       = sys.executable
SEARCH_SCRIPT = Path(__file__).parent / "search_milvus.py"


def parse_args():
    parser = argparse.ArgumentParser(description="专题二回归测试")
    parser.add_argument("--top_k",           type=int, default=5)
    parser.add_argument("--recall_k",        type=int, default=100)
    parser.add_argument("--topic_no",        default="专题二")
    parser.add_argument("--collection",      default="rice_knowledge")
    parser.add_argument("--keyword_recall",  action="store_true")
    parser.add_argument("--keyword_recall_k",type=int, default=50)
    parser.add_argument("--diversify",       action="store_true")
    parser.add_argument("--show_content_chars", type=int, default=200)
    return parser.parse_args()


def main():
    args = parse_args()

    queries = [
        line.strip()
        for line in QUERY_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    if not queries:
        print(f"[错误] {QUERY_FILE} 为空或不存在。")
        sys.exit(1)

    OUTPUT_DIR.mkdir(exist_ok=True)
    timestamp   = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = OUTPUT_DIR / f"topic2_{timestamp}.txt"

    # 构建传给 search_milvus.py 的固定参数
    base_cmd = [
        PYTHON, str(SEARCH_SCRIPT),
        "--topic_no",        args.topic_no,
        "--collection",      args.collection,
        "--top_k",           str(args.top_k),
        "--recall_k",        str(args.recall_k),
        "--show_content_chars", str(args.show_content_chars),
    ]
    if args.keyword_recall:
        base_cmd += ["--keyword_recall", "--keyword_recall_k", str(args.keyword_recall_k)]
    if args.diversify:
        base_cmd += ["--diversify"]

    sep = "═" * 72
    header_lines = [
        sep,
        f"专题二回归测试  {timestamp}",
        f"collection={args.collection}  topic_no={args.topic_no}",
        f"top_k={args.top_k}  recall_k={args.recall_k}  keyword_recall={args.keyword_recall}  diversify={args.diversify}",
        f"查询数: {len(queries)}",
        sep,
        "",
    ]

    print("\n".join(header_lines))

    all_lines = header_lines[:]

    for i, query in enumerate(queries, 1):
        block_header = f"\n{'─'*72}\n[{i}/{len(queries)}] 查询: {query}\n{'─'*72}"
        print(block_header)
        all_lines.append(block_header)

        cmd = base_cmd + ["--query", query]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
            )
            output = result.stdout
            if result.stderr:
                output += "\n[STDERR]\n" + result.stderr
        except subprocess.TimeoutExpired:
            output = "[超时] 该查询超过 120 秒未返回。\n"
        except Exception as e:
            output = f"[错误] 运行失败: {e}\n"

        print(output, end="")
        all_lines.append(output)

    # 写入日志文件
    output_file.write_text("\n".join(all_lines), encoding="utf-8")
    print(f"\n{'═'*72}")
    print(f"回归完成，结果已保存: {output_file}")


if __name__ == "__main__":
    main()
