"""Orchestrator: Planner DAG -> parallel Researcher -> Writer -> Critic -> revision rounds.

Every completed node is checkpointed (JSON). Re-running with the same run_id and
resume=True restores completed nodes/evidence/trace and does not re-execute them.
"""
from __future__ import annotations
import hashlib, threading, time
from .agents import Planner, Researcher, Writer, Critic
from .checkpoint import CheckpointStore
from .dag import DAG, DAGExecutor, TaskNode
from .evidence import EvidenceStore
from .knowledge import KnowledgeBase
from .llm import get_llm
from .tools import build_default_registry

class Orchestrator:
    def __init__(self, kb=None, checkpoint_dir=None, llm=None, inject_fault=None,
                 max_workers=4, max_retries=2, max_revision_rounds=2, allow_web=False):
        self.kb = kb or KnowledgeBase()
        self.evidence = EvidenceStore()
        self.registry = build_default_registry(self.kb, allow_web=allow_web)
        self.planner, self.critic = Planner(), Critic()
        self.researcher = Researcher(self.registry, self.evidence)
        self.writer = Writer(llm=llm or get_llm(), inject_fault=inject_fault)
        self.store = CheckpointStore(checkpoint_dir) if checkpoint_dir else None
        self.max_workers, self.max_retries = max_workers, max_retries
        self.max_revision_rounds = max_revision_rounds
        self.trace = []; self._lock = threading.Lock(); self._seq = 0
        self.executed_nodes = []  # nodes actually executed in this process (resume proof)
    # ---- trace -------------------------------------------------------------
    def _trace(self, agent, action, inp, out):
        with self._lock:
            self._seq += 1
            self.trace.append({"seq": self._seq, "ts": round(time.time(), 3), "agent": agent,
                               "action": action, "input_summary": str(inp)[:160],
                               "output_summary": str(out)[:200]})
    # ---- node handlers -------------------------------------------------------
    def _handler(self, question, dag):
        def handle(node):
            self.executed_nodes.append(node.id)
            if node.kind == "scope":
                self._trace("Planner", "scope", question, node.title)
                return {"scope": question, "subtasks": [n.title for n in dag.nodes.values() if n.kind == "research"]}
            if node.kind == "research":
                result = self.researcher.research(node)
                self._trace("Researcher", node.id, node.query, result["hits"])
                return result
            if node.kind == "write":
                research = [dag.nodes[d].result for d in node.deps]
                report = self.writer.write(question, research, self.evidence.to_list())
                self._trace("Writer", node.id, f"{len(research)} subtasks", report[:120])
                return {"report": report}
            if node.kind == "revise":
                prev_report = dag.nodes[node.deps[0]].result["report"] if "report" in (dag.nodes[node.deps[0]].result or {}) \
                    else self._current_report(dag)
                critique = self._latest_critique(dag)
                report = self.writer.revise(prev_report, critique["issues"], self.evidence.to_list())
                self._trace("Writer", node.id, critique["issues"], report[:120])
                return {"report": report}
            if node.kind == "critic":
                report = self._current_report(dag)
                titles = [n.title for n in dag.nodes.values() if n.kind == "research"]
                result = self.critic.review(report, self.evidence.to_list(), titles)
                self._trace("Critic", node.id, f"evidence={len(self.evidence.items)}", result["issues"] or "passed")
                return result
            raise ValueError(f"unknown node kind {node.kind}")
        return handle
    @staticmethod
    def _current_report(dag):
        for nid in reversed(dag.topo_sort()):
            r = dag.nodes[nid].result
            if isinstance(r, dict) and "report" in r: return r["report"]
        return ""
    @staticmethod
    def _latest_critique(dag):
        for nid in reversed(dag.topo_sort()):
            n = dag.nodes[nid]
            if n.kind == "critic" and isinstance(n.result, dict): return n.result
        return {"passed": True, "issues": []}
    # ---- main run ------------------------------------------------------------
    def run(self, question, run_id=None, resume=False, stop_after=None):
        run_id = run_id or "run-" + hashlib.sha256(question.encode()).hexdigest()[:12]
        dag = None
        if resume and self.store and self.store.exists(run_id):
            state = self.store.load(run_id)
            dag = DAG.from_dict(state["nodes"])
            for n in dag.nodes.values():
                if n.status == "running": n.status = "pending"  # was in-flight at interruption
            self.evidence = EvidenceStore.from_list(state["evidence"])
            self.researcher.evidence = self.evidence
            self.trace = state.get("trace", []); self._seq = len(self.trace)
            self.registry.trace = state.get("tool_trace", [])
            self._trace("Orchestrator", "resume", run_id,
                        f"restored {sum(1 for n in dag.nodes.values() if n.status=='completed')} completed nodes")
        else:
            dag = self.planner.plan(question)
            self._trace("Planner", "plan", question, dag.topo_sort())
        def checkpoint(_node=None):
            if self.store:
                self.store.save(run_id, {"run_id": run_id, "question": question,
                    "nodes": dag.to_dict(), "evidence": self.evidence.to_list(),
                    "trace": self.trace, "tool_trace": self.registry.trace})
        executor = DAGExecutor(dag, self._handler(question, dag), max_workers=self.max_workers,
                               max_retries=self.max_retries, on_node_done=checkpoint, stop_after=stop_after)
        executor.run(); checkpoint()
        # Revision rounds driven by Critic.
        rounds = 0
        while rounds < self.max_revision_rounds:
            critique = self._latest_critique(dag)
            if critique.get("passed", True): break
            rounds += 1
            prev_critic = [n for n in dag.nodes.values() if n.kind == "critic"][-1]
            rev_id, crit_id = f"t7-revise-{rounds}", f"t8-critic-{rounds}"
            if rev_id not in dag.nodes:
                dag.add(TaskNode(rev_id, f"修订轮次{rounds}", "revise", "Writer", deps=[prev_critic.id]))
                dag.add(TaskNode(crit_id, f"复审轮次{rounds}", "critic", "Critic", deps=[rev_id]))
            self._trace("Orchestrator", "revision_round", rounds, critique["issues"])
            DAGExecutor(dag, self._handler(question, dag), max_workers=self.max_workers,
                        max_retries=self.max_retries, on_node_done=checkpoint).run()
            checkpoint()
        critique = self._latest_critique(dag)
        return {"run_id": run_id, "question": question, "report": self._current_report(dag),
                "dag": dag.to_dict(), "layers": dag.layers(), "evidence": self.evidence.to_list(),
                "critique": critique, "revision_rounds": rounds, "trace": self.trace,
                "tool_trace": self.registry.trace, "executed_nodes": list(self.executed_nodes)}

def replay_trace(trace):
    """Human-readable step-by-step replay ordered by sequence."""
    lines = []
    for ev in sorted(trace, key=lambda x: x["seq"]):
        lines.append(f"[{ev['seq']:02d}] {ev['agent']} · {ev['action']}\n"
                     f"     in : {ev['input_summary']}\n     out: {ev['output_summary']}")
    return "\n".join(lines)
