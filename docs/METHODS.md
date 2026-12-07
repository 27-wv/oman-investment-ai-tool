# Calculation methods and conventions

All results come from the deterministic engine in `tea/engine.py`. The AI assistant never changes these numbers.

## Timing convention
- Annual periods, **end-of-year** cash flows (Sullivan et al., 2019, Ch. 4).
- `k = 0` is the end of the first construction year. Construction lasts *C* ≥ 1 years (k = 0 … C−1); with C = 1 all capital is at k = 0 (textbook "time zero").
- Operating year *j* = 1 … *N* occurs at k = C − 1 + j. Final year T = C − 1 + N (closure in the same year).
- Working capital and start-up cost occur at k = C − 1; working capital, land and salvage are recovered at k = T.
- Base-year (k = 0) prices are escalated by (1 + e)^k per cost group. With e = 0 the analysis is in constant money and a real discount rate should be used; with e > 0 use a nominal rate.

## Production and revenue
- Gross output G_j = capacity × utilisation × ramp_j (capacity = annual nameplate or rate × h/day × days/yr)
- Sales S_j = G_j × yield × (1 − losses) × sell-through
- Revenue R_j = S_j × p × (1+e_p)^k + Σ by-products (S_j × ratio × price) + other income

## Capital investment
- CAPEX items: absolute amount, % of equipment, or % of direct capital (contingency, owner's costs).
- Customs duty = rate × imported share × item (unless an approved exemption is marked); non-recoverable VAT = VAT × non-recoverable share × item. Both are capitalised with the item, so they are depreciated and **not** counted again in OPEX.
- FCI = Σ items (incl. duty and non-recoverable VAT). **TCI = FCI (as spent) + land purchase + start-up cost + working capital.**

## Equipment-based CAPEX estimator (optional, does not feed the engine by itself)
A second route to a capital cost, to put beside the CAPEX typed into the project. For each item of equipment:
- Purchased cost from a published size-cost correlation, C_p = f(S), with the number of units. Most correlations offered are Turton et al. (2018) Appendix A, which carry a 2001 cost basis; every row reports its own source and cost year.
- Escalation to the chosen year with the Chemical Engineering Plant Cost Index: C_target = C_base × CEPCI_target / CEPCI_base (2001 = 394.3, 2024 = 800.0).
- Installed ("direct") cost = purchased cost × (1 + Σ factors) for the process type, the factors being erection, piping, instrumentation, electrical, civil, structural and lagging. Fluids = 3.20, Mixed = 3.10, Solids = 2.50, Electrical = 3.30.
- Costs are calculated in USD and converted at the CBO peg (1 OMR = 2.6008 USD) when the project is in OMR.
Two conventions of the correlation package show up in the output and are stated beside it: the **material factor multiplies the installed cost, not the purchased cost** (Hand/Sinnott convention), so the purchased-cost column is the carbon-steel figure for the size given, whereas Turton's own tables apply a material factor to the purchased cost; and a size **above** a correlation's published range is extrapolated, while a size **below** it is refused. The tool warns in both directions and names the valid range.
This is a study-level estimate (roughly −30 % to +50 %). It excludes land, working capital, licences, site preparation and owner's costs, and it is not a quotation. Nothing enters the project until the user copies the rows into the CAPEX table, and the copied rows are labelled *Derived / calculated* with their source, so they appear that way in the input register and the report.

## Operating costs
- Variable cost = quantity (gross output or sales) × specific consumption × unit price × (1+e)^k; duty/VAT added as above.
- Fixed cost = amount, % of FCI, or headcount × salary × (1 + benefits); land lease = area × rate.
- Start-up, overhaul and decommissioning are one-off deductible expenses.
- Depreciation is a non-cash cost: it reduces taxable income only.

## Depreciation and disposal
- Straight line (Oman buildings 4 %/yr, industrial 8 %, pipelines/roads 10 %), declining balance on net book value (Oman pool 1: 33.33 %, pool 3: 15 %), MACRS GDS (US; Sullivan Table 7-3, half-year rule in a disposal year), expense, none (land).
- At T: market value MV = salvage share × basis; gain (loss) = MV − BV_T, taxed as ordinary income (Sullivan Eq. 7-16 and Fig. 7-5).

## Income tax
- Taxable income TI_k = R_k − E_k − d_k + gain_k (− interest_k − fees_k in the equity view)
- Tax_k = t × TI_k (Sullivan Eq. 7-18). Loss treatment: *immediate* (firm-level credit, textbook) or *carry-forward* with expiry (Oman: 5 years; unlimited for losses in a tax-exempt period; no carry-back).
- Tax exemption: rate 0 for the first *H* operating years **only if** eligibility is marked as documented; a Pillar Two group keeps a 15 % minimum.
- Optional one-year payment lag.

## Cash flows and indicators
- **Project (unlevered) cash flow:** CF_k = R_k − E_k − one-offs_k − Tax_k − FCI_k − land_k − WC_k + MV_k + land recovery_k + WC recovery_k. Interest is excluded to avoid double counting the cost of debt in the discount rate (Sullivan Sec. 7.9).
- **Equity cash flow:** CF_k (with levered tax) + loan draws − interest − principal − fees; discounted at the cost of equity.
- Loan: debt share × each year's funding need; interest on the opening balance; annuity or equal principal after a grace period.
- **NPV** = Σ CF_k (1+i)^−k. **IRR**: i with NPV = 0 (bisection on a scanned bracket; flagged when cash flows change sign more than once).
- **ROI** = average annual net profit over the operating years ÷ TCI (net profit = R − E − one-offs − d + gain − interest − fees − tax).
- **Simple / discounted payback**: first year in which cumulative (discounted) CF ≥ 0, linearly interpolated; reported from k = 0 and from the start of operation.
- **Unit cash cost** = (variable + fixed OPEX)/units sold in the steady-state year (base-year money); **unit cost incl. depreciation** adds that year's depreciation.
- **MSP** = main-product base-year price giving NPV = 0 (bisection, other inputs fixed).
- **Break-even capacity** (lecture *Cost Concepts and Design Economics*): Q_BE = F / (p − v); also (F + D)/(p − v) including depreciation; as % of output at 100 % utilisation. The NPV break-even utilisation is solved numerically.

## Sensitivity, scenarios, locations
- Tornado: one input at a time × (1 ± r). Spider: NPV/IRR/MSP versus −r … +r. Both are *local*: every other input stays at its base value.
- **Global sensitivity (Sobol).** All selected inputs are multiplied by independent factors drawn uniformly from [1 − r, 1 + r] and varied together, and the variance of the NPV is split between them (Saltelli et al., 2010, through SALib; Herman and Usher, 2017). S_i is the share of the variance that input *i* explains on its own; S_Ti adds every interaction it takes part in, so S_Ti − S_i is the interaction-only part. The S_i sum to 1 when the model is additive over the sampled range and to less than 1 when interactions matter. Saltelli sampling with `calc_second_order = False` needs n(d + 2) model runs for d inputs; the seed is fixed so the same settings always give the same indices. Confidence intervals are SALib's bootstrap values. This runs on demand from the Sensitivity tab, not as part of Run Assessment, because it needs roughly a thousand engine runs. *Operating life* is left out by default because the engine rounds it to whole years, which makes the output a step function and the indices noisy. The ± range is an assumption with a uniform distribution, not a fitted one, so the indices rank the inputs; they are not probabilities.
- Scenarios: user-defined multiplier sets (optimistic / realistic / pessimistic, plus AI suggestions only if the user adds them).
- Location comparison: the same project with each location's verified land rate, utility tariffs, exemption period, customs and VAT treatment; missing location data keep the project value and are flagged.

## Avoiding double counting
- Interest only in the equity view; depreciation never in cash flow; duty/VAT capitalised once; working capital and land recovered once at T; incentives applied once, only when documented; recoverable VAT excluded from costs.
