"""Cross-encoder 重排器（懒加载单例）。

在召回（向量 + 全文 RRF 融合）得到候选之后，用 cross-encoder（如 BAAI/bge-reranker-base）
对每个 (query, 文档) 逐对重新打相关分并排序，纠正纯向量/关键词召回的排序错误。

设计要点：
- 懒加载单例：首次调用时才下载/加载模型（模型较大，避免启动即占用内存）。
- 分数归一化：cross-encoder 输出的是 logit（可能为负或 >1），用 sigmoid 压到 0~1，
  保证前端"百分比"展示合理；同时把原向量分保留到 metadata['vector_score']。
- 仅在 settings.enable_reranker 为 true 时由 rag.similarity_search 调用。
"""
import math

from app.config import settings

_model = None


def get_reranker():
    """懒加载 CrossEncoder 单例（首次调用时加载/下载模型）。"""
    global _model
    if _model is None:
        from sentence_transformers import CrossEncoder

        _model = CrossEncoder(settings.reranker_model)
    return _model


def _sigmoid(x: float) -> float:
    # 数值稳定的 sigmoid
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    ex = math.exp(x)
    return ex / (1.0 + ex)


def rerank(query: str, docs, top_k: int):
    """按 query 对 docs（langchain Document 列表）重排，返回 top_k。

    每篇文档的 metadata['score'] 会被替换为 sigmoid 后的重排分（0~1），
    原召回分保留到 metadata['vector_score']，并标记 metadata['reranked']=True。
    """
    if not docs:
        return docs
    model = get_reranker()
    pairs = [[query, d.page_content] for d in docs]
    logits = model.predict(pairs)
    for d, logit in zip(docs, logits):
        d.metadata["vector_score"] = d.metadata.get("score", 0.0)
        d.metadata["score"] = round(_sigmoid(float(logit)), 4)
        d.metadata["reranked"] = True
    docs.sort(key=lambda d: d.metadata["score"], reverse=True)
    return docs[:top_k]
