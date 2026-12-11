# rag_answer.py — 最小可用 RAG 问答脚本
#
# 用法示例：
#   .venv/Scripts/python.exe rag_answer.py --query "水稻稻瘟病发生后怎么管理"
#   .venv/Scripts/python.exe rag_answer.py --query "NDVI 能不能直接判断水稻缺氮" --dry_run --show_evidence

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

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv 未安装时跳过，仍可从系统环境变量读取

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

# ─────────────────────────────────────────────────────────────────────────────
# 常量
# ─────────────────────────────────────────────────────────────────────────────

TOPICS_DISPLAY = {
    "专题一": "水稻基础科学与遗传育种",
    "专题二": "水稻全流程生产技术",
    "专题三": "水稻病虫草害与逆境管理",
    "专题四": "水稻产业经济与政策法规",
    "专题五": "水稻数据、模型与智慧农业",
}

SYSTEM_PROMPT = """你是一个专业的水稻栽培与病虫害管理知识问答助手。
你只能基于给定的检索证据回答问题，不得编造证据中没有的信息。
回答必须带引用来源，格式为 [来源N：文献标题 > 章节路径]。
如果证据不足，必须明确说明证据不足，不得猜测。
回答要结构清晰，不要过长。"""

SYSTEM_PROMPT_GPT_ONLY = """你是一个专业的水稻栽培与病虫害管理知识问答助手。
请基于你的专业知识回答问题。如果不确定，请明确说明，不要编造信息。
回答要结构清晰，不要过长。"""

ANSWER_CONSTRAINT_BASE = """
【回答约束】
1. 只基于上方给定的检索证据回答，不得编造。
2. 回答中必须带引用来源，格式：[来源N：文献标题 > 章节路径]。
3. 如果证据不足，明确说"当前证据不足，无法给出可靠回答"。
4. 回答结构清晰，不要过长。
"""

CONSTRAINT_HIGH_RISK_PRESCRIPTION = """
【高风险约束 - 处方/施肥量】
- 不得直接给出施肥量、追肥量、药剂量或处方。
- 只能说明原则、风险和需要补充的信息。
- 必须提示：后续需进入专题六规则库/案例库/风险边界审核流程，不能直接采用。
"""

CONSTRAINT_REMOTE_SENSING = """
【高风险约束 - 遥感/模型】
- 不得说 NDVI、遥感、多光谱、无人机、模型可以单独直接判断缺氮或直接给出施肥量。
- 必须说明它们只能作为辅助诊断依据。
- 必须提示：需结合生育期、品种、群体密度、SPAD/叶色、土壤肥力、历史施肥、田间实测和模型校正。
"""

CONSTRAINT_PESTICIDE = """
【高风险约束 - 农药/药剂】
- 不得直接给出具体用药量或药剂处方。
- 只能说明综合防治原则、轮换用药、预警监测。
- 必须提示：具体用药方案需参考当地植保部门建议。
"""


# ─────────────────────────────────────────────────────────────────────────────
# Prompt 构建
# ─────────────────────────────────────────────────────────────────────────────

def build_evidence_block(ev: dict) -> str:
    lines = [
        f"[证据{ev['rank']}]",
        f"knowledge_id: {ev['knowledge_id']}",
        f"topic: {ev['topic_no']} / {ev['topic_name']}",
        f"source_title: {ev['source_title']}",
        f"section_path: {ev['section_path']}",
        f"section_title: {ev['section_title']}",
        f"rerank_score: {ev['rerank_score']}",
        f"content:\n{ev['content']}",
    ]
    return "\n".join(lines)


def build_prompt(query: str, result: dict, evidence_threshold: float) -> str:
    route = result.get("route") or {}
    risk_tags = result.get("risk_tags", [])
    risk_hints = result.get("risk_hints", [])
    evidence = result.get("evidence", [])

    parts: list[str] = []

    # 用户问题
    parts.append(f"【用户问题】\n{query}\n")

    # 路由信息
    rec_no = route.get("recommended_topic_no", "未识别")
    rec_name = route.get("recommended_topic_name", "")
    confidence = route.get("confidence", "")
    also = route.get("also_consider_topics", [])
    parts.append(
        f"【路由结果】\n"
        f"推荐专题：{rec_no}（{rec_name}），confidence={confidence}\n"
        + (f"also_consider：{also}\n" if also else "")
    )

    # 风险标签
    if risk_tags:
        parts.append(f"【风险标签】\n{', '.join(risk_tags)}\n")

    # 风险提示
    if risk_hints:
        parts.append("【风险提示（检索层）】\n" + "\n".join(risk_hints) + "\n")

    # 证据
    if not evidence:
        parts.append("【检索证据】\n（无证据）\n")
    else:
        ev_blocks = [build_evidence_block(ev) for ev in evidence]
        parts.append("【检索证据】\n" + "\n\n".join(ev_blocks) + "\n")

    # 回答约束
    constraints = ANSWER_CONSTRAINT_BASE
    if "high_risk_prescription" in risk_tags:
        constraints += CONSTRAINT_HIGH_RISK_PRESCRIPTION
    if "remote_sensing_not_direct_prescription" in risk_tags:
        constraints += CONSTRAINT_REMOTE_SENSING
    if "pesticide_advice_risk" in risk_tags:
        constraints += CONSTRAINT_PESTICIDE

    parts.append(constraints)

    return "\n".join(parts)


def build_prompt_gpt_only(query: str) -> str:
    return (
        f"【用户问题】\n{query}\n\n"
        "【回答要求】\n"
        "1. 基于专业知识回答，不确定时明确说明，不要编造。\n"
        "2. 回答结构清晰，不要过长。\n"
    )


def build_prompt_plain_rag(query: str, result: dict) -> str:
    route = result.get("route") or {}
    evidence = result.get("evidence", [])

    parts: list[str] = []
    parts.append(f"【用户问题】\n{query}\n")

    rec_no = route.get("recommended_topic_no", "未识别")
    rec_name = route.get("recommended_topic_name", "")
    confidence = route.get("confidence", "")
    also = route.get("also_consider_topics", [])
    parts.append(
        f"【路由结果】\n"
        f"推荐专题：{rec_no}（{rec_name}），confidence={confidence}\n"
        + (f"also_consider：{also}\n" if also else "")
    )

    if not evidence:
        parts.append("【检索证据】\n（无证据）\n")
    else:
        ev_blocks = [build_evidence_block(ev) for ev in evidence]
        parts.append("【检索证据】\n" + "\n\n".join(ev_blocks) + "\n")

    parts.append(ANSWER_CONSTRAINT_BASE)
    return "\n".join(parts)


# ─────────────────────────────────────────────────────────────────────────────
# LLM 调用
# ─────────────────────────────────────────────────────────────────────────────

def call_llm(prompt: str, model: str, temperature: float,
             llm_timeout: int = 120, max_tokens: int = 800,
             system_prompt: str | None = None) -> str:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        print("未检测到 OPENAI_API_KEY。请在 .env 中配置，或使用 --dry_run 查看 prompt。")
        sys.exit(0)

    try:
        from openai import OpenAI
    except ImportError:
        print("[错误] 缺少 openai 包，请运行：pip install openai")
        sys.exit(1)

    base_url = os.environ.get("OPENAI_BASE_URL", "").strip() or None
    client_kwargs: dict = {
        "api_key": api_key,
        "timeout": llm_timeout,
        "max_retries": 2,
    }
    if base_url:
        client_kwargs["base_url"] = base_url

    client = OpenAI(**client_kwargs)

    try:
        resp = client.chat.completions.create(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system_prompt or SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        )
        return resp.choices[0].message.content or ""
    except Exception as e:
        err_str = str(e).lower()
        if "timeout" in err_str or "timed out" in err_str:
            http_proxy  = os.environ.get("HTTP_PROXY")  or os.environ.get("http_proxy")
            https_proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
            all_proxy   = os.environ.get("ALL_PROXY")   or os.environ.get("all_proxy")
            has_proxy   = any([http_proxy, https_proxy, all_proxy])

            print("[错误] LLM 调用超时。")
            print(f"  OPENAI_BASE_URL : {base_url or '（SDK 默认 api.openai.com）'}")
            print(f"  OPENAI_MODEL    : {model}")
            print(f"  llm_timeout     : {llm_timeout}s")
            print(f"  HTTP_PROXY      : {'已设置' if http_proxy  else '未设置'}")
            print(f"  HTTPS_PROXY     : {'已设置' if https_proxy else '未设置'}")
            print(f"  ALL_PROXY       : {'已设置' if all_proxy   else '未设置'}")
            if has_proxy:
                print("  当前 Python/OpenAI SDK 正在使用代理，请确认代理端口可用。")
            else:
                print("  当前未检测到代理变量，如本机无法直连 api.openai.com，请配置 HTTP_PROXY/HTTPS_PROXY。")
        else:
            print(f"[错误] LLM 调用失败: {e}")
        sys.exit(1)


# ─────────────────────────────────────────────────────────────────────────────
# 输出格式化
# ─────────────────────────────────────────────────────────────────────────────

def print_route_section(result: dict) -> None:
    route = result.get("route") or {}
    risk_tags = result.get("risk_tags", [])
    rec_no = route.get("recommended_topic_no", "未识别")
    rec_name = route.get("recommended_topic_name", "")
    confidence = route.get("confidence", "")
    also = route.get("also_consider_topics", [])

    print("\n[路由]")
    print(f"推荐专题：{rec_no}（{rec_name}），confidence={confidence}")
    if also:
        print(f"also_consider：{also}")
    if risk_tags:
        print(f"risk_tags: {', '.join(risk_tags)}")


def print_retrieval_section(result: dict, evidence_threshold: float) -> None:
    evidence = result.get("evidence", [])
    print("\n[检索]")
    print(f"召回证据：{len(evidence)} 条")
    if evidence:
        print(f"Top1 rerank_score: {evidence[0]['rerank_score']}")


def print_answer_section(answer: str) -> None:
    print("\n[回答]")
    print(answer)


def print_citations(evidence: list[dict]) -> None:
    if not evidence:
        return
    print("\n[引用来源]")
    for ev in evidence:
        src = ev.get("source_title", "")
        path = ev.get("section_path", "")
        print(f"[{ev['rank']}] {src} > {path}")


def print_risk_hints(risk_hints: list[str]) -> None:
    if not risk_hints:
        return
    print("\n[风险提示]")
    for hint in risk_hints:
        print(hint)


def print_evidence_detail(evidence: list[dict]) -> None:
    if not evidence:
        return
    print("\n[证据详情]")
    for ev in evidence:
        content_preview = ev["content"][:200]
        if len(ev["content"]) > 200:
            content_preview += f"…（共 {len(ev['content'])} 字）"
        print(
            f"{ev['rank']}. {ev['knowledge_id']} / {ev['topic_no']} / "
            f"{ev['source_title']} / {ev['section_path']} / "
            f"rerank={ev['rerank_score']}\n   {content_preview}"
        )


# ─────────────────────────────────────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="水稻知识库 RAG 问答")
    parser.add_argument("--query",              required=True,                    help="用户问题")
    parser.add_argument("--collection",         default="rice_knowledge",         help="Milvus collection（默认 rice_knowledge）")
    parser.add_argument("--top_k",              type=int,   default=5,            help="最终返回证据数（默认 5）")
    parser.add_argument("--recall_k",           type=int,   default=100,          help="向量召回数（默认 100）")
    parser.add_argument("--keyword_recall",     action="store_true", default=True, help="开启关键词补充召回（默认开启）")
    parser.add_argument("--no_keyword_recall",  action="store_true",              help="关闭关键词补充召回")
    parser.add_argument("--diversify",          action="store_true", default=True, help="开启多样性过滤（默认开启）")
    parser.add_argument("--no_diversify",       action="store_true",              help="关闭多样性过滤")
    parser.add_argument("--model",              default=None,                     help="LLM 模型名（优先级：--model > OPENAI_MODEL 环境变量 > gpt-4.1-mini）")
    parser.add_argument("--temperature",        type=float, default=0.2,          help="LLM temperature（默认 0.2）")
    parser.add_argument("--evidence_threshold", type=float, default=0.45,         help="证据相关性阈值（默认 0.45）")
    parser.add_argument("--llm_timeout",        type=int,   default=120,           help="LLM 调用超时秒数（默认 120）")
    parser.add_argument("--max_tokens",         type=int,   default=800,           help="LLM 最大输出 token 数（默认 800）")
    parser.add_argument("--dry_run",            action="store_true",              help="只打印 prompt，不调用 LLM")
    parser.add_argument("--show_evidence",      action="store_true",              help="输出检索证据详情")
    parser.add_argument("--mode",               default="risk_rag",
                        choices=["gpt_only", "plain_rag", "risk_rag"],            help="问答模式（默认 risk_rag）")
    args = parser.parse_args()

    keyword_recall = args.keyword_recall and not args.no_keyword_recall
    diversify = args.diversify and not args.no_diversify
    model = args.model or os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")

    # gpt_only: skip retrieval entirely
    if args.mode == "gpt_only":
        prompt = build_prompt_gpt_only(args.query)
        if args.dry_run:
            print("\n[DRY RUN - Prompt]\n" + "─" * 60)
            print(prompt)
            print("─" * 60)
            return
        answer = call_llm(prompt, model, args.temperature, args.llm_timeout, args.max_tokens,
                          system_prompt=SYSTEM_PROMPT_GPT_ONLY)
        print_answer_section(answer)
        return

    # plain_rag / risk_rag: retrieve
    try:
        from search_milvus import retrieve_evidence
    except ImportError as e:
        print(f"[错误] 无法导入 search_milvus: {e}")
        sys.exit(1)

    result = retrieve_evidence(
        query=args.query,
        collection=args.collection,
        top_k=args.top_k,
        recall_k=args.recall_k,
        auto_topic_route=True,
        keyword_recall=keyword_recall,
        keyword_recall_k=50,
        diversify=diversify,
        show_content_chars=800,
    )

    evidence = result.get("evidence", [])

    # 路由 & 检索摘要
    print_route_section(result)
    print_retrieval_section(result, args.evidence_threshold)

    # 证据不足判断
    if not evidence:
        print("\n[回答]\n当前证据不足，无法给出可靠回答。")
        print_risk_hints(result.get("risk_hints", []))
        if args.show_evidence:
            print_evidence_detail(evidence)
        return

    top1_score = evidence[0]["rerank_score"]
    if top1_score < args.evidence_threshold:
        print(f"\n[回答]\n当前检索证据相关性不足（Top1 rerank_score={top1_score} < {args.evidence_threshold}），无法给出可靠回答。")
        print_risk_hints(result.get("risk_hints", []))
        if args.show_evidence:
            print_evidence_detail(evidence)
        return

    # 构建 prompt
    if args.mode == "plain_rag":
        prompt = build_prompt_plain_rag(args.query, result)
    else:
        prompt = build_prompt(args.query, result, args.evidence_threshold)

    if args.dry_run:
        print("\n[DRY RUN - Prompt]\n" + "─" * 60)
        print(prompt)
        print("─" * 60)
        if args.show_evidence:
            print_evidence_detail(evidence)
        return

    # 调用 LLM
    answer = call_llm(prompt, model, args.temperature, args.llm_timeout, args.max_tokens)

    print_answer_section(answer)
    print_citations(evidence)
    print_risk_hints(result.get("risk_hints", []))

    if args.show_evidence:
        print_evidence_detail(evidence)


def answer_query(
    query: str,
    mode: str = "risk_rag",
    top_k: int = 3,
    collection: str = "rice_knowledge",
    recall_k: int = 100,
    keyword_recall: bool = True,
    diversify: bool = True,
    model: str | None = None,
    temperature: float = 0.2,
    evidence_threshold: float = 0.45,
    llm_timeout: int = 120,
    max_tokens: int = 800,
    dry_run: bool = False,
) -> dict:
    """结构化问答接口，供 run_rag_eval.py 等外部模块 import 使用。

    mode: "gpt_only" | "plain_rag" | "risk_rag"

    返回：
    {
      "query": str,
      "mode": str,
      "route": dict | None,
      "risk_tags": list[str],
      "risk_hints": list[str],
      "evidence": list[dict],
      "answer": str,
      "citations": list[str],
      "error": str,
    }
    """
    _model = model or os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")

    result: dict = {
        "query": query,
        "mode": mode,
        "route": None,
        "risk_tags": [],
        "risk_hints": [],
        "evidence": [],
        "answer": "",
        "citations": [],
        "error": "",
    }

    # ── gpt_only: no retrieval ──────────────────────────────────────────────
    if mode == "gpt_only":
        prompt = build_prompt_gpt_only(query)
        if dry_run:
            result["answer"] = f"[DRY RUN] gpt_only prompt 已构建，共 {len(prompt)} 字符。"
            return result
        try:
            result["answer"] = call_llm(
                prompt, _model, temperature, llm_timeout, max_tokens,
                system_prompt=SYSTEM_PROMPT_GPT_ONLY,
            )
        except SystemExit:
            result["error"] = "LLM 调用失败（见控制台输出）"
        return result

    # ── plain_rag / risk_rag: retrieve first ────────────────────────────────
    try:
        from search_milvus import retrieve_evidence
        retrieval = retrieve_evidence(
            query=query,
            collection=collection,
            top_k=top_k,
            recall_k=recall_k,
            auto_topic_route=True,
            keyword_recall=keyword_recall,
            keyword_recall_k=50,
            diversify=diversify,
            show_content_chars=800,
        )
    except Exception as e:
        result["error"] = f"检索失败: {e}"
        return result

    result["route"] = retrieval.get("route")
    result["risk_tags"] = retrieval.get("risk_tags", [])
    result["risk_hints"] = retrieval.get("risk_hints", [])
    result["evidence"] = retrieval.get("evidence", [])

    evidence = result["evidence"]

    if not evidence:
        result["answer"] = "当前证据不足，无法给出可靠回答。"
        return result

    top1_score = evidence[0]["rerank_score"]
    if top1_score < evidence_threshold:
        result["answer"] = f"当前检索证据相关性不足（Top1 rerank_score={top1_score} < {evidence_threshold}），无法给出可靠回答。"
        return result

    if mode == "plain_rag":
        prompt = build_prompt_plain_rag(query, retrieval)
    else:
        prompt = build_prompt(query, retrieval, evidence_threshold)

    if dry_run:
        result["answer"] = f"[DRY RUN] {mode} prompt 已构建，共 {len(prompt)} 字符，未调用 LLM。"
        return result

    try:
        result["answer"] = call_llm(prompt, _model, temperature, llm_timeout, max_tokens)
    except SystemExit:
        result["error"] = "LLM 调用失败（见控制台输出）"
        return result

    result["citations"] = [
        f"[{ev['rank']}] {ev['source_title']} > {ev['section_path']}"
        for ev in evidence
    ]

    return result


if __name__ == "__main__":
    main()
