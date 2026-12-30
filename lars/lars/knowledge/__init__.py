"""Ingest curated Markdown docs into a RAG-ready corpus, and query it."""

from .base import KnowledgeBase, default_corpus_path, format_hits
from .ingest import Chunk, Source, chunk_document, clean_markdown, ingest

__all__ = [
    "clean_markdown",
    "chunk_document",
    "ingest",
    "Source",
    "Chunk",
    "KnowledgeBase",
    "default_corpus_path",
    "format_hits",
]
