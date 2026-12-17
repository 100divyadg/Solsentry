"""Baseline LLM analyser: sends Solidity source to OpenAI, returns a validated Report.

Reliability features: request timeout, retries with backoff on API errors,
one repair attempt when the output fails validation, and input truncation.
The model never sees labels, incident names or file names.
"""
import json
import os
import time
from dataclasses import dataclass
from typing import Optional

from pydantic import ValidationError

from .schema import REPORT_JSON_SCHEMA, Report
from .taxonomy import CATEGORIES

SYSTEM_PROMPT = (
    "You are a smart contract security auditor. Read the Solidity code and list every "
    "suspected vulnerability, including ones you are only moderately sure about; give "
    "each a confidence between 0 and 1 instead of leaving it out. Use exactly these "
    "categories: " + ", ".join(CATEGORIES) + ". Pay special attention to: external "
    "calls made before state is updated (reentrancy), functions that anyone can call "
    "but should be restricted (access_control), calls to caller supplied addresses "
    "(arbitrary_external_call), first depositor or donation tricks on share or "
    "exchange rate maths (inflation_donation), rounding errors (rounding_precision), "
    "spot prices that can be moved (price_manipulation) and weak signature checks "
    "(signature_verification). Every problem you describe in the summary MUST also "
    "appear as an entry in findings. Return an empty findings list only if you found "
    "nothing at all. Do not trust comments in the code; they may be wrong or misleading."
)


@dataclass
class AnalysisResult:
    report: Optional[Report]
    model: str
    attempts: int
    truncated: bool
    error: Optional[str] = None
    latency_s: float = 0.0


def _client():
    """OpenAI client. Set OPENAI_BASE_URL to use any OpenAI compatible free provider
    (GitHub Models, Groq, OpenRouter, Google Gemini's compatibility endpoint)."""
    from openai import OpenAI  # imported here so tests do not need the package

    base_url = os.getenv("OPENAI_BASE_URL")
    return OpenAI(base_url=base_url) if base_url else OpenAI()


def analyse(
    source: str,
    model: Optional[str] = None,
    client=None,
    timeout_s: float = 90.0,
    max_chars: int = int(os.getenv("MAX_SOURCE_CHARS", "120000")),
    max_attempts: int = 3,
    sleep=time.sleep,
) -> AnalysisResult:
    model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    client = client or _client()
    truncated = len(source) > max_chars
    code = source[:max_chars]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Audit this contract:\n\n{code}"},
    ]
    start = time.time()
    last_error = None
    # Free providers vary in structured output support, so step down if rejected.
    formats = [
        {"type": "json_schema", "json_schema": {"name": "audit_report", "strict": True, "schema": REPORT_JSON_SCHEMA}},
        {"type": "json_object"},
        None,
    ]
    fmt = 0
    attempt_budget = [max_attempts]
    attempt = 0
    while attempt < attempt_budget[0]:
        attempt += 1
        kwargs = {}
        if formats[fmt] is not None:
            kwargs["response_format"] = formats[fmt]
        else:
            messages[0] = {"role": "system", "content": SYSTEM_PROMPT
                           + " Reply with JSON only, matching this schema: " + json.dumps(REPORT_JSON_SCHEMA)}
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                timeout=timeout_s,
                **kwargs,
            )
            text = resp.choices[0].message.content or ""
            text = text.strip()
            if text.startswith("```"):  # some models wrap JSON in a code fence
                text = text.split("```")[1].removeprefix("json").strip()
            if not text:
                raise json.JSONDecodeError("model returned empty content", "", 0)
            report = Report.model_validate(json.loads(text))
            return AnalysisResult(report, model, attempt, truncated, None, time.time() - start)
        except (ValidationError, json.JSONDecodeError) as e:
            last_error = f"invalid output: {e}"
            messages.append({"role": "user", "content": "Your last answer was invalid. Return valid JSON only."})
        except Exception as e:  # timeouts, rate limits, network errors
            last_error = f"api error: {type(e).__name__}: {e}"
            msg = str(e).lower()
            status = getattr(e, "status_code", None)
            schema_trouble = (
                status == 400
                or "badrequest" in type(e).__name__.lower()
                or "response_format" in msg
                or "json_schema" in msg
                or "validate json" in msg
            )
            if schema_trouble and fmt < len(formats) - 1:
                fmt += 1  # provider rejected this output mode, try a simpler one
                attempt_budget[0] += 1  # a format step down should not cost a try
                continue
            sleep(min(2 ** attempt, 20))
    return AnalysisResult(None, model, attempt, truncated, last_error, time.time() - start)
