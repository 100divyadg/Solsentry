"""Run Slither on a contract and map its detectors to canonical categories.

Needs: pip install slither-analyzer, plus solc-select with the right compiler version.

Flattened multi file sources do not compile (their import paths point at files that
are not there), so when contracts/<id>/meta.json exists Slither is pointed at the
verified address instead and crytic-compile rebuilds the original file layout from
Etherscan with the exact compiler. That needs ETHERSCAN_API_KEY.
"""
import json
import os
import shutil
import subprocess
import tempfile
from typing import Optional, Set

from .taxonomy import SLITHER_MAP

# crytic-compile's network prefixes for Etherscan targets.
CHAIN_PREFIX = {1: "mainnet", 10: "optim", 56: "bsc", 137: "poly", 8453: "base", 42161: "arbi"}


def categories_from_slither_json(data: dict) -> Set[str]:
    out = set()
    for d in data.get("results", {}).get("detectors", []):
        cat = SLITHER_MAP.get(d.get("check"))
        if cat:
            out.add(cat)
    return out


def slither_target(src_path: str):
    """Return (target, extra args): the verified address when meta.json and a key exist, else the file."""
    meta_path = os.path.join(os.path.dirname(src_path), "meta.json")
    key = os.getenv("ETHERSCAN_API_KEY")
    if key and os.path.exists(meta_path):
        meta = json.load(open(meta_path, encoding="utf-8"))
        prefix = CHAIN_PREFIX.get(int(meta.get("chain_id", 1)))
        if prefix and meta.get("address"):
            return f"{prefix}:{meta['address']}", ["--etherscan-apikey", key]
    return os.path.abspath(src_path), []


def run_slither(path: str, timeout_s: int = 300) -> Optional[Set[str]]:
    """Return categories found, or None if Slither is missing or failed."""
    if not shutil.which("slither"):
        return None
    target, extra = slither_target(path)
    with tempfile.TemporaryDirectory() as work:
        out = os.path.join(work, "slither.json")
        try:
            subprocess.run(
                ["slither", target, "--json", out, *extra],
                capture_output=True,
                timeout=timeout_s,
                check=False,
                cwd=work,  # crytic-export/ lands here, not in the project
            )
            with open(out) as f:
                data = json.load(f)
        except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
            return None
    if not data.get("success"):
        return None
    return categories_from_slither_json(data)
