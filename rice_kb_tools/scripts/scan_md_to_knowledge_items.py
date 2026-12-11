# scan_md_to_knowledge_items.py
# 扫描 E:\AAA-Markdown 下所有 .md 文件，按标题层级切片，
# 生成结构化知识条目，输出到 Excel。
#
# 运行方式（PowerShell）：
#   cd E:\A-PL\rice_kb_tools
#   .\.venv\Scripts\python.exe scan_md_to_knowledge_items.py

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import re
from collections import Counter
from pathlib import Path

import pandas as pd

# ─────────────────────────────────────────────────────────────────────────────
# 路径配置
# ─────────────────────────────────────────────────────────────────────────────
MD_ROOT    = Path(r"E:\AAA-Markdown")
OUTPUT_DIR = Path(r"E:\A-PL\rice_kb_tools\output")
OUTPUT_XLS = OUTPUT_DIR / "knowledge_items_from_markdown.xlsx"

# ─────────────────────────────────────────────────────────────────────────────
# 专题映射
# ─────────────────────────────────────────────────────────────────────────────
TOPIC_CONFIG = {
    "专题一": {
        "topic_no":   "专题一",
        "topic_name": "水稻基础科学与遗传育种",
        "topic_code": "T1",
        "can_be_used_for_prescription": "no",
    },
    "专题二": {
        "topic_no":   "专题二",
        "topic_name": "水稻全流程生产技术",
        "topic_code": "T2",
        "can_be_used_for_prescription": "conditional",
    },
    "专题三": {
        "topic_no":   "专题三",
        "topic_name": "水稻病虫草害与逆境管理",
        "topic_code": "T3",
        "can_be_used_for_prescription": "conditional",
    },
    "专题四": {
        "topic_no":   "专题四",
        "topic_name": "水稻产业经济与政策法规",
        "topic_code": "T4",
        "can_be_used_for_prescription": "no",
    },
    "专题五": {
        "topic_no":   "专题五",
        "topic_name": "水稻数据、模型与智慧农业",
        "topic_code": "T5",
        "can_be_used_for_prescription": "conditional",
    },
}

DEFAULT_TOPIC = {
    "topic_no":   "未分类",
    "topic_name": "未分类",
    "topic_code": "T0",
    "can_be_used_for_prescription": "no",
}

# ─────────────────────────────────────────────────────────────────────────────
# 常量
# ─────────────────────────────────────────────────────────────────────────────
MIN_CONTENT_LEN   = 80    # 少于此字符数的切片跳过
MAX_CONTENT_LEN   = 1200  # 超过此字符数时按段落继续拆分
RELIABILITY_LEVEL = 3
NEED_MANUAL_REVIEW = "yes"

# 简单中文停用词表
ZH_STOPWORDS = {
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都",
    "一", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着",
    "与", "及", "或", "等", "对", "为", "以", "其", "中", "而", "但",
    "如", "则", "被", "由", "从", "将", "可", "能", "应", "该", "此",
    "通过", "进行", "研究", "分析", "结果", "表明", "发现", "显示",
    "表示", "认为", "指出", "提出", "方法", "方式", "这些", "那些",
    "具有", "影响", "作用", "条件", "情况", "水平", "程度", "方面",
}

# ─────────────────────────────────────────────────────────────────────────────
# 工具函数
# ─────────────────────────────────────────────────────────────────────────────

def get_topic_config(folder_name: str) -> dict:
    """根据文件夹名称前缀匹配专题配置。"""
    for key, cfg in TOPIC_CONFIG.items():
        if folder_name.startswith(key):
            return cfg
    return DEFAULT_TOPIC


def parse_heading(line: str):
    """
    解析 Markdown 标题行，返回 (level, clean_title) 或 None。
    处理 '## ## I. 引言' 这种重复井号的情况。
    """
    m = re.match(r'^(#{1,6})\s+(.*)', line)
    if not m:
        return None
    level = len(m.group(1))
    raw_title = m.group(2).strip()
    # 清洗：去掉标题文字开头多余的 # 号（如 "## I. 引言" → "I. 引言"）
    clean_title = re.sub(r'^#+\s*', '', raw_title).strip()
    if not clean_title:
        return None
    # 跳过公式型标题：含 = 且无中文字符
    if '=' in clean_title and not re.search(r'[一-鿿]', clean_title):
        return None
    return (level, clean_title)


def clean_text(text: str) -> str:
    """去除 Markdown 标记，返回纯文本。"""
    t = re.sub(r'^#{1,6}\s+.*$', '', text, flags=re.MULTILINE)   # 去标题行
    t = re.sub(r'\*{1,3}(.+?)\*{1,3}', r'\1', t, flags=re.DOTALL)  # 去加粗/斜体
    t = re.sub(r'`[^`]+`', '', t)                                  # 去行内代码
    t = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', t)               # 链接保留文字
    t = re.sub(r'^[\s]*[-*+]\s+', '', t, flags=re.MULTILINE)      # 去无序列表符
    t = re.sub(r'^[\s]*\d+\.\s+', '', t, flags=re.MULTILINE)      # 去有序列表符
    t = re.sub(r'\n{3,}', '\n\n', t)                              # 压缩空行
    return t.strip()


def extract_source_title(text: str, filename: str) -> str:
    """提取文件第一个 H1 标题；没有则用文件名（去扩展名）。"""
    for line in text.split('\n'):
        h = parse_heading(line)
        if h and h[0] == 1:
            return h[1]
    return Path(filename).stem


def extract_keywords(source_title: str, section_title: str, content: str) -> str:
    """
    从 source_title + section_title + content 前 200 字中提取高频词。
    返回逗号分隔的关键词字符串（最多 6 个）。
    """
    sample = f"{source_title} {section_title} {content[:200]}"
    zh_words = re.findall(r'[一-鿿]{2,4}', sample)
    en_words = [w.lower() for w in re.findall(r'[A-Za-z]{3,}', sample)]
    all_words = zh_words + en_words
    filtered = [w for w in all_words if w not in ZH_STOPWORDS]
    top = [w for w, _ in Counter(filtered).most_common(6)]
    return '，'.join(top)


def split_long_content(content: str, section_path: str, section_title: str) -> list[dict]:
    """
    将超过 MAX_CONTENT_LEN 的 content 按段落拆分为多个子 chunk。
    每个子 chunk 继承 section_path 和 section_title。
    """
    paragraphs = [p.strip() for p in re.split(r'\n\n+', content) if p.strip()]
    chunks = []
    current_parts = []
    current_len = 0

    for para in paragraphs:
        if current_len + len(para) > MAX_CONTENT_LEN and current_parts:
            chunks.append('\n\n'.join(current_parts))
            current_parts = [para]
            current_len = len(para)
        else:
            current_parts.append(para)
            current_len += len(para)

    if current_parts:
        chunks.append('\n\n'.join(current_parts))

    result = []
    for c in chunks:
        if len(c) >= MIN_CONTENT_LEN:
            result.append({
                'section_path':  section_path,
                'section_title': section_title,
                'content':       c,
            })
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 核心切片逻辑
# ─────────────────────────────────────────────────────────────────────────────

def slice_markdown(text: str, source_title: str) -> list[dict]:
    """
    按标题层级切片 Markdown 文本。
    优先按 #### 切片，其次 ###，其次 ##，否则整篇一个切片。
    返回 [{'section_path': ..., 'section_title': ..., 'content': ...}, ...]
    """
    lines = text.split('\n')

    # 第一遍：收集所有非 H1 标题的层级
    heading_levels = set()
    for line in lines:
        h = parse_heading(line)
        if h and h[0] > 1:
            heading_levels.add(h[0])

    # 确定切片层级（优先最深，最深到 H4）
    split_level = None
    for target in [4, 3, 2]:
        if target in heading_levels:
            split_level = target
            break

    # 没有任何子标题：整篇作为一个切片
    if split_level is None:
        content = clean_text(text)
        if len(content) >= MIN_CONTENT_LEN:
            return [{'section_path': source_title,
                     'section_title': source_title,
                     'content': content}]
        return []

    # 第二遍：按 split_level 切片，追踪父级标题路径
    # hierarchy = {level: title}，记录当前各层标题
    hierarchy: dict[int, str] = {}
    current_content_lines: list[str] = []
    raw_chunks: list[dict] = []

    def flush_chunk():
        """将当前积累的内容行提交为一个 chunk。"""
        if not current_content_lines:
            return
        content = clean_text('\n'.join(current_content_lines))
        if len(content) < MIN_CONTENT_LEN:
            return
        # section_path：按层级排序拼接所有父级 + 当前标题
        path_parts = [hierarchy[l] for l in sorted(hierarchy.keys())]
        section_path = ' > '.join(path_parts) if path_parts else source_title
        # section_title：取最深层标题
        section_title = hierarchy[max(hierarchy.keys())] if hierarchy else source_title
        raw_chunks.append({
            'section_path':  section_path,
            'section_title': section_title,
            'content':       content,
        })

    for line in lines:
        h = parse_heading(line)
        if h:
            level, title = h
            if level == 1:
                # H1 是文献标题，不参与切片
                continue

            if level <= split_level:
                # 遇到切片层级或父级标题：先提交已积累内容
                flush_chunk()
                current_content_lines = []
                # 更新层级路径，清除更深层的旧标题
                hierarchy[level] = title
                for l in list(hierarchy.keys()):
                    if l > level:
                        del hierarchy[l]
            else:
                # 比切片层级更深的标题：作为正文内容保留
                current_content_lines.append(line)
        else:
            # 普通正文行
            current_content_lines.append(line)

    # 提交最后一个 chunk
    flush_chunk()
    return raw_chunks


def finalize_chunks(raw_chunks: list[dict]) -> list[dict]:
    """
    对 raw_chunks 做长度控制：
    - 超过 MAX_CONTENT_LEN 的按段落继续拆分
    - 拆分后的子 chunk 继承 section_path
    """
    result = []
    for chunk in raw_chunks:
        if len(chunk['content']) > MAX_CONTENT_LEN:
            sub = split_long_content(
                chunk['content'],
                chunk['section_path'],
                chunk['section_title'],
            )
            result.extend(sub)
        else:
            result.append(chunk)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 主扫描逻辑
# ─────────────────────────────────────────────────────────────────────────────

def scan_all() -> list[dict]:
    """
    递归扫描 MD_ROOT，对每个 .md 文件切片，返回所有知识条目。
    """

    # 按专题统计
    topic_file_counts:  dict[str, int] = {}
    topic_chunk_counts: dict[str, int] = {}
    # 每个专题的 chunk 计数器（用于生成 knowledge_id）
    topic_counters: dict[str, int] = {}

    all_records: list[dict] = []

    md_files = sorted(MD_ROOT.rglob("*.md"))
    total_files = len(md_files)
    print(f"\n共发现 {total_files} 个 .md 文件，开始处理…\n")

    for idx, path in enumerate(md_files, 1):
        # 读取文件（容错编码）
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            print(f"  [跳过] 读取失败：{path.name}  ({e})")
            continue

        # 确定专题（取相对 MD_ROOT 的第一级目录名）
        rel_parts = path.relative_to(MD_ROOT).parts
        folder = rel_parts[0] if len(rel_parts) > 1 else ""
        topic_cfg = get_topic_config(folder)
        topic_no   = topic_cfg["topic_no"]
        topic_name = topic_cfg["topic_name"]
        topic_code = topic_cfg["topic_code"]
        prescription = topic_cfg["can_be_used_for_prescription"]

        # 统计文件数
        topic_file_counts[topic_no] = topic_file_counts.get(topic_no, 0) + 1

        # 提取文献标题
        source_title = extract_source_title(text, path.name)
        source_file  = str(path.relative_to(MD_ROOT))

        # 切片
        raw_chunks = slice_markdown(text, source_title)
        chunks     = finalize_chunks(raw_chunks)

        # 统计 chunk 数
        topic_chunk_counts[topic_no] = topic_chunk_counts.get(topic_no, 0) + len(chunks)

        # 生成记录
        for chunk in chunks:
            # knowledge_id：K_T1_000001 格式
            topic_counters[topic_code] = topic_counters.get(topic_code, 0) + 1
            kid = f"K_{topic_code}_{topic_counters[topic_code]:06d}"

            section_path  = chunk['section_path']
            section_title = chunk['section_title']
            content       = chunk['content']
            keywords      = extract_keywords(source_title, section_title, content)

            embedding_text = (
                f"专题：{topic_name}\n"
                f"文献：{source_title}\n"
                f"章节：{section_path}\n"
                f"内容：{content}\n"
                f"关键词：{keywords}"
            )

            all_records.append({
                "knowledge_id":               kid,
                "topic_no":                   topic_no,
                "topic_name":                 topic_name,
                "source_file":                source_file,
                "source_title":               source_title,
                "section_path":               section_path,
                "section_title":              section_title,
                "content":                    content,
                "content_length":             len(content),
                "reliability_level":          RELIABILITY_LEVEL,
                "can_be_used_for_prescription": prescription,
                "need_manual_review":         NEED_MANUAL_REVIEW,
                "keywords":                   keywords,
                "embedding_text":             embedding_text,
            })

        if idx % 200 == 0:
            print(f"  已处理 {idx}/{total_files} 个文件…")

    # 打印统计
    print("\n" + "=" * 55)
    print(f"{'专题':<20} {'文件数':>8} {'chunk数':>10}")
    print("-" * 55)
    for tno in sorted(topic_file_counts.keys()):
        fc = topic_file_counts.get(tno, 0)
        cc = topic_chunk_counts.get(tno, 0)
        print(f"{tno:<20} {fc:>8} {cc:>10}")
    print("-" * 55)
    print(f"{'合计':<20} {sum(topic_file_counts.values()):>8} "
          f"{sum(topic_chunk_counts.values()):>10}")
    print("=" * 55)

    return all_records


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    records = scan_all()
    if not records:
        print("未生成任何记录，请检查 MD_ROOT 路径。")
        return

    df = pd.DataFrame(records, columns=[
        "knowledge_id", "topic_no", "topic_name",
        "source_file", "source_title",
        "section_path", "section_title",
        "content", "content_length",
        "reliability_level", "can_be_used_for_prescription",
        "need_manual_review", "keywords", "embedding_text",
    ])

    # Excel 单元格上限 32767 字符，embedding_text 可能超限，截断
    for col in ["content", "embedding_text"]:
        df[col] = df[col].str[:32000]

    df.to_excel(OUTPUT_XLS, index=False, engine="openpyxl")
    print(f"\n输出文件：{OUTPUT_XLS}")
    print(f"总记录数：{len(df)}")


if __name__ == "__main__":
    main()
