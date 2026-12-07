"""AI assistance layer.

Two parts, kept separate on purpose:

1. `rule_checks` - deterministic, rule-based input checks (NOT AI). They flag
   missing, inconsistent or unusual inputs using simple engineering-economy
   rules of thumb and say which rule fired.
2. `Assistant` - optional large-language-model helper (Anthropic Claude API).
   It receives the project inputs, provenance labels and the engine's results
   as JSON and returns *advice*: input guidance, scenario suggestions and an
   interpretation of the results. It never changes inputs and never computes
   the economics; scenario suggestions are applied only when the user clicks
   "apply", and are then recalculated by the deterministic engine.

Credentials: the Anthropic SDK reads ANTHROPIC_API_KEY (or an `ant auth login`
profile). Without credentials the app runs fully, minus the LLM features.
"""
from __future__ import annotations

import json
import os

MODEL = "claude-opus-5-5"

SYSTEM = (
    "You are an engineering-economy assistant inside a techno-economic feasibility tool for manufacturing "
    "projects in Oman. A deterministic engine has already calculated every number you receive; never "
    "recalculate, replace or contradict the engine's figures, and never invent data. When you cite a number, "
    "take it from the JSON. Every input carries a status (verified, from_files, user, ai, derived, unverified): "
    "point out where conclusions rest on user-defined or unverified inputs. Tax incentives, free-zone "
    "benefits and exemptions in Oman depend on eligibility and approvals - never present them as automatic. "
    "If you suggest a value that is not in the inputs, label it explicitly as an 'AI-generated estimate' with "
    "its basis and uncertainty, and tell the user to verify it. Be concise and use plain language for an "
    "investor. State uncertainty plainly."
)

SCENARIO_PARAMS = ["Main product price", "Fixed capital (CAPEX)", "Raw materials & other variable costs",
                   "Fixed operating costs", "Capacity utilisation", "Electricity tariff", "Natural gas price"]

SCENARIO_SCHEMA = {
    "type": "object",
    "properties": {
        "scenarios": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "rationale": {"type": "string"},
                    "uncertainty": {"type": "string"},
                    "multipliers": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"parameter": {"type": "string", "enum": SCENARIO_PARAMS},
                                           "multiplier": {"type": "number"}},
                            "required": ["parameter", "multiplier"], "additionalProperties": False,
                        },
                    },
                },
                "required": ["name", "rationale", "uncertainty", "multipliers"], "additionalProperties": False,
            },
        }
    },
    "required": ["scenarios"], "additionalProperties": False,
}


# ---------------------------------------------------------------------------
# 1. Rule-based checks (deterministic, not AI)
# ---------------------------------------------------------------------------

def rule_checks(p, res=None):
    out = []   # (level, message, rule)

    def add(level, msg, rule):
        out.append({"Level": level, "Finding": msg, "Rule": rule})

    t = p.get("technical", {})
    if (t.get("utilization") or 0) > 0.95:
        add("warning", "Utilisation above 95 % is optimistic for a new plant.", "Typical steady-state utilisation 70-95 %")
    if not t.get("ramp_up") and p["timing"].get("construction_years", 1) > 0 and p["meta"].get("industry"):
        add("info", "No ramp-up profile entered; first-year output is assumed at full utilisation.", "New plants usually ramp up over 1-3 years")
    eq = sum(i.get("value", 0) for i in p.get("capex", []) if i.get("group") == "Equipment" and (i.get("basis") or "abs") == "abs")
    if eq and not any(i.get("group") == "Contingency" for i in p.get("capex", [])):
        add("warning", "No contingency in CAPEX.", "Preliminary estimates normally carry 10-30 % contingency")
    if eq and len(p.get("capex", [])) == 1:
        add("info", "CAPEX is a single lumped item; installation, buildings and indirect costs may be missing or hidden.", "Check WBS completeness (Sullivan Ch. 3)")
    tx = p.get("tax", {})
    if tx.get("holiday_years") and not tx.get("holiday_eligibility_documented"):
        add("info", f"A {tx['holiday_years']}-year exemption is available at this location but is not applied because eligibility is not documented.", "Incentives require approval")
    if tx.get("holiday_years") and tx.get("holiday_eligibility_documented") and tx.get("pillar2_in_scope"):
        add("warning", "Pillar Two group: the 15 % minimum tax applies during the exemption.", "Oman Pillar Two (groups >= EUR 750 m)")
    if tx.get("loss_mode") == "immediate":
        add("info", "Tax losses are credited immediately - valid only if the owner has other taxable income in Oman.", "Stand-alone projects should carry losses forward (5 years in Oman)")
    if (tx.get("cit_rate") or 0) not in (0.15, 0.03) and p["meta"].get("location", "custom") not in ("custom", None):
        add("warning", f"Income-tax rate {tx.get('cit_rate')} differs from Oman's 15 % (3 % for qualifying small companies).", "Oman Income Tax Law")
    d = p.get("discount", {})
    esc = p.get("escalation", {})
    if d.get("rate") is not None and any((esc.get(k) or 0) > 0 for k in esc) and d.get("rate") < 0.06:
        add("warning", "Prices are escalated (nominal analysis) but the discount rate looks like a real rate.", "Use a nominal rate with escalated cash flows")
    if not d.get("basis"):
        add("warning", "The basis of the discount rate is not documented.", "State the MARR/WACC basis")
    f = p.get("financing", {})
    if (f.get("debt_share") or 0) > 0.7:
        add("warning", "Debt above 70 % of funding is high; Oman thin-cap rules limit related-party debt to 2:1.", "Thin capitalisation 2:1")
    for i in p.get("variable_costs", []) + p.get("capex", []) + p.get("fixed_costs", []):
        if i.get("status") in ("ai", "unverified"):
            add("warning", f"'{i.get('label')}' is an AI estimate or unverified value.", "Verify before relying on results")
    for path, pr in p.get("provenance", {}).items():
        if pr.get("status") in ("ai", "unverified"):
            add("warning", f"Input '{path}' is an AI estimate or unverified value.", "Verify before relying on results")
    if res is not None:
        k = res.kpi
        if k["IRR (project, after tax)"] is None:
            add("warning", "IRR undefined (no sign change in cash flows).", "IRR needs at least one sign change")
        nchg = sum(1 for a, b in zip(res.cf["Project net cash flow"][:-1], res.cf["Project net cash flow"][1:]) if a * b < 0)
        if nchg > 1:
            add("warning", f"Cash flows change sign {nchg} times: multiple IRRs are possible; rely on NPV.", "Descartes' rule (Sullivan Sec. 5.6)")
        if k["Break-even as % of capacity (cash)"] and k["Break-even as % of capacity (cash)"] > 0.8:
            add("warning", "Cash break-even above 80 % of capacity: little margin of safety.", "Break-even analysis")
    return out


# ---------------------------------------------------------------------------
# 2. LLM assistant (optional)
# ---------------------------------------------------------------------------

def _summary(p, res, extras=None):
    k = {a: (round(b, 6) if isinstance(b, float) else b) for a, b in res.kpi.items()}
    cf = res.cf[["k (end of year)", "Total revenue", "Total cash OPEX", "Income tax (project)",
                 "Project net cash flow", "Cumulative project cash flow"]].round(0).to_dict("records")
    data = {"inputs": {x: p.get(x) for x in p if x not in ("case_notes",)}, "case_notes": p.get("case_notes", {}),
            "results": k, "cash_flows": cf, "engine_warnings": res.warnings,
            "rule_based_checks": rule_checks(p, res)}
    for name, df in (extras or {}).items():
        try:
            data[name] = df.round(4).to_dict("records")
        except Exception:
            pass
    return json.dumps(data, default=str)


class Assistant:
    def __init__(self, client=None):
        self._client = client

    @staticmethod
    def available():
        return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                    or os.path.isdir(os.path.expanduser("~/.config/anthropic")))

    @property
    def client(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic()
        return self._client

    def _call(self, user, output_format=None, max_tokens=16000):
        oc = {"effort": "medium"}
        if output_format:
            oc["format"] = output_format
        resp = self.client.beta.messages.create(
            model=MODEL, max_tokens=max_tokens, system=SYSTEM,
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config=oc, messages=[{"role": "user", "content": user}])
        if resp.stop_reason == "refusal":
            raise RuntimeError("The AI model declined this request.")
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")

    def interpret(self, p, res, extras=None):
        return self._call(
            "Interpret these feasibility results for an investor in 250-400 words: (1) verdict and the indicators "
            "behind it, (2) the 3 drivers that matter most (use the sensitivity data if present), (3) which "
            "conclusions rest on user-defined, AI-estimated or unverified inputs, (4) Oman-specific risks and "
            "incentive eligibility caveats, (5) what to verify next. JSON follows.\n\n" + _summary(p, res, extras))

    def guidance(self, p, res, question):
        return self._call(
            "The user asks for input guidance: " + question + "\nAnswer briefly. If you propose numeric values, label "
            "each as an 'AI-generated estimate', give a range, its basis and uncertainty, and say it must be "
            "verified; do not claim a source you have not been given. Current project JSON:\n\n" + _summary(p, res))

    def suggest_scenarios(self, p, res):
        txt = self._call(
            "Propose 2-4 scenarios (e.g. Omani market or input-cost risks) as multipliers on the allowed parameters. "
            "Multipliers between 0.5 and 1.5. Explain the rationale and uncertainty of each. Project JSON:\n\n"
            + _summary(p, res), output_format={"type": "json_schema", "schema": SCENARIO_SCHEMA})
        return parse_scenarios(txt)


def parse_scenarios(txt):
    """Validate the model's JSON; drop anything outside the allowed set/range."""
    data = json.loads(txt)
    out = []
    for s in data.get("scenarios", []):
        mults = {}
        for m in s.get("multipliers", []):
            if m.get("parameter") in SCENARIO_PARAMS and isinstance(m.get("multiplier"), (int, float)):
                mults[m["parameter"]] = float(min(1.5, max(0.5, m["multiplier"])))
        out.append({"name": str(s.get("name", "AI scenario"))[:60], "rationale": s.get("rationale", ""),
                    "uncertainty": s.get("uncertainty", ""), "multipliers": mults})
    return out
