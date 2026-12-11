# query_router.py — 轻量规则版问题分类与专题路由
#
# 用法：
#   .venv/Scripts/python.exe query_router.py --query "NDVI 能不能直接判断水稻缺氮"
#   .venv/Scripts/python.exe query_router.py --query "水稻为什么要晒田"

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

# ---------------------------------------------------------------------------
# 专题定义
# ---------------------------------------------------------------------------

TOPICS = {
    "专题一": "水稻基础科学与遗传育种",
    "专题二": "水稻全流程生产技术",
    "专题三": "水稻病虫草害与逆境管理",
    "专题四": "水稻产业经济与政策法规",
    "专题五": "水稻数据、模型与智慧农业",
}

# ---------------------------------------------------------------------------
# 路由关键词表
# ---------------------------------------------------------------------------

TOPIC_KEYWORDS = {
    "专题一": [
        "基因", "遗传", "育种", "品种", "杂交", "基因组", "染色体",
        "QTL", "分子标记", "遗传多样性", "亲本", "杂交育种", "分子育种",
        "转基因", "基因编辑", "CRISPR", "抗性基因", "产量基因", "品质基因",
        "遗传图谱", "关联分析", "基因克隆", "功能基因组", "转录组",
        "光合作用", "激素", "开花", "灌浆", "胚乳", "花粉", "授粉",
        "种子萌发", "水稻起源", "进化", "性状", "表型", "基因型",
    ],
    "专题二": [
        "晒田", "水层", "灌溉", "分蘖", "追肥", "施肥", "氮肥", "倒伏",
        "移栽", "直播", "栽培", "田间管理", "水肥管理", "水分管理",
        "穗肥", "分蘖肥", "基肥", "播种", "育秧",
    ],
    "专题三": [
        "稻瘟病", "纹枯病", "稻曲病", "白叶枯病", "条纹叶枯病",
        "病虫害", "虫害", "杂草", "草害", "防治", "用药", "药剂",
        "农药", "抗性", "逆境", "高温热害", "低温冷害", "药害",
        "除草剂", "稻飞虱", "螟虫",
    ],
    "专题五": [
        "NDVI", "ndvi", "遥感", "无人机", "多光谱", "高光谱",
        "植被指数", "LAI", "叶面积指数", "SPAD", "模型", "作物模型",
        "机器学习", "深度学习", "长势监测", "氮营养", "营养诊断",
        "变量施肥", "精准施肥", "决策支持", "遥感模型",
    ],
    "专题四": [
        "粮食安全", "水稻产业", "稻米市场", "价格", "补贴", "政策", "法规",
        "标准", "认证", "有机水稻", "绿色食品", "无公害", "产业链",
        "加工", "储存", "流通", "贸易", "出口", "进口",
        "农业保险", "农业补贴", "种粮补贴", "最低收购价", "农业政策",
        "粮食政策", "土地政策", "农业经济", "稻米经济", "产业发展",
        "农业合作社", "家庭农场", "规模经营", "农业现代化", "农业机械化",
        "社会化服务", "农村政策",
    ],
}

STRONG_KEYWORDS = {
    "专题一": {"基因", "遗传", "育种", "杂交", "基因组", "QTL", "分子标记",
               "基因编辑", "CRISPR", "转基因", "遗传图谱"},
    "专题二": {"晒田", "倒伏", "水层", "分蘖", "移栽", "直播"},
    "专题三": {"稻瘟病", "纹枯病", "稻曲病", "杂草", "除草剂", "病虫害", "用药"},
    "专题四": {"粮食安全", "补贴", "最低收购价", "农业政策", "粮食政策",
               "产业链", "稻米市场", "农业保险"},
    "专题五": {"NDVI", "ndvi", "遥感", "无人机", "多光谱", "高光谱",
               "作物模型", "机器学习", "变量施肥", "SPAD", "spad"},
}

# ---------------------------------------------------------------------------
# 冲突优先规则（按顺序检查，第一个命中的生效）
# ---------------------------------------------------------------------------

CONFLICT_RULES = [
    {
        "name": "遥感/模型+施肥 → 专题五",
        "require_any_a": {"NDVI", "ndvi", "遥感", "无人机", "多光谱", "高光谱", "模型", "作物模型", "遥感模型", "SPAD", "spad"},
        "require_any_b": {"追肥", "施肥", "变量施肥", "施肥量", "追肥量", "处方"},
        "winner": "专题五",
    },
    {
        "name": "病虫草害+施肥/田间管理 → 专题三",
        "require_any_a": {"病虫害", "虫害", "杂草", "草害", "用药", "防治", "稻瘟病", "纹枯病", "稻曲病"},
        "require_any_b": {"施肥", "追肥", "田间管理", "氮肥"},
        "winner": "专题三",
    },
    {
        "name": "品种+栽培/田间管理 → 专题二",
        "require_any_a": {"品种"},
        "require_any_b": {"栽培", "田间管理", "施肥", "灌溉", "移栽", "播种", "育秧", "晒田"},
        "winner": "专题二",
    },
]

# ---------------------------------------------------------------------------
# 风险标签
# ---------------------------------------------------------------------------

RISK_PRESCRIPTION_WORDS = {
    "施肥量", "追肥量", "用多少肥", "变量施肥", "处方", "缺氮",
    "药剂量", "用药量", "农药", "防治方案",
    "施肥决策", "精准施肥", "追肥决策", "施肥处方",
}

RISK_REMOTE_SENSING_TECH = {
    "NDVI", "ndvi", "遥感", "无人机", "多光谱", "高光谱",
    "模型", "作物模型", "遥感模型", "SPAD", "spad",
}

RISK_REMOTE_SENSING_FERT = {
    "缺氮", "施肥量", "追肥量", "施肥", "追肥", "氮肥",
    "变量施肥", "精准施肥", "施肥决策", "处方", "氮营养",
}

RISK_PESTICIDE_WORDS = {
    "用药", "药剂", "农药", "药剂量", "防治方案",
    "杂草", "草害", "除草", "防除", "除草剂", "药害", "抗性杂草",
}


# ---------------------------------------------------------------------------
# 核心路由函数
# ---------------------------------------------------------------------------

def route(query: str) -> dict:
    q = query

    # 1. 计算各专题得分
    scores = {}
    matched = {}
    for topic, keywords in TOPIC_KEYWORDS.items():
        hits = []
        score = 0
        for kw in keywords:
            if kw in q:
                hits.append(kw)
                score += 3 if kw in STRONG_KEYWORDS[topic] else 1
        scores[topic] = score
        matched[topic] = hits

    # 2. 检查冲突规则
    conflict_winner = None
    conflict_rule_name = None
    for rule in CONFLICT_RULES:
        hit_a = any(w in q for w in rule["require_any_a"])
        hit_b = any(w in q for w in rule["require_any_b"])
        if hit_a and hit_b:
            conflict_winner = rule["winner"]
            conflict_rule_name = rule["name"]
            break

    # 3. 确定推荐专题
    sorted_topics = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    top_topic, top_score = sorted_topics[0]
    second_score = sorted_topics[1][1] if len(sorted_topics) > 1 else 0

    if conflict_winner:
        recommended = conflict_winner
        reason_parts = [f"冲突规则命中：{conflict_rule_name}"]
    elif top_score == 0:
        recommended = None
        reason_parts = ["未命中任何路由规则，建议走全库向量检索或人工指定 topic_no"]
    else:
        recommended = top_topic
        reason_parts = [f"命中 {TOPICS[top_topic]} 关键词：{matched[top_topic]}"]

    # 4. confidence
    if top_score == 0:
        confidence = "low"
    elif conflict_winner:
        confidence = "high"
    elif top_score >= 3 and (top_score - second_score) >= 2:
        confidence = "high"
    elif top_score >= 2:
        confidence = "medium"
    else:
        confidence = "low"

    # 5. also_consider（其他得分 > 0 且不是推荐专题）
    also_consider = [
        t for t, s in sorted_topics[1:]
        if s > 0 and t != recommended
    ]

    # 6. risk_tags
    risk_tags = []
    if any(w in q for w in RISK_PRESCRIPTION_WORDS):
        risk_tags.append("high_risk_prescription")
    if (any(w in q for w in RISK_REMOTE_SENSING_TECH) and
            any(w in q for w in RISK_REMOTE_SENSING_FERT)):
        risk_tags.append("remote_sensing_not_direct_prescription")
    if any(w in q for w in RISK_PESTICIDE_WORDS):
        risk_tags.append("pesticide_advice_risk")

    # 7. reason 补充
    if recommended and conflict_winner is None:
        if also_consider:
            reason_parts.append(f"也命中 {', '.join(also_consider)}，但分差明显")
    if risk_tags:
        reason_parts.append(f"风险标签：{', '.join(risk_tags)}，后续回答必须触发风险边界")

    return {
        "query": query,
        "recommended_topic_no": recommended,
        "recommended_topic_name": TOPICS.get(recommended, "未识别明确专题") if recommended else "未识别明确专题",
        "confidence": confidence,
        "scores": {t: s for t, s in scores.items()},
        "matched_rules": {t: v for t, v in matched.items() if v},
        "also_consider_topics": also_consider,
        "risk_tags": risk_tags,
        "reason": "；".join(reason_parts),
    }


# ---------------------------------------------------------------------------
# 输出格式
# ---------------------------------------------------------------------------

def print_result(r: dict) -> None:
    sep = "─" * 60
    print(sep)
    print(f"query:                  {r['query']}")
    print(f"recommended_topic_no:   {r['recommended_topic_no'] or '（未识别）'}")
    print(f"recommended_topic_name: {r['recommended_topic_name']}")
    print(f"confidence:             {r['confidence']}")
    print(f"scores:                 {r['scores']}")
    if r["matched_rules"]:
        print("matched_rules:")
        for t, words in r["matched_rules"].items():
            print(f"  {t}: {words}")
    else:
        print("matched_rules:          （无）")
    if r["also_consider_topics"]:
        print(f"also_consider_topics:   {r['also_consider_topics']}")
    if r["risk_tags"]:
        print("risk_tags:")
        for tag in r["risk_tags"]:
            print(f"  - {tag}")
    else:
        print("risk_tags:              （无）")
    print(f"reason:                 {r['reason']}")
    print(sep)


# route_query 是供外部 import 使用的公开接口（与 route() 等价）
route_query = route


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="水稻知识库问题分类与专题路由")
    parser.add_argument("--query", required=True, help="用户查询问题")
    args = parser.parse_args()
    result = route(args.query)
    print_result(result)


if __name__ == "__main__":
    main()
