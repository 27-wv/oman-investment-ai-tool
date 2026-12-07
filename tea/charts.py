"""Plotly figures. The same functions feed the app and the downloadable report,
so report diagrams always match the application's calculations.

Layout rules (fixed after the overlap review):
* legend above the plot area, below the title, never on top of data;
* long category names on horizontal bars, wrapped to two lines;
* axis titles carry currency, scale and unit ("OMR million", "t/yr");
* long projects get fewer year ticks, but every year is still plotted;
* annotations are anchored inside the plot and never on top of the point they mark.
"""
from __future__ import annotations

import textwrap

import numpy as np
import pandas as pd
import plotly.graph_objects as go

# Categorical palette in fixed order (dataviz reference palette, light mode)
S = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
from . import theme as T
POS, NEG, GRID, TXT, TXT2 = T.TEAL, T.NEG, "#ECE6DA", T.INK, T.INK_SOFT
FONT = T.SANS


def _wrap(s, width=26):
    return "<br>".join(textwrap.wrap(str(s), width)) or str(s)


def _layout(fig, title, xt, yt, subtitle=None, height=440, legend=True):
    full = f"<b>{title}</b>" + (f"<br><span style='font-size:12px;color:{TXT2}'>{subtitle}</span>" if subtitle else "")
    top = 78 if subtitle else 52
    fig.update_layout(title=dict(text=full, x=0, xanchor="left", xref="container", yref="container", y=1, yanchor="top",
                                 pad=dict(t=14, l=12), font=dict(family=FONT, size=16, color=TXT)),
                      template="plotly_white", height=height,
                      margin=dict(l=20, r=30, t=top + (28 if legend else 0), b=60, autoexpand=True),
                      font=dict(family=FONT, size=12, color=TXT),
                      showlegend=legend,
                      legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0,
                                  font=dict(size=11), bgcolor="rgba(255,255,255,0)"),
                      hoverlabel=dict(bgcolor="white"), bargap=0.25,
                      paper_bgcolor="white", plot_bgcolor="white")
    fig.update_xaxes(title_text=xt, gridcolor=GRID, zerolinecolor="#888888", automargin=True, title_standoff=8,
                     tickfont=dict(color=TXT), title_font=dict(color=TXT), linecolor="#B9B0A0")
    fig.update_yaxes(title_text=yt, gridcolor=GRID, zerolinecolor="#888888", automargin=True, title_standoff=8,
                     tickfont=dict(color=TXT), title_font=dict(color=TXT), linecolor="#B9B0A0")
    return fig


def _m(cur):
    return f"{cur} million"


def _year_axis(fig, ks, res=None):
    """Integer year ticks; thin them for long projects (data are all kept)."""
    n = len(ks)
    step = 1 if n <= 14 else 2 if n <= 28 else 5
    cy = None
    if res is not None and "Calendar year" in res.cf and res.cf["Calendar year"].notna().all():
        cy = list(res.cf["Calendar year"])
    vals = [k for i, k in enumerate(ks) if i % step == 0 or i == n - 1]
    if vals and len(vals) > 1 and vals[-1] - vals[-2] < step:
        vals.pop(-2)
    text = [f"{k}<br>{cy[list(ks).index(k)]}" if cy else str(k) for k in vals]
    fig.update_xaxes(tickmode="array", tickvals=vals, ticktext=text, range=[min(ks) - 0.6, max(ks) + 0.6])
    fig.update_yaxes(zeroline=True, zerolinewidth=1.5, zerolinecolor="#555555")


def _phases(fig, res):
    C, Tend = res.trace["C"], res.trace["T"]
    fig.add_vrect(x0=-0.5, x1=C - 0.5, fillcolor="#EFE9DD", opacity=0.8, line_width=0, layer="below",
                  annotation_text="Construction", annotation_position="top left",
                  annotation_font=dict(size=11, color=TXT2))
    fig.add_vrect(x0=C - 0.5, x1=Tend + 0.5, fillcolor=T.TEAL_LIGHT, opacity=0.45, line_width=0, layer="below",
                  annotation_text="Operation", annotation_position="top",
                  annotation_font=dict(size=11, color=TXT2))
    fig.add_vline(x=Tend + 0.45, line_dash="dot", line_color=NEG, line_width=1.5,
                  annotation_text="Closure (end of last year)", annotation_position="top left",
                  annotation_font=dict(size=11, color=NEG))


def capex_breakdown(res, cur):
    df = res.trace["capex"]
    if df.empty:
        return None
    g = df.groupby("Group")[["Base amount", "Customs duty", "Non-recoverable VAT"]].sum()
    g["Total"] = g.sum(axis=1)
    g = g.sort_values("Total")
    fig = go.Figure()
    for i, col in enumerate(["Base amount", "Customs duty", "Non-recoverable VAT"]):
        if g[col].sum() > 0:
            fig.add_bar(y=[_wrap(x) for x in g.index], x=g[col] / 1e6, name=col, orientation="h", marker_color=(T.TEAL, T.COPPER, T.SLATE)[i],
                        marker_line_color="white", marker_line_width=2,
                        hovertemplate="%{y}<br>" + col + ": %{x:,.3f} M<extra></extra>")
    fig.update_layout(barmode="stack")
    tot = res.kpi["FCI (base-year money)"]
    return _layout(fig, "Fixed capital investment by cost group", _m(cur) + " (base-year money)", None,
                   f"FCI = {tot/1e6:,.2f} {cur} million; excludes land, working capital and start-up",
                   height=max(320, 55 * len(g) + 180))


def opex_breakdown(res, cur):
    k = res.trace
    sk = res.kpi["Steady-state operating year"] + k["C"] - 1
    rows = {}
    for cat, arr in k["var_by_cat"].items():
        rows[f"{cat} (variable)"] = arr[sk]
    for cat, arr in k["fix_by_cat"].items():
        rows[f"{cat} (fixed)"] = arr[sk]
    rows = {a: b for a, b in rows.items() if abs(b) > 0}
    if not rows:
        return None
    s = pd.Series(rows).sort_values()
    colors = [T.TEAL if "(variable)" in n else T.COPPER for n in s.index]
    fig = go.Figure(go.Bar(y=[_wrap(x, 30) for x in s.index], x=s.values / 1e6, orientation="h", marker_color=colors,
                           marker_line_color="white", marker_line_width=2,
                           hovertemplate="%{y}: %{x:,.3f} M<extra></extra>", showlegend=False))
    fig.add_bar(y=[None], x=[None], marker_color=T.TEAL, name="Variable cost")
    fig.add_bar(y=[None], x=[None], marker_color=T.COPPER, name="Fixed cost")
    return _layout(fig, f"Annual cash operating cost, operating year {res.kpi['Steady-state operating year']}",
                   _m(cur) + " per year (as spent)", None,
                   f"Total = {s.sum()/1e6:,.2f} {cur} million/yr; depreciation and financing are not operating costs",
                   height=max(320, 42 * len(s) + 180))


def cashflow_chart(res, cur):
    cf = res.cf
    x = list(cf["k (end of year)"])
    y = cf["Project net cash flow"] / 1e6
    fig = go.Figure()
    for nm, col, keep in (("Annual net cash flow, positive (bars)", POS, lambda v: v >= 0),
                          ("Annual net cash flow, negative (bars)", NEG, lambda v: v < 0)):
        yy = [v if keep(v) else None for v in y]
        if any(v is not None for v in yy):
            fig.add_bar(x=x, y=yy, name=nm, marker_color=col, marker_line_width=0,
                        hovertemplate="Year %{x}: %{y:,.3f} M<extra></extra>")
    fig.update_layout(barmode="relative")
    fig.add_scatter(x=x, y=cf["Cumulative project cash flow"] / 1e6, name="Cumulative, undiscounted (solid)",
                    mode="lines+markers", line=dict(color=T.COPPER, width=2.5),
                    marker=dict(size=8, symbol="circle", line=dict(color="white", width=1.5)))
    fig.add_scatter(x=x, y=cf["Cumulative discounted cash flow"] / 1e6, name="Cumulative, discounted (dashed)",
                    mode="lines+markers", line=dict(color=T.SLATE, width=2.5, dash="dash"),
                    marker=dict(size=8, symbol="diamond", line=dict(color="white", width=1.5)))
    _phases(fig, res)
    _year_axis(fig, x, res)
    k = res.kpi
    sub = (("After-tax" if k.get("Taxes included", True) else "Before-tax (taxes switched off)")
           + f" project cash flows, end of year; discount rate {k['Discount rate']*100:.2f} %; "
           f"NPV {k['NPV (project, after tax)']/1e6:,.3f} {cur} million")
    return _layout(fig, "Annual and cumulative project cash flow", "End of year k (k = 0: end of first construction year)",
                   _m(cur), sub, height=470)


def timeline_chart(res, cur):
    cf = res.cf
    fig = go.Figure()
    comps = [("Fixed capital", -1, S[0]), ("Land purchase", -1, S[6]), ("Working capital", -1, S[3]),
             ("Start-up / overhaul / decommissioning", -1, S[4]), ("Income tax (project)", -1, S[7]),
             ("Total revenue", 1, S[2]), ("Total cash OPEX", -1, S[1]),
             ("Salvage value", 1, S[5]), ("Working capital recovery", 1, S[3]), ("Land recovery", 1, S[6])]
    x = list(cf["k (end of year)"])
    for name, sign, col in comps:
        pat = "/" if name in ("Working capital recovery", "Land recovery") else ""   # same hue as the outflow it returns
        v = cf[name] * sign / 1e6
        if np.abs(v).sum() > 0:
            fig.add_bar(x=x, y=v, name=name, marker_color=col, marker_pattern_shape=pat,
                        marker_line_color="white", marker_line_width=1,
                        hovertemplate=name + " year %{x}: %{y:,.3f} M<extra></extra>")
    fig.update_layout(barmode="relative")
    _phases(fig, res)
    _year_axis(fig, x, res)
    C, T = res.trace["C"], res.trace["T"]
    return _layout(fig, "Cash-flow timeline: construction, operation and closure",
                   "End of year k", _m(cur) + " (inflows +, outflows −)",
                   f"Operation k = {C} to {T}; working capital, salvage and land recovered at k = {T} (hatched = recovery)",
                   height=500)


def breakeven_chart(res, cur, unit):
    k = res.kpi
    q100 = k["Sales volume at 100 % utilisation"]
    if not q100:
        return None
    p = k["Selling price (main product)"]
    by = k.get("By-product revenue per unit sold", 0.0)   # same basis as the break-even KPI
    v = k["Variable cost per unit sold"]
    F = k["Annual fixed OPEX (steady state)"]
    D = k["Annual depreciation (steady-state year)"]
    qmax = q100 * 1.1
    q = np.linspace(0, qmax, 60)
    fig = go.Figure()
    fig.add_scatter(x=q, y=(p + by) * q / 1e6, name="Revenue", line=dict(color=T.TEAL, width=2.5))
    fig.add_scatter(x=q, y=(F + v * q) / 1e6, name="Total cash cost", line=dict(color=T.COPPER, width=2.5))
    fig.add_scatter(x=q, y=(F + D + v * q) / 1e6, name="Total cost incl. depreciation",
                    line=dict(color=T.COPPER, width=2, dash="dash"))
    fig.add_scatter(x=q, y=np.full_like(q, F / 1e6), name="Fixed cash cost", line=dict(color=TXT2, width=1.5, dash="dot"))
    be = k["Break-even sales volume (cash)"]
    if be is not None and 0 <= be <= qmax:
        fig.add_scatter(x=[be], y=[(p + by) * be / 1e6], mode="markers", name="Cash break-even point",
                        marker=dict(size=11, color=TXT, symbol="circle", line=dict(color="white", width=2)),
                        hovertemplate="Break-even %{x:,.0f} " + unit + "/yr<extra></extra>")
        fig.add_vline(x=be, line_dash="dot", line_color=TXT, line_width=1)
        txt = f"Cash break-even: {be:,.0f} {unit}/yr<br>({be/q100*100:.0f} % of capacity)"
    else:
        txt = "Cash break-even not reached within 110 % of capacity" if be is None or be > 0 else "No cash break-even"
    # label box in the upper-left corner, inside the plot, away from the intersection
    fig.add_annotation(xref="paper", yref="paper", x=0.01, y=0.99, xanchor="left", yanchor="top", text=txt,
                       showarrow=False, align="left", bgcolor="rgba(255,255,255,0.9)", bordercolor="#cccccc",
                       borderwidth=1, borderpad=4, font=dict(size=12))
    fig.add_vline(x=k["Annual sales volume (steady state)"], line_dash="dash", line_color=S[2], line_width=1.5)
    fig.add_annotation(x=k["Annual sales volume (steady state)"], y=0, yref="paper", yanchor="bottom", xanchor="right",
                       text="Expected sales ", showarrow=False, font=dict(size=11, color=S[5]))
    fig.update_xaxes(range=[0, qmax], tickformat=",.0f")
    sub = (f"Steady-state year, base-year prices: p = {p+by:,.2f} {cur}/{unit} (incl. by-products), "
           f"v = {v:,.2f} {cur}/{unit}, F = {F/1e6:,.3f} {cur} million/yr")
    return _layout(fig, "Break-even chart", f"Annual sales volume ({unit}/yr)", _m(cur) + " per year", sub, height=470)


def tornado_chart(base, df, cur, low, high):
    b = base["NPV"] / 1e6
    d = df.copy()
    d["swing"] = (d["NPV (high)"] - d["NPV (low)"]).abs()
    d = d.sort_values("swing")
    labels = [_wrap(x, 28) for x in d["Parameter"]]
    fig = go.Figure()
    fig.add_bar(y=labels, x=d["NPV (low)"] / 1e6 - b, base=b, orientation="h",
                name=f"Input × {low:g} (lower)", marker_color=T.COPPER,
                hovertemplate="%{y}<br>NPV %{x:,.3f} M<extra></extra>")
    fig.add_bar(y=labels, x=d["NPV (high)"] / 1e6 - b, base=b, orientation="h",
                name=f"Input × {high:g} (higher)", marker_color=T.TEAL,
                hovertemplate="%{y}<br>NPV %{x:,.3f} M<extra></extra>")
    fig.add_vline(x=b, line_color=TXT, line_width=1.5)
    fig.update_layout(barmode="overlay")
    return _layout(fig, "Sensitivity of project NPV (tornado)", f"Project NPV, {_m(cur)}", None,
                   f"One input changed at a time; black line = base NPV {b:,.3f} {cur} million",
                   height=max(340, 40 * len(d) + 200))


def sobol_chart(df, meta, metric="NPV"):
    """Sobol first-order (S1) and total-order (ST) indices, same bar style as the
    tornado chart. Error bars are SALib's bootstrap confidence intervals."""
    if df is None or df.empty:
        return None
    d = df.copy()                      # already sorted ascending by ST
    labels = [_wrap(x, 28) for x in d["Parameter"]]
    fig = go.Figure()
    fig.add_bar(y=labels, x=d["S1"], orientation="h", name="First order (S1): on its own",
                marker_color=T.COPPER, marker_line_color="white", marker_line_width=1.5,
                error_x=dict(type="data", array=d["S1 conf"], color=TXT2, thickness=1.2, width=4),
                hovertemplate="%{y}<br>S1 = %{x:.3f}<extra></extra>")
    fig.add_bar(y=labels, x=d["ST"], orientation="h", name="Total order (ST): incl. interactions",
                marker_color=T.TEAL, marker_line_color="white", marker_line_width=1.5,
                error_x=dict(type="data", array=d["ST conf"], color=TXT2, thickness=1.2, width=4),
                hovertemplate="%{y}<br>ST = %{x:.3f}<extra></extra>")
    fig.update_layout(barmode="group")
    rng = meta.get("range", 0.2) * 100
    s1 = meta.get("sum_S1")
    sub = (f"All inputs varied together, ±{rng:g} %; {meta.get('runs', 0):,} model runs "
           f"(Sobol, n = {meta.get('n', '?')}); bars show the share of the variance in {metric}")
    if s1 is not None:
        sub += f"; S1 sums to {s1:.2f}"
    return _layout(fig, f"Global sensitivity of {metric} (Sobol indices)",
                   "Share of the variance in " + metric + " (0 to 1)", None, sub,
                   height=max(340, 46 * len(d) + 200))


def spider_chart(df, cur, metric="NPV", unit="unit"):
    fig = go.Figure()
    syms = ["circle", "square", "diamond", "triangle-up", "x", "cross", "star", "triangle-down"]
    for i, (name, g) in enumerate(df.groupby("Parameter", sort=False)):
        y = g[metric] / 1e6 if metric == "NPV" else (g[metric] * 100 if metric == "IRR" else g[metric])
        fig.add_scatter(x=g["Change (%)"], y=y, name=name, mode="lines+markers",
                        line=dict(color=S[i % len(S)], width=2, dash=None if i < len(S) else "dash"),
                        marker=dict(size=8, symbol=syms[i % len(syms)]))
    yt = {"NPV": f"Project NPV, {_m(cur)}", "IRR": "IRR (%)", "MSP": f"Minimum selling price ({cur}/{unit})"}[metric]
    n = df["Parameter"].nunique()
    fig = _layout(fig, f"Spider plot: {metric} versus change in each input", "Change in input from base value (%)", yt,
                  "One input varied at a time; legend lists the inputs", height=max(460, 30 * n + 200))
    # many series: legend in its own column at the right, never over the title or the data
    fig.update_layout(legend=dict(orientation="v", yanchor="top", y=1, xanchor="left", x=1.02, font=dict(size=11)),
                      margin=dict(t=78, r=10))
    return fig


def scenario_chart(df, cur):
    d = df.iloc[::-1]
    fig = go.Figure()
    irr = ["IRR n/a" if i is None or i != i else f"IRR {i*100:.1f} %" for i in d["IRR"]]
    fig.add_bar(y=[_wrap(s, 26) for s in d["Scenario"]], x=d["NPV"] / 1e6, orientation="h",
                marker_color=[POS if v >= 0 else NEG for v in d["NPV"]],
                text=[f"{v/1e6:,.2f} M; {t}" for v, t in zip(d["NPV"], irr)], textposition="outside", cliponaxis=False,
                hovertemplate="%{y}: %{x:,.3f} M<extra></extra>", showlegend=False)
    lo, hi = min(0, d["NPV"].min() / 1e6), max(0, d["NPV"].max() / 1e6)
    pad = (hi - lo) * 0.45 or 1
    fig.update_xaxes(range=[lo - (pad if lo < 0 else 0.05 * pad), hi + pad])
    fig.update_yaxes(zeroline=True)
    return _layout(fig, "Scenario comparison: project NPV", f"Project NPV, {_m(cur)}", None,
                   "Scenario multipliers are user-defined assumptions", height=max(320, 55 * len(d) + 170), legend=False)


def location_chart(df, cur):
    d = df.sort_values("NPV")
    fig = go.Figure(go.Bar(y=[_wrap(x, 26) for x in d["Location"]], x=d["NPV"] / 1e6, orientation="h",
                           marker_color=[POS if v >= 0 else NEG for v in d["NPV"]],
                           text=[f"IRR {i*100:.1f} %" if i is not None and i == i else "IRR n/a" for i in d["IRR"]],
                           textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: NPV %{x:,.3f} M<extra></extra>"))
    lo, hi = min(0, d["NPV"].min() / 1e6), max(0, d["NPV"].max() / 1e6)
    pad = (hi - lo) * 0.25 or 1
    fig.update_xaxes(range=[lo - (pad if lo < 0 else 0), hi + pad])
    return _layout(fig, "Location comparison: project NPV with identical project assumptions",
                   f"Project NPV, {_m(cur)}", None,
                   "Only land rate, utility tariffs (where verified), tax exemption, customs and VAT change by location",
                   height=max(320, 50 * len(d) + 170), legend=False)


def for_print(fig, width=820):
    """Copy of a figure sized for an A4 page: larger fonts so labels stay readable at print size."""
    f = go.Figure(fig)
    f.update_layout(width=width, font=dict(size=14), legend=dict(font=dict(size=13)),
                    title=dict(font=dict(size=17)))
    f.update_annotations(font_size=13)
    return f
