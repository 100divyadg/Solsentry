"""Canonical vulnerability categories used for labels, LLM output and Slither mapping."""

CATEGORIES = [
    "reentrancy",
    "access_control",
    "price_manipulation",
    "inflation_donation",
    "rounding_precision",
    "signature_verification",
    "arbitrary_external_call",
    "business_logic",
    "integer_overflow",
    "other",
]

# Slither detector id -> canonical category (partial map, extend as you learn).
SLITHER_MAP = {
    "reentrancy-eth": "reentrancy",
    "reentrancy-no-eth": "reentrancy",
    "reentrancy-benign": "reentrancy",
    "reentrancy-events": "reentrancy",
    "unprotected-upgrade": "access_control",
    "suicidal": "access_control",
    "arbitrary-send-eth": "access_control",
    "arbitrary-send-erc20": "access_control",
    "controlled-delegatecall": "arbitrary_external_call",
    "low-level-calls": "arbitrary_external_call",
    "controlled-array-length": "business_logic",
    "divide-before-multiply": "rounding_precision",
    "incorrect-equality": "business_logic",
    "tx-origin": "access_control",
    "ecrecover": "signature_verification",
    "unchecked-transfer": "business_logic",
}


def normalise(label: str) -> str:
    """Return a canonical category, or 'other' if unknown."""
    label = (label or "").strip().lower().replace(" ", "_").replace("-", "_")
    return label if label in CATEGORIES else "other"
