from typing import List

from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from app.core.rag import get_retriever, similarity_search
from app.core.llm import get_llm
from app.core.roles import RESUME_INSTRUCTION, RESUME_CHAT_INSTRUCTION
from app.models.schemas import ResumeRequest


# ---------- 对话内简历工具 ----------
async def retrieve_resume_docs(query: str, k: int = 12):
    """为简历制作检索个人资料（异步）。

    直接用用户原话（如"帮我生成一份简历"）做向量检索往往命中不了简历素材，
    因此叠加"个人资料"关键词把检索拉向教育/项目/技能等背景片段，
    并适当放大 k，尽量覆盖完整个人资料。

    返回 langchain Document 列表（含 source/score/page 元数据）。
    """
    profile_hint = (
        "个人信息 基本情况 教育背景 院校 专业 学历 项目经历 项目 实习经历 "
        "工作经历 岗位职责 专业技能 技术栈 证书 荣誉 成果 量化"
    )
    enriched = f"{query} {profile_hint}"
    return await similarity_search(enriched, k=k)


async def generate_resume_markdown(instruction: str, docs, tone: str = "project_manager") -> str:
    """依据自由形式的制作要求 + 检索到的资料，生成 Markdown 简历（异步）。

    instruction：用户原始诉求（如"帮我生成一份面向阿里的 Java 后端简历"），
                 由模型自行从中推断目标岗位/公司/需强调的技能。
    docs：retrieve_resume_docs 的结果。
    """
    context = "\n\n".join(
        f"【资料来源：{d.metadata.get('source', '未知')}】\n{d.page_content}" for d in docs
    )
    if not context.strip():
        context = "（知识库暂无个人资料）"
    prompt = ChatPromptTemplate.from_messages([
        ("system", RESUME_CHAT_INSTRUCTION),
        ("human", "制作要求：{instruction}\n\n个人资料：\n{context}"),
    ])
    chain = prompt | get_llm(streaming=False, temperature=0.5) | StrOutputParser()
    return await chain.ainvoke({"instruction": instruction, "context": context})


async def generate_resume(req: ResumeRequest):
    """生成 Markdown 简历，并返回检索到的资料（供结构化解析与溯源）。

    返回 (markdown: str, docs: List[Document])。
    """
    docs = await get_retriever().ainvoke(f"{req.target_role} {req.target_company}")
    context = "\n\n".join(
        f"【资料来源：{d.metadata.get('source', '未知')}】\n{d.page_content}" for d in docs
    )
    emphasize = (
        "，".join(req.emphasize_skills)
        if req.emphasize_skills
        else "（未指定，请依据资料自行判断）"
    )
    prompt = ChatPromptTemplate.from_messages([
        ("system", RESUME_INSTRUCTION),
        ("human",
         "目标岗位：{target_role}\n"
         "目标公司：{target_company}\n"
         "希望强调的技能：{emphasize}\n\n"
         "个人资料：\n{context}"),
    ])
    chain = prompt | get_llm(streaming=False, temperature=0.5) | StrOutputParser()
    md = await chain.ainvoke({
        "target_role": req.target_role,
        "target_company": req.target_company or "未指定",
        "emphasize": emphasize,
        "context": context,
    })
    return md, docs


# ---------- Markdown -> 结构化 JSON（章节归类 + 来源溯源）----------
# 章节标题命中下列关键词即归入对应类别；其余归入 other。
SECTION_CATEGORIES: dict[str, List[str]] = {
    "basic": ["基本信息", "个人信息", "基本情况", "个人概况", "简介", "个人总结"],
    "education": ["教育背景", "教育经历", "学历", "教育"],
    "skills": ["专业技能", "技能", "技术栈", "能力", "擅长"],
    "projects": ["项目经历", "项目经验", "项目", "项目实践"],
    "experience": ["实习经历", "工作经历", "实践经验", "工作/实习"],
    "honors": ["荣誉", "奖项", "证书", "成果"],
}


def _categorize(heading: str) -> str:
    for cat, keys in SECTION_CATEGORIES.items():
        if any(k in heading for k in keys):
            return cat
    return "other"


def build_structured_resume(markdown: str, docs: List[Document]) -> dict:
    """将 Markdown 简历解析为结构化 JSON，并附带来源溯源。

    结构：
      {
        "sections": [{"category","heading","bullets":[...],"paragraphs":[...]}],
        "sources":  [{"source","score"}]   # 本次生成所依据的检索资料
      }
    sources 取本次检索到的资料（简历内容即基于此生成），作为整体溯源；
    字段级归因由批次四的 LangGraph fact-check 节点进一步增强。
    """
    sources = []
    seen = set()
    for d in docs:
        src = d.metadata.get("source", "未知")
        if src not in seen:
            seen.add(src)
            sources.append({"source": src, "score": round(d.metadata.get("score", 0.0), 4)})

    sections: List[dict] = []
    cur: tuple[str, str] | None = None
    buf: List[str] = []

    def flush():
        if cur is not None:
            text = "\n".join(buf).strip()
            if text:
                bullets, paragraphs = [], []
                for ln in text.splitlines():
                    s = ln.strip()
                    if s.startswith(("- ", "* ", "• ")):
                        bullets.append(s[2:].strip())
                    elif s:
                        paragraphs.append(s)
                sections.append({
                    "category": cur[0],
                    "heading": cur[1],
                    "bullets": bullets,
                    "paragraphs": paragraphs,
                })

    for line in markdown.splitlines():
        if line.startswith("## "):
            flush()
            h = line[3:].strip()
            cur = (_categorize(h), h)
            buf = []
        elif cur is not None:
            buf.append(line)
    flush()

    if not sections:
        sections.append({
            "category": "other",
            "heading": "简历",
            "bullets": [],
            "paragraphs": [markdown.strip()],
        })
    return {"sections": sections, "sources": sources}


# ---------- 极简 Markdown -> Word / PDF 渲染 ----------
def _parse_md_lines(md: str):
    """返回 [(level, text)]，level: 0=正文, 1=H1, 2=H2, 3=H3, -1=bullet。"""
    out = []
    for raw in md.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("# "):
            out.append((1, line[2:].strip()))
        elif line.startswith("## "):
            out.append((2, line[3:].strip()))
        elif line.startswith("### "):
            out.append((3, line[4:].strip()))
        elif line.startswith(("- ", "* ", "• ")):
            out.append((-1, line[2:].strip()))
        else:
            out.append((0, line.strip()))
    return out


def export_docx(md: str):
    from io import BytesIO
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Microsoft YaHei"
    style.font.size = Pt(11)

    for level, text in _parse_md_lines(md):
        if level == 1:
            p = doc.add_heading(text, level=0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif level == 2:
            doc.add_heading(text, level=1)
        elif level == 3:
            doc.add_heading(text, level=2)
        elif level == -1:
            doc.add_paragraph(text, style="List Bullet")
        else:
            doc.add_paragraph(text)

    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


def export_pdf(md: str):
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListFlowable, ListItem
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont

    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], fontName="STSong-Light",
                        fontSize=18, alignment=TA_CENTER, spaceAfter=10)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName="STSong-Light",
                        fontSize=13, textColor=RGBColor(0x25, 0x63, 0xEB), spaceBefore=8)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontName="STSong-Light",
                          fontSize=10, leading=15)

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=36, bottomMargin=36,
                            leftMargin=48, rightMargin=48)
    flow = []
    for level, text in _parse_md_lines(md):
        if level == 1:
            flow.append(Paragraph(text, h1))
        elif level == 2:
            flow.append(Paragraph(text, h2))
        elif level == 3:
            flow.append(Paragraph(text, h2))
        elif level == -1:
            flow.append(ListFlowable([ListItem(Paragraph(text, body))], bulletType="bullet"))
        else:
            flow.append(Paragraph(text, body))
        flow.append(Spacer(1, 4))
    doc.build(flow)
    buf.seek(0)
    return buf
