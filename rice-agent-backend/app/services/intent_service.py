"""
Intent service — rule-based multi-intent detection for rice knowledge Q&A.

No ML model required.  Uses keyword matching to classify a query into one or
more intent categories.  Multiple intents are returned in priority order.

Intent categories and their Milvus topic affinities:
  fertilization    → 专题二 ↑↑
  cultivation      → 专题二 ↑
  pest_disease     → 专题三 ↑↑
  policy           → 专题四 ↑↑
  breeding         → 专题一 ↑↑
  smart_agriculture→ 专题五 ↑↑
  remote_sensing   → 专题五 ↑  (+ 专题二 if fertilization also present)
  variety          → 专题一 ↑  (constrained by VAR-001)
  general          → no boost
"""

from __future__ import annotations

_INTENT_KEYWORDS: dict[str, frozenset[str]] = {
    "fertilization": frozenset([
        "追肥", "施肥", "分蘖肥", "穗肥", "基肥", "氮肥", "尿素",
        "追肥方案", "施肥方案", "施肥建议", "追肥建议", "肥料管理",
        "氮肥运筹", "施肥量", "追肥量", "用肥", "施多少肥",
        "施氮", "氮素管理", "钾肥", "磷肥", "复合肥",
    ]),
    "cultivation": frozenset([
        "水分管理", "灌溉", "晒田", "烤田", "机插秧", "直播",
        "栽培方案", "栽培技术", "生育期", "分蘖期", "拔节期",
        "抽穗期", "灌浆期", "成熟期", "返青期", "移栽",
        "移栽期", "适宜播期", "播期", "播种期", "播种日期",
        "密度", "行距", "株距", "播种量", "播量", "用种量", "秧苗", "育秧",
        "栽培管理", "田间管理", "水稻种植", "种植技术",
        "栽培要点", "适宜区域", "茎蘖数", "苗情", "叶色", "叶龄", "有效穗",
    ]),
    "pest_disease": frozenset([
        "农药", "杀菌剂", "杀虫剂", "除草剂", "三环唑", "稻瘟灵",
        "吡虫啉", "噻虫嗪", "氯虫苯甲酰胺", "井冈霉素", "春雷霉素",
        "丙环唑", "苯醚甲环唑", "毒死蜱", "阿维菌素", "甲维盐",
        "用药", "施药", "喷药", "药剂", "混配",
        "安全间隔期", "防治用药", "病虫害用药",
        "稻瘟病", "纹枯病", "白叶枯", "二化螟", "稻飞虱",
        "病虫害", "防治", "虫害", "病害", "草害",
    ]),
    "policy": frozenset([
        "政策", "补贴", "粮食安全", "农业政策", "法规",
        "高标准农田", "种粮补贴", "农业补贴", "粮食收购",
        "最低收购价", "农业保险", "农村政策",
    ]),
    "breeding": frozenset([
        "遗传", "育种", "基因", "杂交", "亲本", "后代", "选育",
        "基因组", "分子标记", "qtl", "snp", "转基因", "基因编辑",
        "杂交水稻", "不育系", "恢复系", "保持系",
    ]),
    "smart_agriculture": frozenset([
        "智慧农业", "精准农业", "数字农业", "物联网", "传感器",
        "无人机", "机器学习", "人工智能", "大数据", "模型预测",
        "决策支持", "农业信息化",
    ]),
    "remote_sensing": frozenset([
        "ndvi", "遥感", "遥感影像", "遥感指数", "遥感监测",
        "归一化植被", "植被指数", "冠层反射", "卫星图像", "卫星影像",
        "无人机图像", "无人机影像", "长势图", "缺氮图", "处方图",
        "氮素诊断", "叶绿素指数",
    ]),
    "variety": frozenset([
        "推荐品种", "适合种什么", "种什么品种", "哪个品种好",
        "品种推荐", "品种选择", "选什么品种", "适宜品种",
        "主推品种", "当地品种", "适合的品种", "好品种",
        "哪种水稻", "种哪个", "品种适应性", "品种审定", "审定公告",
        "南粳", "武运粳", "宁粳", "扬稻", "镇稻",
        "南梗", "淮粳", "淮梗", "苏粳", "苏梗", "南粳9108", "南粳5055",
        "高产品种", "适合种植", "推荐一个品种", "推荐品种",
    ]),
}

# Priority order for intent resolution (higher priority first)
_PRIORITY = [
    "fertilization",
    "pest_disease",
    "cultivation",
    "remote_sensing",
    "variety",
    "breeding",
    "smart_agriculture",
    "policy",
]


def detect_intents(query: str) -> list[str]:
    """
    Detect one or more intents from a free-text query.

    Returns a list of intent strings in priority order.
    Falls back to ["general"] if nothing matches.
    """
    q = query.lower()
    matched: list[str] = []

    for intent in _PRIORITY:
        keywords = _INTENT_KEYWORDS[intent]
        if any(kw in q for kw in keywords):
            matched.append(intent)

    return matched if matched else ["general"]
