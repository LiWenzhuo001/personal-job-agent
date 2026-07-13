import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.config import settings
from app.api import chat, knowledge, resume


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.chroma_persist_dir, exist_ok=True)
    os.makedirs(settings.raw_dir, exist_ok=True)
    yield


app = FastAPI(title="李文卓求职 Agent", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

app.include_router(chat.router, prefix="/api")
app.include_router(knowledge.router, prefix="/api")
app.include_router(resume.router, prefix="/api")


@app.get("/health")
def health():
    return {"status": "ok", "message": "个人求职 Agent 服务正常"}
