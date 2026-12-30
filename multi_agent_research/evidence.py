"""Evidence store and citation validation. Citation [n] maps 1:1 to evidence entry n."""
from __future__ import annotations
import re, threading

CITATION_RE = re.compile(r"\[(\d+)\]")

class EvidenceStore:
    def __init__(self): self.items = []; self._lock = threading.Lock(); self._seen = {}
    def add(self, doc_id, title, snippet, score, subtask=""):
        key = (doc_id, snippet)
        with self._lock:
            if key in self._seen: return self._seen[key]
            idx = len(self.items) + 1
            item = {"index": idx, "evidence_id": f"E{idx}", "doc_id": doc_id, "title": title,
                    "snippet": snippet, "score": score, "subtask": subtask}
            self.items.append(item); self._seen[key] = item; return item
    def to_list(self): return list(self.items)
    @classmethod
    def from_list(cls, items):
        store = cls()
        for it in items:
            store.items.append(it); store._seen[(it["doc_id"], it["snippet"])] = it
        return store

def extract_citations(text): return [int(x) for x in CITATION_RE.findall(text or "")]

def validate_citations(text, evidence):
    cited = extract_citations(text); valid_idx = {e["index"] for e in evidence}
    fabricated = sorted({c for c in cited if c not in valid_idx})
    valid = [c for c in cited if c in valid_idx]
    sentences = [s for s in (text or "").splitlines() if len(s.strip()) > 8
                 and not s.strip().startswith(("#", ">"))]
    cited_sentences = [s for s in sentences if CITATION_RE.search(s)]
    return {
        "cited": cited, "fabricated": fabricated,
        "validity_rate": (len(valid) / len(cited)) if cited else 0.0,
        "coverage_rate": (len(cited_sentences) / len(sentences)) if sentences else 0.0,
        "unique_cited": sorted(set(valid)),
        "evidence_count": len(evidence),
    }
