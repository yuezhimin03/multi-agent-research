"""DAG definition, cycle detection, topological scheduling, parallel executor with retry/skip."""
from __future__ import annotations
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, asdict
from typing import Callable

class CycleError(ValueError): pass
class InterruptedRun(RuntimeError): pass

@dataclass
class TaskNode:
    id: str
    title: str
    kind: str
    agent: str
    deps: list = field(default_factory=list)
    status: str = "pending"  # pending|running|completed|failed|skipped
    attempts: int = 0
    result: object = None
    error: str = ""
    query: str = ""
    def to_dict(self): return asdict(self)
    @classmethod
    def from_dict(cls, d): return cls(**d)

class DAG:
    def __init__(self): self.nodes = {}
    def add(self, node: TaskNode):
        if node.id in self.nodes: raise ValueError(f"duplicate node {node.id}")
        self.nodes[node.id] = node; return node
    def validate(self):
        for n in self.nodes.values():
            for d in n.deps:
                if d not in self.nodes: raise ValueError(f"unknown dependency {d} for {n.id}")
        # DFS cycle detection with path for a readable error
        state, stack = {}, []
        def visit(nid):
            state[nid] = 1; stack.append(nid)
            for d in self.nodes[nid].deps:
                if state.get(d) == 1:
                    i = stack.index(d); raise CycleError("cycle detected: " + " -> ".join(stack[i:] + [d]))
                if state.get(d, 0) == 0: visit(d)
            stack.pop(); state[nid] = 2
        for nid in self.nodes:
            if state.get(nid, 0) == 0: visit(nid)
        return True
    def topo_sort(self):
        self.validate()
        indeg = {nid: 0 for nid in self.nodes}; children = {nid: [] for nid in self.nodes}
        for n in self.nodes.values():
            for d in n.deps: indeg[n.id] += 1; children[d].append(n.id)
        queue = sorted([k for k, v in indeg.items() if v == 0]); out = []
        while queue:
            cur = queue.pop(0); out.append(cur)
            for c in sorted(children[cur]):
                indeg[c] -= 1
                if indeg[c] == 0: queue.append(c); queue.sort()
        return out
    def layers(self):
        order = self.topo_sort(); depth = {}
        for nid in order:
            deps = self.nodes[nid].deps
            depth[nid] = 0 if not deps else max(depth[d] for d in deps) + 1
        result = []
        for nid in order:
            while len(result) <= depth[nid]: result.append([])
            result[depth[nid]].append(nid)
        return result
    def ready(self):
        return [n for n in self.nodes.values() if n.status == "pending"
                and all(self.nodes[d].status == "completed" for d in n.deps)]
    def blocked_by_failure(self):
        return [n for n in self.nodes.values() if n.status == "pending"
                and any(self.nodes[d].status in ("failed", "skipped") for d in n.deps)]
    def to_dict(self): return [self.nodes[k].to_dict() for k in self.topo_sort()] if self.nodes else []
    @classmethod
    def from_dict(cls, items):
        dag = cls()
        for d in items: dag.add(TaskNode.from_dict(d))
        return dag

class DAGExecutor:
    """Parallel executor: ready nodes run in a thread pool; failures retry, then dependents skip."""
    def __init__(self, dag: DAG, handler: Callable, max_workers=4, max_retries=2,
                 on_node_done=None, stop_after=None, retry_backoff=0.01):
        self.dag, self.handler = dag, handler
        self.max_workers, self.max_retries = max_workers, max_retries
        self.on_node_done, self.stop_after = on_node_done, stop_after
        self.retry_backoff = retry_backoff
        self._completed_this_run = 0
    def _run_one(self, node):
        last = None
        for attempt in range(1, self.max_retries + 2):
            node.attempts = attempt; node.status = "running"
            try:
                node.result = self.handler(node); node.status = "completed"; node.error = ""
                return node
            except Exception as e:  # noqa: BLE001 - recorded on node
                last = e
                if attempt <= self.max_retries: time.sleep(self.retry_backoff * attempt)
        node.status = "failed"; node.error = f"{type(last).__name__}: {last}"
        return node
    def run(self):
        self.dag.validate()
        while True:
            for n in self.dag.blocked_by_failure():
                n.status = "skipped"; n.error = "skipped: dependency failed"
                if self.on_node_done: self.on_node_done(n)
            ready = self.dag.ready()
            if not ready: break
            with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                futures = {pool.submit(self._run_one, n): n for n in ready}
                interrupt = False
                for fut in as_completed(futures):
                    node = fut.result()
                    if self.on_node_done: self.on_node_done(node)
                    if node.status == "completed":
                        self._completed_this_run += 1
                        if self.stop_after and self._completed_this_run >= self.stop_after:
                            interrupt = True  # drain current parallel batch so checkpoints stay consistent
                if interrupt:
                    raise InterruptedRun(f"interrupted after {self._completed_this_run} nodes (simulated)")
            # loop: newly-ready nodes (next layer) or termination
        return self.dag
