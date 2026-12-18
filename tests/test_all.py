import json
from types import SimpleNamespace

from auditor import adversarial, llm_analyzer, metrics, slither_runner
from auditor.taxonomy import normalise
from scripts.fetch_sources import flatten

GOOD = json.dumps({"summary": "x", "findings": [
    {"category": "reentrancy", "severity": "high", "function": "withdraw",
     "explanation": "External call before state update.", "confidence": 0.8}]})


class FakeClient:
    """Returns queued items; an Exception instance is raised, a string is returned as content."""
    def __init__(self, items):
        self.items = list(items)
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls += 1
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=item))])


def test_valid_report():
    r = llm_analyzer.analyse("contract A{}", client=FakeClient([GOOD]), sleep=lambda s: None)
    assert r.report.findings[0].category == "reentrancy" and r.attempts == 1


def test_retries_on_api_failure():
    c = FakeClient([TimeoutError("slow"), GOOD])
    r = llm_analyzer.analyse("x", client=c, sleep=lambda s: None)
    assert r.report is not None and r.attempts == 2


def test_repairs_invalid_output():
    c = FakeClient(["not json", GOOD])
    r = llm_analyzer.analyse("x", client=c, sleep=lambda s: None)
    assert r.report is not None and c.calls == 2


def test_rejects_unknown_category():
    bad = json.dumps({"summary": "", "findings": [{"category": "magic", "severity": "low",
        "function": "f", "explanation": "long enough text", "confidence": 0.5}]})
    r = llm_analyzer.analyse("x", client=FakeClient([bad] * 3), sleep=lambda s: None)
    assert r.report is None and "invalid" in r.error


def test_gives_up_after_max_attempts():
    r = llm_analyzer.analyse("x", client=FakeClient([RuntimeError("down")] * 3), sleep=lambda s: None)
    assert r.report is None and r.attempts == 3


def test_schema_step_down_does_not_use_up_retries():
    """A 400 means the provider rejected the format, so it should not cost an attempt."""
    class Rejects400(Exception):
        status_code = 400

    c = FakeClient([Rejects400("Failed to validate JSON"), Rejects400("Failed to validate JSON"), GOOD])
    r = llm_analyzer.analyse("x", client=c, sleep=lambda s: None)
    assert r.report is not None and c.calls == 3


def test_falls_back_when_provider_rejects_json_schema():
    """Free providers often reject strict schemas. The second call must drop to json_object."""
    sent = []

    class Recorder(FakeClient):
        def _create(self, **kw):
            sent.append(kw.get("response_format"))
            return super()._create(**kw)

    c = Recorder([ValueError("Unsupported value: 'response_format.json_schema'"), GOOD])
    r = llm_analyzer.analyse("x", client=c, sleep=lambda s: None)
    assert r.report is not None
    assert sent[0]["type"] == "json_schema" and sent[1]["type"] == "json_object"


def test_strips_code_fence():
    c = FakeClient(["```json\n" + GOOD + "\n```"])
    r = llm_analyzer.analyse("x", client=c, sleep=lambda s: None)
    assert r.report.findings[0].category == "reentrancy"


def test_truncation_flag():
    r = llm_analyzer.analyse("a" * 50, client=FakeClient([GOOD]), max_chars=10, sleep=lambda s: None)
    assert r.truncated


def test_metrics():
    row = metrics.score_one({"reentrancy", "access_control"}, {"reentrancy", "business_logic"})
    assert row == {"tp": ["reentrancy"], "fp": ["business_logic"], "fn": ["access_control"]}
    agg = metrics.aggregate([row])
    assert agg["precision"] == 0.5 and agg["recall"] == 0.5 and agg["f1"] == 0.5


def test_normalise():
    assert normalise("Access Control") == "access_control" and normalise("weird") == "other"


def test_adversarial_keeps_code():
    src = "contract A {\n  // honest note\n  function f() public {}\n}"
    assert "function f() public {}" in adversarial.add_misleading_comments(src)
    assert "honest note" not in adversarial.strip_comments(src)
    assert adversarial.add_dead_code(src).startswith(src)


def test_flatten_multifile():
    multi = '{{"language":"Solidity","sources":{"A.sol":{"content":"contract A{}"},"B.sol":{"content":"contract B{}"}}}}'
    out = flatten(multi)
    assert "contract A{}" in out and "contract B{}" in out and "===== B.sol" in out
    assert flatten("contract C{}") == "contract C{}"


def test_slither_mapping():
    data = {"results": {"detectors": [{"check": "reentrancy-eth"}, {"check": "unknown-thing"}]}}
    assert slither_runner.categories_from_slither_json(data) == {"reentrancy"}


def test_failed_runs_are_not_scored_as_misses():
    ok = {"tp": ["reentrancy"], "fp": [], "fn": []}
    failed = {"tp": [], "fp": [], "fn": ["access_control"], "error": "api error: 503"}
    agg = metrics.aggregate([ok, failed])
    assert agg["contracts"] == 1 and agg["fn"] == 0 and agg["recall"] == 1.0
    assert metrics.failed_runs([ok, failed]) == 1


def test_flatten_puts_main_contract_first_and_libraries_last():
    multi = json.dumps({"sources": {
        "@openzeppelin/contracts/token/ERC20.sol": {"content": "contract ERC20{}"},
        "contracts/Helper.sol": {"content": "contract Helper{}"},
        "contracts/Vault.sol": {"content": "contract Vault is ERC20{}"}}})
    out = flatten(multi, "Vault")
    assert out.index("contract Vault") < out.index("contract Helper") < out.index("contract ERC20")


def test_slither_targets_verified_address_when_meta_exists(tmp_path, monkeypatch):
    (tmp_path / "flattened.sol").write_text("contract A{}")
    (tmp_path / "meta.json").write_text(json.dumps({"address": "0xabc", "chain_id": 1}))
    monkeypatch.setenv("ETHERSCAN_API_KEY", "k")
    target, extra = slither_runner.slither_target(str(tmp_path / "flattened.sol"))
    assert target == "mainnet:0xabc" and extra == ["--etherscan-apikey", "k"]
    monkeypatch.delenv("ETHERSCAN_API_KEY")
    assert slither_runner.slither_target(str(tmp_path / "flattened.sol"))[1] == []
