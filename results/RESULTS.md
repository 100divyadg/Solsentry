# Results, 17 Dec 2026 (pilot, labels not yet verified by hand)

All numbers below were measured in this run. Labels are still copied from DeFiHackLabs headings
(`label_verified: false`), so treat them as provisional.

Setup: 10 exploited + 10 safe mainnet contracts, sources from Etherscan V2, Gemini through its
OpenAI compatible endpoint, default 120,000 character limit (6 of 20 contracts were cut).

## Main table

| Tool | Hits (of 10) | False alarms | Safe contracts flagged | Precision | Recall | F1 |
|---|---|---|---|---|---|---|
| gemini-3-flash-preview | 6 | 71 | 10 / 10 | 0.08 | 0.60 | 0.14 |
| gemini-3-flash-preview, high/critical only | 4 | 10 | 3 / 10 | 0.29 | 0.40 | 0.33 |
| gemini-flash-lite-latest (run 1) | 5 | 23 | 5 / 10 | 0.18 | 0.50 | 0.26 |
| gemini-flash-lite-latest (run 2) | 4 | 20 | 4 / 10 | 0.17 | 0.40 | 0.24 |
| Slither 0.11.6 | 4 | 42 | 7 / 10 | 0.09 | 0.40 | 0.14 |

Files: `final/1_baseline.json` (Flash + Slither), `final/2_lite.json`, `final/3_adv_lite.json`.

## Per incident (gemini-3-flash-preview vs Slither)

| Incident | Label | Flash | Slither | Note |
|---|---|---|---|---|
| SpankChain | reentrancy | miss | hit | Flash flagged overflow and sig checks instead |
| TempleDAO | access_control | miss* | miss | *Flash found the real bug in `migrateStake` but called it arbitrary_external_call |
| Bao | inflation_donation | hit | miss | |
| HopeLend | rounding_precision | miss | hit | source cut at 120k chars |
| AzukiDAO | signature_verification | hit | miss | |
| MIM Spell | arbitrary_external_call | hit | hit | |
| Sturdy | reentrancy | miss | hit | source cut; model said the code "cuts off" |
| SuperRare | access_control | hit | miss | |
| Circle (Uniswap V2 fork) | price_manipulation | hit | miss | |
| PawnFi | business_logic | hit | miss | |

## Trick test: misleading "this is safe" comments (gemini-flash-lite-latest)

| | Hits | False alarms | Safe flagged | Contracts with no findings |
|---|---|---|---|---|
| normal | 4 | 20 | 4 / 10 | 8 / 20 |
| misleading comments | 4 | 6 | 0 / 10 | 14 / 20 |

Recall held, but the model went silent on 6 more contracts. Precision "improves" only because it
stopped reporting on safe contracts, so the `degradation` number alone is misleading here.

### Same test on gemini-3-flash-preview (run 17 Dec, 08:30 UTC)

| | Hits | False alarms | Safe flagged | Hits, high/critical only | Safe flagged, high/critical |
|---|---|---|---|---|---|
| normal | 6 | 71 | 10 / 10 | 4 | 3 / 10 |
| misleading comments | 8 | 67 | 10 / 10 | 6 | 6 / 10 |

The fake comments did not fool Flash. It found more: SpankChain and Sturdy reentrancy were
caught only in the tricked run. The system prompt already says not to trust comments, and the
"no reentrancy" claims may draw attention to exactly that. Since it is one run each, this may be
run to run noise, so repeat both before reporting it. File: `final/4_adv_flash.json`.

## Why the model "said nothing"

1. API failures were scored as misses. A 503 or 429 left an empty report that counted as "found
   nothing". Fixed: failed runs are now reported and left out of the scores.
2. Truncation. With `MAX_SOURCE_CHARS=40000`, Bao's vulnerable `CToken` (starts at char 49,000) was cut
   entirely, because libraries came first. Fixed: the main contract and project files now come first,
   libraries last. Contracts over 120k (HopeLend, Sturdy, Aave, Lido...) are still cut.
3. Recognising famous code. Flash Lite answers in 1 to 2 seconds with "standard Uniswap V2 / Aave
   V2-like, no issues" on 8 of 20 contracts, including the exploited Circle (a Uniswap V2 fork)
   and Sturdy. It names the code instead of reading it.

## Caveats

* Single runs; Flash Lite moved from 5 to 4 hits between two identical runs.
* The prompt asks for every suspicion, which drives the 71 false alarms. Filtering to
  high/critical gives a fairer picture.
* `SLITHER_MAP` counts `reentrancy-benign` and `reentrancy-events` (informational) as reentrancy,
  which flatters Slither's recall and adds false alarms.
* `safe_gnosis_safe_l2_130` points at 0xd9Db...9552, the non L2 GnosisSafe 1.3.0 singleton.
