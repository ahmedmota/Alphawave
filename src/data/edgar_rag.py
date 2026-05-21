"""
SEC filing chunking + embedding pipeline.

Chunks 10-K sections into 512-token segments (128-token overlap),
embeds with OpenAI text-embedding-3-small, and stores in ChromaDB.
"""

import asyncio
import hashlib
import os
from dataclasses import dataclass

import tiktoken
from loguru import logger
from openai import AsyncOpenAI

from src.data.edgar import download_sections
from src.db.vector import delete_collection, get_or_create_collection

_CHUNK_TOKENS = 512
_OVERLAP_TOKENS = 128
_EMBED_MODEL = "text-embedding-3-small"
_EMBED_BATCH_SIZE = 100  # OpenAI max is 2048, but keep batches reasonable


def _get_encoder() -> tiktoken.Encoding:
    return tiktoken.get_encoding("cl100k_base")


def chunk_text(text: str, chunk_size: int = _CHUNK_TOKENS, overlap: int = _OVERLAP_TOKENS) -> list[str]:
    """Split text into token-bounded chunks with overlap."""
    enc = _get_encoder()
    tokens = enc.encode(text)
    chunks: list[str] = []
    start = 0
    while start < len(tokens):
        end = min(start + chunk_size, len(tokens))
        chunk_tokens = tokens[start:end]
        chunks.append(enc.decode(chunk_tokens))
        if end == len(tokens):
            break
        start += chunk_size - overlap
    return chunks


def _collection_name(ticker: str) -> str:
    return f"{ticker.lower()}_sec"


def _chunk_id(ticker: str, accession_no: str, section_label: str, chunk_index: int) -> str:
    raw = f"{ticker}|{accession_no}|{section_label}|{chunk_index}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


async def _embed_batch(client: AsyncOpenAI, texts: list[str]) -> list[list[float]]:
    response = await client.embeddings.create(model=_EMBED_MODEL, input=texts)
    return [item.embedding for item in response.data]


@dataclass
class IngestResult:
    ticker: str
    form: str
    sections_ingested: int
    chunks_stored: int
    collection_name: str


async def ingest_ticker(ticker: str, form: str = "10-K", force: bool = False) -> IngestResult:
    """
    Download SEC filing, chunk, embed, and store in ChromaDB.

    If the collection already has documents and force=False, skips re-ingestion.
    """
    ticker = ticker.upper()
    col_name = _collection_name(ticker)
    col = get_or_create_collection(col_name)

    if col.count() > 0 and not force:
        logger.info(f"{ticker} {form} already ingested ({col.count()} chunks); skipping")
        return IngestResult(
            ticker=ticker,
            form=form,
            sections_ingested=0,
            chunks_stored=col.count(),
            collection_name=col_name,
        )

    if force and col.count() > 0:
        logger.info(f"{ticker} {form} force re-ingest — clearing collection")
        delete_collection(col_name)
        col = get_or_create_collection(col_name)

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")

    client = AsyncOpenAI(api_key=api_key)

    logger.info(f"{ticker} {form} downloading sections …")
    sections = await download_sections(ticker, form)
    logger.info(f"{ticker} {form} {len(sections)} sections downloaded")

    all_ids: list[str] = []
    all_texts: list[str] = []
    all_metas: list[dict] = []

    for section_label, section_text, accession_no in sections:
        chunks = chunk_text(section_text)
        for i, chunk in enumerate(chunks):
            chunk_id = _chunk_id(ticker, accession_no, section_label, i)
            all_ids.append(chunk_id)
            all_texts.append(chunk)
            all_metas.append(
                {
                    "ticker": ticker,
                    "form": form,
                    "section": section_label,
                    "accession_no": accession_no,
                    "chunk_index": i,
                    "total_chunks": len(chunks),
                }
            )

    logger.info(f"{ticker} {form} {len(all_texts)} chunks — embedding in batches …")

    all_embeddings: list[list[float]] = []
    for batch_start in range(0, len(all_texts), _EMBED_BATCH_SIZE):
        batch = all_texts[batch_start : batch_start + _EMBED_BATCH_SIZE]
        embeddings = await _embed_batch(client, batch)
        all_embeddings.extend(embeddings)
        logger.debug(f"{ticker} embedded batch {batch_start}–{batch_start + len(batch)}")

    col.add(
        ids=all_ids,
        documents=all_texts,
        embeddings=all_embeddings,
        metadatas=all_metas,
    )

    logger.info(f"{ticker} {form} stored {len(all_ids)} chunks in '{col_name}'")
    return IngestResult(
        ticker=ticker,
        form=form,
        sections_ingested=len(sections),
        chunks_stored=len(all_ids),
        collection_name=col_name,
    )
