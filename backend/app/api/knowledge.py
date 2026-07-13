from fastapi import APIRouter, UploadFile, File, HTTPException

from app.services import kb_service

router = APIRouter()


@router.post("/kb/upload")
async def upload(file: UploadFile = File(...)):
    try:
        content = await file.read()
        info = kb_service.save_and_index(file.filename, content)
        return {"code": 0, "data": info}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"解析失败：{e}")


@router.get("/kb/files")
async def list_files():
    return {"code": 0, "data": kb_service.list_files()}


@router.delete("/kb/files/{file_id}")
async def delete_file(file_id: str):
    ok = kb_service.delete_file(file_id)
    if not ok:
        raise HTTPException(status_code=404, detail="文件不存在")
    return {"code": 0, "message": "已删除"}
