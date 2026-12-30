"""Built-in capabilities: API discovery, persistent memory, knowledge search.

These wrap Orion's own bundled modules (no external dependencies) and are always
available. Handlers take a single ``params`` dict so the orchestrator can treat
every capability uniformly.
"""

from __future__ import annotations

from ..apis_catalog import search as api_search, stats as api_stats
from ..knowledge import KnowledgeBase
from ..memory import MemoryStore
from ..core.capability import Capability


def _api_handler(params: dict):
    return {
        "stats": api_stats(),
        "results": api_search(
            category=params.get("category") or None,
            auth=params.get("auth") or None,
            keyword=params.get("keyword") or params.get("query") or None,
            https_only=params.get("https_only", True),
            limit=int(params.get("limit", 15)),
        ),
    }


def register_builtin(orch) -> list[str]:
    store = MemoryStore(orch.settings.memory_dir)
    kb = KnowledgeBase(orch.settings.knowledge_corpus)

    def remember(p: dict):
        return store.remember(
            p["text"], kind=p.get("kind", "note"),
            origin=p.get("origin", "user"), tags=p.get("tags", []),
        ).to_dict()

    def recall(p: dict):
        return [e.to_dict() for e in store.recall(p["query"], limit=int(p.get("limit", 5)))]

    def search_knowledge(p: dict):
        return kb.search(p["query"], limit=int(p.get("limit", 5)), repo=p.get("repo") or None)

    def forget(p: dict):
        removed = store.forget(p["id"])
        return {"id": p["id"], "removed": removed}

    caps = [
        Capability(
            name="discover_apis",
            description="Discover free external APIs by keyword, category and auth type.",
            intents=("api", "apis", "external data", "integration", "endpoint", "weather", "service"),
            handler=_api_handler,
        ),
        Capability(
            name="remember",
            description="Save a durable memory (note or standing intent).",
            intents=("remember", "save", "note", "memorize", "store"),
            handler=remember,
        ),
        Capability(
            name="recall",
            description="Recall the most relevant saved memories for a query.",
            intents=("recall", "remember", "memory", "what did i", "my notes"),
            handler=recall,
        ),
        Capability(
            name="search_knowledge",
            description="Search the technical knowledge corpus (curated docs).",
            intents=("knowledge", "docs", "how to", "explain", "learn", "what is", "design"),
            handler=search_knowledge,
        ),
        Capability(
            name="forget",
            description="Delete a saved memory by its id.",
            intents=("forget", "delete memory", "olvidar", "borrar nota"),
            handler=forget,
        ),
    ]
    for c in caps:
        orch.register(c)
    return [c.name for c in caps]
