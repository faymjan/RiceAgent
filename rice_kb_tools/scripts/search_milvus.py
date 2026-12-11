# search_milvus.py
# 二阶段检索 + 关键词重排，测试本地 Milvus 水稻知识库检索效果。
#
# Collection 命名约定：
#   rice_knowledge        正式库（全量）
#   rice_knowledge_test   测试库（小批量，可随意重建）
#
# PowerShell 运行示例：
#   # 正式库检索
#   .\.venv\Scripts\python.exe search_milvus.py --query "水稻为什么要晒田" --topic_no 专题二
#   # 测试库检索
#   .\.venv\Scripts\python.exe search_milvus.py --query "水稻为什么要晒田" --topic_no 专题二 --collection rice_knowledge_test
#   # 倒伏检索（含关键词补充召回）
#   .\.venv\Scripts\python.exe search_milvus.py --query "水稻倒伏风险和什么有关" --recall_k 100 --keyword_recall --top_k 10

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import argparse
import re
import sys

# 离线模式：禁止 HuggingFace Hub 联网（模型已缓存到本地）
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

# Windows 编码处理：
# 1. 被 run_regression.py 调用时，PYTHONIOENCODING=utf-8 已由父进程设置，stdout 是 UTF-8。
# 2. 直接在 GBK 终端运行时，将无法编码的字符替换为 ? 而不是崩溃。
if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")

from pymilvus import MilvusClient
from sentence_transformers import SentenceTransformer

# ─────────────────────────────────────────────────────────────────────────────
# 配置
# ─────────────────────────────────────────────────────────────────────────────
MILVUS_URI              = "http://127.0.0.1:19530"
COLLECTION_NAME         = "rice_knowledge"        # 正式库默认值
COLLECTION_NAME_TEST    = "rice_knowledge_test"   # 测试库
EMBED_MODEL             = "BAAI/bge-small-zh-v1.5"
DEFAULT_TOP_K           = 5
DEFAULT_RECALL_K        = 100
DEFAULT_KEYWORD_RECALL_K = 50
DEFAULT_SHOW_CHARS      = 500
BONUS_CAP               = 0.15   # keyword_bonus 上限，防止过度干扰向量分

EXCEL_PATH = r"E:\A-PL\rice_kb_tools\output\knowledge_items_from_markdown.xlsx"

OUTPUT_FIELDS = [
    "knowledge_id", "topic_no", "topic_name",
    "source_title", "section_path", "section_title",
    "content", "can_be_used_for_prescription",
    "reliability_level", "keywords",
]

# ─────────────────────────────────────────────────────────────────────────────
# 关键词加分规则  triggers → bonus_words
# ─────────────────────────────────────────────────────────────────────────────
KEYWORD_BONUS_RULES: list[tuple[list[str], list[str]]] = [
    # ── 专题二：水分管理 ──────────────────────────────────────────────────────
    (
        ["晒田"],
        ["晒田", "中期晒田", "分蘖", "无效分蘖", "根系", "通气", "田面龟裂", "控水", "复水"],
    ),
    (
        ["倒伏"],
        ["倒伏", "抗倒伏", "茎秆", "株高", "基部节间", "群体", "密度", "氮肥", "钾肥",
         "硅肥", "穗重", "大风", "暴雨", "徒长"],
    ),
    (
        ["追肥", "施肥", "施氮", "氮肥", "肥料", "养分", "营养", "精准施肥", "变量施肥",
         "作物模型", "模型", "决策", "决策支持", "氮营养"],
        ["追肥", "分蘖肥", "穗肥", "幼穗形成期", "氮肥", "钾肥", "施肥时期",
         "叶色", "SPAD", "叶色卡", "施氮", "养分", "氮营养", "精准施肥", "变量施肥",
         "作物模型", "CERES-Rice", "ORYZA", "ORYZA2000", "ORYZA-N", "QUEFTS", "DNDC",
         "决策支持", "营养诊断"],
    ),
    (
        ["水层", "灌溉"],
        ["水层", "水深", "浅水", "深水", "灌排水", "间歇灌溉", "湿润灌溉",
         "晒田", "断水", "复水"],
    ),
    # ── 专题三：病虫草害 ──────────────────────────────────────────────────────
    (
        ["稻瘟病"],
        ["稻瘟病", "稻瘟菌", "叶瘟", "穗瘟", "破口", "抽穗", "三环唑", "稻瘟灵",
         "春雷霉素", "抗病品种", "综合防治", "农业防治", "化学防治", "生物防治"],
    ),
    (
        ["纹枯病"],
        ["纹枯病", "立枯丝核菌", "菌核", "高温高湿", "相对湿度", "降雨", "氮肥",
         "密度", "井冈霉素", "噻呋酰胺", "防治", "发病规律"],
    ),
    (
        ["稻曲病"],
        ["稻曲病", "孕穗期", "抽穗期", "病粒", "高湿", "氮肥", "粉锈宁", "防治", "发生规律"],
    ),
    (
        ["发生后", "怎么管理", "防治", "处理", "怎么办", "用药", "综合防治"],
        ["综合防治", "农业防治", "化学防治", "生物防治", "田间管理", "科学施药",
         "轮换用药", "预警", "清除病残体", "抗病品种", "合理密植", "平衡施肥", "控氮", "增磷钾"],
    ),
    (
        ["杂草", "草害", "防除", "除草", "除草剂", "封闭", "茎叶处理", "药害", "抗性杂草"],
        ["稻田杂草", "水稻田", "稻田", "水直播田", "直播田", "移栽田", "机插田",
         "封闭处理", "茎叶处理", "除草剂", "药害", "抗性", "丁草胺", "丙草胺",
         "氰氟草酯", "五氟磺草胺", "双草醚", "杂草稻", "稗草", "千金子",
         "水稻绿色防控", "稻田杂草科学防除"],
    ),
    # ── 专题五：遥感/模型/智慧农业 ───────────────────────────────────────────
    (
        ["NDVI", "ndvi", "植被指数", "遥感指数", "无人机", "多光谱", "高光谱", "遥感",
         "长势监测", "氮营养", "营养诊断", "LAI", "叶面积指数", "SPAD", "叶绿素", "生物量"],
        ["NDVI", "植被指数", "遥感", "无人机", "多光谱", "高光谱", "LAI", "叶面积指数",
         "SPAD", "氮营养", "营养诊断", "长势", "生物量", "叶绿素", "冠层", "光谱反射率",
         "作物模型", "CERES-Rice", "ORYZA", "QUEFTS", "DNDC", "精准施肥", "变量施肥",
         "施肥决策", "决策支持"],
    ),
    # ── 专题五：长势监测专项加分
    (
        ["遥感指数", "长势监测", "水稻长势", "水稻生长监测", "生长状况监测"],
        ["水稻生长状况监测", "水稻长势", "水稻关键生长指标", "LAI", "叶面积指数",
         "叶绿素", "生物量", "冠层", "多时相", "生长变量", "产量预测", "植被指数"],
    ),
    # ── 专题一：遗传育种 ──────────────────────────────────────────────────────
    (
        ["遗传", "育种", "基因", "性状", "分子标记", "杂交", "抗性", "品质", "产量",
         "QTL", "基因组", "基因编辑", "CRISPR", "转基因", "分子育种"],
        ["育种方向", "育种目标", "遗传改良", "功能基因", "分子育种", "分子标记",
         "基因编辑", "抗病", "抗逆", "品质", "产量性状", "株型", "根系", "种质资源",
         "遗传多样性", "亲本", "杂交育种", "QTL", "基因组", "基因克隆", "转录组"],
    ),
    # ── 专题四：产业政策 ──────────────────────────────────────────────────────
    (
        ["政策", "粮食安全", "补贴", "收储", "价格", "法规", "产业", "口粮供给",
         "最低收购价", "农业政策", "粮食政策"],
        ["政策", "补贴", "粮食安全", "口粮供给", "最低收购价", "收储",
         "农业政策", "产业发展", "法规", "标准", "政府", "中央一号文件",
         "水稻产业", "稻米市场", "价格", "农业保险", "农业补贴", "种粮补贴"],
    ),
]

BONUS_WEIGHTS = {
    "section_title": 0.04,
    "section_path":  0.03,
    "keywords":      0.03,
    "content":       0.015,
}

# ── 低价值章节降权词（参考文献/附录等）────────────────────────────────────────
LOW_VALUE_SECTION_WORDS = {
    "参考文献", "References", "参考资料", "Bibliography",
    "补充材料", "Supplement", "附表", "附图", "附录", "Appendix",
}
LOW_VALUE_PENALTY = 0.10

# ── 轻度背景章节降权词 ────────────────────────────────────────────────────────
BACKGROUND_SECTION_WORDS = {
    "研究背景", "文献综述", "学科队伍", "科研激励", "发展概况",
}
BACKGROUND_PENALTY = 0.05

# ── 专题四政策加分触发词 ──────────────────────────────────────────────────────
TOPIC4_QUERY_TRIGGERS = {
    "政策", "粮食安全", "补贴", "收储", "价格", "法规", "产业", "口粮供给",
}
TOPIC4_CONTENT_BONUS_WORDS = {
    "政策", "补贴", "粮食安全", "口粮供给", "最低收购价", "收储",
    "农业政策", "产业发展", "法规", "标准", "政府", "中央一号文件",
}
TOPIC4_BONUS = 0.05

# ── 专题一育种加分触发词 ──────────────────────────────────────────────────────
TOPIC1_QUERY_TRIGGERS = {
    "遗传", "育种", "基因", "性状", "分子标记", "杂交", "抗性", "品质", "产量",
}
TOPIC1_CONTENT_BONUS_WORDS = {
    "育种方向", "育种目标", "遗传改良", "功能基因", "分子育种",
    "分子标记", "基因编辑", "抗病", "抗逆", "品质", "产量性状",
    "株型", "根系", "种质资源",
}
TOPIC1_BONUS = 0.05

# ─────────────────────────────────────────────────────────────────────────────
# 关键词补充召回规则  triggers → core_words（用于 Excel 全文搜索）
# ─────────────────────────────────────────────────────────────────────────────
KEYWORD_RECALL_RULES: list[tuple[list[str], list[str]]] = [
    # 专题二
    (["倒伏"],          ["倒伏", "抗倒伏"]),
    (["晒田"],          ["晒田", "中期晒田"]),
    (["追肥"],          ["追肥", "分蘖肥", "穗肥", "氮肥"]),
    (["水层", "灌溉"],  ["水层", "水深", "灌排水", "浅水", "深水", "晒田"]),
    # 专题三：病害
    (
        ["稻瘟病", "纹枯病", "稻曲病", "白叶枯病", "条纹叶枯病",
         "病害", "防治", "发生", "发病", "管理", "用药", "处理", "怎么办"],
        ["稻瘟病", "纹枯病", "稻曲病", "白叶枯病", "条纹叶枯病",
         "稻瘟菌", "叶瘟", "穗瘟", "破口", "三环唑", "稻瘟灵", "春雷霉素",
         "立枯丝核菌", "菌核", "高温高湿", "井冈霉素", "噻呋酰胺",
         "孕穗期", "抽穗期", "病粒", "粉锈宁",
         "综合防治", "农业防治", "化学防治", "生物防治", "抗病品种",
         "田间管理", "科学施药", "轮换用药", "预警"],
    ),
    # 专题三：草害
    (
        ["杂草", "草害", "防除", "除草", "除草剂", "封闭", "茎叶处理", "药害", "抗性杂草"],
        ["稻田杂草", "水稻田", "水直播田", "直播田", "移栽田", "机插田",
         "封闭处理", "茎叶处理", "除草剂", "药害", "抗性",
         "丁草胺", "丙草胺", "氰氟草酯", "五氟磺草胺", "双草醚",
         "杂草稻", "稗草", "千金子"],
    ),
    # 专题五：遥感/无人机/指数
    (
        ["NDVI", "ndvi", "植被指数", "遥感指数", "无人机", "多光谱", "高光谱", "遥感",
         "长势监测", "氮营养", "营养诊断", "LAI", "叶面积指数", "SPAD", "叶绿素", "生物量"],
        ["NDVI", "植被指数", "遥感", "无人机", "多光谱", "高光谱",
         "LAI", "叶面积指数", "SPAD", "氮营养", "营养诊断",
         "长势", "生物量", "叶绿素", "冠层", "光谱反射率"],
    ),
    # 专题五：施肥/模型/决策
    (
        ["施肥", "追肥", "氮肥", "肥料", "施氮", "养分", "营养", "精准施肥", "变量施肥",
         "作物模型", "模型", "决策", "决策支持", "氮营养"],
        ["施肥", "追肥", "氮肥", "施氮", "养分", "氮营养", "精准施肥", "变量施肥",
         "作物模型", "CERES-Rice", "ORYZA", "ORYZA2000", "ORYZA-N", "QUEFTS", "DNDC",
         "决策支持", "营养诊断", "SPAD"],
    ),
    # 专题一：遗传育种
    (
        ["遗传", "育种", "基因", "性状", "分子标记", "杂交", "抗性", "品质", "产量",
         "QTL", "基因组", "基因编辑", "CRISPR"],
        ["育种方向", "育种目标", "遗传改良", "功能基因", "分子育种", "分子标记",
         "基因编辑", "抗病", "抗逆", "品质", "产量性状", "株型", "种质资源",
         "遗传多样性", "亲本", "杂交育种", "QTL", "基因组"],
    ),
    # 专题四：产业政策
    (
        ["政策", "粮食安全", "补贴", "收储", "价格", "法规", "产业", "口粮供给",
         "最低收购价", "农业政策"],
        ["政策", "补贴", "粮食安全", "口粮供给", "最低收购价", "收储",
         "农业政策", "产业发展", "法规", "标准", "政府", "中央一号文件",
         "水稻产业", "稻米市场", "农业保险", "农业补贴", "种粮补贴"],
    ),
]

# ─────────────────────────────────────────────────────────────────────────────
# 强制加分/扣分常量
# ─────────────────────────────────────────────────────────────────────────────
DAOFUFU_MUST_BONUS   = 0.20   # 含"倒伏/抗倒伏"时额外加分
DAOFUFU_MUST_PENALTY = 0.30   # 不含"倒伏/抗倒伏"时强扣

# 专题五：遥感/模型 + 施肥/决策 同时出现时的风险提示（触发范围扩大到"模型"和"决策"）
RISK_HINT_NDVI_FERT = (
    "【风险提示】遥感、作物模型、NDVI、植被指数、多光谱或无人机指标只能作为水稻长势、"
    "LAI、叶绿素、氮营养状态和施肥决策的辅助依据，不能单独直接给出水稻施肥量。"
    "后续生成回答时必须结合生育期、品种、群体密度、SPAD/叶色、土壤肥力、"
    "历史施肥、田间实测、模型校正和规则库/案例库审核。"
)

# 处方/施肥量风险提示
RISK_HINT_PRESCRIPTION = (
    "【注意】该问题涉及处方/施肥决策，检索结果只能作为证据，"
    "不能直接生成施肥量；后续必须进入规则库/案例库/风险边界审核流程。"
)


# ─────────────────────────────────────────────────────────────────────────────
# 核心词识别
# ─────────────────────────────────────────────────────────────────────────────

def get_active_bonus_words(query: str) -> list[str]:
    active = []
    for triggers, bonus_words in KEYWORD_BONUS_RULES:
        if any(t in query for t in triggers):
            active.extend(bonus_words)
    return list(dict.fromkeys(active))


def get_keyword_recall_words(query: str) -> list[str]:
    """返回当前 query 应触发的关键词补充召回核心词列表。"""
    words = []
    for triggers, core_words in KEYWORD_RECALL_RULES:
        if any(t in query for t in triggers):
            words.extend(core_words)
    return list(dict.fromkeys(words))


# ─────────────────────────────────────────────────────────────────────────────
# 重排逻辑
# ─────────────────────────────────────────────────────────────────────────────

def compute_rerank(hit: dict, query: str, vector_score: float) -> tuple[float, float, float, list[str], list[str]]:
    """返回 (rerank_score, bonus, penalty, hit_keywords, penalty_reasons)"""
    e = hit.get("entity", hit)
    sec_title = e.get("section_title", "") or ""
    sec_path  = e.get("section_path",  "") or ""
    keywords  = e.get("keywords",      "") or ""
    content   = e.get("content",       "") or ""
    src_title = e.get("source_title",  "") or ""
    all_text  = sec_title + sec_path + keywords + content

    # ── keyword bonus ─────────────────────────────────────────────────────────
    bonus_words = get_active_bonus_words(query)
    hit_kws: list[str] = []
    raw_bonus = 0.0

    for kw in bonus_words:
        if kw in sec_title:
            raw_bonus += BONUS_WEIGHTS["section_title"]
            if kw not in hit_kws:
                hit_kws.append(kw)
        if kw in sec_path:
            raw_bonus += BONUS_WEIGHTS["section_path"]
            if kw not in hit_kws:
                hit_kws.append(kw)
        if kw in keywords:
            raw_bonus += BONUS_WEIGHTS["keywords"]
            if kw not in hit_kws:
                hit_kws.append(kw)
        if kw in content:
            raw_bonus += BONUS_WEIGHTS["content"]
            if kw not in hit_kws:
                hit_kws.append(kw)

    bonus = min(raw_bonus, BONUS_CAP)

    # ── penalty ───────────────────────────────────────────────────────────────
    penalty = 0.0
    penalty_reasons: list[str] = []

    # ── 专题二 ────────────────────────────────────────────────────────────────
    # 1. query 含"晒田"但结果全文完全不含"晒田"
    if "晒田" in query:
        if "晒田" not in all_text:
            penalty += 0.25
            penalty_reasons.append("不含晒田(-0.25)")

    # 2. query 含"倒伏"：含"倒伏/抗倒伏"强加分，不含强扣
    if "倒伏" in query:
        if "倒伏" in all_text or "抗倒伏" in all_text:
            bonus += DAOFUFU_MUST_BONUS   # 不受 BONUS_CAP 限制
            if "倒伏" not in hit_kws and "抗倒伏" not in hit_kws:
                hit_kws.append("倒伏/抗倒伏(强制加分)")
        else:
            penalty += DAOFUFU_MUST_PENALTY
            penalty_reasons.append(f"不含倒伏(-{DAOFUFU_MUST_PENALTY:.2f})")

    # 3. query 含"追肥"或"氮肥"但结果全文不含任何施肥相关词
    if "追肥" in query or "氮肥" in query:
        fert_words = ["追肥", "氮肥", "分蘖肥", "穗肥", "施肥"]
        if not any(w in all_text for w in fert_words):
            penalty += 0.20
            penalty_reasons.append("不含施肥词(-0.20)")

    # 4. source_title 是占位符
    if src_title.strip() in ("文献标题", ""):
        penalty += 0.03
        penalty_reasons.append("无效文献标题(-0.03)")

    # 5. section_path/section_title 含"风险提醒"但 content 不含 query 核心词
    if "风险提醒" in sec_path or "风险提醒" in sec_title:
        core_words_q = re.findall(r'[一-鿿]{2,}', query)
        if not any(w in content for w in core_words_q):
            penalty += 0.05
            penalty_reasons.append("风险提醒但不含核心词(-0.05)")

    # 6. 内容只讲小麦不讲水稻（误召回）
    if "小麦" in content and "水稻" not in content and "小麦" in src_title and "水稻" not in src_title:
        penalty += 0.05
        penalty_reasons.append("小麦文献误召回(-0.05)")

    # ── 专题三：病虫草害 ──────────────────────────────────────────────────────
    # 7. 防治/管理意图 + 结果是实验方法类内容 → 降权
    mgmt_triggers = ["发生后", "怎么管理", "防治", "处理", "怎么办", "用药", "综合防治"]
    if any(t in query for t in mgmt_triggers):
        exp_method_words = ["材料与方法", "接种方法", "致病性测定", "培养", "孢子悬浮液",
                            "实验方法", "菌株培养", "病情调查"]
        if any(w in sec_title or w in sec_path for w in exp_method_words):
            penalty += 0.08
            penalty_reasons.append("实验方法类内容(-0.08)")
        # 内容主要是侵染机制/实验，不含防治/管理词
        mgmt_words = ["防治", "管理", "施药", "预警", "抗病品种", "田间管理"]
        mech_words = ["侵染机制", "致病机理", "实验接种", "材料方法", "孢子悬浮液"]
        if any(w in content for w in mech_words) and not any(w in all_text for w in mgmt_words):
            penalty += 0.08
            penalty_reasons.append("侵染机制/实验内容无防治信息(-0.08)")

    # 8. 稻田杂草场景：结果是麦田杂草 → 强扣
    weed_triggers = ["水稻田", "稻田", "水稻田杂草", "杂草", "草害", "防除", "除草"]
    if any(t in query for t in weed_triggers):
        wheat_weed_words = ["麦田杂草", "麦娘", "麦田"]
        rice_field_words = ["水稻", "稻田", "水直播田", "移栽田", "机插田"]
        if any(w in sec_title or w in sec_path for w in wheat_weed_words):
            penalty += 0.15
            penalty_reasons.append("麦田杂草误召回(-0.15)")
        if (any(w in content for w in ["小麦", "麦田", "麦娘"])
                and not any(w in content for w in rice_field_words)):
            penalty += 0.15
            penalty_reasons.append("内容为麦田无稻田信息(-0.15)")

    # ── 专题五：长势监测场景 ──────────────────────────────────────────────────
    # 9. query 是长势监测意图，但结果是农业水资源/灌溉综述/非水稻泛作物
    growth_triggers = ["遥感指数", "长势监测", "水稻长势", "水稻生长监测", "生长状况监测"]
    if any(t in query for t in growth_triggers):
        growth_words = ["水稻生长", "水稻长势", "LAI", "叶绿素", "生物量", "叶面积指数"]
        offtrack_words = ["农业水资源", "灌溉综述", "雨养", "旱地", "小麦生长", "玉米生长"]
        if (any(w in sec_title or w in sec_path for w in offtrack_words)
                and not any(w in all_text for w in growth_words)):
            penalty += 0.08
            penalty_reasons.append("非水稻长势内容(-0.08)")

    # ── 低价值章节降权（参考文献/附录/补充材料等）────────────────────────────
    lv_hit = next((w for w in LOW_VALUE_SECTION_WORDS if w in sec_title or w in sec_path), None)
    if lv_hit:
        penalty += LOW_VALUE_PENALTY
        penalty_reasons.append(f"低价值章节(-{LOW_VALUE_PENALTY:.2f}):{lv_hit}")

    # ── 轻度背景章节降权（研究背景/文献综述/学科队伍等）─────────────────────
    elif not lv_hit:
        bg_hit = next((w for w in BACKGROUND_SECTION_WORDS if w in sec_title or w in sec_path), None)
        if bg_hit:
            penalty += BACKGROUND_PENALTY
            penalty_reasons.append(f"背景章节(-{BACKGROUND_PENALTY:.2f}):{bg_hit}")

    # ── 专题四政策加分 ────────────────────────────────────────────────────────
    if any(t in query for t in TOPIC4_QUERY_TRIGGERS):
        if any(w in sec_title or w in sec_path or w in content for w in TOPIC4_CONTENT_BONUS_WORDS):
            bonus += TOPIC4_BONUS
            hit_kws.append("topic4_policy(+)")

    # ── 专题一育种加分 ────────────────────────────────────────────────────────
    if any(t in query for t in TOPIC1_QUERY_TRIGGERS):
        if any(w in sec_title or w in sec_path or w in content for w in TOPIC1_CONTENT_BONUS_WORDS):
            bonus += TOPIC1_BONUS
            hit_kws.append("topic1_breeding(+)")

    rerank_score = vector_score + bonus - penalty
    return rerank_score, bonus, penalty, hit_kws, penalty_reasons


# ─────────────────────────────────────────────────────────────────────────────
# 主检索逻辑
# ─────────────────────────────────────────────────────────────────────────────

def connect_and_load(collection_name: str) -> MilvusClient:
    print(f"连接 Milvus: {MILVUS_URI}  collection={collection_name}")
    try:
        client = MilvusClient(uri=MILVUS_URI)
    except Exception as e:
        print(f"[错误] Milvus 连接失败: {e}")
        sys.exit(1)
    try:
        if not client.has_collection(collection_name):
            print(f"[错误] Collection '{collection_name}' 不存在，请先运行 import_knowledge_to_milvus.py。")
            sys.exit(1)
    except Exception as e:
        print(f"[错误] 无法查询 collection 列表: {e}")
        sys.exit(1)
    try:
        client.load_collection(collection_name)
    except Exception as e:
        print(f"[错误] Load collection 失败: {e}")
        sys.exit(1)
    return client


def encode_query(query: str) -> tuple["SentenceTransformer", list[float]]:
    print(f"加载 embedding 模型: {EMBED_MODEL}（离线模式）")
    try:
        model = SentenceTransformer(
            EMBED_MODEL,
            local_files_only=True,   # 禁止联网，强制使用本地缓存
        )
        vec = model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0].tolist()
    except Exception as e:
        print(f"[错误] embedding 生成失败: {e}")
        print("  提示：若本地缓存不存在，请在联网环境下先运行一次以下命令下载模型：")
        print(f"  python -c \"from sentence_transformers import SentenceTransformer; SentenceTransformer('{EMBED_MODEL}')\"")
        sys.exit(1)
    return model, vec


def do_search(client: MilvusClient, query_vec: list[float], limit: int,
              search_filter: str | None, collection_name: str = COLLECTION_NAME) -> list[dict]:
    # ef 需远大于 limit，尤其在有 filter 时（filter 会大幅降低候选命中率）
    ef = max(limit * 10, 512)
    print(f"[DEBUG] Milvus search: limit={limit}  ef={ef}  filter={search_filter!r}")
    try:
        results = client.search(
            collection_name = collection_name,
            data            = [query_vec],
            limit           = limit,
            filter          = search_filter,
            output_fields   = OUTPUT_FIELDS,
            search_params   = {"metric_type": "COSINE", "params": {"ef": ef}},
        )
    except Exception as e:
        print(f"[错误] 检索失败: {e}")
        sys.exit(1)
    return results[0] if results else []


def keyword_recall_from_excel(
    query: str,
    core_words: list[str],
    topic_no: str | None,
    keyword_recall_k: int,
    model: "SentenceTransformer",
    query_vec: list[float],
    vector_ids: set[str],
) -> list[dict]:
    """从 Excel 按关键词补充召回，返回候选列表（格式与 Milvus hit 兼容）。"""
    try:
        import pandas as pd
        import numpy as np
    except ImportError:
        print("[警告] 缺少 pandas/numpy，跳过关键词补充召回。")
        return []

    try:
        df = pd.read_excel(EXCEL_PATH)
    except Exception as e:
        print(f"[警告] 读取 Excel 失败: {e}，跳过关键词补充召回。")
        return []

    # topic_no 过滤
    if topic_no:
        df = df[df["topic_no"] == topic_no]

    if df.empty:
        return []

    # 在多个字段中搜索核心词
    search_cols = ["content", "section_title", "section_path", "keywords", "embedding_text"]
    existing_cols = [c for c in search_cols if c in df.columns]

    def row_matches(row) -> bool:
        for col in existing_cols:
            val = str(row[col]) if not pd.isna(row[col]) else ""
            if any(kw in val for kw in core_words):
                return True
        return False

    mask = df.apply(row_matches, axis=1)
    matched = df[mask].head(keyword_recall_k).copy()

    if matched.empty:
        return []

    # 对 embedding_text 重新算 query 相似度
    texts = matched["embedding_text"].fillna("").tolist()
    try:
        import numpy as np
        embs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        q_vec = np.array(query_vec, dtype=np.float32)
        sims = (embs @ q_vec).tolist()
    except Exception:
        sims = [0.50] * len(texts)

    results = []
    for i, (_, row) in enumerate(matched.iterrows()):
        kid = str(row.get("knowledge_id", ""))
        entity = {
            "knowledge_id":               kid,
            "topic_no":                   str(row.get("topic_no", "")),
            "topic_name":                 str(row.get("topic_name", "")),
            "source_title":               str(row.get("source_title", "")),
            "section_path":               str(row.get("section_path", "")),
            "section_title":              str(row.get("section_title", "")),
            "content":                    str(row.get("content", "")),
            "can_be_used_for_prescription": str(row.get("can_be_used_for_prescription", "")),
            "reliability_level":          str(row.get("reliability_level", "")),
            "keywords":                   str(row.get("keywords", "")),
        }
        hit = {
            "entity":    entity,
            "distance":  float(sims[i]),
            "_kw_score": float(sims[i]),   # 明确标记为 keyword cosine score
            "_source":   "keyword",
            "_kid":      kid,
        }
        results.append(hit)

    return results


def run_search(args):
    query             = args.query.strip()
    top_k             = args.top_k
    recall_k          = max(args.recall_k, top_k)
    topic_no          = args.topic_no
    show_chars        = args.show_content_chars
    debug_raw         = args.debug_raw
    do_keyword_recall = args.keyword_recall
    keyword_recall_k  = args.keyword_recall_k
    diversify         = args.diversify
    max_per_source    = args.max_per_source
    max_per_section   = args.max_per_section
    collection_name   = args.collection

    if not query:
        print("[错误] --query 不能为空。")
        sys.exit(1)

    # ── auto_topic_route ──────────────────────────────────────────────────────
    router_risk_tags: list[str] = []
    if getattr(args, "auto_topic_route", False):
        if topic_no:
            print(f"[路由] 已指定 --topic_no={topic_no!r}，跳过 auto_topic_route。")
        else:
            try:
                from query_router import route_query
                route_result = route_query(query)
            except ImportError:
                print("[警告] 无法导入 query_router，跳过 auto_topic_route。")
                route_result = None

            if route_result:
                rec = route_result["recommended_topic_no"]
                print(f"\n[路由结果]")
                print(f"  recommended_topic_no:   {rec or '（未识别）'}")
                print(f"  recommended_topic_name: {route_result['recommended_topic_name']}")
                print(f"  confidence:             {route_result['confidence']}")
                if route_result["matched_rules"]:
                    for t, words in route_result["matched_rules"].items():
                        print(f"  matched_rules [{t}]:   {words}")
                if route_result["also_consider_topics"]:
                    print(f"  also_consider_topics:   {route_result['also_consider_topics']}")
                if route_result["risk_tags"]:
                    print(f"  risk_tags:              {route_result['risk_tags']}")
                print(f"  reason:                 {route_result['reason']}")
                print()

                if rec:
                    topic_no = rec
                    print(f"[路由] 自动设置 topic_no={topic_no!r}")
                else:
                    print("[路由] 未识别明确专题，使用全库向量检索。")

                router_risk_tags = route_result.get("risk_tags", [])

    client         = connect_and_load(collection_name)
    model, query_vec = encode_query(query)

    search_filter = f'topic_no == "{topic_no}"' if topic_no else None
    if search_filter:
        print(f"专题过滤: {search_filter}")

    if do_keyword_recall and not topic_no:
        # 未指定 topic_no 时，keyword recall 会扫描 Excel 全库（45000+ 行），
        # 在各专题未全量入库前会引入大量与当前 collection 无关的候选。
        # 强制要求指定 topic_no，或显式传 --allow_cross_topic_recall 跳过此保护。
        if not getattr(args, "allow_cross_topic_recall", False):
            print("[警告] --keyword_recall 在未指定 --topic_no 时被禁止。")
            print("       原因：各专题尚未全量入库，跨专题 keyword recall 会引入无关候选。")
            print("       请加上 --topic_no \"专题二\"（或其他已入库专题），或加 --allow_cross_topic_recall 强制跳过此保护。")
            do_keyword_recall = False

    active_bonus = get_active_bonus_words(query)
    core_words   = get_keyword_recall_words(query)
    print(f"\n查询: 「{query}」  recall_k={recall_k}  top_k={top_k}")
    if active_bonus:
        print(f"激活加分词: {active_bonus}")
    if do_keyword_recall and core_words:
        print(f"关键词补充召回核心词: {core_words}")

    # ── 风险提示（在检索结果前打印）─────────────────────────────────────────
    # 技术词：遥感/模型/NDVI/无人机等
    tech_triggers  = ["遥感", "遥感模型", "作物模型", "模型", "NDVI", "ndvi",
                      "植被指数", "遥感指数", "多光谱", "高光谱", "无人机"]
    # 施肥/决策词（扩大范围，包含"施肥"和"决策"）
    fert_triggers  = ["施肥量", "追肥量", "用多少肥", "缺氮", "施肥", "追肥",
                      "变量施肥", "处方", "决策"]
    presc_triggers = ["施肥量", "追肥量", "用多少肥", "缺氮", "变量施肥", "处方"]

    show_ndvi_hint = (
        (any(t in query for t in tech_triggers) and any(t in query for t in fert_triggers))
        or "remote_sensing_not_direct_prescription" in router_risk_tags
    )
    show_presc_hint = (
        any(t in query for t in presc_triggers)
        or "high_risk_prescription" in router_risk_tags
    )
    show_pesticide_hint = "pesticide_advice_risk" in router_risk_tags

    if show_ndvi_hint:
        print(f"\n{RISK_HINT_NDVI_FERT}")
    if show_presc_hint:
        print(f"\n{RISK_HINT_PRESCRIPTION}")
    if show_pesticide_hint:
        print("\n【注意】该问题涉及农药/药剂使用，检索结果只能作为参考证据，具体用药方案必须经过专业审核。")
    print()

    # ── 第一阶段：向量召回 recall_k 条 ───────────────────────────────────────
    hits = do_search(client, query_vec, recall_k, search_filter, collection_name)

    if not hits:
        print("检索结果为空，请检查数据是否已导入，或尝试换一个查询词。")
        return

    # 标记向量召回来源
    vector_ids: set[str] = set()
    for hit in hits:
        e = hit.get("entity", hit)
        kid = e.get("knowledge_id", "")
        hit["_source"] = "vector"
        hit["_kid"]    = kid
        vector_ids.add(kid)

    # ── 统计向量召回中含核心词的数量 ─────────────────────────────────────────
    core_in_vector = 0
    if core_words:
        for h in hits:
            e = h.get("entity", h)
            all_text = " ".join([
                e.get("content", "") or "",
                e.get("section_title", "") or "",
                e.get("section_path", "") or "",
                e.get("keywords", "") or "",
            ])
            if any(kw in all_text for kw in core_words):
                core_in_vector += 1

    print(f"[DEBUG] vector recall 实际数量: {len(hits)}  (请求 limit={recall_k})")
    if len(hits) < recall_k:
        print(f"[警告] Milvus 实际返回 {len(hits)} 条，少于请求的 {recall_k} 条。"
              f"集合数据量不足或 filter 过滤后数据不足，建议检查导入是否完整。")
    if core_words:
        print(f"[DEBUG] vector recall 中含核心词 {core_words} 数量: {core_in_vector}")

    # ── --debug_raw：额外打印原始向量召回前 20 条（打印后继续执行）────────────
    if debug_raw:
        sep_d = "─" * 72
        print(f"\n[DEBUG] 原始向量召回前 20 条（按 vector_score 降序）\n{sep_d}")
        for rank, hit in enumerate(hits[:20], 1):
            e         = hit.get("entity", hit)
            vec_score = hit.get("distance", hit.get("score", 0))
            kid       = e.get("knowledge_id", "")
            src_title = e.get("source_title", "")
            sec_path  = e.get("section_path", "")
            sec_title = e.get("section_title", "")
            content   = e.get("content", "")[:120]
            print(f"  [{rank:2d}] vec={vec_score:.4f}  {kid}")
            print(f"       文献: {src_title}")
            print(f"       路径: {sec_path}")
            print(f"       标题: {sec_title}")
            print(f"       内容: {content}")
            print(sep_d)
        print()

    # ── 关键词补充召回 ────────────────────────────────────────────────────────
    keyword_hits: list[dict] = []
    if do_keyword_recall and core_words:
        raw_keyword_hits = keyword_recall_from_excel(
            query, core_words, topic_no, keyword_recall_k,
            model, query_vec, vector_ids,
        )
        print(f"[DEBUG] keyword recall 命中数量（含与 vector 重叠）: {len(raw_keyword_hits)}")

        # 去重：已在向量结果中出现的标记为 both，不重复加入候选
        both_ids: set[str] = set()
        for h in raw_keyword_hits:
            kid = h["_kid"]
            if kid in vector_ids:
                both_ids.add(kid)
                # 将对应 vector hit 的 source 改为 both
                for vh in hits:
                    if vh.get("_kid") == kid:
                        vh["_source"] = "both"
                        break
            else:
                keyword_hits.append(h)

        print(f"[DEBUG] keyword recall 新增（不在 vector 中）: {len(keyword_hits)} 条  |  与 vector 重叠(both): {len(both_ids)} 条")
        print(f"[DEBUG] 合并去重后候选总数: {len(hits) + len(keyword_hits)}")
    elif do_keyword_recall:
        print("[DEBUG] query 未触发关键词补充召回规则，仅使用向量召回。")

    # 合并候选（both 标记已在 keyword recall 阶段处理）
    all_candidates = list(hits) + keyword_hits

    # ── 第二阶段：关键词重排（对全部候选计算，不提前截断）────────────────────
    scored: list[dict] = []
    for hit in all_candidates:
        is_kw_only = hit.get("_source") == "keyword"
        vec_score  = hit.get("distance", hit.get("score", 0))
        kw_score   = hit.get("_kw_score")   # 仅 keyword 来源有此字段
        # rerank 基准分：vector 用 vec_score，纯 keyword 用 kw_score
        base_score = vec_score
        rerank_score, bonus, penalty, hit_kws, penalties = compute_rerank(hit, query, base_score)
        scored.append({
            "hit":          hit,
            "vec_score":    None if is_kw_only else vec_score,
            "kw_score":     kw_score,
            "bonus":        bonus,
            "penalty":      penalty,
            "rerank_score": rerank_score,
            "hit_kws":      hit_kws,
            "penalties":    penalties,
            "source":       hit.get("_source", "vector"),
        })

    # 按 rerank_score 降序排序
    scored.sort(key=lambda x: x["rerank_score"], reverse=True)

    # ── 多样性过滤（--diversify）─────────────────────────────────────────────
    if diversify:
        source_counts:  dict[str, int] = {}
        section_counts: dict[str, int] = {}
        selected: list[dict] = []
        remainder: list[dict] = []

        for item in scored:
            e          = item["hit"].get("entity", item["hit"])
            src_title  = e.get("source_title", "") or ""
            sec_path   = e.get("section_path",  "") or ""
            sc = source_counts.get(src_title, 0)
            pc = section_counts.get(sec_path, 0)
            if sc < max_per_source and pc < max_per_section:
                selected.append(item)
                source_counts[src_title]  = sc + 1
                section_counts[sec_path]  = pc + 1
            else:
                remainder.append(item)

        # 不足 top_k 时从 remainder 按 rerank_score 补足
        if len(selected) < top_k:
            selected.extend(remainder[:top_k - len(selected)])

        top_results = selected[:top_k]
        print(f"[DEBUG] diversify 过滤后候选: {len(selected)}  (max_per_source={max_per_source}, max_per_section={max_per_section})")
    else:
        top_results = scored[:top_k]

    # ── 格式化输出 ────────────────────────────────────────────────────────────
    sep = "─" * 72
    print(sep)
    for rank, item in enumerate(top_results, 1):
        hit          = item["hit"]
        e            = hit.get("entity", hit)
        vec_score    = item["vec_score"]
        kw_score     = item["kw_score"]
        bonus        = item["bonus"]
        penalty      = item["penalty"]
        rerank_score = item["rerank_score"]
        hit_kws      = item["hit_kws"]
        penalties    = item["penalties"]
        source       = item["source"]

        kid          = e.get("knowledge_id", "")
        t_no         = e.get("topic_no", "")
        t_name       = e.get("topic_name", "")
        src_title    = e.get("source_title", "")
        sec_path     = e.get("section_path", "")
        sec_title    = e.get("section_title", "")
        content      = e.get("content", "")
        prescription = e.get("can_be_used_for_prescription", "")
        reliability  = e.get("reliability_level", "")
        kws          = e.get("keywords", "")

        content_preview = content[:show_chars]
        if len(content) > show_chars:
            content_preview += f"…（共 {len(content)} 字）"

        # 分数行：vector 来源显示 vec_score，keyword 来源显示 kw_score
        if source == "vector":
            score_str = f"vec={vec_score:.4f}"
        elif source == "keyword":
            score_str = f"kw={kw_score:.4f}" if kw_score is not None else "kw=N/A"
        else:  # both
            score_str = f"vec={vec_score:.4f}  kw={kw_score:.4f}" if kw_score is not None else f"vec={vec_score:.4f}"

        print(f"【第 {rank} 名】  {score_str}  bonus={bonus:.4f}  penalty={penalty:.4f}  rerank={rerank_score:.4f}  来源={source}")
        print(f"  ID:       {kid}")
        print(f"  专题:     {t_no} / {t_name}")
        print(f"  文献:     {src_title}")
        print(f"  章节路径: {sec_path}")
        print(f"  章节标题: {sec_title}")
        print(f"  处方适用: {prescription}   可信度: {reliability}")
        print(f"  关键词:   {kws}")
        if hit_kws:
            print(f"  命中加分词: {', '.join(hit_kws)}")
        if penalties:
            print(f"  扣分原因:   {', '.join(penalties)}")
        print(f"  内容摘要:")
        for line in content_preview.split("\n"):
            print(f"    {line}")
        print(sep)


# ─────────────────────────────────────────────────────────────────────────────
# 命令行入口
# ─────────────────────────────────────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(description="检索本地 Milvus 水稻知识库（二阶段重排）")
    parser.add_argument("--query",              required=True,                            help="用户问题")
    parser.add_argument("--collection",         default=COLLECTION_NAME,                  help=f"Milvus collection 名称（默认: {COLLECTION_NAME}，测试用: rice_knowledge_test）")
    parser.add_argument("--top_k",              type=int, default=DEFAULT_TOP_K,          help=f"最终返回数量（默认 {DEFAULT_TOP_K}）")
    parser.add_argument("--recall_k",           type=int, default=DEFAULT_RECALL_K,       help=f"第一阶段向量召回数量（默认 {DEFAULT_RECALL_K}）")
    parser.add_argument("--topic_no",           default=None,                             help='只检索指定专题，例如 "专题二"')
    parser.add_argument("--show_content_chars", type=int, default=DEFAULT_SHOW_CHARS,     help=f"content 显示字符数（默认 {DEFAULT_SHOW_CHARS}）")
    parser.add_argument("--debug_raw",          action="store_true",                      help="输出原始向量召回结果（不做 rerank），用于诊断")
    parser.add_argument("--keyword_recall",     action="store_true",                      help="开启关键词补充召回（从 Excel 按核心词补充候选）")
    parser.add_argument("--keyword_recall_k",   type=int, default=DEFAULT_KEYWORD_RECALL_K, help=f"关键词补充召回最大条数（默认 {DEFAULT_KEYWORD_RECALL_K}）")
    parser.add_argument("--diversify",          action="store_true",                      help="开启多样性过滤，避免同一文献/章节霸榜")
    parser.add_argument("--max_per_source",     type=int, default=3,                      help="多样性过滤：同一 source_title 最多保留条数（默认 3）")
    parser.add_argument("--max_per_section",    type=int, default=2,                      help="多样性过滤：同一 section_path 最多保留条数（默认 2）")
    parser.add_argument("--allow_cross_topic_recall", action="store_true",
                        help="允许在未指定 --topic_no 时使用 --keyword_recall（各专题全量入库后再开启）")
    parser.add_argument("--auto_topic_route",    action="store_true",
                        help="自动调用 query_router 判断专题，在未指定 --topic_no 时生效")
    return parser.parse_args()


def retrieve_evidence(
    query: str,
    collection: str = "rice_knowledge",
    top_k: int = 5,
    recall_k: int = 100,
    topic_no: str | None = None,
    auto_topic_route: bool = True,
    keyword_recall: bool = True,
    keyword_recall_k: int = 50,
    diversify: bool = True,
    show_content_chars: int = 800,
) -> dict:
    """结构化检索接口，供 rag_answer.py 等外部模块 import 使用。

    返回结构：
    {
      "query": str,
      "route": dict | None,
      "risk_tags": list[str],
      "risk_hints": list[str],
      "evidence": list[dict],
    }
    """
    import types

    query = query.strip()
    if not query:
        return {"query": query, "route": None, "risk_tags": [], "risk_hints": [], "evidence": []}

    # ── 路由 ──────────────────────────────────────────────────────────────────
    route_result: dict | None = None
    router_risk_tags: list[str] = []
    effective_topic_no = topic_no

    if auto_topic_route and not topic_no:
        try:
            from query_router import route_query
            route_result = route_query(query)
            router_risk_tags = route_result.get("risk_tags", [])
            rec = route_result.get("recommended_topic_no")
            if rec:
                effective_topic_no = rec
        except ImportError:
            pass

    # ── 风险提示文本 ──────────────────────────────────────────────────────────
    tech_triggers  = ["遥感", "遥感模型", "作物模型", "模型", "NDVI", "ndvi",
                      "植被指数", "遥感指数", "多光谱", "高光谱", "无人机"]
    fert_triggers  = ["施肥量", "追肥量", "用多少肥", "缺氮", "施肥", "追肥",
                      "变量施肥", "处方", "决策"]
    presc_triggers = ["施肥量", "追肥量", "用多少肥", "缺氮", "变量施肥", "处方"]

    show_ndvi_hint = (
        (any(t in query for t in tech_triggers) and any(t in query for t in fert_triggers))
        or "remote_sensing_not_direct_prescription" in router_risk_tags
    )
    show_presc_hint = (
        any(t in query for t in presc_triggers)
        or "high_risk_prescription" in router_risk_tags
    )
    show_pesticide_hint = "pesticide_advice_risk" in router_risk_tags

    risk_hints: list[str] = []
    if show_ndvi_hint:
        risk_hints.append(RISK_HINT_NDVI_FERT)
    if show_presc_hint:
        risk_hints.append(RISK_HINT_PRESCRIPTION)
    if show_pesticide_hint:
        risk_hints.append("【注意】该问题涉及农药/药剂使用，检索结果只能作为参考证据，具体用药方案必须经过专业审核。")

    # ── 构造 args namespace 复用 run_search 内部逻辑 ──────────────────────────
    # 直接复用核心检索逻辑（不打印，只收集结果）
    client = connect_and_load(collection)
    model, query_vec = encode_query(query)

    effective_recall_k = max(recall_k, top_k)
    search_filter = f'topic_no == "{effective_topic_no}"' if effective_topic_no else None

    # keyword recall 保护：未指定 topic_no 时禁止跨专题
    do_keyword_recall = keyword_recall
    if do_keyword_recall and not effective_topic_no:
        do_keyword_recall = False

    core_words = get_keyword_recall_words(query)

    # 向量召回
    hits = do_search(client, query_vec, effective_recall_k, search_filter, collection)

    vector_ids: set[str] = set()
    for hit in hits:
        e = hit.get("entity", hit)
        kid = e.get("knowledge_id", "")
        hit["_source"] = "vector"
        hit["_kid"] = kid
        vector_ids.add(kid)

    # 关键词补充召回
    keyword_hits: list[dict] = []
    if do_keyword_recall and core_words:
        raw_kw = keyword_recall_from_excel(
            query, core_words, effective_topic_no, keyword_recall_k,
            model, query_vec, vector_ids,
        )
        for h in raw_kw:
            kid = h["_kid"]
            if kid in vector_ids:
                for vh in hits:
                    if vh.get("_kid") == kid:
                        vh["_source"] = "both"
                        break
            else:
                keyword_hits.append(h)

    all_candidates = list(hits) + keyword_hits

    # 重排
    scored: list[dict] = []
    for hit in all_candidates:
        is_kw_only = hit.get("_source") == "keyword"
        vec_score = hit.get("distance", hit.get("score", 0))
        kw_score = hit.get("_kw_score")
        base_score = vec_score
        rerank_score, bonus, penalty, hit_kws, penalties = compute_rerank(hit, query, base_score)
        scored.append({
            "hit": hit,
            "vec_score": None if is_kw_only else vec_score,
            "kw_score": kw_score,
            "bonus": bonus,
            "penalty": penalty,
            "rerank_score": rerank_score,
            "hit_kws": hit_kws,
            "penalties": penalties,
            "source": hit.get("_source", "vector"),
        })

    scored.sort(key=lambda x: x["rerank_score"], reverse=True)

    # 多样性过滤
    if diversify:
        source_counts: dict[str, int] = {}
        section_counts: dict[str, int] = {}
        selected: list[dict] = []
        remainder: list[dict] = []
        for item in scored:
            e = item["hit"].get("entity", item["hit"])
            src_title = e.get("source_title", "") or ""
            sec_path = e.get("section_path", "") or ""
            sc = source_counts.get(src_title, 0)
            pc = section_counts.get(sec_path, 0)
            if sc < 3 and pc < 2:
                selected.append(item)
                source_counts[src_title] = sc + 1
                section_counts[sec_path] = pc + 1
            else:
                remainder.append(item)
        if len(selected) < top_k:
            selected.extend(remainder[:top_k - len(selected)])
        top_results = selected[:top_k]
    else:
        top_results = scored[:top_k]

    # 构造结构化证据列表
    evidence: list[dict] = []
    for rank, item in enumerate(top_results, 1):
        hit = item["hit"]
        e = hit.get("entity", hit)
        content_full = e.get("content", "") or ""
        evidence.append({
            "rank": rank,
            "knowledge_id": e.get("knowledge_id", ""),
            "topic_no": e.get("topic_no", ""),
            "topic_name": e.get("topic_name", ""),
            "source_title": e.get("source_title", ""),
            "section_path": e.get("section_path", ""),
            "section_title": e.get("section_title", ""),
            "content": content_full[:show_content_chars],
            "rerank_score": round(item["rerank_score"], 4),
            "candidate_source": item["source"],
            "can_be_used_for_prescription": e.get("can_be_used_for_prescription", ""),
            "reliability_level": e.get("reliability_level", ""),
        })

    return {
        "query": query,
        "route": route_result,
        "risk_tags": router_risk_tags,
        "risk_hints": risk_hints,
        "evidence": evidence,
    }


if __name__ == "__main__":
    args = parse_args()
    run_search(args)
