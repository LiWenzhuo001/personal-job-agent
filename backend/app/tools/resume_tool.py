from typing import List, Optional
from langchain_core.tools import tool
from app.services.resume_service import retrieve_resume_docs, generate_resume_markdown


@tool("generate_resume")
async def generate_resume(
    target_role: str,
    target_company: str = "",
    emphasize_skills: Optional[List[str]] = None,
    tone: str = "project_manager",
) -> str:
    """Generate a tailored resume given a target role and company.
    Call this when the user explicitly asks to create, write, or make a resume.
    Inputs: target_role (required), target_company (optional),
    emphasize_skills (optional list), tone (project_manager or student)."""
    instruction = (
        f"Generate a resume for the role '{target_role}'"
        f"{' at ' + target_company if target_company else ''}"
    )
    docs = await retrieve_resume_docs(instruction, k=12)
    return await generate_resume_markdown(instruction, docs, tone)
