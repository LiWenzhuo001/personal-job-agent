from langchain_core.tools import tool

from app.core.web_search import format_web_context, search_web


@tool("search_web")
async def search_web_tool(query: str) -> str:
    """Search the public web for current or external information.

    Use this for recent news, current technology or policy information, job-market
    data, salaries, weather, and explicit online lookup requests. Return concise
    search-result snippets with source URLs.
    """
    results = await search_web(query)
    return format_web_context(results)
