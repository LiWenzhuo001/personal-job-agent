"""Pydantic 请求/响应模型——前后端数据契约。

所有 API 入参与出参均在此定义，包括：
- ChatRequest / ChatResponse：问答请求与响应
- KBFileInfo：知识库文件信息
- ResumeRequest / ResumeResponse：简历生成
- ResumeExportRequest：简历导出
"""

from typing import List, Optional, Literal
from pydantic import BaseModel


# ===== 问答 / 角色扮演 =====
class ChatRequest(BaseModel):
    message: str
    role: Literal["project_manager", "student"] = "project_manager"
    history: Optional[List[dict]] = None  # [{"role": "user/assistant", "content": ""}]
    session_id: Optional[str] = None  # 会话 ID，不传则服务端新建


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


class ResumeExportRequest(BaseModel):
    """导出请求：直接传入已生成的 markdown，不再重新调用 LLM。"""
    markdown: str
    target_role: str = "简历"


# ===== LangGraph 简历 Agent（检索→起草→事实核查→人工确认→定稿）=====
class ResumeAgentRequest(BaseModel):
    instruction: str  # 自由形式的制作要求，如"帮我生成一份面向阿里的 Java 后端简历"
    role: Literal["project_manager", "student"] = "project_manager"


class ResumeConfirmRequest(BaseModel):
    thread_id: str  # start_resume_agent 返回的 thread_id
    edited_markdown: str = ""  # 用户确认后的修改稿；留空表示直接采用草稿
