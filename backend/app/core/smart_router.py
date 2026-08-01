"""Smart routing for knowledge-base, web-search, and direct chat paths."""
import json
import re
from dataclasses import dataclass
from enum import Enum
from typing import Sequence

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

from app.config import settings
from app.core.llm import get_llm
from app.core.logging_config import get_logger

log = get_logger("smart_router")


class Route(str, Enum):
    KNOWLEDGE_BASE = "knowledge_base"
    WEB_SEARCH = "web_search"
    DIRECT = "direct"


@dataclass(frozen=True)
class RouteDecision:
    route: Route
    reason: str
    confidence: float = 1.0
    allow_web_fallback: bool = False


_WEB_PATTERNS = (
    r"最新|今天|今日|现在|近期|实时|新闻|热搜|行情|天气|政策|招聘信息|招聘要求",
    r"薪资|工资|市场价|发布日期|版本更新|官网|网址|搜索|联网|查一下",
    r"latest|today|current|recent|news|weather|search the web|online|market salary",
)
_KB_PATTERNS = (
    r"我(的|有|会|做过|负责|熟悉|掌握)|本人|我的项目|我的经历|我的技能|我的学历",
    r"项目经验|工作经验|教育背景|个人资料|知识库|简历里|自我介绍",
    r"my (resume|experience|project|skill|education|background)|about me",
)
_DIRECT_PATTERNS = (
    r"^(你好|您好|嗨|hello|hi|谢谢|感谢|再见)[！!。.]?$",
    r"^(你是谁|你能做什么|怎么用)[？?。.]?$",
)


def _matches(patterns: tuple[str, ...], query: str) -> bool:
    return any(re.search(pattern, query, flags=re.IGNORECASE) for pattern in patterns)


def _parse_model_route(content: object) -> RouteDecision | None:
    text = content if isinstance(content, str) else str(content)
    text = text.strip().strip("`")
    if text.startswith("json"):
        text = text[4:].strip()
    try:
        payload = json.loads(text)
        route = Route(payload.get("route", ""))
        confidence = float(payload.get("confidence", 0.6))
        reason = str(payload.get("reason", "model classification"))
        return RouteDecision(
            route=route,
            reason=reason,
            confidence=max(0.0, min(1.0, confidence)),
            allow_web_fallback=route == Route.WEB_SEARCH,
        )
    except (ValueError, TypeError, json.JSONDecodeError):
        normalized = text.lower()
        for route in Route:
            if route.value in normalized:
                return RouteDecision(
                    route=route,
                    reason="model classification",
                    confidence=0.6,
                    allow_web_fallback=route == Route.WEB_SEARCH,
                )
    return None


async def route_query(
    query: str,
    history: Sequence[BaseMessage] = (),
    *,
    llm=None,
) -> RouteDecision:
    """Choose a route with rules first and an optional LLM classifier for ambiguity."""
    text = query.strip()
    if not settings.enable_smart_routing:
        return RouteDecision(Route.KNOWLEDGE_BASE, "smart routing disabled")
    if not text:
        return RouteDecision(Route.DIRECT, "empty query")
    # Personal-data intent wins over freshness keywords to avoid sending private
    # resume queries to a public search provider.
    if _matches(_KB_PATTERNS, text):
        return RouteDecision(Route.KNOWLEDGE_BASE, "personal background or resume question")
    if _matches(_WEB_PATTERNS, text):
        route = Route.WEB_SEARCH if settings.enable_web_search else Route.KNOWLEDGE_BASE
        reason = "time-sensitive or external information" if settings.enable_web_search else "web search disabled"
        return RouteDecision(route, reason, allow_web_fallback=route == Route.WEB_SEARCH)
    if _matches(_DIRECT_PATTERNS, text):
        return RouteDecision(Route.DIRECT, "casual conversation")
    if not settings.enable_llm_router:
        return RouteDecision(Route.KNOWLEDGE_BASE, "default route")

    recent = []
    for message in list(history)[-settings.router_history_messages:]:
        content = message.content if isinstance(message.content, str) else str(message.content)
        if content.strip():
            recent.append(content.strip())
    context = "\n".join(recent)
    prompt = (
        "Classify the latest message into exactly one route:\n"
        "- knowledge_base: questions about the user's resume, skills, projects, education, or experience\n"
        "- web_search: current, time-sensitive, external facts, job-market information, news, or explicit web lookup\n"
        "- direct: greetings, general reasoning, writing, or questions not needing personal documents or current facts\n"
        "Return only compact JSON: "
        '{"route":"knowledge_base|web_search|direct","confidence":0.0,"reason":"short reason"}.\n\n'
        f"Recent context:\n{context or '(none)'}\n\nLatest message:\n{text}"
    )
    try:
        model = llm or get_llm(temperature=0)
        response = await model.ainvoke([
            SystemMessage(content="You are a strict three-way request router."),
            HumanMessage(content=prompt),
        ])
        decision = _parse_model_route(response.content)
        if decision:
            if decision.route == Route.WEB_SEARCH and not settings.enable_web_search:
                return RouteDecision(Route.KNOWLEDGE_BASE, "web search disabled", decision.confidence)
            return decision
    except Exception as exc:  # noqa: BLE001
        log.warning("smart_router.failed", error=str(exc))
    return RouteDecision(Route.KNOWLEDGE_BASE, "router fallback")
