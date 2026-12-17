"""Download verified Solidity source for each contract in data/incidents.json.

Usage:  ETHERSCAN_API_KEY=... python scripts/fetch_sources.py [data/incidents.json]
Uses the Etherscan V2 API (one key covers many chains via chain_id).
Writes contracts/<id>/flattened.sol. Follows proxies to the implementation.
"""
import json
import os
import sys
import time

import requests

API = "https://api.etherscan.io/v2/api"


def flatten(source_code: str) -> str:
    """Etherscan returns plain text, or JSON (single or double braced) for multi file sources."""
    s = source_code.strip()
    if s.startswith("{{") and s.endswith("}}"):
        s = s[1:-1]
    if s.startswith("{"):
        try:
            data = json.loads(s)
        except json.JSONDecodeError:
            return source_code
        files = data.get("sources", data)
        parts = []
        for name, meta in files.items():
            content = meta.get("content", "") if isinstance(meta, dict) else str(meta)
            parts.append(f"// ===== {name} =====\n{content}")
        return "\n\n".join(parts)
    return source_code


def get_source(chain_id: int, address: str, key: str, depth: int = 0):
    r = requests.get(API, params={"chainid": chain_id, "module": "contract", "action": "getsourcecode",
                                  "address": address, "apikey": key}, timeout=30)
    r.raise_for_status()
    result = r.json().get("result")
    if not isinstance(result, list) or not result or not result[0].get("SourceCode"):
        return None
    info = result[0]
    impl = info.get("Implementation")
    if impl and depth < 1 and impl.lower() != address.lower():
        time.sleep(0.3)
        return get_source(chain_id, impl, key, depth + 1) or flatten(info["SourceCode"])
    return flatten(info["SourceCode"])


def main():
    key = os.environ.get("ETHERSCAN_API_KEY")
    if not key:
        sys.exit("Set ETHERSCAN_API_KEY first.")
    path = sys.argv[1] if len(sys.argv) > 1 else "data/incidents.json"
    items = json.load(open(path, encoding="utf-8"))
    items = items.get("contracts", items) if isinstance(items, dict) else items
    for it in items:
        out = os.path.join("contracts", it["id"], "flattened.sol")
        if os.path.exists(out):
            continue
        src = get_source(it["chain_id"], it["address"], key)
        if not src:
            print(f"MISSING  {it['id']} (not verified or wrong address; check by hand)")
            continue
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "w", encoding="utf-8").write(src)
        print(f"OK       {it['id']}  {len(src):,} chars")
        time.sleep(0.3)


if __name__ == "__main__":
    main()
