"""Web tools: fetch (readable text + cache) and search (DuckDuckGo HTML).

Network may be blocked; every failure is returned as {ok: false, error}
instead of raising, so the agent degrades gracefully.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import urllib.parse
import urllib.request
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")


def _strip_html(raw: str) -> tuple[str, str]:
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
    title = html.unescape(title_m.group(1)).strip() if title_m else ""
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return title, text


def fetch(url: str, root: str = DEFAULT_ROOT, timeout: float = 12.0,
          max_chars: int = 6000) -> dict[str, Any]:
    cache_path = os.path.join(root, "web_cache.json")
    try:
        with open(cache_path) as f:
            cache = json.load(f)
    except Exception:
        cache = {}
    key = hashlib.sha256(url.encode()).hexdigest()[:16]
    if key in cache:
        return {**cache[key], "cached": True}
    try:
        req = urllib.request.Request(url, headers={
            "user-agent": "Mozilla/5.0 (compatible; LGM-Lab/1.0)"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(2_000_000).decode("utf-8", "replace")
            final_url = r.geturl()
        title, text = _strip_html(raw)
        rec = {"ok": True, "url": final_url, "title": title,
               "text": text[:max_chars], "chars": len(text)}
        cache[key] = rec
        os.makedirs(root, exist_ok=True)
        with open(cache_path, "w") as f:
            json.dump(cache, f)
        return {**rec, "cached": False}
    except Exception as e:  # offline / blocked / bad URL
        return {"ok": False, "url": url, "error": str(e)}


def search(query: str, root: str = DEFAULT_ROOT, timeout: float = 12.0,
           limit: int = 5) -> dict[str, Any]:
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query)
    try:
        req = urllib.request.Request(url, headers={
            "user-agent": "Mozilla/5.0 (compatible; LGM-Lab/1.0)"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(1_500_000).decode("utf-8", "replace")
    except Exception as e:
        return {"ok": False, "query": query, "error": str(e), "results": []}
    results = []
    for m in re.finditer(
            r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
            raw, re.I | re.S):
        href, title = m.group(1), re.sub(r"<[^>]+>", "", m.group(2))
        if "uddg=" in href:
            q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
            href = q.get("uddg", [href])[0]
        results.append({"url": href, "title": html.unescape(title).strip()})
        if len(results) >= limit:
            break
    return {"ok": bool(results), "query": query, "results": results}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--fetch")
    ap.add_argument("--search")
    args = ap.parse_args()
    if args.fetch:
        print(json.dumps(fetch(args.fetch, args.root), indent=2))
    elif args.search:
        print(json.dumps(search(args.search, args.root), indent=2))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
