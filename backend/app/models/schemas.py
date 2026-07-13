from typing import List, Optional, Literal
from pydantic import BaseModel


# ===== 问答 / 角色扮演 =====
class ChatRequest(BaseModel):
    message: str
    role: Literal["project_manager", "student"] = "project_manager"
    history: Optional[List[dict]] = None  # [{"role": "user/assistant", "content": ""}]


class SourceDoc(BaseModel):
    source: str
    snippet: str
    score: float


class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceDoc]
    role: str


# ===== 知识库 =====
class KBFileInfo(BaseModel):
    id: str
    filename: str
    filetype: str
    size: int
    chunks: int
    created_at: str


# ===== 简历生成 =====
class ResumeRequest(BaseModel):
    target_role: str
    target_company: str = ""
    emphasize_skills: Optional[List[str]] = None
    tone: Literal["project_manager", "student"] = "project_manager"


class ResumeResponse(BaseModel):
    markdown: str
