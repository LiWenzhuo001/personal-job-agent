"""RAG 向量层（pgvector + SQLAlchemy）。

用 PostgreSQL + pgvector 替换原 Chroma，实现「向量 + 关系」单库统一：
- 向量片段存放在 embeddings 表（vector 列）
- 业务数据（knowledge_files / chat_sessions / chat_messages）在同一 Postgres 库

对外保持与原 Chroma 版本一致的接口：
- add_documents(chunks)        入库（由 kb_service 调用）
- delete_by_source(source)     按文件名删除（由 kb_service 调用）
- similarity_search(query, k)  混合检索，返回 langchain Document（含 score、page 等元数据）
- get_retriever()              供 chat / resume 链路使用的检索器
- query(text, top_k) / count() 兼容旧结构的辅助函数
"""
import json
from typing import List

from sqlalchemy import func
from langchain_core.documents import Document

from app.config import settings
from app.core.embed import get_embeddings
from app.db import SessionLocal
from app.db.models import Embedding


def add_documents(chunks: List[Document]) -> None:
    """将 LangChain Document 列表写入 pgvector。

    每个 chunk 的 metadata 里需带 source（文件名）与 file_id。
    """
    if not chunks:
        return
    texts = [c.page_content for c in chunks]
    metas = [c.metadata for c in chunks]
    vectors = get_embeddings().embed_documents(texts)

    rows = []
    for text, meta, vec in zip(texts, metas, vectors):
        extra = {k: v for k, v in meta.items() if k not in ("source", "file_id")}
        rows.append(
            Embedding(
                content=text,
                embedding=vec,
                source=meta.get("source", "未知"),
                file_id=meta.get("file_id"),
                meta_json=json.dumps(extra, ensure_ascii=False),
            )
        )

    db = SessionLocal()
    try:
        db.add_all(rows)
        db.commit()
    finally:
        db.close()


def delete_by_source(source: str) -> None:
    """按文件名删除该知识库文件产生的全部向量片段。

    注意：同名文件会互相影响，推荐使用 delete_by_file_id。
    """
    db = SessionLocal()
    try:
        db.query(Embedding).filter(Embedding.source == source).delete()
        db.commit()
    finally:
        db.close()


def delete_by_file_id(file_id: str) -> None:
    """按 file_id 精确删除该文件的全部向量片段（推荐）。"""
    db = SessionLocal()
    try:
        db.query(Embedding).filter(Embedding.file_id == file_id).delete()
        db.commit()
    finally:
        db.close()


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


def _vector_search(db, qvec, k: int, filter_source: str = None):
    """纯向量检索，返回 [(row, score)]。"""
    distance = Embedding.embedding.cosine_distance(qvec)
    stmt = db.query(Embedding, distance.label("distance")).order_by(distance)
    if filter_source:
        stmt = stmt.filter(Embedding.source == filter_source)
    rows = stmt.limit(k).all()
    return [(r, max(0.0, 1.0 - float(dist))) for r, dist in rows]


def _fts_search(db, query: str, k: int, filter_source: str = None):
    """全文检索（PostgreSQL FTS），返回 [(row, score)]。"""
    tsquery = func.plainto_tsquery("simple", query)
    rank = func.ts_rank(Embedding.search_vector, tsquery)
    stmt = (
        db.query(Embedding, rank.label("rank"))
        .filter(Embedding.search_vector.op("@@")(tsquery))
        .order_by(rank.desc())
    )
    if filter_source:
        stmt = stmt.filter(Embedding.source == filter_source)
    rows = stmt.limit(k).all()
    # ts_rank 范围不固定，归一化到 0~1（经验上 0.1 以上即高度相关）
    return [(r, min(1.0, float(rank_val) / 0.1)) for r, rank_val in rows]


def _rrf_fuse(
    vector_results: list,
    fts_results: list,
    k: int,
    rrf_c: int = 60,
) -> List[tuple]:
    """Reciprocal Rank Fusion 融合两路检索结果。

    返回 [(row, fused_score)]，按 fused_score 降序排列。
    """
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


def similarity_search(query: str, k: int = None, filter_source: str = None) -> List[Document]:
    """混合检索（向量 + 全文 + RRF 融合 [+ cross-encoder 重排] + 阈值过滤）。

    当 settings.enable_hybrid_search 为 true 时执行混合检索，否则退化为纯向量检索。
    低于 settings.similarity_threshold 的结果会被过滤。
    若 settings.enable_reranker 为 true，则用 cross-encoder 对候选重新打分排序。
    返回 langchain Document（page_content + metadata，含 score、page 等元数据）。
    """
    k = k or settings.top_k
    qvec = get_embeddings().embed_query(query)

    # 需要重排时，候选池取大一点（reranker_candidate_n），否则直接取 k
    pool_n = settings.reranker_candidate_n if settings.enable_reranker else k

    db = SessionLocal()
    try:
        if settings.enable_hybrid_search:
            cand_k = settings.hybrid_candidate_k
            vec_results = _vector_search(db, qvec, cand_k, filter_source)
            fts_results = _fts_search(db, query, cand_k, filter_source)
            fused = _rrf_fuse(vec_results, fts_results, pool_n, settings.rrf_k)
            # fused score 是 RRF 分数，同时取向量相似度作为展示分数
            vec_score_map = {r.id: s for r, s in vec_results}
            pool = []
            for row, _fused_score in fused:
                vec_score = vec_score_map.get(row.id, 0.0)
                if vec_score >= settings.similarity_threshold:
                    meta = _parse_meta(row)
                    meta["score"] = round(vec_score, 4)
                    pool.append(Document(page_content=row.content, metadata=meta))
        else:
            raw = _vector_search(db, qvec, pool_n, filter_source)
            pool = []
            for row, score in raw:
                if score >= settings.similarity_threshold:
                    meta = _parse_meta(row)
                    meta["score"] = round(score, 4)
                    pool.append(Document(page_content=row.content, metadata=meta))
    finally:
        db.close()

    # Cross-encoder 重排（可选）；失败时回退为 RRF/向量排序截断，不影响主流程
    if settings.enable_reranker and pool:
        try:
            from app.core.rerank import rerank
            return rerank(query, pool, k)
        except Exception as e:  # noqa: BLE001
            print(f"[WARNING] reranker 失败，回退为原始排序：{e}")

    return pool[:k]


class _PGVectorRetriever:
    """兼容 langchain retriever 接口（invoke 返回 Document 列表）。"""

    def __init__(self, k: int = None):
        self.k = k or settings.top_k

    def invoke(self, query: str) -> List[Document]:
        return similarity_search(query, k=self.k)


def get_retriever():
    """构建检索器，供 chat / resume 链路使用。"""
    return _PGVectorRetriever(k=settings.top_k)


def query(text: str, top_k: int = None) -> list:
    """简单检索，返回与旧结构兼容的 dict 列表。"""
    k = top_k or settings.top_k
    docs = similarity_search(text, k=k)
    return [
        {
            "text": d.page_content,
            "source": d.metadata.get("source", "未知"),
            "score": d.metadata.get("score", 0.0),
        }
        for d in docs
    ]


def count() -> int:
    db = SessionLocal()
    try:
        return db.query(Embedding).count()
    finally:
        db.close()
