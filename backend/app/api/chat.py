import asyncio
import json
import uuid
from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from app.db import SessionLocal
from app.db.models import ChatMessage, ChatSession
from app.models.schemas import ChatRequest
from app.core.rag import get_retriever
from app.core.llm import get_llm
from app.core.roles import CONTEXT_INSTRUCTION, ROLE_PROMPTS, NO_CONTEXT_INSTRUCTION
from app.core.intent import is_resume_request
from app.services.resume_service import retrieve_resume_docs, generate_resume_markdown

router = APIRouter()


# ---------- 工具 ----------
def _to_lc_messages(history: list):
    msgs = []
    for h in (history or [])[-12:]:  # 最近 12 条，避免上下文过长
        role = h.get("role")
        content = h.get("content")
        if not content:
            continue
        if role == "user":
            msgs.append(HumanMessage(content=content))
        elif role == "assistant":
            msgs.append(AIMessage(content=content))
    return msgs


def _persist_turn(sid: str, role: str, user_msg: str, assistant_msg: str, sources: list):
    """流式结束后落库：更新会话标题/角色，写入 user + assistant 两条消息。"""
    db = SessionLocal()
    try:
        session = db.query(ChatSession).filter(ChatSession.id == sid).first()
        if not session:
            session = ChatSession(id=sid, role=role)
            db.add(session)
        if not session.title or session.title == "新对话":
            session.title = (user_msg or "新对话")[:40]
        session.role = role
        db.add(ChatMessage(session_id=sid, role="user", content=user_msg))
        db.add(
            ChatMessage(
                session_id=sid,
                role="assistant",
                content=assistant_msg,
                sources=json.dumps(sources, ensure_ascii=False),
            )
        )
        db.commit()
    finally:
        db.close()


# ---------- 会话管理 ----------
@router.post("/chat/sessions")
async def create_session():
    sid = uuid.uuid4().hex
    db = SessionLocal()
    try:
        db.add(ChatSession(id=sid))
        db.commit()
    finally:
        db.close()
    return {"code": 0, "data": {"id": sid, "title": "新对话"}}


@router.get("/chat/sessions")
async def list_sessions():
    db = SessionLocal()
    try:
        rows = (
            db.query(ChatSession)
            .order_by(ChatSession.updated_at.desc())
            .all()
        )
        return {
            "code": 0,
            "data": [
                {
                    "id": r.id,
                    "title": r.title,
                    "role": r.role,
                    "updated_at": r.updated_at.strftime("%Y-%m-%d %H:%M")
                    if r.updated_at
                    else "",
                }
                for r in rows
            ],
        }
    finally:
        db.close()


@router.get("/chat/sessions/{session_id}/messages")
async def get_messages(session_id: str):
    db = SessionLocal()
    try:
        rows = (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.id)
            .all()
        )
        return {
            "code": 0,
            "data": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "sources": json.loads(m.sources or "[]"),
                }
                for m in rows
            ],
        }
    finally:
        db.close()


# ---------- 简历制作流水线（对话内工具调用）----------
def _sources_payload(docs) -> list:
    return [
        {
            "source": d.metadata.get("source", "未知"),
            "page": d.metadata.get("page"),
            "snippet": d.page_content[:200],
            "score": d.metadata.get("score", 0.0),
        }
        for d in docs
    ]


def _resume_event_gen(req: ChatRequest, sid: str, role_for_session: str):
    """简历制作：依次推送工具步骤（检索→生成）、成果卡片、收尾对话。"""

    async def gen():
        yield {"event": "session", "data": sid}

        # 工具 1：检索个人资料
        yield {"event": "tool_start", "data": json.dumps(
            {"id": "t1", "tool": "retrieve_kb", "label": "检索个人资料",
             "detail": "在知识库中匹配简历素材"}, ensure_ascii=False)}
        try:
            docs = await asyncio.to_thread(retrieve_resume_docs, req.message, 8)
        except Exception as e:  # noqa: BLE001
            yield {"event": "tool_end", "data": json.dumps(
                {"id": "t1", "status": "error", "summary": str(e)}, ensure_ascii=False)}
            yield {"event": "token", "data": f"检索资料时出错：{e}"}
            yield {"event": "done", "data": ""}
            return
        yield {"event": "tool_end", "data": json.dumps(
            {"id": "t1", "status": "ok", "summary": f"命中 {len(docs)} 条资料"}, ensure_ascii=False)}

        sources = _sources_payload(docs)
        yield {"event": "sources", "data": json.dumps(sources, ensure_ascii=False)}

        # 工具 2：生成简历草稿
        yield {"event": "tool_start", "data": json.dumps(
            {"id": "t2", "tool": "generate_resume", "label": "生成简历草稿",
             "detail": "调用大模型撰写 Markdown 简历"}, ensure_ascii=False)}
        try:
            md = await asyncio.to_thread(generate_resume_markdown, req.message, docs, role_for_session)
        except Exception as e:  # noqa: BLE001
            yield {"event": "tool_end", "data": json.dumps(
                {"id": "t2", "status": "error", "summary": str(e)}, ensure_ascii=False)}
            yield {"event": "token", "data": f"生成简历时出错：{e}"}
            yield {"event": "done", "data": ""}
            return
        yield {"event": "tool_end", "data": json.dumps(
            {"id": "t2", "status": "ok", "summary": f"已生成 {len(md)} 字"}, ensure_ascii=False)}

        # 成果卡片（markdown 由前端渲染，并可据此导出 Word/PDF）
        title = "求职简历"
        yield {"event": "artifact", "data": json.dumps(
            {"type": "resume", "title": title, "markdown": md, "target_role": title},
            ensure_ascii=False)}

        # 收尾对话
        summary = "已为你生成简历，见下方卡片，可导出 Word / PDF。"
        yield {"event": "token", "data": summary}
        yield {"event": "done", "data": ""}
        _persist_turn(sid, role_for_session, req.message, summary, sources)

    return gen()


# ---------- 流式问答（带会话持久化）----------
@router.post("/chat")
async def chat_endpoint(req: ChatRequest):
    # 1) 解析 / 创建会话
    db = SessionLocal()
    try:
        sid = req.session_id
        if sid:
            session = db.query(ChatSession).filter(ChatSession.id == sid).first()
            if not session:
                session = ChatSession(id=sid, role=req.role)
                db.add(session)
        else:
            sid = uuid.uuid4().hex
            session = ChatSession(id=sid, role=req.role)
            db.add(session)
        db.commit()
        role_for_session = req.role

        # 2) 历史：优先用客户端传入，否则从 DB 读取该会话历史
        if req.history:
            history_msgs = _to_lc_messages(req.history)
        else:
            rows = (
                db.query(ChatMessage)
                .filter(ChatMessage.session_id == sid)
                .order_by(ChatMessage.id)
                .all()
            )
            history_msgs = _to_lc_messages(
                [{"role": r.role, "content": r.content} for r in rows]
            )
    finally:
        db.close()

    # ===== 简历制作意图：走工具化流水线 =====
    if is_resume_request(req.message):
        return EventSourceResponse(_resume_event_gen(req, sid, role_for_session))

    # 3) RAG 检索 + 构造链路
    retriever = get_retriever()
    docs = retriever.invoke(req.message)

    sources = [
        {
            "source": d.metadata.get("source", "未知"),
            "page": d.metadata.get("page"),
            "snippet": d.page_content[:200],
            "score": d.metadata.get("score", 0.0),
        }
        for d in docs
    ]
    context = "\n\n".join(
        f"【资料来源：{d.metadata.get('source', '未知')}"
        + (f" 第{d.metadata['page'] + 1}页" if d.metadata.get("page") is not None else "")
        + f"】\n{d.page_content}"
        for d in docs
    )

    # 无相关资料时使用拒绝编造指令，否则使用正常上下文指令
    if not docs:
        system = (
            ROLE_PROMPTS.get(req.role, ROLE_PROMPTS["project_manager"])
            + "\n\n"
            + NO_CONTEXT_INSTRUCTION
        )
    else:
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
    history_msgs = history_msgs  # noqa: F841

    buf = {"text": ""}

    async def event_gen():
        # 先把会话 ID 推给前端，便于后续续聊
        yield {"event": "session", "data": sid}
        yield {"event": "sources", "data": json.dumps(sources, ensure_ascii=False)}
        async for chunk in chain.astream(
            {"input": req.message, "chat_history": history_msgs}
        ):
            if getattr(chunk, "content", ""):
                buf["text"] += chunk.content
                yield {"event": "token", "data": chunk.content}
        yield {"event": "done", "data": ""}
        # 流式结束后再落库
        _persist_turn(sid, role_for_session, req.message, buf["text"], sources)

    return EventSourceResponse(event_gen())
