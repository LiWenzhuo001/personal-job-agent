"""RAG 向量层（pgvector + SQLAlchemy 2.0 异步）。

用 PostgreSQL + pgvector 实现「向量 + 关系」单库统一：
- 向量片段存放在 embeddings 表（vector 列）
- 业务数据（knowledge_files / chat_sessions / chat_messages）在同一 Postgres 库

对外接口（全异步）：
- add_documents(chunks)                 入库（kb_service 调用）
- delete_by_source / delete_by_file_id  删除（kb_service 调用）
- similarity_search(query, k)           混合检索 + 可选 cross-encoder 重排
- get_retriever()                       供 chat / resume 使用的检索器（ainvoke）
- query(text, top_k) / count()          辅助函数

说明：embedding、reranker 等阻塞调用（CPU/网络）用 asyncio.to_thread 包裹，
避免阻塞事件循环。
"""
import asyncio
import json
import time
from typing import List

from sqlalchemy import delete, func, select
from langchain_core.documents import Document

from app.config import settings
from app.core.embed import get_embeddings
from app.core.metrics import metrics
from app.core.context import get_current_user
from app.db import AsyncSessionLocal
from app.db.models import Embedding


async def add_documents(chunks: List[Document]) -> None:
    """将 LangChain Document 列表写入 pgvector（每个 chunk 的 metadata 需带 source 与 file_id）。"""
    if not chunks:
        return
    texts = [c.page_content for c in chunks]
    metas = [c.metadata for c in chunks]
    # 向量化是 CPU/网络阻塞操作，放到线程池
    vectors = await asyncio.to_thread(get_embeddings().embed_documents, texts)

    rows = []
    for text_, meta, vec in zip(texts, metas, vectors):
        extra = {k: v for k, v in meta.items() if k not in ("source", "file_id")}
        rows.append(
            Embedding(
                content=text_,
                embedding=vec,
                source=meta.get("source", "未知"),
                file_id=meta.get("file_id"),
                user_id=get_current_user(),
                meta_json=json.dumps(extra, ensure_ascii=False),
            )
        )

    async with AsyncSessionLocal() as session:
        session.add_all(rows)
        await session.commit()


async def delete_by_source(source: str) -> None:
    """按文件名删除该知识库文件产生的全部向量片段（同名文件会互相影响，推荐 delete_by_file_id）。"""
    async with AsyncSessionLocal() as session:
        await session.execute(delete(Embedding).where(Embedding.source == source))
        await session.commit()


async def delete_by_file_id(file_id: str) -> None:
    """按 file_id 精确删除该文件的全部向量片段（推荐）。"""
    async with AsyncSessionLocal() as session:
        await session.execute(delete(Embedding).where(Embedding.file_id == file_id))
        await session.commit()


def _parse_meta(r: Embedding) -> dict:
    """从 ORM 行解析 metadata，合并 meta_json 中的 page 等字段。"""
    base = {"source": r.source, "file_id": r.file_id}
    if r.meta_json:
        try:
            extra = json.loads(r.meta_json)
            base.update(extra)
        except (json.JSONDecodeError, TypeError):
            pass
    return base


async def _vector_search(session, qvec, k: int, filter_source: str = None, filter_user: str = None):
    """纯向量检索，返回 [(row, score)]。"""
    distance = Embedding.embedding.cosine_distance(qvec)
    stmt = select(Embedding, distance.label("distance")).order_by(distance)
    if filter_source:
        stmt = stmt.where(Embedding.source == filter_source)
    if filter_user:
        stmt = stmt.where(Embedding.user_id == filter_user)
    stmt = stmt.limit(k)
    result = await session.execute(stmt)
    return [(row, max(0.0, 1.0 - float(dist))) for row, dist in result.all()]


async def _fts_search(session, query: str, k: int, filter_source: str = None, filter_user: str = None):
    """全文检索（PostgreSQL FTS），返回 [(row, score)]。"""
    tsquery = func.plainto_tsquery("simple", query)
    rank = func.ts_rank(Embedding.search_vector, tsquery)
    stmt = (
        select(Embedding, rank.label("rank"))
        .where(Embedding.search_vector.op("@@")(tsquery))
        .order_by(rank.desc())
        .limit(k)
    )
    if filter_source:
        stmt = stmt.where(Embedding.source == filter_source)
    if filter_user:
        stmt = stmt.where(Embedding.user_id == filter_user)
    result = await session.execute(stmt)
    # ts_rank 范围不固定，归一化到 0~1（经验上 0.1 以上即高度相关）
    return [(row, min(1.0, float(rank_val) / 0.1)) for row, rank_val in result.all()]


def _rrf_fuse(
    vector_results: list,
    fts_results: list,
    k: int,
    rrf_c: int = 60,
) -> List[tuple]:
    """Reciprocal Rank Fusion 融合两路检索结果，返回 [(row, fused_score)] 按分数降序。"""
    scores: dict[str, float] = {}
    rows_by_id: dict[str, tuple] = {}

    for rank_idx, (row, _) in enumerate(vector_results):
        rid = row.id
        scores[rid] = scores.get(rid, 0.0) + 1.0 / (rrf_c + rank_idx + 1)
        rows_by_id[rid] = row

    for rank_idx, (row, _) in enumerate(fts_results):
        rid = row.id
        scores[rid] = scores.get(rid, 0.0) + 1.0 / (rrf_c + rank_idx + 1)
        rows_by_id[rid] = row

    fused = [(rows_by_id[rid], score) for rid, score in scores.items()]
    fused.sort(key=lambda x: x[1], reverse=True)
    return fused[:k]


async def similarity_search(query: str, k: int = None, filter_source: str = None) -> List[Document]:
    """混合检索（向量 + 全文 + RRF 融合 [+ cross-encoder 重排] + 阈值过滤）。

    当 settings.enable_hybrid_search 为 true 时执行混合检索，否则退化为纯向量检索。
    低于 settings.similarity_threshold 的结果会被过滤。
    若 settings.enable_reranker 为 true，则用 cross-encoder 对候选重新打分排序。
    返回 langchain Document（page_content + metadata，含 score、page 等元数据）。
    """
    k = k or settings.top_k
    metrics.incr("retrieval_calls")
    # 查询向量化是阻塞操作，放到线程池
    _start = time.perf_counter()
    filter_user = get_current_user()
    qvec = await asyncio.to_thread(get_embeddings().embed_query, query)

    # 需要重排时，候选池取大一点（reranker_candidate_n），否则直接取 k
    pool_n = settings.reranker_candidate_n if settings.enable_reranker else k

    async with AsyncSessionLocal() as session:
        if settings.enable_hybrid_search:
            cand_k = settings.hybrid_candidate_k
            vec_results = await _vector_search(session, qvec, cand_k, filter_source, filter_user)
            fts_results = await _fts_search(session, query, cand_k, filter_source, filter_user)
            fused = _rrf_fuse(vec_results, fts_results, pool_n, settings.rrf_k)
            vec_score_map = {r.id: s for r, s in vec_results}
            pool = []
            for row, _fused_score in fused:
                vec_score = vec_score_map.get(row.id, 0.0)
                if vec_score >= settings.similarity_threshold:
                    meta = _parse_meta(row)
                    meta["score"] = round(vec_score, 4)
                    pool.append(Document(page_content=row.content, metadata=meta))
        else:
            raw = await _vector_search(session, qvec, pool_n, filter_source, filter_user)
            pool = []
            for row, score in raw:
                if score >= settings.similarity_threshold:
                    meta = _parse_meta(row)
                    meta["score"] = round(score, 4)
                    pool.append(Document(page_content=row.content, metadata=meta))

    # Cross-encoder 重排（可选，模型推理是阻塞操作，放到线程池）；
    # 失败时回退为 RRF/向量排序截断，不影响主流程
    if settings.enable_reranker and pool:
        try:
            from app.core.rerank import rerank
            ranked = await asyncio.to_thread(rerank, query, pool, k)
            metrics.record_latency("retrieval", (time.perf_counter() - _start) * 1000)
            return ranked
        except Exception as e:  # noqa: BLE001
            print(f"[WARNING] reranker 失败，回退为原始排序：{e}")

    metrics.record_latency("retrieval", (time.perf_counter() - _start) * 1000)
    return pool[:k]


class _PGVectorRetriever:
    """兼容 langchain retriever 接口：ainvoke 返回 Document 列表（异步）。"""

    def __init__(self, k: int = None):
        self.k = k or settings.top_k

    async def ainvoke(self, query: str) -> List[Document]:
        return await similarity_search(query, k=self.k)


def get_retriever():
    """构建检索器，供 chat / resume 链路使用（异步 ainvoke）。"""
    return _PGVectorRetriever(k=settings.top_k)


async def query(text: str, top_k: int = None) -> list:
    """简单检索，返回与旧结构兼容的 dict 列表。"""
    k = top_k or settings.top_k
    docs = await similarity_search(text, k=k)
    return [
        {
            "text": d.page_content,
            "source": d.metadata.get("source", "未知"),
            "score": d.metadata.get("score", 0.0),
        }
        for d in docs
    ]


async def count() -> int:
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(func.count()).select_from(Embedding))
        return int(result.scalar_one())
