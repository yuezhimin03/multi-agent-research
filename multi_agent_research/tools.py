"""Tool registry with permissions, timeouts and a call trace."""
from __future__ import annotations
import ast, operator, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout

class ToolPermissionError(PermissionError): pass
class ToolTimeoutError(TimeoutError): pass

class ToolRegistry:
    def __init__(self, allowed_permissions=("read", "compute")):
        self.tools = {}; self.trace = []; self._lock = threading.Lock()
        self.allowed = set(allowed_permissions)
    def register(self, name, func, permission="read", timeout=5.0, description=""):
        self.tools[name] = {"func": func, "permission": permission, "timeout": timeout, "description": description}
    def call(self, name, agent="unknown", **kwargs):
        if name not in self.tools: raise KeyError(f"unknown tool {name}")
        spec = self.tools[name]
        started = time.time(); status, result_summary = "ok", ""
        try:
            if spec["permission"] not in self.allowed:
                raise ToolPermissionError(f"tool {name} requires permission '{spec['permission']}' (not granted)")
            with ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(spec["func"], **kwargs)
                try: result = fut.result(timeout=spec["timeout"])
                except FutTimeout: raise ToolTimeoutError(f"tool {name} timed out after {spec['timeout']}s")
            result_summary = str(result)[:160]
            return result
        except Exception as e:
            status = f"error:{type(e).__name__}"; result_summary = str(e)[:160]; raise
        finally:
            with self._lock:
                self.trace.append({"seq": len(self.trace) + 1, "tool": name, "agent": agent,
                    "args": {k: str(v)[:80] for k, v in kwargs.items()}, "status": status,
                    "duration_ms": round((time.time() - started) * 1000, 2), "result_summary": result_summary})

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
def safe_calculate(expression: str):
    """AST-whitelist arithmetic evaluator; rejects names, calls, attributes, etc."""
    tree = ast.parse(expression, mode="eval")
    def ev(node):
        if isinstance(node, ast.Expression): return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)): return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 12: raise ValueError("exponent too large")
            return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS: return _OPS[type(node.op)](ev(node.operand))
        raise ValueError(f"disallowed expression element: {type(node).__name__}")
    return ev(tree)

def build_default_registry(kb, allow_web=False):
    reg = ToolRegistry(allowed_permissions=("read", "compute") + (("network",) if allow_web else ()))
    reg.register("kb_search", lambda query, top_k=3, focus=None: kb.search(query, top_k=top_k, focus=focus),
                 permission="read", timeout=5, description="BM25 知识库检索")
    reg.register("doc_read", lambda doc_id: kb.read(doc_id), permission="read", timeout=5, description="读取文档全文")
    reg.register("calculator", lambda expression: safe_calculate(expression),
                 permission="compute", timeout=2, description="安全算术求值")
    def web_fetch(url):
        with urllib.request.urlopen(url, timeout=5) as r:  # only reachable with network permission
            return r.read(20000).decode("utf-8", "ignore")
    reg.register("web_fetch", web_fetch, permission="network", timeout=6,
                 description="网页抓取（默认关闭，需显式授予 network 权限）")
    return reg
