# Phase 1 review: brief and economics files (CHPE5412)

Files reviewed: Semester Project brief (24 Nov 2026), the seven lecture PDFs (Introduction; Time Value of Money; Cost Concepts and Design Economics; Cost-Estimation Techniques; Evaluating a Single Project; Comparison and Selection among Alternatives; Breakeven and Sensitivity Analysis) and Sullivan, Wicks & Koelling, Engineering Economy, 17th ed. (2019).

## What the files provide
- Methods, not project data: time value of money (P/F, P/A, A/P, CRF), cost concepts, cost estimation (indexes, power sizing, percentage factors), PW/AW/FW, IRR, ERR, simple and discounted payback, after-tax cash flow (Sullivan Ch. 7, Eq. 7-18 to 7-21), MACRS GDS (Table 7-3), break-even and sensitivity (tornado/spider), comparison of alternatives.
- Worked examples used as tool test cases: Sullivan Examples 7-13 to 7-18 and Case 6.7 (see tests/test_engine.py).
- The brief states the task (tool, case studies, report) and requires a PowerPoint, which you asked me not to make.

## Missing information (filled from external sources, all logged in data/sources.json with links and the access date 6 Dec 2026)
- No numeric project data at all in the brief: prices, plant costs, Omani tax, utilities, land, financing all had to come from outside.
- No Omani tax, VAT, customs, incentive, utility tariff, land rate or interest rate data in the course files.

## Inconsistencies and errors found
- Sullivan Table 7-8 (Example 7-18): the tax column header prints -0.4 for a 25 % rate; the year-4 tax prints 3,772,200 (should be 3,772,000); a book value prints 6,912,900 (should be 6,912,000). Cash flows are internally consistent with 25 %, and the tool reproduces NPV 6,158,093 and IRR 15.3 %.
- Free-zone income tax exemption: 10 years under Royal Decree 38/2025 (EY) vs "up to 30 years" (Deloitte 2026). Not resolved silently: the tool uses 10 years by default and flags the conflict.

## Outdated or unavailable data
- Duqm (SEZAD) setup and running cost page last updated 2019.
- Water tariff from a 2020 announcement.
- No published industrial natural gas price (allocated/tendered by IGC under the 2025 framework): the user must enter it.
- Free-zone land rates (Sohar, Salalah) could not be verified.
- Electricity tariff (APSR 2025) is reset annually.

## Assumptions that materially change the economics (shown to the user, not auto-applied)
- Tax holiday or exemption: applied only when the user ticks that eligibility is documented.
- Tax-loss treatment (immediate credit vs carry-forward with 5-year expiry): the engine and spreadsheet differ by OMR 11,777 NPV on the custom case when expiry binds.
- Case 2 (Tzitzili 2025) tax rate, discount rate and depreciation not stated in the paper: labelled AI estimates (40 %, 7 %, 10-year straight line).
