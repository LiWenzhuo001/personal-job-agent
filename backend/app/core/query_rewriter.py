"""Conversation-aware query rewriting for retrieval.

The rewriter resolves references in follow-up questions before RAG retrieval. It is
best-effort: disabled, standalone, empty, or failed rewrites always return the
original query so chat remains available when the LLM is unavailable.
"""
import re
from dataclasses import dataclass
from typing import Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from app.config import settings
from app.core.llm import get_llm
from app.core.logging_config import get_logger

log = get_logger("query_rewriter")


@dataclass(frozen=True)
class RewriteResult:
    original: str
    query: str
    applied: bool
    reason: str


def _history_text(history: Sequence[BaseMessage], limit: int) -> str:
    lines: list[str] = []
    for message in list(history)[-limit:]:
        content = message.content if isinstance(message.content, str) else str(message.content)
        content = content.strip()
        if not content:
            continue
        if isinstance(message, HumanMessage):
            role = "user"
        elif isinstance(message, AIMessage):
            role = "assistant"
        else:
            continue
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def _clean_rewrite(content: object) -> str:
    text = content if isinstance(content, str) else str(content)
    text = text.strip().strip("`").strip()
    for prefix in ("rewritten_query:", "query:", "改写结果：", "改写结果:"):
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()
            break
    return text.splitlines()[0].strip().strip('"').strip("'") if text else ""


def _needs_rewrite(query: str) -> bool:
    """Avoid spending an LLM call on greetings or already standalone questions."""
    follow_up_patterns = (
        r"^(那|那么|这个|那个|它|他|她|这些|那些|其中|上述|前面|刚才)",
        r"(这个|那个|它|他|她|其中|上述|前面|刚才)(项目|公司|技术|经历|部分|呢|又)?",
        r"^(what about|how about|and |that |it |they |those |this )",
    )
    return any(re.search(pattern, query, flags=re.IGNORECASE) for pattern in follow_up_patterns)


async def rewrite_query(
    query: str,
    history: Sequence[BaseMessage],
    *,
    llm=None,
) -> RewriteResult:
    """Rewrite a follow-up query into a standalone retrieval query.

    ``llm`` is injectable for deterministic unit tests. Runtime failures are logged
    and intentionally fall back to the original query.
    """
    original = query.strip()
    if not original:
        return RewriteResult(query=query, original=query, applied=False, reason="empty")
    if not settings.enable_query_rewrite:
        return RewriteResult(original=original, query=original, applied=False, reason="disabled")

    history_text = _history_text(history, settings.query_rewrite_history_messages)
    if not history_text:
        return RewriteResult(original=original, query=original, applied=False, reason="no_history")
    if not _needs_rewrite(original):
        return RewriteResult(original=original, query=original, applied=False, reason="standalone")

    prompt = (
        "Rewrite the latest user question as one standalone search query for a "
        "personal resume and project knowledge base. Resolve pronouns and omitted "
        "subjects using the conversation. Preserve names, technologies, numbers, "
        "and the user's intent. Do not answer the question. Output only the rewritten "
        "query in the same language as the user.\n\n"
        f"Conversation:\n{history_text}\n\nLatest question:\n{original}"
    )
    try:
        model = llm or get_llm(temperature=0)
        response = await model.ainvoke([
            SystemMessage(content="You rewrite follow-up questions for retrieval."),
            HumanMessage(content=prompt),
        ])
        rewritten = _clean_rewrite(response.content)
        if not rewritten:
            return RewriteResult(original=original, query=original, applied=False, reason="empty_result")
        return RewriteResult(
            original=original,
            query=rewritten,
            applied=rewritten != original,
            reason="rewritten" if rewritten != original else "unchanged",
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("query_rewrite.failed", error=str(exc))
        return RewriteResult(original=original, query=original, applied=False, reason="error")
