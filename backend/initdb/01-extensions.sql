-- 首次启动数据库时由 postgres 超级用户执行（仅一次）。
-- 启用 pgvector 扩展，供 RAG 向量检索使用。
CREATE EXTENSION IF NOT EXISTS vector;
