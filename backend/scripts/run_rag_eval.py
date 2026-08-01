"""RAG 检索质量离线评测脚本。

用法：
    cd backend
    ../.venv/Scripts/python.exe scripts/run_rag_eval.py [--topk 5] [--eval tests/rag_eval.json]

逻辑：对评测集中每条 query 调用 similarity_search（混合检索 + 阈值 + 重排），
检查期望来源文件是否出现在 top-k 召回中，输出逐条命中与整体命中率。

依赖：已运行的 PostgreSQL + 已入库的知识库 + 可用的 embedding（API 或本地）。
"""

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


async def main(topk: int, eval_path: str):
    from app.core.rag import similarity_search

    with open(eval_path, "r", encoding="utf-8") as f:
        cases = json.load(f)

    print(f"RAG 评测：共 {len(cases)} 条，top_k={topk}\n" + "=" * 56)
    hits = 0
    for i, case in enumerate(cases, 1):
        query = case["query"]
        expect = set(case.get("expect_source", []))
        try:
            docs = await similarity_search(query, k=topk)
        except Exception as e:  # noqa: BLE001
            print(f"[{i}] ❌ 检索异常：{e}")
            continue
        got = [d.metadata.get("source", "未知") for d in docs]
        hit = bool(expect & set(got))
        hits += 1 if hit else 0
        status = "✅" if hit else "❌"
        print(f"[{i}] {status} {query}")
        print(f"     期望: {sorted(expect)}")
        print(f"     召回: {got[:topk]}")

    rate = hits / len(cases) if cases else 0.0
    print("=" * 56)
    print(f"命中率：{hits}/{len(cases)} = {rate:.0%}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--topk", type=int, default=5)
    parser.add_argument(
        "--eval",
        default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "rag_eval.json"),
    )
    args = parser.parse_args()
    asyncio.run(main(args.topk, args.eval))
