from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from app.core.rag import get_retriever
from app.core.llm import get_llm
from app.core.roles import RESUME_INSTRUCTION
from app.models.schemas import ResumeRequest


def generate_resume(req: ResumeRequest) -> str:
    docs = get_retriever().invoke(f"{req.target_role} {req.target_company}")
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
    return chain.invoke({
        "target_role": req.target_role,
        "target_company": req.target_company or "未指定",
        "emphasize": emphasize,
        "context": context,
    })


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
