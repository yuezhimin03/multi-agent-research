"""CLI: research / eval / replay / serve."""
from __future__ import annotations
import argparse, json
from .checkpoint import CheckpointStore
from .evaluate import run_eval
from .orchestrator import Orchestrator, replay_trace
from .server import serve

def main(argv=None):
    p = argparse.ArgumentParser(prog="multi-agent-research", description="多 Agent 研究助手（个人项目，虚构示例知识库）")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("research"); r.add_argument("question")
    r.add_argument("--checkpoint-dir", default=".checkpoints"); r.add_argument("--run-id")
    r.add_argument("--resume", action="store_true"); r.add_argument("--inject-fault", choices=["fabricated_citation"])
    r.add_argument("--json", action="store_true")
    e = sub.add_parser("eval"); e.add_argument("--out")
    rp = sub.add_parser("replay"); rp.add_argument("run_id"); rp.add_argument("--checkpoint-dir", default=".checkpoints")
    s = sub.add_parser("serve"); s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8765)
    args = p.parse_args(argv)
    if args.cmd == "research":
        result = Orchestrator(checkpoint_dir=args.checkpoint_dir, inject_fault=args.inject_fault).run(
            args.question, run_id=args.run_id, resume=args.resume)
        if args.json: print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(result["report"]); print("\n--- Critic ---")
            print(json.dumps(result["critique"], ensure_ascii=False, indent=2))
            print(f"\nrun_id={result['run_id']} revision_rounds={result['revision_rounds']}")
    elif args.cmd == "eval":
        result = run_eval(); print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f: json.dump(result, f, ensure_ascii=False, indent=2)
    elif args.cmd == "replay":
        state = CheckpointStore(args.checkpoint_dir).load(args.run_id)
        if not state: raise SystemExit(f"checkpoint not found: {args.run_id}")
        print(replay_trace(state["trace"]))
    elif args.cmd == "serve":
        serve(args.host, args.port)
if __name__ == "__main__": main()
