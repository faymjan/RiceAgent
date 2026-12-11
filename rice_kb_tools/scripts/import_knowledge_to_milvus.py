# import_knowledge_to_milvus.py
# 读取 knowledge_items_from_markdown.xlsx，生成 embedding，批量写入 Milvus。
#
# Collection 命名约定：
#   rice_knowledge        正式库（全量，不要随意 --drop_old）
#   rice_knowledge_test   测试库（小批量，可随意重建）
#
# PowerShell 运行示例：
#   # 测试：专题二前 50 条写入测试库（可随意重建）
#   .\.venv\Scripts\python.exe import_knowledge_to_milvus.py --collection rice_knowledge_test --topic_no 专题二 --max_rows 50 --drop_old
#
#   # 正式：专题二全量写入正式库（首次建库）
#   .\.venv\Scripts\python.exe import_knowledge_to_milvus.py --collection rice_knowledge --topic_no 专题二 --drop_old
#
#   # 正式：追加其他专题（不加 --drop_old，保留已有数据）
#   .\.venv\Scripts\python.exe import_knowledge_to_milvus.py --collection rice_knowledge --topic_no 专题三

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import argparse
import sys
import time
from pathlib import Path

import pandas as pd
from pymilvus import DataType, MilvusClient
from sentence_transformers import SentenceTransformer

# ─────────────────────────────────────────────────────────────────────────────
# 默认配置
# ─────────────────────────────────────────────────────────────────────────────
DEFAULT_EXCEL           = Path(r"E:\A-PL\rice_kb_tools\output\knowledge_items_from_markdown.xlsx")
DEFAULT_COLLECTION      = "rice_knowledge"
DEFAULT_TEST_COLLECTION = "rice_knowledge_test"
DEFAULT_BATCH_SIZE      = 100
MILVUS_URI         = "http://127.0.0.1:19530"
EMBED_MODEL        = "BAAI/bge-small-zh-v1.5"
EMBED_DIM          = 512   # bge-small-zh-v1.5 输出维度

# 各 VarChar 字段的 max_length（单位：UTF-8 字节，与 Milvus schema 保持一致）
FIELD_MAX_LEN = {
    "knowledge_id":               64,
    "topic_no":                   32,
    "topic_name":                 128,
    "source_file":                512,
    "source_title":               512,
    "section_path":               1024,
    "section_title":              512,
    "content":                    16000,
    "can_be_used_for_prescription": 32,
    "keywords":                   1024,
}


# ─────────────────────────────────────────────────────────────────────────────
# Collection Schema
# ─────────────────────────────────────────────────────────────────────────────

def build_schema(client: MilvusClient) -> object:
    """构建 collection schema。"""
    schema = client.create_schema(auto_id=True, enable_dynamic_field=False)

    schema.add_field("id",           DataType.INT64,   is_primary=True)
    schema.add_field("knowledge_id", DataType.VARCHAR, max_length=64)
    schema.add_field("topic_no",     DataType.VARCHAR, max_length=32)
    schema.add_field("topic_name",   DataType.VARCHAR, max_length=128)
    schema.add_field("source_file",  DataType.VARCHAR, max_length=512)
    schema.add_field("source_title", DataType.VARCHAR, max_length=512)
    schema.add_field("section_path", DataType.VARCHAR, max_length=1024)
    schema.add_field("section_title",DataType.VARCHAR, max_length=512)
    schema.add_field("content",      DataType.VARCHAR, max_length=16000)
    schema.add_field("reliability_level",            DataType.INT64)
    schema.add_field("can_be_used_for_prescription", DataType.VARCHAR, max_length=32)
    schema.add_field("keywords",     DataType.VARCHAR, max_length=1024)
    schema.add_field("embedding",    DataType.FLOAT_VECTOR, dim=EMBED_DIM)

    return schema


def build_index_params(client: MilvusClient) -> object:
    """构建 HNSW 索引参数。"""
    index_params = client.prepare_index_params()
    index_params.add_index(
        field_name   = "embedding",
        index_type   = "HNSW",
        metric_type  = "COSINE",
        params       = {"M": 16, "efConstruction": 200},
    )
    return index_params


def ensure_collection(client: MilvusClient, collection_name: str, drop_old: bool):
    """创建或重建 collection。"""
    exists = client.has_collection(collection_name)

    if exists and drop_old:
        # 正式库误操作保护
        if collection_name == DEFAULT_COLLECTION:
            print(f"[警告] 即将删除正式库 '{collection_name}'，请确认（输入 yes 继续）: ", end="", flush=True)
            confirm = input().strip().lower()
            if confirm != "yes":
                print("  已取消。若要测试，请使用 --collection rice_knowledge_test。")
                sys.exit(0)
        print(f"  删除旧 collection: {collection_name}")
        client.drop_collection(collection_name)
        exists = False

    if not exists:
        print(f"  创建 collection: {collection_name}  (dim={EMBED_DIM})")
        schema       = build_schema(client)
        index_params = build_index_params(client)
        client.create_collection(
            collection_name = collection_name,
            schema          = schema,
            index_params    = index_params,
        )
        print(f"  Collection 创建完成。")
    else:
        print(f"  Collection 已存在，追加写入: {collection_name}")


# ─────────────────────────────────────────────────────────────────────────────
# 数据清洗
# ─────────────────────────────────────────────────────────────────────────────

def truncate_utf8(text: str, max_bytes: int) -> str:
    """
    按 UTF-8 字节数截断字符串，确保 encode("utf-8") 不超过 max_bytes。
    在字符边界截断，不会产生乱码。
    """
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    # 截到 max_bytes 字节，再解码（ignore 丢弃末尾不完整字符）
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def safe_str(val, max_bytes: int) -> str:
    """空值转空字符串，按 UTF-8 字节数截断。"""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return truncate_utf8(str(val), max_bytes)


def safe_int(val, default: int = 3) -> int:
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def clean_row(row: dict) -> dict:
    """清洗一行数据，确保类型和长度合规。"""
    return {
        "knowledge_id":               safe_str(row.get("knowledge_id"),               FIELD_MAX_LEN["knowledge_id"]),
        "topic_no":                   safe_str(row.get("topic_no"),                   FIELD_MAX_LEN["topic_no"]),
        "topic_name":                 safe_str(row.get("topic_name"),                 FIELD_MAX_LEN["topic_name"]),
        "source_file":                safe_str(row.get("source_file"),                FIELD_MAX_LEN["source_file"]),
        "source_title":               safe_str(row.get("source_title"),               FIELD_MAX_LEN["source_title"]),
        "section_path":               safe_str(row.get("section_path"),               FIELD_MAX_LEN["section_path"]),
        "section_title":              safe_str(row.get("section_title"),              FIELD_MAX_LEN["section_title"]),
        "content":                    safe_str(row.get("content"),                    FIELD_MAX_LEN["content"]),
        "reliability_level":          safe_int(row.get("reliability_level"), 3),
        "can_be_used_for_prescription": safe_str(row.get("can_be_used_for_prescription"), FIELD_MAX_LEN["can_be_used_for_prescription"]),
        "keywords":                   safe_str(row.get("keywords"),                   FIELD_MAX_LEN["keywords"]),
    }


# ─────────────────────────────────────────────────────────────────────────────
# 主导入逻辑
# ─────────────────────────────────────────────────────────────────────────────

def run_import(args):
    excel_path      = Path(args.excel)
    collection_name = args.collection
    drop_old        = args.drop_old
    batch_size      = args.batch_size
    topic_filter    = args.topic_no   # None 表示全量
    max_rows        = args.max_rows   # None 表示不限

    # ── 读取 Excel ────────────────────────────────────────────────────────────
    print(f"\n读取 Excel: {excel_path}")
    if not excel_path.exists():
        print(f"[错误] 文件不存在: {excel_path}")
        sys.exit(1)

    df = pd.read_excel(excel_path, engine="openpyxl", dtype=str)
    print(f"  原始行数: {len(df)}")

    # 按专题过滤
    if topic_filter:
        df = df[df["topic_no"] == topic_filter].reset_index(drop=True)
        print(f"  过滤专题 [{topic_filter}] 后: {len(df)} 行")

    # 限制行数（测试用）
    if max_rows and max_rows > 0:
        if collection_name == DEFAULT_COLLECTION:
            print(f"[警告] --max_rows={max_rows} 在正式库上使用，建议改用 --collection rice_knowledge_test。")
        df = df.iloc[:max_rows].reset_index(drop=True)
        print(f"  限制 max_rows={max_rows} 后: {len(df)} 行")

    total = len(df)
    if total == 0:
        print("  无数据可导入，退出。")
        return

    # ── 加载 embedding 模型 ───────────────────────────────────────────────────
    print(f"\n加载 embedding 模型: {EMBED_MODEL}")
    model = SentenceTransformer(EMBED_MODEL)
    print(f"  模型加载完成，向量维度: {EMBED_DIM}")

    # ── 连接 Milvus ───────────────────────────────────────────────────────────
    print(f"\n连接 Milvus: {MILVUS_URI}")
    client = MilvusClient(uri=MILVUS_URI)
    print(f"  连接成功。")

    ensure_collection(client, collection_name, drop_old)

    # ── 分批生成 embedding 并插入 ─────────────────────────────────────────────
    inserted_total = 0
    failed_total   = 0
    batch_no       = 0
    t_start        = time.time()

    # 当前导入的专题（用于日志）
    topics_in_data = df["topic_no"].unique().tolist() if "topic_no" in df.columns else ["未知"]
    print(f"\n开始导入  专题: {topics_in_data}  总行数: {total}  batch_size: {batch_size}")
    print("-" * 60)

    for start in range(0, total, batch_size):
        batch_no += 1
        end       = min(start + batch_size, total)
        batch_df  = df.iloc[start:end]

        # 取 embedding_text 列，空值用 content 兜底
        embed_texts = []
        for _, row in batch_df.iterrows():
            et = str(row.get("embedding_text", "") or "")
            if not et.strip():
                et = str(row.get("content", "") or "")
            embed_texts.append(et[:2000])  # 模型输入截断，避免超长

        # 生成向量
        try:
            vectors = model.encode(
                embed_texts,
                batch_size      = batch_size,
                show_progress_bar = False,
                normalize_embeddings = True,  # COSINE 距离建议归一化
            )
        except Exception as e:
            print(f"  [批次 {batch_no}] embedding 生成失败: {e}")
            failed_total += len(batch_df)
            continue

        # 构建插入数据
        insert_data = []
        for i, (_, row) in enumerate(batch_df.iterrows()):
            cleaned = clean_row(row.to_dict())
            cleaned["embedding"] = vectors[i].tolist()
            insert_data.append(cleaned)

        # 插入 Milvus
        try:
            res = client.insert(
                collection_name = collection_name,
                data            = insert_data,
            )
            n_inserted = res.get("insert_count", len(insert_data))
            inserted_total += n_inserted
            print(f"  批次 {batch_no:4d} | 行 {end:6d}/{total} | "
                  f"本批插入 {n_inserted:4d} | 累计 {inserted_total:6d} | "
                  f"失败 {failed_total}")
        except Exception as e:
            print(f"  [批次 {batch_no}] 插入失败: {e}")
            failed_total += len(insert_data)

    # ── 完成 ──────────────────────────────────────────────────────────────────
    elapsed = time.time() - t_start
    print("-" * 60)
    print(f"\n导入完成！")
    print(f"  总行数:   {total}")
    print(f"  已插入:   {inserted_total}")
    print(f"  失败:     {failed_total}")
    print(f"  耗时:     {elapsed:.1f} 秒")

    # Load collection（使 collection 可查询）
    print(f"\nFlushing collection: {collection_name} …")
    client.flush(collection_name)
    print(f"  Flush 完成。")

    print(f"Loading collection: {collection_name} …")
    client.load_collection(collection_name)
    print(f"  Load 完成，collection 已就绪。")

    # 打印 collection 统计
    stats = client.get_collection_stats(collection_name)
    print(f"  Collection 当前总向量数: {stats.get('row_count', '未知')}")


# ─────────────────────────────────────────────────────────────────────────────
# 命令行入口
# ─────────────────────────────────────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(
        description="将 knowledge_items_from_markdown.xlsx 导入 Milvus"
    )
    parser.add_argument(
        "--excel",
        default=str(DEFAULT_EXCEL),
        help=f"输入 Excel 路径（默认: {DEFAULT_EXCEL}）",
    )
    parser.add_argument(
        "--collection",
        default=DEFAULT_COLLECTION,
        help=f"Milvus collection 名称（默认: {DEFAULT_COLLECTION}）",
    )
    parser.add_argument(
        "--drop_old",
        action="store_true",
        help="删除旧 collection 后重建（默认: 追加写入）",
    )
    parser.add_argument(
        "--batch_size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"每批处理行数（默认: {DEFAULT_BATCH_SIZE}）",
    )
    parser.add_argument(
        "--topic_no",
        default=None,
        help='只导入指定专题，例如 "专题二"（默认: 全量）',
    )
    parser.add_argument(
        "--max_rows",
        type=int,
        default=None,
        help="只导入前 N 条，用于测试（默认: 不限）",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run_import(args)
