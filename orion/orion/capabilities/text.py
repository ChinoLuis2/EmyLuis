"""Text capabilities: extractive summary, keyword extraction, readability stats.

All dependency-free. They share a small tokenizer and a term-frequency model so
their behaviour is predictable and testable.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from ..core.capability import Capability

_WORD = re.compile(r"[A-Za-zÀ-ÿ0-9]+")
_SENT = re.compile(r"(?<=[.!?])\s+")

# A compact multilingual stop-word set (English + Spanish) — enough to keep
# keyword/summary output focused without pulling in a dependency.
_STOP = set("""
a an the and or but if then else of to in on at by for with from as is are was were
be been being this that these those it its his her their our your my we you they he she
not no yes do does did done have has had will would can could should may might must i me
el la los las un una unos unas y o pero si de a en por para con sin sobre entre que como
es son era eran ser sido su sus tu tus mi mis nos vos ellos ellas lo le les del al se
no sí muy más menos este esta estos estas eso esa ese esas esos
""".split())


def _tokens(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def _content_tokens(text: str) -> list[str]:
    return [t for t in _tokens(text) if t not in _STOP and len(t) > 2]


def _sentences(text: str) -> list[str]:
    parts = [s.strip() for s in _SENT.split(text.strip()) if s.strip()]
    return parts or ([text.strip()] if text.strip() else [])


def summarize(params: dict) -> dict:
    text = params.get("text", "")
    n = max(1, int(params.get("sentences", 3)))
    sents = _sentences(text)
    if len(sents) <= n:
        return {"summary": " ".join(sents), "sentences": sents, "reduced": False}
    freq = Counter(_content_tokens(text))
    if not freq:
        chosen = sents[:n]
    else:
        peak = max(freq.values())
        norm = {w: c / peak for w, c in freq.items()}
        scored = []
        for i, s in enumerate(sents):
            toks = _content_tokens(s)
            score = sum(norm.get(t, 0.0) for t in toks) / (len(toks) or 1)
            scored.append((score, i, s))
        top = sorted(scored, reverse=True)[:n]
        chosen = [s for _, _, s in sorted(top, key=lambda t: t[1])]  # original order
    return {"summary": " ".join(chosen), "sentences": chosen, "reduced": True}


def keywords(params: dict) -> dict:
    text = params.get("text", "")
    n = max(1, int(params.get("limit", 10)))
    toks = _content_tokens(text)
    counts = Counter(toks)
    total = sum(counts.values()) or 1
    ranked = [{"term": w, "count": c, "weight": round(c / total, 4)}
              for w, c in counts.most_common(n)]
    return {"keywords": ranked}


def text_stats(params: dict) -> dict:
    text = params.get("text", "")
    words = _tokens(text)
    sents = _sentences(text)
    uniq = len(set(words))
    wc = len(words)
    sc = len(sents) or 1
    # Average word length as a light readability proxy.
    avg_wlen = round(sum(len(w) for w in words) / (wc or 1), 2)
    return {
        "characters": len(text),
        "words": wc,
        "sentences": len(sents),
        "unique_words": uniq,
        "lexical_diversity": round(uniq / (wc or 1), 3),
        "avg_words_per_sentence": round(wc / sc, 2),
        "avg_word_length": avg_wlen,
    }


def register_text(orch) -> list[str]:
    caps = [
        Capability("summarize", "Extractive summary of a block of text.",
                   summarize, intents=("summarize", "summary", "resumir", "resumen", "tldr")),
        Capability("keywords", "Extract the most salient terms from text.",
                   keywords, intents=("keywords", "terms", "palabras clave", "tags", "topics")),
        Capability("text_stats", "Word/sentence counts and readability stats.",
                   text_stats, intents=("stats", "count words", "readability", "estadisticas", "legibilidad")),
    ]
    for c in caps:
        orch.register(c)
    return [c.name for c in caps]
