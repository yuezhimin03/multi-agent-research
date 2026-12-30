"""Evaluation over the fictional 10-question set + Critic detection on seeded faults."""
from __future__ import annotations
import json
from pathlib import Path
from .agents import Critic
from .evidence import validate_citations
from .orchestrator import Orchestrator

CASES = Path(__file__).parent / "data" / "eval_cases.json"

def load_cases(): return json.loads(CASES.read_text(encoding="utf-8"))["cases"]

def run_eval(cases=None):
    cases = cases or load_cases(); rows = []
    for case in cases:
        result = Orchestrator().run(case["question"])
        nodes = result["dag"]
        done = sum(1 for n in nodes if n["status"] == "completed")
        stats = validate_citations(result["report"], result["evidence"])
        kw_hit = sum(1 for k in case["expected_keywords"] if k in result["report"])
        doc_hit = any(e["doc_id"] == case["expected_doc"] for e in result["evidence"])
        rows.append({"id": case["id"], "question": case["question"],
                     "subtask_completion": done / len(nodes) if nodes else 0,
                     "citation_coverage": round(stats["coverage_rate"], 4),
                     "citation_validity": round(stats["validity_rate"], 4),
                     "keyword_hit_rate": kw_hit / len(case["expected_keywords"]),
                     "expected_doc_retrieved": doc_hit,
                     "critic_passed": result["critique"]["passed"]})
    # Critic detection: seed a fabricated citation + unsupported number into each clean report.
    detected = 0
    for case in cases:
        result = Orchestrator().run(case["question"])
        faulty = result["report"] + "\n另有研究称效率提升了百分之九十九。[99]"
        review = Critic().review(faulty, result["evidence"])
        if any(i["type"] in ("fabricated_citation", "unsupported_number") for i in review["issues"]):
            detected += 1
    def avg(key): return round(sum(r[key] for r in rows) / len(rows), 4) if rows else 0
    return {"cases": rows, "summary": {
        "n_cases": len(rows), "subtask_completion_rate": avg("subtask_completion"),
        "citation_coverage_rate": avg("citation_coverage"),
        "citation_validity_rate": avg("citation_validity"),
        "keyword_hit_rate": avg("keyword_hit_rate"),
        "expected_doc_retrieval_rate": round(sum(r["expected_doc_retrieved"] for r in rows) / len(rows), 4),
        "critic_fault_detection_rate": round(detected / len(cases), 4) if cases else 0,
        "note": "虚构知识库与虚构评测集，仅验证系统机制，不代表真实世界效果"}}
