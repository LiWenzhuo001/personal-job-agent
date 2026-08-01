"""RAG 纯函数单测（无 DB / 无 LLM 依赖）。

覆盖：
- RRF 融合：多路排序的融合分数与顺序符合预期。
- 结构化简历解析：章节归类与来源溯源正确。
"""

from types import SimpleNamespace

from app.core import rag
from app.services.resume_service import build_structured_resume
from langchain_core.documents import Document


def _row(rid: str):
    return SimpleNamespace(id=rid)


def test_rrf_fuse_basic():
    vec = [(_row("a"), 0.9), (_row("b"), 0.8), (_row("c"), 0.7)]
    fts = [(_row("c"), 0.9), (_row("a"), 0.8)]  # c 在 FTS 排第一
    fused = rag._rrf_fuse(vec, fts, k=10, rrf_c=60)
    ids = [r.id for r, _ in fused]
    # a 两路都在前二，c 在 FTS 第一、vec 第三，融合后 a 应居首，c 次之
    assert ids[0] == "a"
    assert "b" in ids and "c" in ids


def test_rrf_fuse_empty():
    assert rag._rrf_fuse([], [], k=5) == []


def test_build_structured_resume_categories():
    md = (
        "# 张三\n"
        "## 基本信息\n- 姓名：张三\n- 电话：123\n"
        "## 教育背景\n- 某某大学\n"
        "## 专业技能\n- Java / Spring\n"
        "## 项目经历\n- 项目A\n"
    )
    docs = [
        Document(page_content="x", metadata={"source": "个人简历Java.pdf", "score": 0.55}),
        Document(page_content="y", metadata={"source": "2023083208_李文卓PDF.pdf", "score": 0.48}),
    ]
    res = build_structured_resume(md, docs)
    cats = {s["category"] for s in res["sections"]}
    assert {"basic", "education", "skills", "projects"} <= cats
    assert res["sources"][0]["source"] == "个人简历Java.pdf"
    assert res["sources"][0]["score"] == 0.55


def test_build_structured_resume_no_heading():
    md = "就一段纯文本简历内容，没有二级标题。"
    res = build_structured_resume(md, [])
    assert res["sections"][0]["category"] == "other"
    assert res["sources"] == []
