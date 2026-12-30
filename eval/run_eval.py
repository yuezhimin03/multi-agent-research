"""Run evaluation and write eval/results.json."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from multi_agent_research.evaluate import run_eval
if __name__ == "__main__":
    result = run_eval()
    out = pathlib.Path(__file__).parent / "results.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
