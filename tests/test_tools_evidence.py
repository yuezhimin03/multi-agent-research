import time, unittest
from multi_agent_research.evidence import EvidenceStore, extract_citations, validate_citations
from multi_agent_research.knowledge import KnowledgeBase
from multi_agent_research.tools import (ToolRegistry, ToolPermissionError, ToolTimeoutError,
                                        build_default_registry, safe_calculate)

class TestTools(unittest.TestCase):
    def setUp(self): self.kb = KnowledgeBase(); self.reg = build_default_registry(self.kb)
    def test_kb_has_at_least_8_fictional_docs(self):
        self.assertGreaterEqual(len(self.kb.docs), 8)
        self.assertTrue(all(d["fictional"] for d in self.kb.docs))
    def test_bm25_finds_relevant_doc(self):
        hits = self.reg.call("kb_search", query="星桥市智慧交通拥堵信号灯", top_k=2)
        self.assertEqual(hits[0]["doc_id"], "doc-traffic")
    def test_doc_read(self):
        doc = self.reg.call("doc_read", doc_id="doc-water"); self.assertIn("漏损", doc["content"])
    def test_doc_read_unknown(self):
        with self.assertRaises(KeyError): self.reg.call("doc_read", doc_id="nope")
    def test_calculator_basic(self): self.assertEqual(safe_calculate("(3+4)*2**3"), 56)
    def test_calculator_rejects_call(self):
        with self.assertRaises(ValueError): safe_calculate("__import__('os').system('x')")
    def test_calculator_rejects_name(self):
        with self.assertRaises(ValueError): safe_calculate("x+1")
    def test_web_fetch_denied_by_default(self):
        with self.assertRaises(ToolPermissionError):
            self.reg.call("web_fetch", url="https://example.com")
    def test_unknown_tool(self):
        with self.assertRaises(KeyError): self.reg.call("nope")
    def test_tool_timeout(self):
        reg = ToolRegistry(); reg.register("slow", lambda: time.sleep(1), timeout=0.05)
        with self.assertRaises(ToolTimeoutError): reg.call("slow")
    def test_tool_trace_recorded(self):
        self.reg.call("calculator", agent="Researcher", expression="1+2")
        self.assertEqual(self.reg.trace[-1]["tool"], "calculator")
        self.assertEqual(self.reg.trace[-1]["status"], "ok")
    def test_tool_trace_records_errors(self):
        with self.assertRaises(ToolPermissionError): self.reg.call("web_fetch", url="https://example.com")
        self.assertTrue(self.reg.trace[-1]["status"].startswith("error"))

class TestEvidence(unittest.TestCase):
    def test_dedup_same_snippet(self):
        s = EvidenceStore(); a = s.add("d1", "t", "片段", 1.0); b = s.add("d1", "t", "片段", 1.0)
        self.assertEqual(a["index"], b["index"]); self.assertEqual(len(s.items), 1)
    def test_extract_citations(self): self.assertEqual(extract_citations("a[1] b[23]"), [1, 23])
    def test_validate_fabricated(self):
        s = EvidenceStore(); s.add("d1", "t", "片段内容足够长", 1.0)
        stats = validate_citations("论断内容足够长。[1] 另一论断。[99]", s.to_list())
        self.assertEqual(stats["fabricated"], [99]); self.assertEqual(stats["validity_rate"], 0.5)
    def test_validate_coverage(self):
        s = EvidenceStore(); s.add("d1", "t", "片段", 1.0)
        stats = validate_citations("有引用的论断行。[1]\n没有引用的论断行内容。", s.to_list())
        self.assertEqual(stats["coverage_rate"], 0.5)
if __name__ == "__main__": unittest.main()
