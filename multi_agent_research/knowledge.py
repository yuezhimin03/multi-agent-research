"""Self-built BM25 knowledge base over a fictional sample corpus (labelled as such)."""
from __future__ import annotations
import json, math, re
from collections import Counter
from pathlib import Path

DATA = Path(__file__).parent / "data" / "knowledge.json"

def tokenize(text: str):
    text = text.lower()
    words = re.findall(r"[a-z0-9]+", text)
    han = re.findall(r"[\u4e00-\u9fff]", text)
    bigrams = ["".join(han[i:i+2]) for i in range(len(han) - 1)]
    return words + han + bigrams

class KnowledgeBase:
    def __init__(self, docs=None):
        self.docs = docs if docs is not None else json.loads(DATA.read_text(encoding="utf-8"))["docs"]
        self._tokens = [tokenize(d["title"] + " " + d["content"]) for d in self.docs]
        self._tf = [Counter(t) for t in self._tokens]
        self._len = [len(t) or 1 for t in self._tokens]
        self.avg_len = sum(self._len) / max(len(self._len), 1)
        df = Counter()
        for tf in self._tf:
            for term in tf: df[term] += 1
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
    def search(self, query: str, top_k=3, k1=1.5, b=0.75, focus=None):
        q = Counter(tokenize(query)); scored = []
        for i, doc in enumerate(self.docs):
            score = 0.0
            for term, qc in q.items():
                tf = self._tf[i].get(term, 0)
                if not tf: continue
                denom = tf + k1 * (1 - b + b * self._len[i] / self.avg_len)
                score += self.idf.get(term, 0.0) * tf * (k1 + 1) / denom * min(qc, 3)
            if score > 0: scored.append((score, doc))
        scored.sort(key=lambda x: -x[0])
        if scored: scored = [x for x in scored if x[0] >= 0.45 * scored[0][0]]
        return [{"doc_id": d["id"], "title": d["title"], "score": round(s, 4),
                 "snippet": self._snippet(d["content"], focus or query), "fictional": d.get("fictional", True)}
                for s, d in scored[:top_k]]
    def _snippet(self, content, query, width=160):
        terms = [t for t in tokenize(query) if len(t) >= 2]
        best, best_score = content[:width], -1.0
        for sent in re.split(r"(?<=[。！？])", content):
            if not sent.strip(): continue
            score = sum(self.idf.get(t, 1.0) for t in set(terms) if t in sent)
            if score > best_score: best, best_score = sent.strip(), score
        return best[:width]
    def read(self, doc_id):
        for d in self.docs:
            if d["id"] == doc_id: return dict(d)
        raise KeyError(f"unknown doc {doc_id}")
