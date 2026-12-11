# check_milvus_collection.py
# 快速检查 Milvus rice_knowledge 集合状态。
#
# Collection 命名约定：
#   rice_knowledge        正式库
#   rice_knowledge_test   测试库
#
# 运行：
#   .\.venv\Scripts\python.exe check_milvus_collection.py
#   .\.venv\Scripts\python.exe check_milvus_collection.py --collection rice_knowledge_test

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import argparse
import sys

if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")

from pymilvus import MilvusClient

MILVUS_URI = "http://127.0.0.1:19530"

def parse_args():
    parser = argparse.ArgumentParser(description="检查 Milvus collection 状态")
    parser.add_argument("--collection", default="rice_knowledge",
                        help="collection 名称（默认: rice_knowledge）")
    return parser.parse_args()

args = parse_args()
COLLECTION_NAME = args.collection

print(f"连接 Milvus: {MILVUS_URI}")
client = MilvusClient(uri=MILVUS_URI)

if not client.has_collection(COLLECTION_NAME):
    print(f"[错误] Collection '{COLLECTION_NAME}' 不存在。")
    sys.exit(1)

client.load_collection(COLLECTION_NAME)
print(f"Collection '{COLLECTION_NAME}' 已加载。")

# ── 总条数（用 count(*) 而非 get_collection_stats，后者在部分版本返回 0）────
r = client.query(collection_name=COLLECTION_NAME, filter="", output_fields=["count(*)"])
total = r[0]["count(*)"] if r else 0
print(f"\n总条数: {total}")

# ── 各专题条数 ────────────────────────────────────────────────────────────────
topics = ["专题一", "专题二", "专题三", "专题四", "专题五"]
print("\n各专题条数:")
for t in topics:
    r2 = client.query(
        collection_name=COLLECTION_NAME,
        filter=f'topic_no == "{t}"',
        output_fields=["count(*)"],
    )
    cnt = r2[0]["count(*)"] if r2 else 0
    print(f"  {t}: {cnt} 条")

# ── 前 5 条样例 ───────────────────────────────────────────────────────────────
sep = "─" * 64
print(f"\n前 5 条样例 (无 filter):\n{sep}")
samples = client.query(
    collection_name=COLLECTION_NAME,
    filter="",
    output_fields=["knowledge_id", "topic_no", "source_title", "section_title"],
    limit=5,
)
for row in samples:
    print(f"  knowledge_id : {row.get('knowledge_id', '')}")
    print(f"  topic_no     : {row.get('topic_no', '')}")
    print(f"  source_title : {row.get('source_title', '')}")
    print(f"  section_title: {row.get('section_title', '')}")
    print(sep)

# ── 专题二前 5 条 ─────────────────────────────────────────────────────────────
print(f'\n专题二前 5 条:\n{sep}')
t2_rows = client.query(
    collection_name=COLLECTION_NAME,
    filter='topic_no == "专题二"',
    output_fields=["knowledge_id", "topic_no", "source_title", "section_title"],
    limit=5,
)
if t2_rows:
    for row in t2_rows:
        print(f"  knowledge_id : {row.get('knowledge_id', '')}")
        print(f"  topic_no     : {row.get('topic_no', '')}")
        print(f"  source_title : {row.get('source_title', '')}")
        print(f"  section_title: {row.get('section_title', '')}")
        print(sep)
else:
    print("  (无数据)")
    print(sep)

# ── 向量检索冒烟测试（零向量，仅验证 search 可用）────────────────────────────
print("\n向量检索冒烟测试 (零向量, limit=5, filter=专题二):")
try:
    dim = 512
    res = client.search(
        collection_name=COLLECTION_NAME,
        data=[[0.0] * dim],
        limit=5,
        filter='topic_no == "专题二"',
        output_fields=["knowledge_id", "topic_no"],
        search_params={"metric_type": "COSINE", "params": {"ef": 64}},
    )
    hits = res[0] if res else []
    print(f"  返回 {len(hits)} 条")
    for h in hits:
        e = h.get("entity", h)
        print(f"    {e.get('knowledge_id','')}  {e.get('topic_no','')}")
except Exception as e:
    print(f"  [错误] {e}")

print("\n检查完成。")
