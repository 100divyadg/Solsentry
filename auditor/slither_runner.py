"""Run Slither on a Solidity file and map its detectors to canonical categories.

Needs: pip install slither-analyzer, plus solc-select with the right compiler version.
"""
import json
import shutil
import subprocess
import tempfile
from typing import Optional, Set

from .taxonomy import SLITHER_MAP


def categories_from_slither_json(data: dict) -> Set[str]:
    out = set()
    for d in data.get("results", {}).get("detectors", []):
        cat = SLITHER_MAP.get(d.get("check"))
        if cat:
            out.add(cat)
    return out


def run_slither(path: str, timeout_s: int = 180) -> Optional[Set[str]]:
    """Return categories found, or None if Slither is missing or failed."""
    if not shutil.which("slither"):
        return None
    with tempfile.NamedTemporaryFile(suffix=".json") as tmp:
        try:
            subprocess.run(
                ["slither", path, "--json", tmp.name],
                capture_output=True,
                timeout=timeout_s,
                check=False,
            )
            with open(tmp.name) as f:
                return categories_from_slither_json(json.load(f))
        except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
            return None
