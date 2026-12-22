"""Policy retrieval: vector index over synthetic policy chunks with
versioned citations and explicit abstention.

Uses dense LLM embeddings when a key is configured; otherwise a
deterministic TF-IDF index so the system stays fully testable offline.
"""
import math
import re
from collections import Counter

from ..data import fixtures
from ..models import PolicyCitation
from . import llm

# Below these cosine scores we have no relevant policy → abstain honestly
_ABSTAIN_THRESHOLD = 0.15          # TF-IDF path
_ABSTAIN_THRESHOLD_DENSE = 0.60    # dense-embedding path
_TOKEN = re.compile(r"[a-z]{3,}")


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class PolicyIndex:
    """In-memory vector index — built once from the policy corpus."""

    def __init__(self, chunks: list[dict] | None = None):
        self.chunks = chunks or fixtures.POLICY_CHUNKS
        df: Counter = Counter()
        self._tf: list[Counter] = []
        for c in self.chunks:
            tf = Counter(_tokens(c["passage"]))
            self._tf.append(tf)
            df.update(tf.keys())
        n = len(self.chunks)
        self._idf = {t: math.log((1 + n) / (1 + d)) + 1 for t, d in df.items()}
        self._dense: list[list[float]] | None = None   # lazy corpus embeddings

    def _vec(self, tf: Counter) -> dict[str, float]:
        return {t: f * self._idf.get(t, 0.0) for t, f in tf.items()}

    @staticmethod
    def _cos(a: dict[str, float], b: dict[str, float]) -> float:
        dot = sum(v * b.get(t, 0.0) for t, v in a.items())
        na, nb = math.sqrt(sum(v * v for v in a.values())), math.sqrt(sum(v * v for v in b.values()))
        return dot / (na * nb) if na and nb else 0.0

    @staticmethod
    def _cos_dense(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
        return dot / (na * nb) if na and nb else 0.0

    def _search_dense(self, query: str) -> list[tuple[float, int]] | None:
        """Embedding-based ranking; None when the provider is unavailable."""
        if self._dense is None:
            self._dense = llm.embed([c["passage"] for c in self.chunks]) or []
        qv = llm.embed([query])
        if not qv or not self._dense:
            return None
        return sorted(
            ((self._cos_dense(qv[0], dv), i) for i, dv in enumerate(self._dense)),
            reverse=True)

    def _citation(self, c: dict, score: float) -> PolicyCitation:
        return PolicyCitation(
            doc_id=c["doc_id"], version=c["version"], section=c["section"],
            chunk_id=c.get("chunk_id") or f"{c['doc_id']}:{c['section']}",
            passage=c["passage"], score=round(score, 3))

    def search(self, query: str, top_k: int = 3) -> list[PolicyCitation]:
        """Return cited passages, or [] when nothing is relevant (abstain)."""
        scored = self._search_dense(query)
        threshold = _ABSTAIN_THRESHOLD_DENSE
        if scored is None:                             # offline → TF-IDF index
            qv = self._vec(Counter(_tokens(query)))
            scored = sorted(
                ((self._cos(qv, self._vec(tf)), i) for i, tf in enumerate(self._tf)),
                reverse=True,
            )
            threshold = _ABSTAIN_THRESHOLD
        out = []
        for score, i in scored[:top_k]:
            if score < threshold:
                break                                    # no grounded citation
            out.append(self._citation(self.chunks[i], score))
        return out


policy_index = PolicyIndex()
