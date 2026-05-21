import os
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb import Collection

_DEFAULT_PATH = os.getenv("CHROMADB_PATH", "./data/chromadb")


@lru_cache(maxsize=1)
def _client() -> chromadb.PersistentClient:
    path = Path(_DEFAULT_PATH)
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(path))


def get_or_create_collection(name: str) -> Collection:
    return _client().get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def delete_collection(name: str) -> None:
    try:
        _client().delete_collection(name)
    except Exception:
        pass


def query_collection(
    name: str,
    query_text: str,
    n_results: int = 5,
    where: dict | None = None,
) -> list[dict]:
    col = get_or_create_collection(name)
    if col.count() == 0:
        return []
    kwargs: dict = {"query_texts": [query_text], "n_results": min(n_results, col.count())}
    if where:
        kwargs["where"] = where
    result = col.query(
        include=["documents", "metadatas", "distances"],
        **kwargs,
    )
    docs = result["documents"][0]
    metas = result["metadatas"][0]
    dists = result["distances"][0]
    return [
        {"text": doc, "metadata": meta, "distance": dist}
        for doc, meta, dist in zip(docs, metas, dists)
    ]
