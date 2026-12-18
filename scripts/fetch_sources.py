"""Download verified Solidity source for each contract in data/incidents.json.

Usage:  ETHERSCAN_API_KEY=... python scripts/fetch_sources.py [data/incidents.json] [--refresh]
Uses the Etherscan V2 API (one key covers many chains via chain_id).
Writes contracts/<id>/flattened.sol and contracts/<id>/meta.json (the address the
source came from, contract name, compiler). Follows proxies to the implementation.
Multi file sources are ordered main contract first and libraries last, so a model
with a small context window still sees the victim code when the input is cut.
"""
import json
import os
import re
import sys
import time

import requests

API = "https://api.etherscan.io/v2/api"


LIBRARY_HINTS = ("@openzeppelin", "openzeppelin", "node_modules/", "lib/", "dependencies/", "@aragon", "solmate")


def _order(name: str, content: str, main: str) -> int:
    """0 = file that defines the main contract, 1 = other project files, 2 = libraries."""
    if main and re.search(rf"\b(contract|library)\s+{re.escape(main)}\b", content):
        return 0
    return 2 if any(h in name.lower() for h in LIBRARY_HINTS) else 1


def flatten(source_code: str, main: str = "") -> str:
    """Etherscan returns plain text, or JSON (single or double braced) for multi file sources.
    `main` is Etherscan's ContractName; its file is put first."""
    s = source_code.strip()
    if s.startswith("{{") and s.endswith("}}"):
        s = s[1:-1]
    if s.startswith("{"):
        try:
            data = json.loads(s)
        except json.JSONDecodeError:
            return source_code
        files = data.get("sources", data)
        items = [(name, meta.get("content", "") if isinstance(meta, dict) else str(meta))
                 for name, meta in files.items()]
        items.sort(key=lambda nc: _order(nc[0], nc[1], main))  # stable: keeps Etherscan order within a group
        return "\n\n".join(f"// ===== {name} =====\n{content}" for name, content in items)
    return source_code


def get_source(chain_id: int, address: str, key: str, depth: int = 0):
    """Return (flattened source, meta) or None."""
    r = requests.get(API, params={"chainid": chain_id, "module": "contract", "action": "getsourcecode",
                                  "address": address, "apikey": key}, timeout=30)
    r.raise_for_status()
    result = r.json().get("result")
    if not isinstance(result, list) or not result or not result[0].get("SourceCode"):
        return None
    info = result[0]
    impl = info.get("Implementation")
    meta = {"address": address, "chain_id": chain_id, "contract_name": info.get("ContractName", ""),
            "compiler": info.get("CompilerVersion", "")}
    if impl and depth < 1 and impl.lower() != address.lower():
        time.sleep(0.3)
        got = get_source(chain_id, impl, key, depth + 1)
        if got:
            got[1]["proxy"] = address
            return got
    return flatten(info["SourceCode"], meta["contract_name"]), meta


def main():
    key = os.environ.get("ETHERSCAN_API_KEY")
    if not key:
        sys.exit("Set ETHERSCAN_API_KEY first.")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = args[0] if args else "data/incidents.json"
    items = json.load(open(path, encoding="utf-8"))
    items = items.get("contracts", items) if isinstance(items, dict) else items
    refresh = "--refresh" in sys.argv
    for it in items:
        out = os.path.join("contracts", it["id"], "flattened.sol")
        meta_path = os.path.join("contracts", it["id"], "meta.json")
        if os.path.exists(out) and os.path.exists(meta_path) and not refresh:
            continue
        got = get_source(it["chain_id"], it["address"], key)
        if not got:
            print(f"MISSING  {it['id']} (not verified or wrong address; check by hand)")
            continue
        src, meta = got
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "w", encoding="utf-8").write(src)
        json.dump(meta, open(meta_path, "w", encoding="utf-8"), indent=2)
        print(f"OK       {it['id']}  {len(src):,} chars  {meta['contract_name']} {meta['compiler']}")
        time.sleep(0.3)


if __name__ == "__main__":
    main()
