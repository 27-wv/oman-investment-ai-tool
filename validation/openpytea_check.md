# Independent cross-check against OpenPyTEA

`compare.py` checks the engine against a spreadsheet written to the same conventions, so it proves the arithmetic. This check runs the same project through **OpenPyTEA 3.2.3** (MIT), a techno-economic package written independently of this tool, and reports every difference. Nothing was tuned to make the two agree, and the engine was not changed.

## Test project

The ammonia test project from the README: 10,000 t/yr at 300 OMR/t, 1 construction year and 3 operating years, fixed capital 3,000,000 OMR, working capital 300,000 OMR, electricity 5,000 kWh/t at 0.020 OMR/kWh, fixed cost 500,000 OMR/yr, no tax, no loan, no escalation, discount rate 10 %. Its cash flows are known by hand, so a third reference is available for both tools.

## What had to be translated

OpenPyTEA describes a plant differently, so three things are restated rather than copied. Each is forced by the package's own structure, not chosen to move the answer.

1. **Fixed capital.** OpenPyTEA builds it up as ISBL + OSBL + design and engineering + contingency from the installed equipment cost. OSBL, D&E and contingency are set to zero and the single equipment item is given a purchased cost of FCI / 3.2, which its Fluids installation factor turns back into an ISBL of 3,000,000 OMR.
2. **Daily rates.** Production and consumption are stated per day, so the annual figures are divided by 365.
3. **Fixed operating cost.** There is no free-form fixed cost, so 500,000 OMR/yr is entered through the maintenance factor with every other fixed-OPEX factor set to zero.

## Results

| Quantity | This tool | OpenPyTEA | Same |
|---|---|---|---|
| Fixed capital (OMR) | 3,000,000.00 | 3,000,000.00 | yes |
| Working capital (OMR) | 300,000.00 | 300,000.00 | yes |
| Annual revenue, steady state (OMR) | 3,000,000.00 | 3,000,000.00 | yes |
| Annual variable OPEX (OMR) | 1,000,000.00 | 1,000,000.00 | yes |
| Annual fixed OPEX (OMR) | 500,000.00 | 500,000.00 | yes |
| IRR | 0.206247 | 0.206247 | yes |
| NPV at 10 % (OMR) | 655,672.43 | 596,065.84 | **no** |

### Annual cash flows (OMR)

| Year k | This tool | OpenPyTEA | Difference |
|---|---|---|---|
| 0 | -3,300,000.00 | -3,300,000.00 | 0.00 |
| 1 | 1,500,000.00 | 1,500,000.00 | 0.00 |
| 2 | 1,500,000.00 | 1,500,000.00 | 0.00 |
| 3 | 1,800,000.00 | 1,800,000.00 | 0.00 |

## The one difference, and why

The cash flows agree to the cent and the IRR agrees to six decimals, which is the strongest part of this check: two independently written tools build the same yearly cash flows from the same project, including the working capital drawn before start-up and released in the final year.

The NPV differs by 59,606.58 OMR. The ratio between them is 1.100000, which is exactly 1 + i = 1.1. The two tools place the first cash flow at a different point in time:

* This tool follows the textbook convention (Sullivan et al., 2019, Ch. 4) in which `k = 0` is time zero and is **not** discounted, so the capital spent in the first construction year is paid at full value.
* OpenPyTEA discounts every year of the project, including the first, so the same cash flow is treated as falling at the end of year 1.

Discounting the engine's own cash flows one year later gives 596,065.84 OMR against OpenPyTEA's 596,065.84 OMR, a difference of -0.00 OMR. The convention accounts for the whole gap; nothing is left unexplained.

Neither convention is wrong. The textbook convention is the one the course and the benchmark cases use, and it is the one the independent spreadsheet in `compare.py` reproduces exactly, so the engine keeps it.

## Conclusion

An independently written package reproduces this tool's capital, working capital, revenue, operating costs, annual cash flows and IRR on the test project. The only difference is the discounting convention for the first year, which is documented, reproducible and fully accounted for. No change was made to `tea/engine.py` as a result of this check.

Reproduce with `python validation/openpytea_check.py` (needs `OpenPyTEA==3.2.3`).