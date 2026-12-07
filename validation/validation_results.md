# Independent validation results

Engine = `tea/engine.py` (the app). Spreadsheet = `validation/independent_check.xlsx`, built from the case JSON inputs with live Excel formulas (no engine code), recalculated by LibreOffice Calc. Tolerance: |difference| < 0.01 % of the largest cash flow.

## Case 1 - IC production line, Sohar Industrial City (Oman tax basis)
File: `cases/case1_ic_line_oman_sohar.json`

| Indicator | Engine (app) | Independent spreadsheet | Difference |
|---|---|---|---|
| NPV | 5,398,141.15 | 5,398,141.15 | -0.0000 |
| IRR | 14.7561 % | 14.7561 % | 0.000000 pp |
| Simple payback from k=0 (yr) | 3.6806 | 3.6806 | |
| Max. abs. difference in annual net cash flow | | | 0.000000 |
| Max. abs. difference in annual income tax | | | 0.000000 |

Loss carry-forward expiry binding (hand check): no. **Result: AGREE.**

## Case 1 - IC production line (Sullivan Ex. 7-18, textbook basis)
File: `cases/case1_ic_line_textbook.json`

| Indicator | Engine (app) | Independent spreadsheet | Difference |
|---|---|---|---|
| NPV | 6,158,093.09 | 6,158,093.09 | 0.0000 |
| IRR | 15.3164 % | 15.3164 % | 0.000000 pp |
| Simple payback from k=0 (yr) | 3.5538 | 3.5538 | |
| Max. abs. difference in annual net cash flow | | | 0.000000 |
| Max. abs. difference in annual income tax | | | 0.000000 |

Loss carry-forward expiry binding (hand check): no. **Result: AGREE.**

Published results in the source:

- NPV (project, after tax): 6158093
- IRR (project, after tax): 0.153
- ATCF: [-70275000, 19500000, 21300000, 19380000, 18228000, 29367000]

## Case 2 - Duqm case (CO2-to-formic acid, Duqm SEZ, Oman tax basis)
File: `cases/case2_formic_acid_oman_duqm.json`

| Indicator | Engine (app) | Independent spreadsheet | Difference |
|---|---|---|---|
| NPV | -3,522,269.53 | -3,522,269.53 | 0.0000 |
| IRR | 7.8201 % | 7.8201 % | 0.000000 pp |
| Simple payback from k=0 (yr) | 10.1628 | 10.1628 | |
| Max. abs. difference in annual net cash flow | | | 0.000000 |
| Max. abs. difference in annual income tax | | | 0.000000 |

Loss carry-forward expiry binding (hand check): no. **Result: AGREE.**

## Case 2 - Duqm case (CO2-to-formic acid, Duqm SEZ, Oman tax basis) [variant: exemption applied]
File: `cases/case2_formic_acid_oman_duqm.json#holiday`

| Indicator | Engine (app) | Independent spreadsheet | Difference |
|---|---|---|---|
| NPV | -2,508,577.71 | -2,508,577.71 | -0.0000 |
| IRR | 8.4629 % | 8.4629 % | 0.000000 pp |
| Simple payback from k=0 (yr) | 9.6123 | 9.6123 | |
| Max. abs. difference in annual net cash flow | | | 0.000000 |
| Max. abs. difference in annual income tax | | | 0.000000 |

Loss carry-forward expiry binding (hand check): no. **Result: AGREE.**

## Case 2 - Duqm with incentives (eligibility assumed documented)
File: `cases/case2_formic_acid_oman_duqm_incentives.json`

| Indicator | Engine (app) | Independent spreadsheet | Difference |
|---|---|---|---|
| NPV | -1,918,514.86 | -1,918,514.86 | -0.0000 |
| IRR | 8.8017 % | 8.8017 % | -0.000000 pp |
| Simple payback from k=0 (yr) | 9.4191 | 9.4191 | |
| Max. abs. difference in annual net cash flow | | | 0.000000 |
| Max. abs. difference in annual income tax | | | 0.000000 |

Loss carry-forward expiry binding (hand check): no. **Result: AGREE.**

## Case 2 - Paper-basis case (CO2-to-formic acid, Tzitzili et al. 2025)
File: `cases/case2_formic_acid_paper.json`

| Indicator | Engine (app) | Independent spreadsheet | Difference |
|---|---|---|---|
| NPV | -2,156,282.29 | -2,156,282.29 | 0.0000 |
| IRR | 8.7115 % | 8.7115 % | 0.000000 pp |
| Simple payback from k=0 (yr) | 8.7926 | 8.7926 | |
| Max. abs. difference in annual net cash flow | | | 0.000000 |
| Max. abs. difference in annual income tax | | | 0.000000 |

Loss carry-forward expiry binding (hand check): no. **Result: AGREE.**

Published results in the source:

- Unit production cost (USD/kg): 1.18
- NPV (USD M): 3.79
- IRR: 0.0916
- Break-even price (USD/kg): 1.36
- ROI: 0.1675
- Payback (yr): 5.97
- NPV slope vs price (USD M per USD/kg): 73.0

## Custom Oman project - HDPE pipe extrusion plant, Sohar Industrial City (user-defined)
File: `cases/case3_custom_hdpe_pipe_sohar.json`

| Indicator | Engine (app) | Independent spreadsheet | Difference |
|---|---|---|---|
| NPV | 809,650.04 | 809,650.04 | -0.0000 |
| IRR | 11.6645 % | 11.6645 % | 0.000000 pp |
| Simple payback from k=0 (yr) | 7.9636 | 7.9636 | |
| Equity NPV | 264,448.49 | 264,448.49 | -0.0000 |
| Equity IRR | 15.1570 % | 15.1570 % | -0.000000 pp |
| Max. abs. difference in annual net cash flow | | | 0.000000 |
| Max. abs. difference in annual income tax | | | 0.000000 |

Loss carry-forward expiry binding (hand check): no. **Result: AGREE.**

## Custom Oman project - HDPE pipe extrusion plant, Sohar Industrial City (user-defined) [variant: exemption applied]
File: `cases/case3_custom_hdpe_pipe_sohar.json#holiday`

| Indicator | Engine (app) | Independent spreadsheet | Difference |
|---|---|---|---|
| NPV | 1,007,196.67 | 1,018,973.65 | -11,776.9788 |
| IRR | 12.0747 % | 12.0985 % | -0.023775 pp |
| Simple payback from k=0 (yr) | 7.6954 | 7.6769 | |
| Equity NPV | 337,589.33 | 353,268.73 | -15,679.4045 |
| Equity IRR | 15.4766 % | 15.5439 % | -0.067291 pp |
| Max. abs. difference in annual net cash flow | | | 22,950.000000 |
| Max. abs. difference in annual income tax | | | 22,950.000000 |

Loss carry-forward expiry binding (hand check): yes. **Result: DIFFERS - loss expiry binds (not modelled in sheet).**

## Summary

| Case | Engine NPV | Sheet NPV | Engine IRR | Sheet IRR | Max CF diff | Status |
|---|---|---|---|---|---|---|
| case1_ic_line_oman_sohar.json | 5,398,141 | 5,398,141 | 14.756 % | 14.756 % | 0.0000 | AGREE |
| case1_ic_line_textbook.json | 6,158,093 | 6,158,093 | 15.316 % | 15.316 % | 0.0000 | AGREE |
| case2_formic_acid_oman_duqm.json | -3,522,270 | -3,522,270 | 7.820 % | 7.820 % | 0.0000 | AGREE |
| case2_formic_acid_oman_duqm.json#holiday | -2,508,578 | -2,508,578 | 8.463 % | 8.463 % | 0.0000 | AGREE |
| case2_formic_acid_oman_duqm_incentives.json | -1,918,515 | -1,918,515 | 8.802 % | 8.802 % | 0.0000 | AGREE |
| case2_formic_acid_paper.json | -2,156,282 | -2,156,282 | 8.711 % | 8.711 % | 0.0000 | AGREE |
| case3_custom_hdpe_pipe_sohar.json | 809,650 | 809,650 | 11.664 % | 11.664 % | 0.0000 | AGREE |
| case3_custom_hdpe_pipe_sohar.json#holiday | 1,007,197 | 1,018,974 | 12.075 % | 12.098 % | 22,950.0000 | DIFFERS - loss expiry binds (not modelled in sheet) |

## NPV at the hurdle-rate sensitivity values

Engine NPV re-run at each rate versus the NPV of the spreadsheet's own cash-flow row discounted at that rate (the cash flows do not depend on the discount rate).

| Case | Rate | Engine NPV | Spreadsheet NPV | Agree |
|---|---|---|---|---|
| case1_ic_line_oman_sohar.json | 7.0 % | 16,958,065 | 16,958,065 | yes |
| case1_ic_line_oman_sohar.json | 8.0 % | 14,440,187 | 14,440,187 | yes |
| case1_ic_line_oman_sohar.json | 8.8 % | 12,504,448 | 12,504,448 | yes |
| case1_ic_line_oman_sohar.json | 10.0 % | 9,724,610 | 9,724,610 | yes |
| case1_ic_line_textbook.json | 7.0 % | 17,217,716 | 17,217,716 | yes |
| case1_ic_line_textbook.json | 8.0 % | 14,811,152 | 14,811,152 | yes |
| case1_ic_line_textbook.json | 8.8 % | 12,960,140 | 12,960,140 | yes |
| case1_ic_line_textbook.json | 10.0 % | 10,300,625 | 10,300,625 | yes |
| case2_formic_acid_oman_duqm.json | 7.0 % | 1,575,062 | 1,575,062 | yes |
| case2_formic_acid_oman_duqm.json | 8.0 % | -325,683 | -325,683 | yes |
| case2_formic_acid_oman_duqm.json | 8.8 % | -1,693,479 | -1,693,479 | yes |
| case2_formic_acid_oman_duqm.json | 10.0 % | -3,522,270 | -3,522,270 | yes |
| case2_formic_acid_oman_duqm_incentives.json | 7.0 % | 3,429,181 | 3,429,181 | yes |
| case2_formic_acid_oman_duqm_incentives.json | 8.0 % | 1,437,904 | 1,437,904 | yes |
| case2_formic_acid_oman_duqm_incentives.json | 8.8 % | 2,976 | 2,976 | yes |
| case2_formic_acid_oman_duqm_incentives.json | 10.0 % | -1,918,515 | -1,918,515 | yes |
| case2_formic_acid_paper.json | 7.0 % | 3,339,516 | 3,339,516 | yes |
| case2_formic_acid_paper.json | 8.0 % | 1,316,767 | 1,316,767 | yes |
| case2_formic_acid_paper.json | 8.8 % | -157,272 | -157,272 | yes |
| case2_formic_acid_paper.json | 10.0 % | -2,156,282 | -2,156,282 | yes |
| case3_custom_hdpe_pipe_sohar.json | 7.0 % | 2,698,703 | 2,698,703 | yes |
| case3_custom_hdpe_pipe_sohar.json | 8.0 % | 1,997,557 | 1,997,557 | yes |
| case3_custom_hdpe_pipe_sohar.json | 8.8 % | 1,490,707 | 1,490,707 | yes |
| case3_custom_hdpe_pipe_sohar.json | 10.0 % | 809,650 | 809,650 | yes |