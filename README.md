# Oman Manufacturing Techno-Economic Feasibility Tool

An interactive Streamlit application for preliminary (screening-level) techno-economic feasibility assessment of manufacturing projects at locations across Oman. A transparent, deterministic engine calculates all results; an optional AI assistant (Anthropic Claude API) gives advice only and never changes inputs or calculations.

Built for CHPE5412 Plant and Process Design, Sultan Qaboos University (semester project, Dec 2026).

## Folder structure

```
oman_tea_tool/
├── app.py                      Streamlit user interface: Home → project inputs → Run Assessment → results
├── requirements.txt          Pinned versions the tool was tested with
├── packages.txt              System package for Streamlit Community Cloud (Chromium, for PDF charts)
├── .streamlit/config.toml    Server and theme settings
├── tools/make_samples.py     Regenerates sample_outputs/ (PDF + Excel per case and for the ammonia test project)
├── tools/browser_checks/     Real-browser (Playwright) checks: input → Run → results, plus t_new_features.py for the estimator and Sobol
├── tea/                        Calculation package
│   ├── engine.py               Deterministic cash-flow engine and KPIs
│   ├── depreciation.py         SL, declining balance (Oman pools), MACRS, expense
│   ├── workflow.py             Example groups, clean new project, input validation, one-click run, run description
│   ├── analysis.py             Sensitivity, scenarios, location comparison, break-even utilisation
│   ├── model.py                Input dictionary, provenance labels, location application, currency
│   ├── charts.py               Plotly charts (used by both the app and the PDF report)
│   ├── capex_estimator.py      Equipment cost estimator: Turton correlations + CEPCI (optional)
│   ├── report.py               Input register, KPI table, PDF and Excel export
│   └── ai.py                   Rule-based checks + optional Claude assistant
├── data/
│   ├── sources.json            Source registry (name, link, access date, applicability)
│   └── locations.json          Oman location database (land, tariffs, incentives, conditions)
├── cases/                      Case studies as JSON (load them in the app)
│   ├── build_cases.py          Script that writes the case files, with every value's status/source
│   ├── case1_ic_line_textbook.json      Sullivan et al. (2019) Example 7-18 (benchmark)
│   ├── case1_ic_line_oman_sohar.json    Same project, Omani tax/location basis
│   ├── case2_formic_acid_paper.json     Tzitzili et al. (2025) Case A (paper basis)
│   ├── case2_formic_acid_oman_duqm.json Same plant, Duqm SEZ basis ("Duqm case")
│   ├── case2_formic_acid_oman_duqm_incentives.json  Duqm with SEZ incentives, eligibility assumed documented
│   └── case3_custom_hdpe_pipe_sohar.json Earlier custom-mode demo (not shown on the home page)
├── validation/
│   ├── build_check_workbook.py Builds the independent formula spreadsheet from case inputs
│   ├── independent_check.xlsx  Spreadsheet with live formulas (open in Excel/LibreOffice)
│   ├── recalc/                 Same workbook recalculated by LibreOffice
│   ├── compare.py              Engine vs spreadsheet comparison
│   ├── validation_results.md   Comparison results
│   ├── case2_benchmark.py / .md  Case 2 vs published paper (one assumption at a time)
│   ├── case2_reconciliation.py / .md  Why Case 2 differed from the paper, and what is still unexplained
│   ├── openpytea_check.py / .md  Same project through an independently written TEA package
├── tests/                      pytest: textbook benchmarks, integrity rules, UI workflow, AI layer (mocked)
└── docs/METHODS.md             Formulas and conventions (also shown in the app)
```

## Install and run (Windows, macOS or Linux)

1. Install Python 3.13 (the version the tool was tested with; 3.10 or newer should work).
2. In a terminal, in this folder:
   ```
   python -m venv .venv
   .venv\Scripts\activate          (Windows)   |   source .venv/bin/activate   (macOS/Linux)
   pip install -r requirements.txt
   streamlit run app.py
   ```
3. The app opens at http://localhost:8501.

Optional AI features: set an Anthropic API key before starting (`set ANTHROPIC_API_KEY=...` on Windows, `export ANTHROPIC_API_KEY=...` on macOS/Linux), or sign in with `ant auth login`. Without credentials every calculation, chart and report still works; only the "AI assistant" buttons are disabled. Clicking an AI button sends the project inputs and results to Anthropic's API.

PDF export renders charts with Kaleido, which needs Google Chrome or Chromium installed on the machine.

## How the app works

* **Home** has three cards: *Case 1 — Integrated Circuit Production Line* (textbook and Sohar versions), *Case 2 — Formic Acid Plant* (paper basis, Duqm, Duqm with incentives) and *New Project in Oman*. Each case opens an editable copy; *Reload original* brings back the saved example. Leaving a project with unsaved edits offers *Save project file (.json)*.
* **New Project** starts clean: empty product, CAPEX, variable- and fixed-cost tables; no capacity, prices, land, start-up, working capital, salvage, decommissioning or loan values. General defaults (utilisation 100 %, yield 100 %, 10 % discount rate) are labelled *Default*. Choose a location and click *Apply location data* to copy its published values.
* **Two switches**, both OFF for a new project: *Include taxes and customs* and *Include loan financing*. While a switch is OFF its fields are hidden and have no effect; values typed earlier are kept. The discount rate is always visible. Example cases set the switches so their documented results reproduce.
* **Run Assessment** is the only button that calculates. Editing never runs the model. Results, charts, comparisons, PDF and Excel all come from the same run, and each export names its run number and time. After an edit the app shows *Inputs changed. Click Run Assessment to update results.*
* Percentages are entered as percent (10 for 10 %). Fractions are labelled as fractions with an example (0.6 = 60 %).

### Two optional extras

* **Global sensitivity (Sobol).** The tornado chart moves one input at a time. On *Results → Sensitivity & scenarios* there is a second chart beside it that varies every input together over the same ± range and splits the variance of the NPV between them: S1 is what an input explains on its own, ST adds its interactions. It needs about a thousand engine runs, so it is started with its own button rather than being part of Run Assessment, and the result is included in the PDF and Excel once it has been run. Fixed seed, so the same settings always give the same indices.
* **Equipment CAPEX estimator.** On *Project inputs → Capital & land* you can list the main equipment with sizes and get a purchased and installed cost from published size-cost correlations (mostly Turton et al. 2018, Appendix A), escalated to a chosen year with the CEPCI and converted at the CBO peg. It is a study-level estimate (about −30 % to +50 %), it is shown against the CAPEX you typed in, and it changes nothing until you click *Add to the CAPEX table* — rows added that way are labelled *Derived / calculated* with their source.

## Demonstration steps (about 10 minutes)

1. **Case 1 benchmark.** Home → *Case 1* → *Textbook basis* → *Run Assessment*. NPV = 6,158,093 USD and IRR = 15.3 %, the published values of Sullivan et al. (2019) Example 7-18.
2. **Case 1 in Oman.** Choose the *Sohar Industrial City* version → *Run Assessment*: CIT 15 %, Oman pool-3 depreciation, 5-year loss carry-forward, 5 % customs, Madayn land lease.
3. **Case 2.** Home → *Case 2*; run each version. The Summary shows the basis of the result, NPV/IRR at 7 %, 8 %, 8.8 % and 10 %, and the three saved runs side by side (not a pure location comparison). See `validation/case2_reconciliation.md`.
4. **New project.** Home → *New Project in Oman*. Example test inputs (test assumptions, not data): 10,000 t/yr ammonia at 300 OMR/t, 1-year construction, 3-year operation, 3,000,000 OMR capital, electricity 5,000 kWh/t × 0.020 OMR/kWh, fixed cost 500,000 OMR/yr, working capital 300,000 OMR, both switches OFF, discount rate 10 %. Expected: cash flows −3,300,000, +1,500,000, +1,500,000, +1,800,000 OMR; NPV 655,672.43 OMR; IRR 20.62 % (at 12 %: NPV 516,280.98 OMR).
5. **Switches.** Turn *Include taxes and customs* on (Oman reference values appear beside the fields) and/or *Include loan financing* on (project and equity results are shown separately), then *Run Assessment*.
6. **Report.** Results → *Report & downloads* → *Build PDF report* / *Build Excel workbook*.
7. **Validation.** `python -m pytest -q tests`, `python validation/compare.py` (engine vs an independent formula spreadsheet) and `python validation/openpytea_check.py` (the same project through OpenPyTEA, a separately written TEA package).
8. **Sobol.** Results → *Sensitivity & scenarios* → *Run Sobol analysis* (about 15 s at the standard sample size).
9. **CAPEX estimator.** Project inputs → *Capital & land* → *Open the equipment cost estimator*. A 10 kW carbon-steel centrifugal pump costs 3,950 USD on the 2001 Turton basis, 8,014 USD escalated to 2024, 25,646 USD installed for a fluids plant.

## Deploying online (Streamlit Community Cloud, free)

1. Put this folder in a GitHub repository (private is fine).
2. Go to https://share.streamlit.io, sign in with GitHub, choose *Create app* → *Deploy a public app from GitHub*.
3. Repository: your repository; Branch: `main`; Main file path: `app.py`. Under *Advanced settings* choose Python 3.13 if it is offered.
4. Optional, for the AI tab: in *Advanced settings* → *Secrets*, add `ANTHROPIC_API_KEY = "..."`. Never commit the key.
5. Click *Deploy*. The app gets a `https://<name>.streamlit.app` address.

`packages.txt` asks the host to install Chromium so PDF reports can include charts. If chart rendering fails on a host, the PDF is still produced and says which charts could not be rendered.

## Input status labels

Every sourced input shows its label beside the field (Verified, Course files, Derived, User, AI estimate, Default). The full labels are: *Verified source data* (credible external source, see `data/sources.json`), *Value from student's course files*, *User-defined assumption*, *AI-generated estimate*, *Derived / calculated*, *Unverified*. Editing a sourced value in the app re-labels it as a user-defined assumption.

## Known limitations

See *Results → Methods*, the PDF report's limitations section, and the technical report. The AI assistant was tested with a mocked client only; live API calls were not executed during development because no API key was available in the build environment.

The two extras above have limits of their own:

* **Sobol indices** rank the inputs under a symmetric uniform range that the user chooses. That range is an assumption, not a fitted distribution, so the indices say which inputs drive the spread; they are not probabilities of any outcome. *Operating life* is left out by default because the engine rounds it to whole years, which makes the output a step function and the indices noisy.
* **The CAPEX estimator** is a study-level estimate from generic correlations. It covers process equipment only: no land, working capital, licences, site preparation or owner's costs. It extrapolates above a correlation's published size range and refuses sizes below it, warning in both cases. Two conventions of the correlation package are worth knowing and are stated in the app: the material factor multiplies the installed cost rather than the purchased cost, so the purchased-cost column is the carbon-steel figure for that size; and Turton's own tables instead apply a material factor to the purchased cost.
* **The OpenPyTEA cross-check** matches capital, working capital, revenue, operating costs, annual cash flows and IRR exactly on the ammonia test project. The NPV differs because OpenPyTEA discounts the first year while this tool follows the textbook convention of an undiscounted time zero; the difference is exactly a factor of (1 + i) and nothing is left unexplained. See `validation/openpytea_check.md`.
