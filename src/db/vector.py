import os
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb import Collection

_DEFAULT_PATH = os.getenv("CHROMADB_PATH", "./data/chromadb")
_EMBED_MODEL = "text-embedding-3-small"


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


def _embed_query(text: str) -> list[float] | None:
    """Embed a query string with OpenAI if key is available, else return None."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    from openai import OpenAI  # sync client — only for query-time convenience
    client = OpenAI(api_key=api_key)
    response = client.embeddings.create(model=_EMBED_MODEL, input=[text])
    return response.data[0].embedding


def query_collection(
    name: str,
    query_text: str,
    n_results: int = 5,
    where: dict | None = None,
) -> list[dict]:
    col = get_or_create_collection(name)
    if col.count() == 0:
        return []

    n = min(n_results, col.count())
    embedding = _embed_query(query_text)

    kwargs: dict = {"n_results": n, "include": ["documents", "metadatas", "distances"]}
    if embedding is not None:
        kwargs["query_embeddings"] = [embedding]
    else:
        kwargs["query_texts"] = [query_text]
    if where:
        kwargs["where"] = where

    result = col.query(**kwargs)
    docs = result["documents"][0]
    metas = result["metadatas"][0]
    dists = result["distances"][0]
    return [
        {"text": doc, "metadata": meta, "distance": dist}
        for doc, meta, dist in zip(docs, metas, dists)
    ]
