import asyncio
from urllib.parse import quote
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.schemas import ResumeRequest, ResumeExportRequest, ResumeAgentRequest, ResumeConfirmRequest
from app.services import resume_service
from app.services import resume_graph

router = APIRouter()


@router.post("/resume/generate")
async def generate(req: ResumeRequest):
    try:
        md, docs = await resume_service.generate_resume(req)
        structured = resume_service.build_structured_resume(md, docs)
        return {"code": 0, "data": {"markdown": md, "structured": structured}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成失败：{e}")


@router.post("/resume/export")
async def export_resume(req: ResumeExportRequest, format: str = "docx"):
    if not req.markdown or not req.markdown.strip():
        raise HTTPException(status_code=400, detail="markdown 内容为空，无法导出")
    try:
        md = req.markdown
        if format == "pdf":
            buf = await asyncio.to_thread(resume_service.export_pdf, md)
            media = "application/pdf"
            ext = "pdf"
        else:
            buf = await asyncio.to_thread(resume_service.export_docx, md)
            media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ext = "docx"
        fname = f"简历_{req.target_role}.{ext}"
        return StreamingResponse(
            buf,
            media_type=media,
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导出失败：{e}")


# ---------- LangGraph 简历 Agent（检索→起草→事实核查→人工确认→定稿）----------
@router.post("/resume/generate_agent")
async def generate_agent(req: ResumeAgentRequest):
    """第一步：运行到「人工确认」节点中断，返回草稿 + 事实核查结果 + thread_id。"""
    try:
        result = await resume_graph.start_resume_agent(req.instruction, req.role)
        return {"code": 0, "data": result}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"简历 Agent 生成失败：{e}")


@router.post("/resume/confirm_agent")
async def confirm_agent(req: ResumeConfirmRequest):
    """第二步：用 thread_id 恢复，传入用户确认/修改后的版本，产出终稿（含结构化）。"""
    try:
        edited = req.edited_markdown if req.edited_markdown.strip() else None
        result = await resume_graph.resume_resume_agent(req.thread_id, edited)
        return {"code": 0, "data": result}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"简历 Agent 确认失败：{e}")
