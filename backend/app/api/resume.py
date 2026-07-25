from urllib.parse import quote
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.schemas import ResumeRequest, ResumeExportRequest
from app.services import resume_service

router = APIRouter()


@router.post("/resume/generate")
async def generate(req: ResumeRequest):
    try:
        md = resume_service.generate_resume(req)
        return {"code": 0, "data": {"markdown": md}}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成失败：{e}")


@router.post("/resume/export")
async def export_resume(req: ResumeExportRequest, format: str = "docx"):
    if not req.markdown or not req.markdown.strip():
        raise HTTPException(status_code=400, detail="markdown 内容为空，无法导出")
    try:
        md = req.markdown
        if format == "pdf":
            buf = resume_service.export_pdf(md)
            media = "application/pdf"
            ext = "pdf"
        else:
            buf = resume_service.export_docx(md)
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
