import json
from fastapi import APIRouter
from sse_starlette.sse import EventSourceResponse
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage

from app.models.schemas import ChatRequest
from app.core.rag import get_retriever
from app.core.llm import get_llm
from app.core.roles import ROLE_PROMPTS, CONTEXT_INSTRUCTION

router = APIRouter()


def _to_lc_messages(history: list):
    msgs = []
    for h in (history or [])[-6:]:
        role = h.get("role")
        content = h.get("content")
        if not content:
            continue
        if role == "user":
            msgs.append(HumanMessage(content=content))
        elif role == "assistant":
            msgs.append(AIMessage(content=content))
    return msgs


@router.post("/chat")
async def chat_endpoint(req: ChatRequest):
    retriever = get_retriever()
    docs = retriever.invoke(req.message)

    sources = [
        {
            "source": d.metadata.get("source", "未知"),
            "snippet": d.page_content[:200],
            "score": 0.0,
        }
        for d in docs
    ]
    context = "\n\n".join(
        f"【资料来源：{d.metadata.get('source', '未知')}】\n{d.page_content}" for d in docs
    )
    system = (
        ROLE_PROMPTS.get(req.role, ROLE_PROMPTS["project_manager"])
        + "\n\n"
        + CONTEXT_INSTRUCTION
        + "\n\n"
        + context
    )
    prompt = ChatPromptTemplate.from_messages([
        ("system", system),
        MessagesPlaceholder("chat_history"),
        ("human", "{input}"),
    ])
    chain = prompt | get_llm(streaming=True)
    history_msgs = _to_lc_messages(req.history)

    async def event_gen():
        yield {"event": "sources", "data": json.dumps(sources, ensure_ascii=False)}
        async for chunk in chain.astream(
            {"input": req.message, "chat_history": history_msgs}
        ):
            if getattr(chunk, "content", ""):
                yield {"event": "token", "data": chunk.content}
        yield {"event": "done", "data": ""}

    return EventSourceResponse(event_gen())
