"""Structured output format for the analyser, with strict validation."""
from typing import List, Literal

from pydantic import BaseModel, Field, field_validator

from .taxonomy import CATEGORIES

Severity = Literal["low", "medium", "high", "critical"]


class Finding(BaseModel):
    category: str
    severity: Severity
    function: str = Field(description="Function or area affected, or 'unknown'")
    explanation: str = Field(min_length=10)
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("category")
    @classmethod
    def _known_category(cls, v: str) -> str:
        if v not in CATEGORIES:
            raise ValueError(f"category must be one of {CATEGORIES}")
        return v


class Report(BaseModel):
    findings: List[Finding]
    summary: str = ""


# Hand written JSON schema for OpenAI strict structured outputs.
REPORT_JSON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["findings", "summary"],
    "properties": {
        "summary": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["category", "severity", "function", "explanation", "confidence"],
                "properties": {
                    "category": {"type": "string", "enum": CATEGORIES},
                    "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                    "function": {"type": "string"},
                    "explanation": {"type": "string"},
                    "confidence": {"type": "number"},
                },
            },
        },
    },
}
