"""AI layer tests with a mocked client (no network). They check that the
assistant only returns advice, that scenario JSON is validated/clamped, and
that applying a suggestion goes through the deterministic engine."""
import json, os, sys, copy
from types import SimpleNamespace
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from tea import ai, analysis
from tea.engine import run
from tea.model import load_case

CASE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "cases", "case3_custom_hdpe_pipe_sohar.json")


class FakeMessages:
    def __init__(self, text): self.text, self.calls = text, []
    def create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=self.text)])


def fake_client(text):
    m = FakeMessages(text)
    return SimpleNamespace(beta=SimpleNamespace(messages=m)), m


def test_scenarios_parsed_clamped_and_inputs_unchanged():
    p = load_case(CASE); before = copy.deepcopy(p); res = run(p)
    payload = {"scenarios": [{"name": "Resin spike", "rationale": "r", "uncertainty": "u",
                              "multipliers": [{"parameter": "Raw materials & other variable costs", "multiplier": 1.25},
                                              {"parameter": "Main product price", "multiplier": 9.0},
                                              {"parameter": "Hack", "multiplier": 0.1}]}]}
    client, msgs = fake_client(json.dumps(payload))
    out = ai.Assistant(client).suggest_scenarios(p, res)
    assert p == before                                  # AI never edits inputs
    assert out[0]["multipliers"] == {"Raw materials & other variable costs": 1.25, "Main product price": 1.5}
    kw = msgs.calls[0]
    assert kw["model"] == "claude-opus-5-5" and kw["output_config"]["format"]["type"] == "json_schema"
    df, _ = analysis.scenarios(p, {"AI: Resin spike": out[0]["multipliers"]})   # engine recalculates
    assert df["NPV"].iloc[0] != res.kpi["NPV (project, after tax)"]


def test_interpret_sends_engine_results_and_status_labels():
    p = load_case(CASE); res = run(p)
    client, msgs = fake_client("advice")
    assert ai.Assistant(client).interpret(p, res) == "advice"
    content = msgs.calls[0]["messages"][0]["content"]
    assert "NPV (project, after tax)" in content and '"status": "user"' in content


def test_rule_checks_flag_unverified_and_undocumented_incentive():
    p = load_case(os.path.join(os.path.dirname(CASE), "case2_formic_acid_paper.json"))
    p["provenance"]["tax.cit_rate"]["status"] = "ai"      # mark one input as an AI estimate
    msgs = [c["Finding"] for c in ai.rule_checks(p, run(p))]
    assert any("AI estimate" in m for m in msgs)
    assert any("immediately" in m for m in msgs)
