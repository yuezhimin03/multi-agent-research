"""LLM abstraction. Default: deterministic offline mock. Optional DeepSeek via env var only.

The API key is read ONLY from the DEEPSEEK_API_KEY environment variable and is
never logged, stored, or written to disk by this module.
"""
from __future__ import annotations
import hashlib, json, os, urllib.request

class MockLLM:
    name = "mock-offline"
    def generate(self, prompt: str) -> str:
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:8]
        return f"[mock:{digest}] 基于所给证据的确定性离线生成。"

class DeepSeekLLM:
    name = "deepseek"
    def __init__(self, api_key=None, model=None, base_url="https://api.deepseek.com", timeout=30):
        self._key = api_key or os.environ.get("DEEPSEEK_API_KEY", "")
        if not self._key: raise ValueError("DEEPSEEK_API_KEY is not set")
        self.model = model or os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
        self.base_url = base_url.rstrip("/"); self.timeout = timeout
    def generate(self, prompt: str) -> str:
        body = json.dumps({"model": self.model,
                           "messages": [{"role": "user", "content": prompt}],
                           "temperature": 0.2}).encode("utf-8")
        req = urllib.request.Request(self.base_url + "/chat/completions", data=body, method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]

def get_llm(prefer_real=False):
    """Real DeepSeek only when explicitly requested AND a key is present; else mock."""
    if prefer_real and os.environ.get("DEEPSEEK_API_KEY"):
        return DeepSeekLLM()
    return MockLLM()
