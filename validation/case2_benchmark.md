# Case 2 benchmark against the published study

The engine reproduces the paper's unit production cost (USD 1.18/kg) by construction of the inputs. NPV, IRR and MSP depend on the discount rate, tax rate, depreciation, construction period and escalation basis, which are in the paper's supplementary Table S19 and were not available. The table shows how the result moves with each undisclosed assumption. No variant was tuned to match the paper.

| Variant | NPV (USD M) | IRR | MSP (USD/kg) | dNPV/dprice (USD M per USD/kg) | Unit cost incl. dep. (USD/kg) |
|---|---|---|---|---|---|
| **Published (Tzitzili et al. 2025, Case A)** | 3.79 | 9.16 % | 1.36 | 73.00 | 1.18 |
| Base paper-basis assumptions (4 %/yr escalation of prices and costs, 1-yr construction, 7 %, 40 % tax) | 3.34 | 8.71 % | 1.380 | 94.1 | 1.337 |
| No escalation (constant prices) | -2.03 | 5.84 % | 1.444 | 71.2 | 1.337 |
| Costs escalate 4 %/yr, price constant | -29.08 | n/m (multiple sign changes) | 1.824 | 71.2 | 1.337 |
| 3-yr construction (30/40/30) | 3.16 | 8.57 % | 1.380 | 88.9 | 1.337 |
| No escalation + 3-yr construction | -3.10 | 5.25 % | 1.465 | 62.2 | 1.337 |
| Tax 25 % instead of 40 % | 6.71 | 10.28 % | 1.358 | 117.6 | 1.337 |
| Discount rate 10 % instead of 7 % | -2.16 | 8.71 % | 1.443 | 77.1 | 1.337 |