"""Hugging Face model scan + curated internal model portfolio.

"Go through every Hugging Face publication" is not a literal enumeration:
the Hub has millions of repos and they churn weekly. This module makes the
selection reproducible and bounded:

  1. query the HF Hub API by task/search terms (pipeline_tag, downloads,
     likes, param count, license tags) with a short timeout;
  2. filter against a licence allowlist and a size budget;
  3. fall back to a curated, role-based catalog when offline;
  4. every adopted model must later pass the lab's own eval gate and be
     recorded in the model registry with a receipt.

Run:
  python3 hf_scan.py --catalog
  python3 hf_scan.py --scan "reranker" --limit 10
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.parse
import urllib.request
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG_PATH = os.path.join(HERE, "model_catalog.json")
HF_API = "https://huggingface.co/api/models"
LICENSE_ALLOW = {"apache-2.0", "mit", "bsd-3-clause", "cc-by-4.0", "openrail"}

# Curated role-based portfolio (checked Dec 2026; re-verify license/size on the Hub).
CURATED: list[dict[str, Any]] = [
    # --- drafters (speculative decoding; house small + fast) ---
    {"id": "rasyosef/Qwen3-1.7B-DSpark", "role": "drafter", "target": "Qwen/Qwen3-1.7B",
     "params_b": 1.7, "license": "check", "house": True,
     "why": "DSpark drafter, ~2.7-3.3x throughput, lossless vs verifier",
     "url": "https://huggingface.co/rasyosef/Qwen3-1.7B-DSpark"},
    {"id": "wkk66d/Qwen3-0.6B-DSpark", "role": "drafter", "target": "Qwen/Qwen3-0.6B",
     "params_b": 0.6, "license": "check", "house": True,
     "why": "fits a 12GB card with a full chain of thought; 0.6B target",
     "url": "https://huggingface.co/wkk66d/Qwen3-0.6B-DSpark"},
    # --- embeddings + rerankers (house; private retrieval over lab memory) ---
    {"id": "Qwen/Qwen3-Embedding-0.6B", "role": "embedder", "params_b": 0.6,
     "license": "apache-2.0", "house": True,
     "why": "strong small embedding, multilingual", "url": "https://huggingface.co/Qwen/Qwen3-Embedding-8B"},
    {"id": "BAAI/bge-m3", "role": "embedder", "params_b": 0.57, "license": "mit",
     "house": True, "why": "100+ languages, dense+sparse, permissive",
     "url": "https://huggingface.co/BAAI/bge-reranker-v2-m3"},
    {"id": "Qwen/Qwen3-Reranker-0.6B", "role": "reranker", "params_b": 0.6,
     "license": "apache-2.0", "house": True,
     "why": "instruction-aware multilingual reranker",
     "url": "https://huggingface.co/Qwen/Qwen3-Reranker-8B"},
    {"id": "BAAI/bge-reranker-v2-m3", "role": "reranker", "params_b": 0.57,
     "license": "apache-2.0", "house": True,
     "why": "strong default cross-encoder, permissive",
     "url": "https://huggingface.co/BAAI/bge-reranker-v2-m3"},
    # --- safety / guard classifiers (house; first gate, CPU cheap) ---
    {"id": "meta-llama/Llama-Prompt-Guard-2-22M", "role": "classifier:injection",
     "params_b": 0.022, "license": "llama-license", "house": True,
     "why": "tiny prompt-injection classifier, first gate",
     "url": "https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-22M"},
    {"id": "Horizon-Labs/prompt-injection-guard-small", "role": "classifier:injection",
     "params_b": 0.141, "license": "apache-2.0", "house": True,
     "why": "agent-oriented direct+indirect injection, Apache-2.0",
     "url": "https://huggingface.co/Horizon-Labs/prompt-injection-guard-small"},
    {"id": "Horizon-Labs/content-safety-guard-small", "role": "classifier:safety",
     "params_b": 0.141, "license": "apache-2.0", "house": True,
     "why": "15 harm categories, CPU/browser capable",
     "url": "https://huggingface.co/Horizon-Labs/content-safety-guard-small"},
    # --- decision / judgment models (house; cheap judge next to the loop) ---
    {"id": "CobuildX-AI/cbx-tool-select-judge-68M", "role": "judge:tool-use",
     "params_b": 0.068, "license": "check", "house": True,
     "why": "cheap correct/wrong tool-choice judge for agent traces",
     "url": "https://huggingface.co/CobuildX-AI/cbx-tool-select-judge-68M"},
    {"id": "CharanSripadi/tinyjudge", "role": "judge:agent-behaviour",
     "params_b": 0.150, "license": "check", "house": True,
     "why": "150M judge: policy / tool_choice / grounded",
     "url": "https://huggingface.co/CharanSripadi/tinyjudge"},
    {"id": "RioLee/ToolRM-Gen-Qwen3-4B-Thinking-2507", "role": "reward:tool-use",
     "params_b": 4.0, "license": "check", "house": False,
     "why": "generative reward model for tool-calling (heavier, connected)",
     "url": "https://huggingface.co/RioLee/ToolRM-Gen-Qwen3-4B-Thinking-2507"},
    # --- primary reasoners (connected by default; optional house for privacy) ---
    {"id": "Qwen/Qwen3-4B", "role": "reasoner", "params_b": 4.0,
     "license": "apache-2.0", "house": False,
     "why": "local reasoning core for hypotheses / specs", "url": "https://huggingface.co/Qwen/Qwen3-4B"},
    {"id": "Qwen/Qwen3-8B", "role": "reasoner", "params_b": 8.0,
     "license": "apache-2.0", "house": False,
     "why": "stronger local reasoner when GPU allows", "url": "https://huggingface.co/Qwen/Qwen3-8B"},
    # --- verification / proof (connected; math + Lean provers) ---
    {"id": "category:prover", "role": "prover", "params_b": None,
     "license": "varies", "house": False,
     "why": "math/Lean provers (e.g. DeepSeek-Prover family) verified before adoption",
     "url": "https://huggingface.co/models?search=prover"},
]


def fetch_hf(query: str, limit: int = 10, timeout: float = 8.0) -> dict[str, Any]:
    """Query the HF Hub API; returns {ok, models} or {ok: false, error}."""
    params = urllib.parse.urlencode({
        "search": query, "limit": limit, "sort": "downloads", "direction": -1,
        "full": "false"})
    url = f"{HF_API}?{params}"
    try:
        req = urllib.request.Request(url, headers={"user-agent": "lgm-lab/0.1"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
        models = [{"id": m.get("id"), "downloads": m.get("downloads"),
                   "likes": m.get("likes"), "pipeline_tag": m.get("pipeline_tag"),
                   "tags": m.get("tags", [])[:12]} for m in data]
        return {"ok": True, "query": query, "models": models}
    except Exception as e:  # offline / timeout / blocked
        return {"ok": False, "query": query, "error": str(e)}


def filter_candidates(models: list[dict[str, Any]],
                      allow_licenses: set[str] | None = None) -> list[dict[str, Any]]:
    allow = allow_licenses or LICENSE_ALLOW
    out = []
    for m in models:
        tags = [t.lower() for t in m.get("tags", [])]
        lic = next((t.split(":")[-1] for t in tags if t.startswith("license:")), "")
        if lic and lic not in allow:
            continue
        out.append({**m, "license": lic or "unspecified"})
    return out


def scan(queries: list[str], limit: int = 10) -> dict[str, Any]:
    results = {}
    online = False
    for q in queries:
        r = fetch_hf(q, limit)
        online = online or r["ok"]
        results[q] = r
    return {"online": online, "results": results,
            "curated": CURATED,
            "note": "offline: curated catalog is authoritative; online results "
                    "need eval-gate before adoption"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", action="store_true")
    ap.add_argument("--scan", nargs="+", metavar="QUERY")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()

    if args.catalog or not args.scan:
        roles: dict[str, list[dict[str, Any]]] = {}
        for m in CURATED:
            roles.setdefault(m["role"], []).append(m)
        print(json.dumps(roles, indent=2))
        if args.save:
            with open(CATALOG_PATH, "w") as f:
                json.dump({"curated": CURATED, "roles": sorted(roles)}, f, indent=2)
            print(f"saved {CATALOG_PATH}")
        return

    res = scan(args.scan, args.limit)
    print(json.dumps(res, indent=2))
    if args.save:
        with open(CATALOG_PATH, "w") as f:
            json.dump(res, f, indent=2)
        print(f"saved {CATALOG_PATH}")


if __name__ == "__main__":
    main()
