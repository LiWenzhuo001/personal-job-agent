"""LangGraph 简历 Agent 编排测试（mock 外部依赖，验证 interrupt/resume 流程）。

验证：
- 首次运行在 human_confirm 处中断，返回草稿 + 事实核查结果 + thread_id；
- 用同一 thread_id 恢复并传入修改稿，能走到 finalize 得到终稿与结构化结果。
真实 LLM / embedding / 数据库均被替身替换，仅测试图编排正确性。
"""

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda


@pytest.fixture
def patch_graph(monkeypatch):
    import app.services.resume_graph as rg

    async def fake_retrieve(instruction, k=12):
        return [
            Document(page_content="大连民族大学 计算机", metadata={"source": "个人简历Java.pdf", "score": 0.6}),
        ]

    async def fake_draft(instruction, docs, role):
        return "# 张三\n## 基本信息\n- 姓名：张三\n## 专业技能\n- Java\n"

    # 事实核查节点用 get_llm() | JsonOutputParser()，替身需是 Runnable
    fake_llm = RunnableLambda(lambda _inp: AIMessage(content='["疑似编造：年薪百万"]'))
    monkeypatch.setattr(rg, "retrieve_resume_docs", fake_retrieve)
    monkeypatch.setattr(rg, "generate_resume_markdown", fake_draft)
    monkeypatch.setattr(rg, "get_llm", lambda *a, **k: fake_llm)
    yield rg


@pytest.mark.asyncio
async def test_resume_agent_interrupt_then_resume(patch_graph):
    rg = patch_graph

    # 第一步：运行到 human_confirm 中断
    start = await rg.start_resume_agent("帮我生成一份简历", "student")
    assert start["need_confirm"] is True
    assert start["thread_id"]
    assert "专业技能" in start["draft_markdown"]
    assert any("年薪百万" in i for i in start["fact_issues"])

    # 第二步：用户修改后恢复，得到终稿
    final = await rg.resume_resume_agent(start["thread_id"], "# 张三(修改)\n## 专业技能\n- Java/Go\n")
    assert "Java/Go" in final["final_markdown"]
    assert any(s["category"] == "skills" for s in final["structured"]["sections"])


@pytest.mark.asyncio
async def test_resume_agent_approve_without_edit(patch_graph):
    rg = patch_graph
    start = await rg.start_resume_agent("简历", "student")
    final = await rg.resume_resume_agent(start["thread_id"])  # 直接采用草稿
    assert final["final_markdown"] == start["draft_markdown"]
