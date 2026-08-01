"""API 集成测试（基于 FastAPI TestClient，复用真实 PostgreSQL）。

覆盖：健康检查、指标端点、知识库上传/列表/删除、可选鉴权。
聊天/简历生成等需调用 LLM 的接口不在此处测（留给人工/评测脚本）。

注意：kb 上传的后台索引任务会真实调用 embedding，测试中以 no-op 替身避免
外部依赖与耗时；仅验证接口契约（上传即时返回、列表可见、删除生效）。
"""

import io

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch):
    # 替身：跳过真实 embedding 索引，仅验证接口链路
    async def fake_indexing(*args, **kwargs):
        return None

    import app.api.knowledge as kb_api

    monkeypatch.setattr(kb_api.kb_service, "run_indexing", fake_indexing)

    from app.main import app

    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in ("ok", "degraded")
    assert "database" in body


def test_metrics(client):
    r = client.get("/metrics")
    assert r.status_code == 200
    body = r.json()
    assert "counters" in body and "latency" in body
    assert "uptime_seconds" in body


def test_kb_upload_list_delete(client):
    content = "测试知识库条目：熟悉 Java 与 Spring Boot 后端开发。".encode("utf-8")
    files = {"file": ("test_upload.txt", io.BytesIO(content), "text/plain")}
    up = client.post("/api/kb/upload", files=files)
    assert up.status_code == 200
    data = up.json()
    assert data["code"] == 0
    fid = data["data"]["id"]

    lst = client.get("/api/kb/files").json()
    ids = [f["id"] for f in lst["data"]]
    assert fid in ids

    dele = client.delete(f"/api/kb/files/{fid}")
    assert dele.status_code == 200
    lst2 = client.get("/api/kb/files").json()
    assert fid not in [f["id"] for f in lst2["data"]]


def test_kb_upload_rejects_bad_type(client):
    content = b"x"
    files = {"file": ("evil.exe", io.BytesIO(content), "application/octet-stream")}
    r = client.post("/api/kb/upload", files=files)
    assert r.status_code == 400


def test_resume_generate_contract(client, monkeypatch):
    """仅校验结构化字段存在（生成本身仍走真实 LLM，失败则跳过以免依赖外部）。"""
    from app.services import resume_service

    async def fake_generate(req):
        md = "# 测试\n## 基本信息\n- 张三\n## 专业技能\n- Java\n"
        docs = []
        return md, docs

    monkeypatch.setattr(resume_service, "generate_resume", fake_generate)

    r = client.post(
        "/api/resume/generate",
        json={"target_role": "Java后端", "target_company": "", "tone": "student"},
    )
    assert r.status_code == 200
    d = r.json()["data"]
    assert "markdown" in d and "structured" in d
    assert any(s["category"] == "skills" for s in d["structured"]["sections"])
