from langchain_core.tools import tool
from app.core.rag import similarity_search


@tool("search_knowledge_base")
async def search_knowledge_base(query: str) -> str:
    """Search the personal knowledge base / resume materials and return relevant snippets.
    Use this to answer questions about personal experience, skills, projects, and education.
    Input: a natural-language query, e.g. 'what projects have I done', 'what tech stack do I know'."""
    docs = await similarity_search(query, k=4)
    if not docs:
        return "(no relevant materials in knowledge base)"
    return "\n\n".join(
        f"[source: {d.metadata.get('source', 'unknown')}]\n{d.page_content}" for d in docs
    )
