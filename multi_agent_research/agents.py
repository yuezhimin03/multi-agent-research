"""Planner / Researcher / Writer / Critic agents (deterministic offline; LLM hook optional)."""
from __future__ import annotations
import re
from .dag import DAG, TaskNode
from .evidence import extract_citations, validate_citations

class Planner:
    name = "Planner"
    def plan(self, question: str) -> DAG:
        dag = DAG()
        dag.add(TaskNode("t1-scope", "界定研究范围", "scope", self.name, query=question))
        dag.add(TaskNode("t2-core", "核心方案与证据", "research", "Researcher", deps=["t1-scope"],
                         query=f"{question} 方案 包括 部署 使用"))
        dag.add(TaskNode("t3-effect", "效果与数据", "research", "Researcher", deps=["t1-scope"],
                         query=f"{question} 下降 提升 百分之 结果 达到"))
        dag.add(TaskNode("t4-risk", "风险与局限", "research", "Researcher", deps=["t1-scope"],
                         query=f"{question} 风险 局限 不能 未"))
        dag.add(TaskNode("t5-write", "带引用成文", "write", "Writer",
                         deps=["t2-core", "t3-effect", "t4-risk"]))
        dag.add(TaskNode("t6-critic", "审查引用与覆盖", "critic", "Critic", deps=["t5-write"]))
        dag.validate(); return dag

class Researcher:
    name = "Researcher"
    def __init__(self, registry, evidence): self.registry, self.evidence = registry, evidence
    FOCUS = {"t2-core": "方案 包括 部署 使用 结合", "t3-effect": "下降 提升 百分之 达到 缩短 保持",
             "t4-risk": "风险 局限 不能 未 误差"}
    def research(self, node):
        hits = self.registry.call("kb_search", agent=self.name, query=node.query, top_k=2,
                                  focus=self.FOCUS.get(node.id))
        added = []
        for h in hits:
            item = self.evidence.add(h["doc_id"], h["title"], h["snippet"], h["score"], subtask=node.id)
            added.append(item["index"])
        return {"subtask": node.title, "query": node.query, "evidence_indices": added,
                "hits": [{"doc_id": h["doc_id"], "title": h["title"], "score": h["score"]} for h in hits]}

class Writer:
    name = "Writer"
    def __init__(self, llm=None, inject_fault=None): self.llm, self.inject_fault = llm, inject_fault
    def write(self, question, research_results, evidence):
        lines = [f"# 研究报告：{question}", "",
                 "> 说明：本报告基于虚构示例知识库生成，为个人项目演示，结论不代表真实世界事实。", ""]
        for res in research_results:
            lines.append(f"## {res['subtask']}")
            idxs = res.get("evidence_indices", [])
            if not idxs:
                lines.append("未检索到相关证据，该部分结论缺失，需补充资料。")
            for idx in idxs:
                ev = next((e for e in evidence if e["index"] == idx), None)
                if ev: lines.append(f"证据显示：{ev['snippet'].rstrip('。')}。[{idx}]")
            lines.append("")
        lines.append("## 结论")
        if evidence:
            first = evidence[0]
            lines.append(f"综合以上证据，该主题已有初步方案与量化结果，但仍需结合风险与局限审慎判断。[{first['index']}]")
        if self.inject_fault == "fabricated_citation":
            lines.append("另有研究称效率提升了百分之九十九。[99]")
        if self.llm is not None:
            _ = self.llm.generate(f"为研究报告写一句话摘要：{question}")  # hook; mock is deterministic
        return "\n".join(lines)
    def revise(self, report, issues, evidence):
        text = report
        valid = {e["index"] for e in evidence}
        # Drop sentences carrying fabricated citations.
        kept = []
        for line in text.splitlines():
            cites = extract_citations(line)
            if cites and any(c not in valid for c in cites): continue
            kept.append(line)
        text = "\n".join(kept)
        # If coverage is low, append an evidence-backed summary sentence.
        if any(i["type"] == "low_coverage" for i in issues) and evidence:
            ev = evidence[0]
            text += f"\n补充说明：以上结论均来自所引证据片段。[{ev['index']}]\n"
        return text

class Critic:
    name = "Critic"
    CONTRADICTION_PAIRS = [("提升", "下降"), ("增加", "减少"), ("改善", "恶化")]
    def review(self, report, evidence, subtask_titles=None):
        issues = []
        stats = validate_citations(report, evidence)
        if stats["fabricated"]:
            issues.append({"type": "fabricated_citation", "severity": "high",
                           "detail": f"引用编号 {stats['fabricated']} 不存在于证据库",
                           "suggestion": "删除伪造引用或补充真实证据"})
        if stats["coverage_rate"] < 0.5:
            issues.append({"type": "low_coverage", "severity": "medium",
                           "detail": f"引用覆盖率 {stats['coverage_rate']:.2f} 低于 0.50",
                           "suggestion": "为无引用论断补证据或删改"})
        # Unsupported numbers: percentages in report absent from all evidence snippets.
        ev_text = " ".join(e["snippet"] for e in evidence)
        for num in sorted(set(re.findall(r"百分之[零一二三四五六七八九十百点]+", report))):
            if num not in ev_text:
                issues.append({"type": "unsupported_number", "severity": "high",
                               "detail": f"数字「{num}」未出现在任何证据片段中",
                               "suggestion": "核对数字来源或删除"})
        for title in (subtask_titles or []):
            if title not in report:
                issues.append({"type": "missing_subtask", "severity": "medium",
                               "detail": f"子任务「{title}」未在报告中覆盖",
                               "suggestion": "补充该子任务章节"})
        # Contradiction scan across evidence snippets.
        for a, b in self.CONTRADICTION_PAIRS:
            docs_a = {e["doc_id"] for e in evidence if a in e["snippet"]}
            docs_b = {e["doc_id"] for e in evidence if b in e["snippet"]}
            overlap = docs_a & docs_b
            # Same doc mentioning both directions is normal (e.g. time down, rate up); only flag
            # when the report asserts one direction while evidence for that doc says the other.
            if overlap and a in report and b not in report:
                issues.append({"type": "possible_contradiction", "severity": "low",
                               "detail": f"证据同时含「{a}」与「{b}」，报告只提「{a}」",
                               "suggestion": "核对方向性表述是否完整"})
        return {"passed": not any(i["severity"] == "high" for i in issues),
                "issues": issues, "citation_stats": stats}
