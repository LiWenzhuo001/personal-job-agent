import json

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import tool

from app.api import chat
from app.core import query_rewriter, smart_router, web_search


@pytest.mark.asyncio
async def test_rewrite_query_uses_history(monkeypatch):
    monkeypatch.setattr(query_rewriter.settings, "enable_query_rewrite", True)
    model = RunnableLambda(lambda _: AIMessage(content="我在求职 Agent 项目中使用了哪些技术？"))

    result = await query_rewriter.rewrite_query(
        "这个项目用了哪些技术？",
        [HumanMessage(content="介绍一下我的求职 Agent 项目")],
        llm=model,
    )

    assert result.applied is True
    assert "求职 Agent" in result.query


@pytest.mark.asyncio
async def test_rewrite_query_falls_back_on_error(monkeypatch):
    monkeypatch.setattr(query_rewriter.settings, "enable_query_rewrite", True)

    async def fail(_):
        raise RuntimeError("model unavailable")

    result = await query_rewriter.rewrite_query(
        "它用了什么数据库？",
        [HumanMessage(content="介绍一下项目")],
        llm=RunnableLambda(fail),
    )

    assert result.query == "它用了什么数据库？"
    assert result.reason == "error"


@pytest.mark.asyncio
async def test_rewrite_skips_standalone_message(monkeypatch):
    monkeypatch.setattr(query_rewriter.settings, "enable_query_rewrite", True)
    calls = 0

    async def count_call(_):
        nonlocal calls
        calls += 1
        return AIMessage(content="不应调用")

    result = await query_rewriter.rewrite_query(
        "谢谢",
        [HumanMessage(content="介绍一下项目")],
        llm=RunnableLambda(count_call),
    )

    assert result.reason == "standalone"
    assert calls == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("我做过哪些 Java 项目？", smart_router.Route.KNOWLEDGE_BASE),
        ("查一下今天大连的天气", smart_router.Route.WEB_SEARCH),
        ("你好", smart_router.Route.DIRECT),
    ],
)
async def test_smart_router_rules(monkeypatch, query, expected):
    monkeypatch.setattr(smart_router.settings, "enable_smart_routing", True)
    monkeypatch.setattr(smart_router.settings, "enable_web_search", True)
    decision = await smart_router.route_query(query)
    assert decision.route == expected


@pytest.mark.asyncio
async def test_smart_router_llm_classification(monkeypatch):
    monkeypatch.setattr(smart_router.settings, "enable_smart_routing", True)
    monkeypatch.setattr(smart_router.settings, "enable_llm_router", True)
    monkeypatch.setattr(smart_router.settings, "enable_web_search", True)
    model = RunnableLambda(lambda _: AIMessage(content=(
        '{"route":"direct","confidence":0.9,"reason":"general writing request"}'
    )))

    decision = await smart_router.route_query("帮我润色这句话", llm=model)

    assert decision.route == smart_router.Route.DIRECT
    assert decision.confidence == 0.9


def test_parse_duckduckgo_results():
    page = """
    <div class="result">
      <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fjob">Example Job</a>
      <a class="result__snippet">A <b>current</b> job listing.</a>
    </div>
    """

    results = web_search._parse_results(page, 3)

    assert len(results) == 1
    assert results[0].title == "Example Job"
    assert results[0].url == "https://example.com/job"
    assert results[0].snippet == "A current job listing."


def test_parse_bing_rss_results():
    payload = b"""<?xml version="1.0" encoding="utf-8"?>
    <rss><channel><item><title>FastAPI Release</title>
    <link>https://example.com/release</link>
    <description>Latest release notes.</description>
    </item></channel></rss>"""

    results = web_search._parse_bing_rss(payload, 3)

    assert len(results) == 1
    assert results[0].title == "FastAPI Release"
    assert results[0].url == "https://example.com/release"


@pytest.mark.asyncio
async def test_web_failure_falls_back_to_knowledge_base(monkeypatch):
    @tool("search_web")
    async def failing_web(query: str) -> str:
        """Fail web search."""
        raise RuntimeError("network down")

    @tool("search_knowledge_base")
    async def fake_kb(query: str) -> str:
        """Return knowledge-base evidence."""
        return "[source: profile.txt]\n熟悉 FastAPI"

    async def fake_stream(_):
        yield AIMessageChunk(content="已从知识库回退回答。")

    monkeypatch.setitem(chat.tools_map, "search_web", failing_web)
    monkeypatch.setitem(chat.tools_map, "search_knowledge_base", fake_kb)
    monkeypatch.setattr(chat, "llm_with_tools", RunnableLambda(lambda _: AIMessage(content="已从知识库回退回答。")))
    chat.llm_with_tools.astream = fake_stream

    events = []
    async for event in chat._run_routed_agent(
        [SystemMessage(content="test"), HumanMessage(content="今天有什么新岗位？")],
        smart_router.RouteDecision(smart_router.Route.WEB_SEARCH, "time-sensitive"),
        "今天有什么新岗位？",
    ):
        events.append(event)

    ended = [json.loads(event["data"]) for event in events if event["event"] == "tool_end"]
    assert [item["tool"] for item in ended] == ["search_web", "search_knowledge_base"]
    assert [item["status"] for item in ended] == ["error", "ok"]
    assert any(event["event"] == "token" for event in events)
