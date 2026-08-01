"""基于 LangGraph 的简历生成 Agent（批次四：Agent 化改造）。

相对原有的「固定 RAG 流水线」（resume_service.generate_resume），这里把复杂简历
流程建模为有状态的图，明确拆出节点并引入两道质量护栏：

    START → retrieve → draft → fact_check → human_confirm → finalize → END

- retrieve：检索个人资料（复用 resume_service.retrieve_resume_docs）
- draft   ：依据诉求 + 资料起草 Markdown 简历
- fact_check：用 LLM 对照资料核查草稿，列出无依据 / 疑似编造的要点
- human_confirm：interrupt 暂停，交用户确认或修改（防止模型编造直接落稿）
- finalize：采信用户确认/修改后的版本，输出 markdown + 结构化 JSON

human_confirm 通过 langgraph 的 interrupt/Command 实现「人机协作」：首次 ainvoke
在 human_confirm 处中断并返回草稿+核查结果；用户确认/修改后，用同一 thread_id
以 Command(resume=...) 恢复，继续走到 finalize。

原有 resume_service 的固定流程保持不变，本模块为增强实现，互不影响。
"""

from typing import Any, List, Optional, TypedDict

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langgraph.checkpoint.memory import MemorySaver
from langgraph.errors import GraphInterrupt
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.core.llm import get_llm
from app.services.resume_service import (
    build_structured_resume,
    generate_resume_markdown,
    retrieve_resume_docs,
)


class ResumeState(TypedDict, total=False):
    """图状态：各字段作为 langgraph 通道，节点以字典形式更新。"""

    instruction: str
    role: str
    docs: List[Any]
    draft_markdown: str
    fact_issues: List[str]
    edited_markdown: str
    final_markdown: str
    structured: dict


FACT_CHECK_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "你是严谨的简历事实核查员。下面给出【简历草稿】和【候选资料】。请逐条核对草稿中的"
     "关键事实（姓名、学校、专业、项目、技能、时间、数字等）是否能在资料中找到依据。"
     "只输出一个 JSON 数组，元素为字符串，描述「无法从资料佐证或疑似编造」的要点；"
     "若全部有依据则输出空数组 []。不要输出多余文字。"),
    ("human", "【简历草稿】\n{draft}\n\n【候选资料】\n{context}"),
])


async def _retrieve(state: dict) -> dict:
    docs = await retrieve_resume_docs(state["instruction"], k=12)
    return {"docs": docs}


async def _draft(state: dict) -> dict:
    md = await generate_resume_markdown(
        state["instruction"], state.get("docs") or [], state.get("role", "project_manager")
    )
    return {"draft_markdown": md}


async def _fact_check(state: dict) -> dict:
    docs = state.get("docs") or []
    context = "\n\n".join(
        f"【来源：{d.metadata.get('source', '未知')}】\n{d.page_content}" for d in docs
    )
    if not context.strip():
        return {"fact_issues": []}
    chain = FACT_CHECK_PROMPT | get_llm(streaming=False, temperature=0) | JsonOutputParser()
    try:
        issues = await chain.ainvoke({"draft": state["draft_markdown"], "context": context})
        if not isinstance(issues, list):
            issues = []
    except Exception:  # noqa: BLE001
        # 核查失败不应阻断流程，仅视为「未核查」
        issues = []
    return {"fact_issues": issues}


def _human_confirm(state: dict) -> dict:
    """暂停，等待用户确认或修改（人机协作节点）。"""
    action = interrupt({
        "draft": state.get("draft_markdown", ""),
        "fact_issues": state.get("fact_issues", []),
    })
    # action: {"approve": true} 或 {"edited": "修改后的 markdown"}
    edited = action.get("edited") if isinstance(action, dict) else None
    if not edited:
        edited = state.get("draft_markdown", "")
    return {"edited_markdown": edited}


async def _finalize(state: dict) -> dict:
    final = state.get("edited_markdown") or state.get("draft_markdown") or ""
    structured = build_structured_resume(final, state.get("docs") or [])
    return {"final_markdown": final, "structured": structured}


def _build_graph():
    g = StateGraph(ResumeState)
    g.add_node("retrieve", _retrieve)
    g.add_node("draft", _draft)
    g.add_node("fact_check", _fact_check)
    g.add_node("human_confirm", _human_confirm)
    g.add_node("finalize", _finalize)
    g.add_edge(START, "retrieve")
    g.add_edge("retrieve", "draft")
    g.add_edge("draft", "fact_check")
    g.add_edge("fact_check", "human_confirm")
    g.add_edge("human_confirm", "finalize")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=MemorySaver())


# 模块级单例：图 + 内存检查点（演示用；生产可换 Postgres 检查点）
resume_graph = _build_graph()


async def start_resume_agent(instruction: str, role: str) -> dict:
    """第一步：运行到 human_confirm 中断，返回草稿 + 核查结果 + thread_id。"""
    import uuid

    tid = uuid.uuid4().hex
    cfg = {"configurable": {"thread_id": tid}}
    try:
        await resume_graph.ainvoke({"instruction": instruction, "role": role}, config=cfg)
    except GraphInterrupt:
        pass  # 正常：在 human_confirm 处暂停
    snap = resume_graph.get_state(cfg)
    vals = snap.values or {}
    return {
        "thread_id": tid,
        "draft_markdown": vals.get("draft_markdown", ""),
        "fact_issues": vals.get("fact_issues", []),
        "need_confirm": True,
    }


async def resume_resume_agent(thread_id: str, edited_markdown: Optional[str] = None) -> dict:
    """第二步：用同一 thread_id 恢复，传入用户确认/修改后的版本，产出终稿。"""
    cfg = {"configurable": {"thread_id": thread_id}}
    action = {"edited": edited_markdown} if edited_markdown else {"approve": True}
    result = await resume_graph.ainvoke(Command(resume=action), config=cfg)
    return {
        "final_markdown": result.get("final_markdown", ""),
        "structured": result.get("structured", {}),
    }
