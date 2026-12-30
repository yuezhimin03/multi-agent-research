import threading, time, unittest
from multi_agent_research.dag import DAG, DAGExecutor, TaskNode, CycleError, InterruptedRun

def node(nid, deps=None): return TaskNode(nid, nid, "research", "Researcher", deps=deps or [])

class TestDAG(unittest.TestCase):
    def test_topo_order_respects_deps(self):
        dag = DAG(); dag.add(node("c", ["b"])); dag.add(node("b", ["a"])); dag.add(node("a"))
        self.assertEqual(dag.topo_sort(), ["a", "b", "c"])
    def test_cycle_detected(self):
        dag = DAG(); dag.add(node("a", ["b"])); dag.add(node("b", ["a"]))
        with self.assertRaises(CycleError): dag.validate()
    def test_self_cycle_detected(self):
        dag = DAG(); dag.add(node("a", ["a"]))
        with self.assertRaises(CycleError): dag.validate()
    def test_unknown_dependency(self):
        dag = DAG(); dag.add(node("a", ["ghost"]))
        with self.assertRaises(ValueError): dag.validate()
    def test_duplicate_node_rejected(self):
        dag = DAG(); dag.add(node("a"))
        with self.assertRaises(ValueError): dag.add(node("a"))
    def test_layers_parallel_group(self):
        dag = DAG(); dag.add(node("a")); dag.add(node("b", ["a"])); dag.add(node("c", ["a"])); dag.add(node("d", ["b", "c"]))
        self.assertEqual(dag.layers(), [["a"], ["b", "c"], ["d"]])
    def test_parallel_execution_concurrency(self):
        dag = DAG(); dag.add(node("root"))
        for i in range(3): dag.add(node(f"w{i}", ["root"]))
        active, peak, lock = [0], [0], threading.Lock()
        def handler(n):
            with lock: active[0] += 1; peak[0] = max(peak[0], active[0])
            time.sleep(0.15)
            with lock: active[0] -= 1
            return n.id
        DAGExecutor(dag, handler, max_workers=3).run()
        self.assertGreaterEqual(peak[0], 2)
        self.assertTrue(all(n.status == "completed" for n in dag.nodes.values()))
    def test_retry_then_success(self):
        dag = DAG(); dag.add(node("a")); calls = [0]
        def flaky(n):
            calls[0] += 1
            if calls[0] < 3: raise RuntimeError("boom")
            return "ok"
        DAGExecutor(dag, flaky, max_retries=2).run()
        self.assertEqual(dag.nodes["a"].status, "completed"); self.assertEqual(calls[0], 3)
    def test_failure_skips_dependents(self):
        dag = DAG(); dag.add(node("a")); dag.add(node("b", ["a"])); dag.add(node("c"))
        def handler(n):
            if n.id == "a": raise RuntimeError("always")
            return n.id
        DAGExecutor(dag, handler, max_retries=1).run()
        self.assertEqual(dag.nodes["a"].status, "failed")
        self.assertEqual(dag.nodes["b"].status, "skipped")
        self.assertEqual(dag.nodes["c"].status, "completed")
    def test_attempts_recorded(self):
        dag = DAG(); dag.add(node("a"))
        DAGExecutor(dag, lambda n: (_ for _ in ()).throw(RuntimeError("x")), max_retries=2).run()
        self.assertEqual(dag.nodes["a"].attempts, 3)
    def test_stop_after_raises(self):
        dag = DAG(); dag.add(node("a")); dag.add(node("b", ["a"]))
        with self.assertRaises(InterruptedRun):
            DAGExecutor(dag, lambda n: n.id, stop_after=1).run()
if __name__ == "__main__": unittest.main()
