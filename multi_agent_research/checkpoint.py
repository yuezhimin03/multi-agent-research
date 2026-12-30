"""JSON checkpoint store: one file per run, atomic replace, resume without re-running done nodes."""
from __future__ import annotations
import json, os, threading
from pathlib import Path

class CheckpointStore:
    def __init__(self, directory):
        self.dir = Path(directory); self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
    def _path(self, run_id): return self.dir / f"{run_id}.json"
    def save(self, run_id, state: dict):
        with self._lock:
            tmp = self._path(run_id).with_suffix(".tmp")
            tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self._path(run_id))
    def load(self, run_id):
        p = self._path(run_id)
        if not p.exists(): return None
        return json.loads(p.read_text(encoding="utf-8"))
    def exists(self, run_id): return self._path(run_id).exists()
