import tempfile, unittest
from multi_agent_research.agents import Critic, Planner
from multi_agent_research.dag import InterruptedRun
from multi_agent_research.evaluate import load_cases, run_eval
from multi_agent_research.evidence import EvidenceStore
from multi_agent_research.llm import MockLLM, get_llm
from multi_agent_research.orchestrator import Orchestrator, replay_trace

Q = "星桥市智慧交通试点如何改善拥堵，效果和风险是什么？"

class TestAgents(unittest.TestCase):
    def test_planner_dag_shape(self):
        dag = Planner().plan(Q)
        self.assertEqual(len(dag.nodes), 6)
        self.assertEqual(set(dag.layers()[1]), {"t2-core", "t3-effect", "t4-risk"})
    def test_critic_detects_fabricated_citation(self):
        s = EvidenceStore(); s.add("d1", "t", "真实片段百分之十", 1.0)
        r = Critic().review("论断内容。[99]", s.to_list())
        self.assertFalse(r["passed"])
        self.assertTrue(any(i["type"] == "fabricated_citation" for i in r["issues"]))
    def test_critic_detects_unsupported_number(self):
        s = EvidenceStore(); s.add("d1", "t", "真实片段百分之十", 1.0)
        r = Critic().review("效率提升百分之九十九。[1]", s.to_list())
        self.assertTrue(any(i["type"] == "unsupported_number" for i in r["issues"]))
    def test_critic_detects_missing_subtask(self):
        s = EvidenceStore(); s.add("d1", "t", "片段", 1.0)
        r = Critic().review("核心方案与证据\n论断。[1]", s.to_list(), ["核心方案与证据", "风险与局限"])
        self.assertTrue(any(i["type"] == "missing_subtask" for i in r["issues"]))
    def test_critic_passes_clean_report(self):
        s = EvidenceStore(); s.add("d1", "t", "下降百分之十", 1.0)
        r = Critic().review("核心方案与证据\n下降百分之十。[1]", s.to_list(), ["核心方案与证据"])
        self.assertTrue(r["passed"])
    def test_mock_llm_deterministic(self):
        self.assertEqual(MockLLM().generate("x"), MockLLM().generate("x"))
    def test_default_llm_is_mock_without_optin(self):
        self.assertEqual(get_llm(prefer_real=False).name, "mock-offline")

class TestOrchestrator(unittest.TestCase):
    def test_end_to_end_research(self):
        r = Orchestrator().run(Q)
        self.assertIn("研究报告", r["report"]); self.assertTrue(r["critique"]["passed"])
        self.assertTrue(all(n["status"] == "completed" for n in r["dag"]))
        self.assertGreaterEqual(len(r["evidence"]), 1)
        self.assertEqual(r["critique"]["citation_stats"]["fabricated"], [])
    def test_revision_round_fixes_fabricated_citation(self):
        r = Orchestrator(inject_fault="fabricated_citation").run(Q)
        self.assertGreaterEqual(r["revision_rounds"], 1)
        self.assertNotIn("[99]", r["report"]); self.assertTrue(r["critique"]["passed"])
    def test_checkpoint_resume_does_not_rerun_completed(self):
        with tempfile.TemporaryDirectory() as td:
            first = Orchestrator(checkpoint_dir=td)
            with self.assertRaises(InterruptedRun):
                first.run(Q, run_id="resume-test", stop_after=2)
            done_before = list(first.executed_nodes)
            second = Orchestrator(checkpoint_dir=td)
            r = second.run(Q, run_id="resume-test", resume=True)
            self.assertTrue(set(done_before).isdisjoint(set(second.executed_nodes)),
                            f"re-ran completed nodes: {done_before} vs {second.executed_nodes}")
            self.assertTrue(all(n["status"] == "completed" for n in r["dag"]))
            self.assertIn("研究报告", r["report"])
    def test_trace_and_replay(self):
        r = Orchestrator().run(Q)
        agents = {e["agent"] for e in r["trace"]}
        self.assertTrue({"Planner", "Researcher", "Writer", "Critic"} <= agents)
        text = replay_trace(r["trace"]); self.assertIn("Planner", text)
    def test_tool_trace_present(self):
        r = Orchestrator().run(Q)
        self.assertTrue(any(t["tool"] == "kb_search" for t in r["tool_trace"]))
    def test_eval_cases_at_least_10(self): self.assertGreaterEqual(len(load_cases()), 10)
    def test_eval_metrics(self):
        s = run_eval()["summary"]
        self.assertEqual(s["n_cases"], 10)
        self.assertEqual(s["subtask_completion_rate"], 1.0)
        self.assertEqual(s["citation_validity_rate"], 1.0)
        self.assertGreaterEqual(s["critic_fault_detection_rate"], 0.9)
        self.assertGreaterEqual(s["expected_doc_retrieval_rate"], 0.9)
if __name__ == "__main__": unittest.main()
