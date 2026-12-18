# Smart contract vulnerability analyser (LLM + Slither)

Pilot stage: 10 real incidents from DeFiHackLabs, a baseline OpenAI analyser,
Slither as a rule based comparison, scoring against labels, and adversarial tests.

## Set up

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    export ETHERSCAN_API_KEY=...     # free key from etherscan.io
    export OPENAI_API_KEY=...        # see "Free providers" below

## Free providers

Any OpenAI compatible endpoint works. Set OPENAI_BASE_URL and use that provider's model name.

| Provider | Base URL | Card needed |
|---|---|---|
| Groq | https://api.groq.com/openai/v1 | no |
| Google Gemini | https://generativelanguage.googleapis.com/v1beta/openai/ | no |
| OpenRouter | https://openrouter.ai/api/v1 | no, free models end in :free |

Free tiers are rate limited, so pass `--pause 4` to wait between contracts.
Gemini's free tier also caps requests per day per model (20 a day for gemini-3-flash-preview in Dec 2026),
so one 20 contract run uses a whole day. A failed call is reported as FAILED and left out of the scores.
Small context windows need `MAX_SOURCE_CHARS=40000`; the results record which contracts were truncated.
Pick model names from the provider's own list, since they change often.

## Steps

1. Fetch sources:  `python scripts/fetch_sources.py` and `python scripts/fetch_sources.py data/safe_contracts.json`
   (prints MISSING for any contract to check by hand; `--refresh` downloads again). Also writes meta.json,
   which Slither uses to rebuild the original multi file project from Etherscan.
2. Verify labels:  open `data/incidents.json`, read the DeFiHackLabs write up for each incident,
   fix `labels`, then set `label_verified` to true. Labels come from the repo's headings, not from you yet.
3. Add safe contracts to `data/safe_contracts.json` (needed to measure false positives).
   Slither needs each contract's exact solc. If `solc-select install` cannot reach binaries.soliditylang.org,
   download `solc-static-linux` from github.com/ethereum/solidity/releases into
   `~/.solc-select/artifacts/solc-X.Y.Z/solc-X.Y.Z`.
4. Baseline:  `python -m auditor.cli evaluate --models gpt-4o-mini --slither`
5. Compare models:  `python -m auditor.cli evaluate --models gpt-4o-mini gpt-4o`
6. Adversarial:  `python -m auditor.cli compare --models gpt-4o-mini --mode misleading_comments`
7. Tests (no API needed):  `python -m pytest`

## Honest limits

* The exploit repo shows attacks, not victim source, so step 1 is required.
* The address in an exploit file may be a proxy or the wrong contract; check MISSING and odd results.
* An "FP" can be a real bug the label missed. Review extra findings by hand before reporting a rate.
* Ten contracts is a pilot. Scale to 30 to 50 before claiming anything on a CV.
* Report only numbers you measured yourself.
