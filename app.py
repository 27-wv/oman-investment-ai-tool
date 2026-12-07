"""Oman Industrial Feasibility Tool (Streamlit app).

Run:  streamlit run app.py

Workflow: Home -> project inputs (draft) -> Run Assessment -> results.
The draft is the only source of truth for inputs; widgets are initialised from it
and write back to it on every rerun. Calculations run only when the user clicks
Run Assessment, on a frozen copy of the draft.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from tea import ai, analysis, capex_estimator, charts, report, theme
from tea.engine import DEFAULT_DEP_CLASSES
from tea.model import (STATUS_LABELS, apply_location, get_path, load_locations, load_sources,
                       mark_user_edit, reference_note, set_path)
from tea.workflow import (CASE_GROUPS, TAX_REFERENCES, blank_project, canon, load_example, plain,
                          run_assessment, validate)

st.set_page_config(page_title="Oman Industrial Feasibility Tool", layout="wide", page_icon="🏭",
                   initial_sidebar_state="collapsed")
ROOT = Path(__file__).resolve().parent
SOURCES = load_sources()
LOCS = load_locations()
ss = st.session_state

st.markdown(theme.css(), unsafe_allow_html=True)
IMG = ROOT / "static" / "img"

# ---------------------------------------------------------------------------
# session state
# ---------------------------------------------------------------------------
ss.setdefault("view", "home")
ss.setdefault("projects", {})   # key -> project record
ss.setdefault("cur", None)
ss.setdefault("variant", {"case1": 0, "case2": 0})
ss.setdefault("_wmeta", {})   # widget key -> how to write its value into the draft


def new_record(draft, original=None):
    return {"draft": draft, "original": copy.deepcopy(original) if original else None, "V": 0,
            "saved_sig": canon(draft), "runs": 0, "run": None, "run_sig": None, "errors": None,
            "loc_log": None, "pdf": None, "xlsx": None, "ai_text": "", "ai_scen": [], "ai_guidance": "",
            "capex_est": None}


def project_key(group, idx=None):
    return group if group == "new" else f"{group}:{idx}"


def open_project(group, idx=0):
    key = project_key(group, idx)
    if key not in ss.projects:
        if group == "new":
            ss.projects[key] = new_record(blank_project())
        else:
            fn = CASE_GROUPS[group]["variants"][idx][1]
            ss.projects[key] = new_record(load_example(fn), load_example(fn))
    if group != "new":
        ss.variant[group] = idx
    ss.cur = key
    ss.view = "project"


STATUS_COLOR = {"verified": "green", "from_files": "blue", "derived": "gray", "ai": "orange", "user": "violet"}
STATUS_SHORT = {"verified": "Verified", "from_files": "Course files", "derived": "Derived", "ai": "AI estimate - verify",
                "user": "User"}


# ---------------------------------------------------------------------------
# HOME
# ---------------------------------------------------------------------------
HOME_CARDS = [
    ("case1", "Case 1", "Integrated Circuit Production Line", "card_case1.jpg",
     "Semiconductor wafer and chip",
     "Explore the textbook example and its Sohar industrial scenario.", "Open Case 1"),
    ("case2", "Case 2", "Formic Acid Plant", "card_case2.jpg", "Chemical plant vessels and piping",
     "Compare the paper-basis scenario with Duqm, with and without incentives.", "Open Case 2"),
    ("new", "Custom project", "New Project in Oman", "card_new.jpg", "Industrial site plan with a location pin",
     "Enter your plant data, choose an Omani location, and run your own assessment.", "Start new project"),
]


def home():
    left, right = st.columns([1, 1.55], vertical_alignment="center", gap="large")
    with left:
        st.markdown("<h1 class='home-title'>Oman Industrial Feasibility Tool</h1><div class='home-rule'></div>"
                    "<p class='home-lead'>Explore two case studies or assess your own manufacturing project in Oman.</p>",
                    unsafe_allow_html=True)
    with right:
        st.image(str(IMG / "hero_port.jpg"), width="stretch")
    with st.container(key="cards"):
        cols = st.columns(3, gap="medium")
        for col, (g, tag, title, img, alt, text, btn) in zip(cols, HOME_CARDS):
            with col:
                with st.container(key=f"card_{g}"):
                    st.image(str(IMG / img), width="stretch")
                    st.markdown(f"<span class='badge'>{tag}</span><div class='card-title'>{title}</div>"
                                f"<div class='card-text'>{text}</div>", unsafe_allow_html=True)
                    edited = [k for k, r in ss.projects.items()
                              if k.split(":")[0] == g and r["saved_sig"] != canon(r["draft"])]
                    if edited:
                        st.caption("You have unsaved edits in this project in this browser session.")
                    with st.container(key=f"go_{g}"):
                        if st.button(btn, key=f"open_{g}", type="primary", width="stretch"):
                            open_project(g, ss.variant.get(g, 0) if g != "new" else None)
                            st.rerun()
    st.markdown("<div class='home-foot'>For preliminary investment screening.</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# PROJECT VIEW helpers (use the current record R / draft D / version V)
# ---------------------------------------------------------------------------
UI_ERRORS: list[dict] = []


def wkey(path):
    return f"{ss.cur}|{R['V']}|{path}"


def badge(path):
    pr = (D.get("provenance") or {}).get(path)
    if not pr:
        return ""
    s = pr.get("status", "user")
    if s == "user" and str(pr.get("note", "")).startswith("Default"):
        return "  :gray[Default]"
    return f"  :{STATUS_COLOR.get(s, 'gray')}[{STATUS_SHORT.get(s, s)}]"


def helptext(path, extra=""):
    pr = (D.get("provenance") or {}).get(path) or {}
    src = SOURCES.get(pr.get("source") or "", {}).get("name")
    bits = [extra] if extra else []
    if pr:
        bits.append(f"Status: {STATUS_LABELS.get(pr.get('status', 'user'))}." + (f" Source: {src}." if src else ""))
        if pr.get("note"):
            bits.append(str(pr["note"]))
    return "\n\n".join(bits) or None


def _same(a, b):
    if a is None or b is None:
        return a is b
    try:
        return abs(float(a) - float(b)) < 1e-12
    except (TypeError, ValueError):
        return a == b


def _write_num(path, new, pct, default):
    v = get_path(D, path)
    newv = None if new is None else (new / 100 if pct else new)
    if v is None and default is not None and _same(newv, default):
        return newv
    if not _same(newv, v):
        mark_user_edit(D, path, v)
        set_path(D, path, newv)
    return newv


def num(path, label, unit=None, pct=False, integer=False, minv=None, maxv=None, fmt=None, help=None, ref=False,
        default=None):
    """Number field initialised from the draft. `default` is the value the engine
    uses when the input is absent; it is displayed but not written unless changed."""
    k = wkey(path)
    v = get_path(D, path)
    shown_v = default if v is None else v
    if k not in ss:
        if shown_v is None:
            ss[k] = None
        else:
            shown = shown_v * 100 if pct else shown_v
            ss[k] = int(round(shown)) if integer else float(round(shown, 10))
    if pct:
        unit = "%"
        help = (help + "\n\n" if help else "") + "Enter 10 for 10 %."
    lab = label + (f" ({unit})" if unit else "") + badge(path)
    if integer:
        new = st.number_input(lab, key=k, min_value=None if minv is None else int(minv),
                              max_value=None if maxv is None else int(maxv), step=1, help=helptext(path, help))
    else:
        new = st.number_input(lab, key=k, min_value=None if minv is None else float(minv),
                              max_value=None if maxv is None else float(maxv), step=None,
                              format=fmt or "%.2f",
                              help=helptext(path, help))
    ss._wmeta[k] = ("num", path, pct, default)
    newv = _write_num(path, new, pct, default)
    if ref:
        rn = reference_note(D, path)
        if rn:
            st.caption(rn[0].upper() + rn[1:])
    return newv


def txt(path, label, help=None, placeholder=None):
    k = wkey(path)
    v = get_path(D, path)
    if k not in ss:
        ss[k] = "" if v is None else str(v)
    new = st.text_input(label, key=k, help=help, placeholder=placeholder)
    ss._wmeta[k] = ("txt", path)
    _write_txt(path, new)


def _write_txt(path, new):
    if new != (get_path(D, path) or ""):
        set_path(D, path, new)


def sel(path, label, options, fmt=None, help=None, horizontal=False, radio=False):
    k = wkey(path)
    v = get_path(D, path)
    if k not in ss or ss[k] not in options:
        ss[k] = v if v in options else options[0]
    f = (lambda x: fmt.get(x, x)) if isinstance(fmt, dict) else (fmt or str)
    if radio:
        new = st.radio(label + badge(path), options, key=k, format_func=f, help=helptext(path, help), horizontal=horizontal)
    else:
        new = st.selectbox(label + badge(path), options, key=k, format_func=f, help=helptext(path, help))
    ss._wmeta[k] = ("sel", path, options)
    _write_sel(path, new, options)
    return new


def _write_sel(path, new, options):
    v = get_path(D, path)
    if v is None and new == options[0]:
        return
    if new != v:
        if v is not None:
            mark_user_edit(D, path, v)
        set_path(D, path, new)


def flag(path, label, help=None, toggle=False):
    k = wkey(path)
    v = bool(get_path(D, path))
    if k not in ss:
        ss[k] = v
    new = (st.toggle if toggle else st.checkbox)(label, key=k, help=help)
    ss._wmeta[k] = ("flag", path)
    _write_flag(path, new)
    return new


def _write_flag(path, new):
    if bool(new) != bool(get_path(D, path)):
        set_path(D, path, bool(new))


def flist(path, label, section, example, n_expected=None, help=None):
    k = wkey(path)
    v = get_path(D, path) or []
    if k not in ss:
        ss[k] = ", ".join(f"{x:g}" for x in v)
    s = st.text_input(f"{label} (e.g. {example})" + badge(path), key=k, help=help)
    ss._wmeta[k] = ("flist", path, section, label)
    new = _write_flist(path, s, section, label)
    if new is None:
        st.error(f"'{s}' is not a list of numbers separated by commas.")
    elif n_expected is not None and len(new) != n_expected:
        st.caption(f":orange[Enter {n_expected} value(s), one per construction year.]")


def _write_flist(path, s, section, label):
    try:
        new = [float(x) for x in s.replace(";", ",").split(",") if x.strip()]
    except ValueError:
        UI_ERRORS.append({"Section": section, "Field": label, "Problem": f"'{s}' is not a comma-separated list of numbers"})
        return None
    v = get_path(D, path) or []
    if new != v:
        mark_user_edit(D, path, v)
        set_path(D, path, new)
    return new


# ---- tables ---------------------------------------------------------------
LABEL_MAPS = {
    "status": {c: STATUS_LABELS[c] for c in STATUS_LABELS},
    "capex.basis": {"abs": "Amount", "pct_equipment": "Fraction of equipment cost", "pct_direct": "Fraction of direct capital"},
    "fixed_costs.basis": {"abs": "Amount per year", "pct_fci": "Fraction of FCI per year", "headcount": "Headcount × salary"},
    "variable_costs.basis": {"sales": "Per unit sold", "gross": "Per unit produced (gross)"},
    "esc": {"raw_materials": "Raw materials", "utilities": "Utilities", "labour": "Labour", "other_opex": "Other OPEX"},
}


def _map_for(section, col):
    if col == "status":
        return LABEL_MAPS["status"]
    if col == "esc":
        return LABEL_MAPS["esc"]
    return LABEL_MAPS.get(f"{section}.{col}")


def _clean(v):
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(v, "item"):
        v = v.item()
    return v


def table(section, cols, colcfg, valkey, numeric=(), boolean=(), visible=None, height="auto"):
    """Editable table whose base frame is built once per (project, version) from
    the draft; every rerun writes the edited rows back to the draft."""
    k = wkey(f"tbl:{section}")
    bk = k + "|base"
    rows_key = k + "|rows"
    if k not in ss or bk not in ss:
        rows = copy.deepcopy(D.get(section) or [])
        data = []
        for i, r in enumerate(rows):
            rec = {"_row": i}
            for c in cols:
                v = r.get(c)
                m = _map_for(section, c)
                rec[c] = m.get(v, v) if (m and v is not None) else v
            data.append(rec)
        df = pd.DataFrame(data, columns=["_row"] + cols)
        for c in cols:
            if c in numeric:
                df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
            elif c in boolean:
                df[c] = df[c].astype("boolean")
            else:
                df[c] = df[c].astype("object")
        df["_row"] = pd.to_numeric(df["_row"], errors="coerce").astype("float64")
        ss[bk] = df
        ss[rows_key] = rows
    base_rows = ss[rows_key]
    order = visible or cols
    edited = st.data_editor(ss[bk], key=k, num_rows="dynamic", hide_index=True, width="stretch",
                            column_config=colcfg, column_order=order, height=height)
    ss._wmeta[k] = ("table", section, cols, valkey)
    _write_table(k, section, cols, valkey, edited)


def _apply_deltas(base, state):
    """Rebuild the edited frame from the editor's stored changes (used when the
    editor is not rendered in this rerun)."""
    df = base.copy()
    for ri, chg in (state.get("edited_rows") or {}).items():
        for c, v in chg.items():
            if c in df.columns:
                df.at[df.index[int(ri)], c] = v
    dels = [df.index[int(i)] for i in (state.get("deleted_rows") or []) if int(i) < len(df)]
    df = df.drop(index=dels)
    add = [dict(r) for r in (state.get("added_rows") or [])]
    if add:
        df = pd.concat([df, pd.DataFrame(add)], ignore_index=True)
    return df


def _write_table(k, section, cols, valkey, edited=None):
    base_rows = ss[k + "|rows"]
    if not _has_edits(k):
        if base_rows or section in D:
            D[section] = copy.deepcopy(base_rows)
        return
    if edited is None:
        edited = _apply_deltas(ss[k + "|base"], ss[k])
    out = []
    for rec in edited.to_dict("records"):
        rec = {c: _clean(v) for c, v in rec.items()}
        if all(rec.get(c) in (None, "", False) for c in cols):
            continue           # empty new row
        i = rec.pop("_row", None)
        old = copy.deepcopy(base_rows[int(i)]) if i is not None and int(i) < len(base_rows) else {}
        new = dict(old)
        for c in cols:
            v = rec.get(c)
            m = _map_for(section, c)
            if m and v is not None:
                inv = {lab: code for code, lab in m.items()}
                v = inv.get(v, v)
            new[c] = v
        if old and not _same(new.get(valkey), old.get(valkey)) and new.get("status") == old.get("status") \
                and old.get("status") in ("verified", "from_files", "derived", "ai"):
            new["status"] = "user"
            new["note"] = f"Edited by user (source value was {old.get(valkey)})"
        if not new.get("status"):
            new["status"] = "user"
        out.append(new)
    D[section] = out


def presync():
    """Write every widget value the browser sent into the draft, including widgets
    that will not be drawn in this rerun (e.g. the user typed a value and then
    clicked Results or switched a section off)."""
    prefix = f"{ss.cur}|{R['V']}|"
    for k, meta in list(ss._wmeta.items()):
        if not k.startswith(prefix):
            if not k.startswith(f"{ss.cur}|"):
                continue
            ss._wmeta.pop(k, None)
            continue
        if k not in ss:
            continue
        kind, val = meta[0], ss[k]
        try:
            if kind == "num":
                _write_num(meta[1], val, meta[2], meta[3])
            elif kind == "txt":
                _write_txt(meta[1], val)
            elif kind == "sel":
                if val in meta[2]:
                    _write_sel(meta[1], val, meta[2])
            elif kind == "flag":
                _write_flag(meta[1], val)
            elif kind == "flist":
                _write_flist(meta[1], val, meta[2], meta[3])
            elif kind == "table" and k + "|base" in ss:
                _write_table(k, meta[1], meta[2], meta[3])
        except Exception:
            pass
    UI_ERRORS.clear()


def _has_edits(key):
    stt = ss.get(key) or {}
    return bool(stt.get("edited_rows") or stt.get("added_rows") or stt.get("deleted_rows"))


def status_col():
    return st.column_config.SelectboxColumn("Status", options=list(STATUS_LABELS.values()), width="small")


# ---------------------------------------------------------------------------
# PROJECT VIEW
# ---------------------------------------------------------------------------
def save_name():
    n = (D["meta"].get("name") or "project").strip().replace(" ", "_")
    return "".join(ch for ch in n if ch.isalnum() or ch in "_-")[:60] + ".json"


def mark_saved(key):
    r = ss.projects[key]
    r["saved_sig"] = canon(r["draft"])


def mark_saved_and_leave(key):
    mark_saved(key)
    ss.view = "home"


@st.dialog("Unsaved changes")
def leave_dialog(key):
    r = ss.projects[key]
    st.write("This project has edits that are not saved to a file. Your edits stay in this browser session, but they "
             "are lost when the session ends. Save a project file to keep them.")
    st.download_button("Save project file (.json) and go home", json.dumps(r["draft"], indent=2),
                       file_name=save_name(), mime="application/json", type="primary",
                       on_click=mark_saved_and_leave, args=(key,), width="stretch")
    c1, c2 = st.columns(2)
    if c1.button("Leave without saving", width="stretch"):
        ss.view = "home"
        st.rerun()
    if c2.button("Stay", width="stretch"):
        st.rerun()


_ICON_ATTR = 'viewBox="0 0 64 64" fill="none" stroke="#B65C28" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"'
PROJECT_INFO = {
    "case1": ("About this case",
              "Evaluate an integrated circuit production line using Sullivan's textbook example. Compare the "
              "original assumptions with a scenario for Sohar Industrial City.",
              f'<svg {_ICON_ATTR}><rect x="18" y="18" width="28" height="28" rx="3"/><rect x="25" y="25" width="14" height="14" rx="1.5"/>'
              '<path d="M24 18v-7M32 18v-7M40 18v-7M24 46v7M32 46v7M40 46v7M18 24h-7M18 32h-7M18 40h-7M46 24h7M46 32h7M46 40h7"/></svg>'),
    "case2": ("About this case",
              "Evaluate a plant that converts CO₂ into formic acid. Explore the paper-basis scenario and compare "
              "the Duqm project with and without assumed incentives.",
              f'<svg {_ICON_ATTR}><rect x="36" y="8" width="12" height="48" rx="6"/><path d="M36 20h12M36 32h12M36 44h12"/>'
              '<path d="M10 56V36a8 8 0 0 1 16 0v20M8 56h48"/><path d="M26 42h10M18 28V16h18"/></svg>'),
    "new": ("About this assessment",
            "Build a preliminary feasibility assessment for your manufacturing project in Oman. Enter your "
            "production, costs, and project assumptions, then run the assessment to review cash flow and "
            "financial performance.",
            f'<svg {_ICON_ATTR}><rect x="8" y="10" width="48" height="44" rx="3"/><path d="M8 24h48M22 24v30"/>'
            '<rect x="28" y="32" width="10" height="8"/><rect x="42" y="32" width="8" height="14"/>'
            '<path d="M32 4c-3.3 0-6 2.6-6 5.8C26 14 32 20 32 20s6-6 6-10.2C38 6.6 35.3 4 32 4z" fill="#FFFCF7"/><circle cx="32" cy="10" r="2"/></svg>'),
}
INPUT_TABS = [(":material/location_on:", "Project & location"), (":material/calendar_month:", "Production & timing"),
              (":material/bar_chart:", "Revenue"), (":material/layers:", "Capital & land"),
              (":material/toll:", "Operating costs"), (":material/description:", "Taxes & customs"),
              (":material/account_balance:", "Financing & discount rate"), (":material/tune:", "Advanced settings")]


def info_card(group, extra_class=""):
    head, text, icon = PROJECT_INFO[group]
    return (f'<div class="info-card {extra_class}" role="note" aria-label="{head}">{icon}'
            f'<div class="info-body"><p class="info-h">{head}</p><p class="info-t">{text}</p></div></div>')


def project_view():
    global R, D, cur, unit
    R = ss.projects[ss.cur]
    D = R["draft"]
    presync()
    group = ss.cur.split(":")[0]
    actions = {}

    # ---- header ---------------------------------------------------------
    st.markdown(f'<div class="deco deco-l deco-{group}"></div><div class="deco deco-r deco-{group}"></div>',
                unsafe_allow_html=True)
    h1, h2 = st.columns([1, 7], vertical_alignment="center")
    if h1.button("← Home", width="stretch"):
        actions["home"] = True
    h2.markdown("### New Project in Oman" if group == "new" else f"### {CASE_GROUPS[group]['title']}")
    st.markdown(info_card(group, "info-mobile"), unsafe_allow_html=True)

    cur = D["meta"].get("currency") or "OMR"
    unit = D["meta"].get("product_unit") or "unit"
    opts = D.setdefault("options", {"include_tax": True, "include_financing": True})
    dirty_saved = R["saved_sig"] != canon(D)

    left, right = st.columns([1.3, 1], gap="medium", vertical_alignment="top")
    with right:
        with st.container(key="infodesk"):
            st.markdown(info_card(group), unsafe_allow_html=True)
    with left:
        if group != "new":
            labels = [v[0] for v in CASE_GROUPS[group]["variants"]]
            idx = int(ss.cur.split(":")[1])
            pick = st.segmented_control("Version of this case", labels, default=labels[idx], key=f"variant|{group}",
                                        help="Each version is a separate editable copy. Your edits in one version "
                                             "are kept when you switch to another during this session.")
            if pick and pick != labels[idx]:
                actions["variant"] = labels.index(pick)
        cols = st.columns(([1.5, 1.05, 0.95, 1.6] if group == "new" else [1.35, 1.0, 1.35]), vertical_alignment="center")
        cols[0].download_button("Save project (.json)", json.dumps(D, indent=2), file_name=save_name(),
                                mime="application/json", on_click=mark_saved, args=(ss.cur,), width="stretch",
                                help="Download all inputs, labels and sources as a project file you can open again.")
        dot, msg_ = ("#B65C28", "Unsaved edits") if dirty_saved else ("#07585B", "All edits saved")
        cols[1].markdown(f'<span class="save-state"><span class="dot" style="background:{dot}"></span>{msg_}</span>',
                         unsafe_allow_html=True)
        if group == "new":
            with cols[2].popover("Clear all", width="stretch"):
                st.write("Remove every entry and start a clean project?")
                if st.button("Yes, clear everything", type="primary"):
                    actions["clear"] = True
            with cols[3].popover("Open a saved project", width="stretch"):
                up = st.file_uploader("Project file (.json)", type="json", key=f"upl|{R['V']}")
                if up is not None and st.button("Open this file", type="primary"):
                    actions["open_file"] = up.getvalue()
        else:
            with cols[2].popover("Reload original", width="stretch"):
                st.write("Replace your edits in this version with the original example inputs?")
                if st.button("Yes, reload the original", type="primary"):
                    actions["reset"] = True

    # ---- step selector ---------------------------------------------------
    step_key = f"step|{ss.cur}"
    if ss.get("_goto"):
        ss[step_key] = ss.pop("_goto")
    ss.setdefault(step_key, "1 · Project inputs")
    with left:
        step = st.segmented_control("Workflow", ["1 · Project inputs", "2 · Results"], key=step_key,
                                    label_visibility="collapsed") or "1 · Project inputs"

    run = R["run"]
    changed_since_run = run is not None and R["run_sig"] != canon(D)

    if step.startswith("1"):
        with st.container(key="runbar"):
            c1, c2 = st.columns([1.2, 4], vertical_alignment="center")
            actions["run"] = c1.button("Run Assessment", type="primary", width="stretch", key="run_btn")
            if run is None:
                c2.caption("Enter all inputs, then click Run Assessment. Nothing is calculated while you edit.")
            elif changed_since_run:
                c2.warning("Inputs changed. Click Run Assessment to update results.")
            else:
                c2.caption(f"Results are up to date (Run {run['id']}, {run['time']}).")
        msg = st.container()
        inputs_section(group, actions)
        if R["errors"]:
            with msg:
                st.error("The assessment did not run. Fix these inputs (all your entries are kept):")
                st.table(pd.DataFrame(R["errors"]).set_index("Section"))
    else:
        results_section(run, changed_since_run, actions)

    # ---- actions (after every input has been written to the draft) ------
    if actions.get("run"):
        errs = UI_ERRORS + validate(D)
        if errs:
            R["errors"] = errs
            st.rerun()
        R["errors"] = None
        with st.spinner("Running the assessment (engine, sensitivity, scenarios, locations, charts)..."):
            try:
                R["runs"] += 1
                R["run"] = run_assessment(D, R["runs"], R["original"])
                R["run_sig"] = canon(D)
                R["pdf"] = R["xlsx"] = None
            except Exception as exc:   # InputError or unexpected
                R["runs"] -= 1
                R["errors"] = [{"Section": "Calculation", "Field": "-", "Problem": str(exc)}]
                st.rerun()
        ss["_goto"] = "2 · Results"
        st.rerun()
    if actions.get("add_capex"):
        D.setdefault("capex", []).extend(actions["add_capex"])
        R["V"] += 1                      # rebuild the CAPEX editor from the draft
        st.rerun()
    if actions.get("apply_loc"):
        loc, inc = actions["apply_loc"]
        newp, log = apply_location(D, loc, inc)
        R["draft"] = newp
        R["loc_log"] = log
        R["V"] += 1
        st.rerun()
    if actions.get("reset"):
        fn = CASE_GROUPS[group]["variants"][int(ss.cur.split(":")[1])][1]
        R.update(draft=load_example(fn), V=R["V"] + 1, errors=None, loc_log=None)
        R["saved_sig"] = canon(R["draft"])
        st.rerun()
    if actions.get("clear"):
        ss.projects["new"] = new_record(blank_project())
        ss.projects["new"]["V"] = R["V"] + 1
        st.rerun()
    if actions.get("open_file"):
        try:
            p = json.loads(actions["open_file"])
            p.setdefault("options", {"include_tax": True, "include_financing": True})
            R.update(draft=p, V=R["V"] + 1, errors=None, loc_log=None, run=None, run_sig=None)
            R["saved_sig"] = canon(p)
            st.rerun()
        except Exception as exc:
            st.error(f"Could not read this file: {exc}")
    if "variant" in actions:
        open_project(group, actions["variant"])
        st.rerun()
    if actions.get("home"):
        if R["saved_sig"] != canon(D):
            leave_dialog(ss.cur)
        else:
            ss.view = "home"
            st.rerun()


# ---------------------------------------------------------------------------
# INPUTS
# ---------------------------------------------------------------------------
def inputs_section(group, actions):
    opts = D["options"]
    with st.container(key="intabs"):
        tabs = st.tabs([f"{icon} {label}" for icon, label in INPUT_TABS])
    src_ids = [s for s in SOURCES if not s.startswith("_")]

    with tabs[0]:
        st.markdown('#### Project and location')
        c1, c2, c3 = st.columns(3)
        with c1:
            txt("meta.name", "Project name")
            txt("meta.industry", "Industry", placeholder="e.g. Chemicals")
        with c2:
            txt("meta.product", "Main product", placeholder="e.g. Ammonia")
            txt("meta.product_unit", "Unit of production", placeholder="e.g. t",
                help="Used in all labels: capacity in unit/yr, prices in currency/unit.")
        with c3:
            sel("meta.currency", "Currency", ["OMR", "USD"],
                help="Labels only: values are not converted. 1 OMR = 2.6008 USD (Central Bank of Oman peg).")
            st.caption(f"All money inputs are in {cur}. Percentages: enter 10 for 10 %.")
        st.markdown("##### Location")
        loc_ids = list(LOCS)
        cur_loc = D["meta"].get("location", "custom")
        lk = wkey("loc_pick")
        if lk not in ss:
            ss[lk] = cur_loc if cur_loc in loc_ids else "custom"
        l1, l2, l3 = st.columns([2, 2, 1.4], vertical_alignment="bottom")
        loc = l1.selectbox("Omani location", loc_ids, key=lk, format_func=lambda x: LOCS[x]["name"])
        inc = False
        if opts.get("include_tax"):
            ik = wkey("inc_doc")
            ss.setdefault(ik, bool(D["tax"].get("holiday_eligibility_documented")))
            inc = l2.checkbox("Incentive eligibility is documented", key=ik,
                              help="Tick only if you hold a licence or approval showing eligibility. Otherwise tax "
                                   "exemptions, customs exemptions and VAT zero-rating are not applied.")
        else:
            l2.caption("Taxes and customs are switched off, so location tax and incentive data will not be applied.")
        if l3.button("Apply location data", width="stretch",
                     help="Copies the location's published land rate, utility tariffs and (if taxes are on) tax data "
                          "into your inputs. Nothing changes until you click."):
            actions["apply_loc"] = (loc, inc)
        st.caption(f"Location recorded in the inputs: **{LOCS.get(cur_loc, {}).get('name', cur_loc)}**. Choosing a "
                   "location does not change any value until you click Apply location data.")
        if R.get("loc_log"):
            with st.expander("What the last location update changed", expanded=True):
                st.dataframe(pd.DataFrame(R["loc_log"], columns=["Input", "New value", "Source"]).astype(str),
                             hide_index=True, width="stretch")

    with tabs[1]:
        st.markdown('#### Production and timing')
        c1, c2, c3 = st.columns(3)
        with c1:
            basis = sel("technical.capacity_basis", "Capacity basis", ["annual", "hourly"],
                        fmt={"annual": "Annual capacity", "hourly": "Hourly rate × hours × days"}, radio=True,
                        horizontal=True)
            if basis == "hourly":
                num("technical.hourly_rate", "Production rate", f"{unit}/h", minv=0)
                num("technical.hours_per_day", "Operating hours per day", "h/day", minv=0, maxv=24)
                num("technical.days_per_year", "Operating days per year", "days/yr", minv=0, maxv=366)
            else:
                num("technical.nameplate_capacity", "Nameplate capacity", f"{unit}/yr", minv=0, fmt="%.2f")
        with c2:
            num("technical.utilization", "Capacity utilisation", pct=True, minv=0, maxv=100)
            num("technical.yield", "Process yield (saleable / gross)", pct=True, minv=0.01, maxv=100)
        with c3:
            num("timing.construction_years", "Construction period", "years", integer=True, minv=1, maxv=10)
            num("timing.operating_years", "Operating life", "years", integer=True, minv=1, maxv=60)
            num("timing.start_year", "First calendar year (optional)", "year", integer=True, minv=1990, maxv=2100)
        C = int(D["timing"].get("construction_years") or 1)
        flist("timing.capex_phasing", "CAPEX spending profile by construction year, fractions adding to 1",
              "Production & timing", "0.4, 0.6" if C == 2 else ", ".join(["1"] if C == 1 else [f"{1/C:.2g}"] * C), C)
        st.caption("Production and sales in the first operating years can be reduced with a ramp-up profile "
                   "(Advanced settings).")

    with tabs[2]:
        st.markdown('#### Revenue')
        st.markdown(f"**Products and by-products** (prices in {cur}/{unit}, base year)")
        table("products", ["label", "is_main", "price", "ratio_to_main", "status", "source", "note"],
              {"label": st.column_config.TextColumn("Product", width="medium"),
               "is_main": st.column_config.CheckboxColumn("Main product?"),
               "price": st.column_config.NumberColumn(f"Price ({cur} per unit)", min_value=0.0, format="%.4g"),
               "ratio_to_main": st.column_config.NumberColumn("By-product units per unit of main product",
                                                              min_value=0.0, format="%.4g"),
               "status": status_col(),
               "source": st.column_config.SelectboxColumn("Source id", options=src_ids),
               "note": st.column_config.TextColumn("Note", width="medium")},
              "price", numeric=("price", "ratio_to_main"), boolean=("is_main",),
              visible=["label", "price", "is_main", "ratio_to_main", "status", "note"])
        st.caption("Tick exactly one main product. By-product volume = main-product sales × ratio. Press Enter or "
                   "click outside a cell to finish typing; Run Assessment also picks up the cell you typed last.")
        c1, c2 = st.columns(2)
        with c1:
            num("other_income", "Other income", f"{cur}/yr", minv=0, help="Leave empty if none (used as 0).")

    with tabs[3]:
        st.markdown('#### Capital cost and land')
        st.markdown(f"**Capital cost items (CAPEX)** in base-year {cur}")
        classes = list(DEFAULT_DEP_CLASSES) + [c for c in (D.get("depreciation") or {}).get("classes", {})
                                               if c not in DEFAULT_DEP_CLASSES]
        vis = ["label", "value", "basis", "group"] + (["dep_class", "imported_share", "vatable"] if opts.get("include_tax") else []) \
            + ["status", "note"]
        table("capex", ["label", "group", "basis", "value", "dep_class", "imported_share", "vatable", "status", "source", "note"],
              {"label": st.column_config.TextColumn("Item", width="medium"),
               "group": st.column_config.SelectboxColumn("Group", options=[
                   "Equipment", "Installation", "Buildings & construction", "Site & infrastructure",
                   "Engineering & owner's costs", "Contingency", "Other"]),
               "basis": st.column_config.SelectboxColumn("Basis", options=list(LABEL_MAPS["capex.basis"].values()),
                                                         help="Amount in project currency, or a fraction (0.1 = 10 %) of "
                                                              "equipment cost or of all other direct items"),
               "value": st.column_config.NumberColumn(f"Value ({cur}, or fraction for fraction bases)", min_value=0.0,
                                                      format="%.6g"),
               "dep_class": st.column_config.SelectboxColumn("Tax depreciation class", options=classes),
               "imported_share": st.column_config.NumberColumn("Imported share (fraction, 0.6 = 60 %)", min_value=0.0,
                                                               max_value=1.0, format="%.3g"),
               "vatable": st.column_config.CheckboxColumn("VAT applies?"),
               "status": status_col(),
               "source": st.column_config.SelectboxColumn("Source id", options=src_ids),
               "note": st.column_config.TextColumn("Note", width="medium")},
              "value", numeric=("value", "imported_share"), boolean=("vatable",), visible=vis)
        st.caption("New rows default to: basis Amount, group Other, depreciation class Plant & machinery.")
        capex_estimator_section(actions)
        st.markdown("**Land**")
        c1, c2, c3 = st.columns(3)
        with c1:
            mode = sel("land.mode", "Land", ["lease", "purchase"], fmt={"lease": "Lease (annual rent)",
                                                                       "purchase": "Purchase"}, radio=True, horizontal=True)
        with c2:
            if mode == "lease":
                num("land.area_m2", "Land area", "m²", minv=0, help="Leave empty if no land cost (used as 0).")
            else:
                num("land.purchase_cost", "Land purchase cost", cur, minv=0)
        with c3:
            if mode == "lease":
                num("land.lease_rate", "Land lease rate", f"{cur}/m²/yr", minv=0, fmt="%.4f")
            else:
                num("land.recovery_share", "Land value recovered at the end", pct=True, minv=0, maxv=100, default=1.0)
        st.markdown("**Working capital, start-up and closure**")
        c1, c2, c3 = st.columns(3)
        with c1:
            wm = sel("working_capital.method", "Working-capital method", ["abs", "pct_revenue", "months_opex"],
                     fmt={"abs": f"Amount ({cur})", "pct_revenue": "Fraction of annual revenue",
                          "months_opex": "Months of cash operating cost"})
            num("working_capital.value", "Working capital",
                {"abs": cur, "pct_revenue": "fraction, 0.1 = 10 %", "months_opex": "months"}[wm], minv=0,
                help="Invested before start-up and recovered in the final year. Leave empty if none.")
        with c2:
            num("startup.amount", "Start-up cost", cur, minv=0, help="One-off cost at the start of operation. Leave empty if none.")
            sel("startup.tax_treatment", "Start-up cost tax treatment", ["expense", "capitalise"],
                fmt={"expense": "Expensed", "capitalise": "Capitalised"})
        with c3:
            num("end_of_life.decommissioning_cost", "Decommissioning cost", cur, minv=0,
                help="Paid in the final year. Leave empty if none.")
            num("working_capital.recovery_share", "Working capital recovered at the end", pct=True, minv=0, maxv=100, default=1.0)

    with tabs[4]:
        st.markdown('#### Operating costs')
        st.markdown("**Variable costs** (scale with production)")
        vis = ["label", "specific_consumption", "consumption_unit", "unit_price", "category", "basis", "esc"] + \
              (["imported_share", "vatable"] if opts.get("include_tax") else []) + ["status", "note"]
        table("variable_costs", ["label", "category", "specific_consumption", "consumption_unit", "unit_price", "basis",
                                 "esc", "imported_share", "vatable", "status", "source", "note"],
              {"label": st.column_config.TextColumn("Item", width="medium"),
               "category": st.column_config.SelectboxColumn("Category", options=[
                   "Raw materials", "Electricity", "Natural gas", "Fuel", "Water", "Steam", "Utilities (lumped)",
                   "Packaging", "Logistics", "Storage", "Waste", "Emissions / environmental", "Other variable"]),
               "specific_consumption": st.column_config.NumberColumn(f"Consumption per {unit}", min_value=0.0, format="%.6g"),
               "consumption_unit": st.column_config.TextColumn("Consumption unit", help="e.g. kWh, m³, t"),
               "unit_price": st.column_config.NumberColumn(f"Price ({cur} per consumption unit)", min_value=0.0, format="%.6g"),
               "basis": st.column_config.SelectboxColumn("Applies to", options=list(LABEL_MAPS["variable_costs.basis"].values())),
               "esc": st.column_config.SelectboxColumn("Escalation group", options=list(LABEL_MAPS["esc"].values())),
               "imported_share": st.column_config.NumberColumn("Imported share (fraction)", min_value=0.0, max_value=1.0),
               "vatable": st.column_config.CheckboxColumn("VAT applies?"),
               "status": status_col(),
               "source": st.column_config.SelectboxColumn("Source id", options=src_ids),
               "note": st.column_config.TextColumn("Note", width="medium")},
              "unit_price", numeric=("specific_consumption", "unit_price", "imported_share"), boolean=("vatable",),
              visible=vis)
        st.caption(f"Cost per {unit} = consumption × price, e.g. 5,000 kWh/{unit} × 0.020 {cur}/kWh = 100 {cur}/{unit}.")
        st.markdown("**Fixed costs** (independent of output)")
        vis = ["label", "value", "basis", "category", "headcount", "salary", "benefits_share", "esc"] + \
              (["vatable"] if opts.get("include_tax") else []) + ["status", "note"]
        table("fixed_costs", ["label", "category", "basis", "value", "headcount", "salary", "benefits_share", "esc",
                              "vatable", "status", "source", "note"],
              {"label": st.column_config.TextColumn("Item", width="medium"),
               "category": st.column_config.SelectboxColumn("Category", options=[
                   "Labour", "Maintenance", "Insurance", "Administration", "Operating expenses",
                   "Maintenance, insurance & facility", "Other fixed"]),
               "basis": st.column_config.SelectboxColumn("Basis", options=list(LABEL_MAPS["fixed_costs.basis"].values())),
               "value": st.column_config.NumberColumn(f"Value ({cur}/yr, or fraction of FCI)", min_value=0.0, format="%.6g"),
               "headcount": st.column_config.NumberColumn("Headcount (people)", min_value=0),
               "salary": st.column_config.NumberColumn(f"Salary ({cur}/yr each)", min_value=0.0),
               "benefits_share": st.column_config.NumberColumn("Benefits (fraction of salary)", min_value=0.0),
               "esc": st.column_config.SelectboxColumn("Escalation group", options=list(LABEL_MAPS["esc"].values())),
               "vatable": st.column_config.CheckboxColumn("VAT applies?"),
               "status": status_col(),
               "source": st.column_config.SelectboxColumn("Source id", options=src_ids),
               "note": st.column_config.TextColumn("Note", width="medium")},
              "value", numeric=("value", "headcount", "salary", "benefits_share"), boolean=("vatable",), visible=vis)
        st.caption("A leased land rent is added automatically from Capital & land. Omani employer social security for "
                   "Omani staff is 14.5 % of salary (PwC): include it in benefits.")

    with tabs[5]:
        st.markdown('#### Taxes and customs')
        on = flag("options.include_tax", "Include taxes and customs", toggle=True,
                  help="Off: income tax, VAT, customs duty and tax incentives are all excluded from the run. "
                       "Values you entered are kept and come back when you switch on again.")
        if not on:
            st.info("Taxes and customs excluded by user assumption.")
        else:
            c1, c2, c3 = st.columns(3)
            with c1:
                num("tax.cit_rate", "Corporate income tax rate", pct=True, minv=0, maxv=100, ref=True)
                st.caption(f"Oman reference: {TAX_REFERENCES['tax.cit_rate'][0]}")
                sel("tax.loss_mode", "Tax losses", ["carryforward", "immediate"],
                    fmt={"carryforward": "Carried forward (stand-alone company)",
                         "immediate": "Credited in the same year (group relief)"})
                num("tax.loss_carryforward_years", "Loss carry-forward period", "years", integer=True, minv=0, maxv=100, ref=False)
                st.caption(f"Oman reference: {TAX_REFERENCES['tax.loss_carryforward_years'][0]}")
            with c2:
                num("tax.vat_rate", "VAT rate", pct=True, minv=0, maxv=100, ref=True)
                st.caption(f"Oman reference: {TAX_REFERENCES['tax.vat_rate'][0]}")
                num("tax.vat_nonrecoverable_share", "Non-recoverable VAT share", pct=True, minv=0, maxv=100, default=0.0)
                num("tax.customs_rate", "Customs duty rate", pct=True, minv=0, maxv=100, ref=True)
                st.caption(f"Oman reference: {TAX_REFERENCES['tax.customs_rate'][0]}")
            with c3:
                num("tax.holiday_years", "Tax exemption period (incentive)", "years", integer=True, minv=0, maxv=50, default=0)
                flag("tax.holiday_eligibility_documented", "Incentive eligibility is documented",
                     help="Exemptions and zero-rating are applied only when this is ticked.")
                flag("tax.customs_exempt_capex", "Customs exemption on equipment")
                flag("tax.customs_exempt_inputs", "Customs exemption on raw materials")
                flag("tax.vat_zero_rated_inputs", "VAT zero-rating on inputs")
                num("tax.payment_lag_years", "Tax paid one year later (0 or 1)", "years", integer=True, minv=0, maxv=1, default=0)
            st.caption("Tax depreciation classes and rates are under Advanced settings. Sources: "
                       + "; ".join(sorted({SOURCES.get(s, {}).get('name', s) for _, s in TAX_REFERENCES.values()})))

    with tabs[6]:
        st.markdown('#### Financing and discount rate')
        c1, c2 = st.columns([1, 2])
        with c1:
            num("discount.rate", "Discount rate (hurdle rate, MARR)", pct=True, minv=-10, maxv=100, ref=True,
                help="Used for NPV, discounted payback and MSP. A project assumption, not an official rate.")
        with c2:
            txt("discount.basis", "Basis of the discount rate", help="Say where the rate comes from.")
        st.caption("Reference points (verify): average Omani bank lending rate 5.323 % (Aug 2026, CBO via Oman Observer); "
                   "CPI inflation 1.0 % average in 2025 (NCSI). With escalation above 0 use a nominal rate.")
        st.divider()
        on = flag("options.include_financing", "Include loan financing", toggle=True,
                  help="Off: no debt, interest, fees or repayments. The discount rate above still applies.")
        if not on:
            st.info("Loan financing switched off: the run uses all-equity project cash flows (zero debt, interest, "
                    "fees and repayments).")
        else:
            c1, c2, c3 = st.columns(3)
            with c1:
                num("financing.debt_share", "Debt share of capital", pct=True, minv=0, maxv=100)
                num("financing.interest_rate", "Loan interest rate", pct=True, minv=0, maxv=100)
            with c2:
                num("financing.tenor_years", "Repayment period", "years", integer=True, minv=0, maxv=40)
                num("financing.grace_years", "Grace period", "years", integer=True, minv=0, maxv=20)
            with c3:
                sel("financing.repayment", "Repayment method", ["annuity", "equal_principal"],
                    fmt={"annuity": "Equal instalments (annuity)", "equal_principal": "Equal principal"})
                num("financing.upfront_fee", "Up-front loan fee", pct=True, minv=0, maxv=20)
                num("financing.cost_of_equity", "Cost of equity", pct=True, minv=0, maxv=100,
                    help="Discount rate for the equity cash flows. Leave empty to use the project discount rate.")
            st.caption("Project NPV and IRR always use project (unlevered) cash flows. The equity NPV and IRR include "
                       "the loan and are shown separately in the results.")

    with tabs[7]:
        st.markdown('#### Advanced settings')
        st.caption("Optional settings. Leave them as they are unless your project needs them.")
        with st.expander("Production details: losses, sell-through, ramp-up"):
            c1, c2 = st.columns(2)
            with c1:
                num("technical.losses", "Process losses", pct=True, minv=0, maxv=99, default=0.0)
            with c2:
                num("technical.sell_through", "Share of output sold", pct=True, minv=0, maxv=100, default=1.0)
            flist("technical.ramp_up", "Ramp-up: fraction of capacity in the first operating years",
                  "Advanced settings", "0.6, 0.85")
        with st.expander("Escalation (price and cost growth per year)"):
            c = st.columns(3)
            for i, (pth, lab) in enumerate((("escalation.product_price", "Product price"), ("escalation.raw_materials", "Raw materials"),
                                            ("escalation.utilities", "Utilities"), ("escalation.labour", "Labour"),
                                            ("escalation.other_opex", "Other OPEX"), ("escalation.capex", "CAPEX"))):
                with c[i % 3]:
                    num(pth, f"{lab} escalation", pct=True, minv=-20, maxv=50, default=0.0)
        with st.expander("Overhaul and salvage values"):
            c1, c2 = st.columns(2)
            with c1:
                num("overhaul.amount", "Overhaul / replacement cost", cur, minv=0)
                num("overhaul.interval_years", "Overhaul interval", "years", integer=True, minv=0, maxv=50)
            with c2:
                sv = D.setdefault("end_of_life", {}).setdefault("salvage_share", {})
                for cls in sorted({i.get("dep_class") or "equipment" for i in D.get("capex", [])} - {"land", "expense"}):
                    num(f"end_of_life.salvage_share.{cls}", f"Market value at the end, {cls}", pct=True, minv=0, maxv=100,
                        help="Percent of the item's cost recovered as salvage in the final year.", default=0.0)
        if opts.get("include_tax"):
            with st.expander("Tax depreciation classes"):
                dk = wkey("depcls")
                if dk not in ss or dk + "|base" not in ss:
                    dc = copy.deepcopy(DEFAULT_DEP_CLASSES)
                    dc.update((D.get("depreciation") or {}).get("classes", {}))
                    ddf = pd.DataFrame([{"class": k2, **v2} for k2, v2 in dc.items()])
                    for col in ("label", "method", "rate", "life", "macrs_class"):
                        if col not in ddf:
                            ddf[col] = None
                    ss[dk + "|base"] = ddf[["class", "label", "method", "rate", "life", "macrs_class"]]
                ed = st.data_editor(ss[dk + "|base"], key=dk, num_rows="dynamic", width="stretch", hide_index=True,
                                    column_config={"method": st.column_config.SelectboxColumn("Method", options=["sl", "db", "macrs", "expense", "none"]),
                                                   "rate": st.column_config.NumberColumn("Rate (fraction/yr, 0.15 = 15 %)"),
                                                   "life": st.column_config.NumberColumn("Life (years, straight line)"),
                                                   "macrs_class": st.column_config.SelectboxColumn("MACRS class", options=[3, 5, 7, 10, 15, 20])})
                if _has_edits(dk):
                    D.setdefault("depreciation", {})["classes"] = {
                        r["class"]: {k2: _clean(v2) for k2, v2 in r.items() if k2 != "class" and _clean(v2) is not None}
                        for r in ed.to_dict("records") if r.get("class")}
                st.caption("Defaults follow Oman tax depreciation (PwC, reviewed Jul 2026): buildings SL 4 % (industrial 8 %), "
                           "pipelines/roads 10 %, pool 1 33.33 %, pool 3 15 % on net book value.")
        with st.expander("Sensitivity range and scenarios"):
            num("analysis_settings.sensitivity_range", "Sensitivity range (± change in each input)", pct=True, minv=5, maxv=50,
                help="Used for the tornado and spider charts. Default 20 %.", default=0.2)
            scen = (D.get("analysis_settings") or {}).get("scenarios") or copy.deepcopy(analysis.DEFAULT_SCENARIOS)
            params = [x for x in analysis.SENS_PARAMS if x not in ("Discount rate", "Income-tax rate", "Operating life")]
            sk = wkey("scen")
            if sk not in ss or sk + "|base" not in ss:
                ss[sk + "|base"] = pd.DataFrame([{"Input": prm, **{s: float(scen[s].get(prm, 1.0)) for s in scen}}
                                                 for prm in params])
            st.caption("Multipliers on the base value (1 = unchanged, 0.9 = 10 % lower). These are your assumptions, "
                       "not forecasts.")
            ed = st.data_editor(ss[sk + "|base"], key=sk, hide_index=True, width="stretch", disabled=["Input"])
            newscen = {s: {r["Input"]: float(r[s]) for r in ed.to_dict("records") if r[s] is not None and float(r[s]) != 1.0}
                       for s in ed.columns if s != "Input"}
            if _has_edits(sk):
                D.setdefault("analysis_settings", {})["scenarios"] = newscen


# ---------------------------------------------------------------------------
# CAPEX ESTIMATOR (a second opinion beside the CAPEX the user typed in)
# ---------------------------------------------------------------------------
EST_COLS = ["label", "equipment", "material", "size", "size2", "num_units"]


def _eq_choices(turton_only):
    cat = capex_estimator.catalogue()
    if turton_only:
        cat = cat[cat["Turton"]]
    cat = cat.sort_values(["category", "type"])
    return {f"{r['category']} — {r['type']}": (r["category"], r["type"]) for _, r in cat.iterrows()}


def capex_estimator_section(actions):
    """Estimate equipment cost from sizes. It never writes to the project by
    itself: the user clicks to copy the result into the CAPEX table above."""
    st.markdown("**Estimate capital cost from equipment sizes** (optional, second opinion)")
    with st.expander("Open the equipment cost estimator"):
        try:
            years = capex_estimator.cepci_years()
        except capex_estimator.EstimatorUnavailable as exc:
            st.info(str(exc))
            return
        st.caption(
            "Costs each item from a published size-cost correlation, escalates it to the chosen year "
            "with the Chemical Engineering Plant Cost Index, and multiplies by an installation factor. "
            "Most correlations here are Turton et al. (2018) Appendix A, on a 2001 cost basis. This is a "
            f"**{capex_estimator.ACCURACY_NOTE}**, not a quotation, and it changes nothing above until you "
            "click *Add to the CAPEX table*.")
        c1, c2, c3 = st.columns(3)
        proc = c1.selectbox("Process type", capex_estimator.PROCESS_TYPES, key=wkey("est_proc"),
                            help="Sets the installation factor: erection, piping, instrumentation, "
                                 "electrical, civil, structural and lagging.")
        ty = c2.selectbox("Cost year (CEPCI)", years[::-1], key=wkey("est_year"),
                          help="The year the estimate is expressed in.")
        turton = c3.toggle("Turton correlations only", value=True, key=wkey("est_turton"),
                           help="Off also offers Seider, Towler and Perry correlations. "
                                "Every row reports which source its correlation came from.")
        st.caption(f"Installation factor for {proc}: installed cost = purchased cost × "
                   f"{capex_estimator.installation_multiplier(proc):.2f}. All amounts in {cur}.")

        choices = _eq_choices(turton)
        ek = wkey("est_tbl")
        if ek + "|base" not in ss:
            saved = (D.get("capex_estimate") or {}).get("items") or []
            ss[ek + "|base"] = pd.DataFrame(saved, columns=EST_COLS) if saved else \
                pd.DataFrame([{c: None for c in EST_COLS}])
        ed = st.data_editor(
            ss[ek + "|base"], key=ek, num_rows="dynamic", hide_index=True, width="stretch",
            column_config={
                "label": st.column_config.TextColumn("Item / tag", width="medium"),
                "equipment": st.column_config.SelectboxColumn("Equipment (category — type)",
                                                              options=list(choices), width="large"),
                "material": st.column_config.SelectboxColumn("Material",
                                                             options=capex_estimator.materials()),
                "size": st.column_config.NumberColumn("Size", min_value=0.0, format="%.6g"),
                "size2": st.column_config.NumberColumn("Second size (only if asked for)",
                                                       min_value=0.0, format="%.6g"),
                "num_units": st.column_config.NumberColumn("Identical units", min_value=1, step=1)})
        rows = [r for r in ed.to_dict("records") if r.get("equipment")]
        D["capex_estimate"] = {"items": [{c: _clean(r.get(c)) for c in EST_COLS} for r in rows],
                               "process_type": proc, "target_year": int(ty)}

        if rows:
            ref = []
            for r in rows:
                cat_, typ_ = choices.get(r["equipment"], (None, None))
                hit = capex_estimator.catalogue()
                hit = hit[(hit["category"] == cat_) & (hit["type"] == typ_)]
                if len(hit):
                    h = hit.iloc[0]
                    ref.append({"Equipment": r["equipment"], "Size unit": h["size unit"],
                                "Valid range": f"{h['size min']:g} to {h['size max']:g}",
                                "Cost basis year": h["cost year"], "Correlation source": h["source"]})
            if ref:
                st.caption("Units and published size range for the equipment you chose:")
                st.dataframe(pd.DataFrame(ref), hide_index=True, width="stretch")

        if st.button("Calculate estimate", type="primary", key=wkey("est_go"), disabled=not rows):
            items = []
            for r in rows:
                cat_, typ_ = choices.get(r["equipment"], (None, None))
                items.append({"label": r.get("label"), "category": cat_, "type": typ_,
                              "material": r.get("material"), "size": r.get("size"),
                              "size2": r.get("size2"), "num_units": r.get("num_units") or 1})
            try:
                R["capex_est"] = capex_estimator.estimate(items, target_year=int(ty),
                                                          process_type=proc, currency=cur)
            except Exception as exc:
                R["capex_est"] = None
                st.error(f"The estimate could not be calculated: {exc}")

        got = R.get("capex_est")
        if got:
            edf, notes = got
            t = capex_estimator.totals(edf)
            show = edf.copy()
            for c in ("Purchased cost", "Installed cost"):
                show[c] = show[c].map(lambda v: f"{v:,.0f}")
            st.dataframe(show, hide_index=True, width="stretch")
            m = st.columns(3)
            m[0].metric(f"Purchased equipment ({cur})", f"{t['purchased']:,.0f}")
            m[1].metric(f"Installed equipment ({cur})", f"{t['installed']:,.0f}")
            m[2].metric("Items costed", f"{t['items']}" + (f" ({t['failed']} failed)" if t["failed"] else ""))
            for n in notes:
                st.warning(n)
            if t["failed"]:
                st.caption(":orange[Rows with a Problem were skipped and are not in the totals.]")
            try:
                comp = capex_estimator.comparison(D, edf)
                st.caption("Against the CAPEX already in the table above:")
                st.dataframe(pd.DataFrame({
                    "Basis": comp["Basis"],
                    "Amount": [f"{v:,.0f} {cur}" if "difference" not in b else f"{v:+.1f} %"
                               for b, v in zip(comp["Basis"], comp["Amount"])]}),
                    hide_index=True, width="stretch")
            except ValueError as exc:
                st.info(str(exc))
            st.markdown("**Copy into the CAPEX table**")
            c1, c2 = st.columns([2, 1])
            how = c1.radio("How", ["One combined row", "One row per item"], horizontal=True,
                           key=wkey("est_how"), label_visibility="collapsed")
            if c2.button("Add to the CAPEX table", key=wkey("est_add"), disabled=not t["items"]):
                actions["add_capex"] = capex_estimator.to_capex_rows(
                    edf, one_row=(how == "One combined row"))
            st.caption("Added rows are labelled *Derived / calculated* with their source, so they show up "
                       "that way in the input register and the report. Review them before running.")


# ---------------------------------------------------------------------------
# RESULTS
# ---------------------------------------------------------------------------
def fmt_m(x, cur):
    return "n/a" if x is None else f"{x/1e6:,.3f}"


def result_table(df, cur, unit, drop=()):
    """Show a results table with readable units: money in millions, ratios in %, blanks as '-'."""
    src = df.drop(columns=[c for c in drop if c in df.columns])
    out, cfg = {}, {}
    for c in src.columns:
        col, name = src[c], str(c)
        if col.dtype == object and col.map(lambda v: v is None or isinstance(v, (int, float))).all():
            col = pd.to_numeric(col, errors="coerce")
            if col.isna().all():
                continue          # nothing to show (e.g. not computed for this case)
        if not pd.api.types.is_numeric_dtype(col) or pd.api.types.is_bool_dtype(col):
            out[name] = col
            continue
        base = name.split(" (")[0]
        if base.startswith("NPV") or base in ("TCI", "Total investment") or base.endswith("swing"):
            name, col, f = f"{name} ({cur} million)", col / 1e6, "%.3f"
        elif base.startswith(("IRR", "ROI")):
            name, col, f = f"{name} (%)", col * 100, "%.2f"
        elif base.startswith(("MSP", "Unit cash cost")):
            name, f = f"{name} ({cur}/{unit})", "%.1f"
        else:
            f = "%.2f"
        out[name] = col
        cfg[name] = st.column_config.NumberColumn(format=f)
    st.dataframe(pd.DataFrame(out), hide_index=True, width="stretch", column_config=cfg)


SOBOL_SIZES = {128: "Quick (n = 128)", 256: "Standard (n = 256)", 512: "Fine (n = 512)"}


def sobol_panel(run):
    """Global (Sobol) sensitivity, computed on demand beside the tornado chart.

    It is not part of Run Assessment: it needs roughly a thousand extra engine
    runs, so the user starts it here and the result is cached on this run."""
    p = run["inputs"]
    got = run.get("sobol")
    if got and got.get("indices") is not None:
        st.plotly_chart(charts.sobol_chart(got["indices"], got["meta"]), width="stretch", theme=None,
                        key=f"f_sobol{run['id']}")
        m = got["meta"]
        if m.get("failed"):
            st.caption(f":orange[{m['failed']} of {m['runs']} sample runs did not produce a result and were "
                       "filled with the median before the indices were calculated.]")
        if st.button("Run again with different settings", key=f"sob_again{run['id']}"):
            run["sobol"] = None
            st.rerun()
        return
    if got:
        st.info(got.get("reason") or "No Sobol result.")
        if st.button("Try again", key=f"sob_retry{run['id']}"):
            run["sobol"] = None
            st.rerun()
        return

    opts = analysis.sobol_params(p)
    st.markdown("**Global sensitivity (Sobol)**")
    if len(opts) < 2:
        st.info("Sobol analysis needs at least two varying inputs. This project has "
                f"{len(opts)}, so only the tornado chart is available.")
        return
    st.caption("Varies every input together instead of one at a time, and splits the variance of NPV "
               "between the inputs and their interactions. This runs the engine about a thousand times, "
               "so it is not part of Run Assessment.")
    sel = st.multiselect("Inputs to include", opts, default=opts, key=f"sob_p{run['id']}")
    n = st.selectbox("Sample size", list(SOBOL_SIZES), index=1, format_func=lambda k: SOBOL_SIZES[k],
                     key=f"sob_n{run['id']}",
                     help="Larger samples give narrower confidence intervals and take longer.")
    rng = float((p.get("analysis_settings") or {}).get("sensitivity_range", 0.2) or 0.2)
    est = n * (len(sel) + 2) if sel else 0
    st.caption(f"Range ±{rng*100:g} % (same as the tornado chart, set in Advanced settings). "
               f"About {est:,} model runs.")
    if st.button("Run Sobol analysis", type="primary", key=f"sob_go{run['id']}", disabled=len(sel) < 2):
        bar = st.progress(0.0, text="Sampling...")
        try:
            out = analysis.sobol_sensitivity(
                p, params=sel, rng=rng, n=n,
                progress=lambda d, t: bar.progress(d / t, text=f"Model run {d:,} of {t:,}"))
        except Exception as exc:
            bar.empty()
            st.error(f"Sobol analysis failed: {exc}")
            return
        bar.empty()
        run["sobol"] = out
        st.rerun()


def sobol_table(run):
    got = run.get("sobol")
    if not got or got.get("indices") is None:
        return
    d = got["indices"].sort_values("ST", ascending=False)
    st.dataframe(pd.DataFrame({
        "Input": d["Parameter"],
        "First order S1": d["S1"], "S1 ±": d["S1 conf"],
        "Total order ST": d["ST"], "ST ±": d["ST conf"],
        "Interaction (ST − S1)": d["Interaction (ST - S1)"]}),
        hide_index=True, width="stretch",
        column_config={c: st.column_config.NumberColumn(format="%.3f")
                       for c in ("First order S1", "S1 ±", "Total order ST", "ST ±", "Interaction (ST − S1)")})
    m = got["meta"]
    st.caption(f"Sobol indices for {m['metric']}, {m['runs']:,} model runs, ±{m['range']*100:g} % range, "
               f"seed {m['seed']} (the same settings always give the same indices). "
               f"S1 sums to {m.get('sum_S1', float('nan')):.2f}. Method: Saltelli sampling, SALib "
               "(Herman and Usher, 2017); ± is SALib's bootstrap 95 % confidence interval.")


def results_section(run, changed, actions):
    if run is None:
        st.info("No results yet. Go to 1 · Project inputs, enter the inputs and click Run Assessment.")
        return
    res, p = run["res"], run["inputs"]
    cur = res.kpi["currency"]
    unit = p["meta"].get("product_unit", "unit")
    if changed:
        st.warning("Inputs changed. Click Run Assessment to update results. The results below are from "
                   f"Run {run['id']} ({run['time']}).")
    else:
        st.success(f"Results of Run {run['id']} ({run['time']}). Every table, chart and download below comes from this run.")
    k = res.kpi
    tabs = st.tabs(["Summary", "Cash flow", "Costs & break-even", "Sensitivity & scenarios", "Locations",
                    "Input register", "AI assistant", "Report & downloads", "Methods"])
    with tabs[0]:
        m = st.columns(3) + st.columns(3)
        npv = k["NPV (project, after tax)"]
        m[0].metric(f"NPV ({cur} million)", fmt_m(npv, cur))
        irr = k["IRR (project, after tax)"]
        m[1].metric("IRR", f"{irr*100:.2f} %" if irr is not None else "Not defined")
        m[2].metric(f"Total investment ({cur} million)", fmt_m(k["TCI (as spent, escalated)"], cur))
        msp = k.get("Minimum selling price (NPV = 0)")
        m[3].metric(f"Minimum selling price ({cur}/{unit})", report.num(msp) if msp is not None else "n/a")
        pb = k["Simple payback (years from start of operation)"]
        m[4].metric("Payback from start-up", f"{pb:.2f} yr" if pb is not None else "Not recovered")
        be = k["Break-even as % of capacity (cash)"]
        m[5].metric("Cash break-even", f"{be*100:.1f} % of capacity" if be is not None else "Not reached")
        st.plotly_chart(run["figs"]["cf"], width="stretch", theme=None, key="f_cf_summary")
        for kind, v in (("payback", pb), ("irr", irr), ("msp", msp)):
            if v is None:
                st.caption(f"{ {'payback': 'Payback', 'irr': 'IRR', 'msp': 'Minimum selling price'}[kind]}: {plain(v, kind)}.")
        for w in res.warnings:
            st.warning(w)
        st.markdown("#### What this run used")
        for line in run["description"]:
            st.markdown("- " + line)
        ch = run["changes"]
        if isinstance(ch, pd.DataFrame) and len(ch):
            with st.expander(f"Inputs changed from the original example ({len(ch)})", expanded=True):
                st.table(ch.set_index("Input"))
        notes = p.get("case_notes") or {}
        if notes.get("conclusion"):
            if isinstance(ch, pd.DataFrame) and len(ch):
                st.info("**Conclusion written for the original example inputs** (this run has changed inputs; check "
                        "whether it still holds): " + notes["conclusion"])
            else:
                st.info("**Conclusion (conditional preliminary assessment):** " + notes["conclusion"])
        st.markdown("#### Basis of these results")
        st.table(run["basis"].set_index("Assumption"))
        st.markdown("#### Result at different hurdle rates (other inputs as in this run)")
        rt = run["rate_table"]
        st.dataframe(pd.DataFrame({
            "Hurdle rate": [f"{r*100:.1f} %" for r in rt["Hurdle rate"]], "Run": rt["Run"],
            f"NPV ({cur} million)": [f"{v/1e6:,.3f}" for v in rt["Project NPV"]],
            "IRR": ["Not defined" if v is None or v != v else f"{v*100:.2f} %" for v in rt["IRR"]],
            "NPV ≥ 0?": rt["Meets criterion (NPV >= 0)"],
            f"MSP ({cur}/{unit})": [report.num(v) if v is not None else "n/a" for v in rt["MSP (NPV = 0)"]],
            "Re-checked from cash flows": ["OK" if ok else "MISMATCH" for ok in rt["Check passed"]]}),
            hide_index=True, width="stretch")
        if run["group"] is not None:
            gr, ga = run["group"]
            with st.expander("Original example runs at the same hurdle rates (saved inputs, not this run's edits)"):
                piv = gr.pivot_table(index="Run", columns="Hurdle rate", values="Project NPV", sort=False)
                piv.columns = [f"NPV at {c*100:.1f} % ({cur} million)" for c in piv.columns]
                piv = (piv / 1e6).round(3)
                irr_g = gr.groupby("Run", sort=False)["IRR"].first()
                piv["IRR"] = [f"{irr_g[r]*100:.2f} %" for r in piv.index]
                st.dataframe(piv.reset_index(), hide_index=True, width="stretch")
                st.dataframe(ga, hide_index=True, width="stretch")
                st.caption("The runs differ in tax rate, loss treatment, escalation, construction time and customs/VAT, "
                           "not only in location. 'Duqm with incentives' assumes eligibility is documented; this has "
                           "not been verified.")
        st.markdown("#### All indicators")
        st.table(report.kpi_table(res, p).set_index("Indicator"))
        if run["checks"]:
            with st.expander(f"Rule-based input checks ({len(run['checks'])})"):
                st.dataframe(pd.DataFrame(run["checks"]), hide_index=True, width="stretch")
    with tabs[1]:
        st.plotly_chart(run["figs"]["cf"], width="stretch", theme=None, key="f_cf")
        st.plotly_chart(run["figs"]["tl"], width="stretch", theme=None, key="f_tl")
        st.markdown(f"#### Annual cash flows ({cur})")
        cft = report.cf_table(p, res).set_index("k (end of year)").T
        st.dataframe(cft.map(lambda v: f"{v:,.0f}" if isinstance(v, (int, float)) and v == v else str(v)), width="stretch")
        with st.expander("Full cash-flow table (all columns)"):
            st.dataframe(res.cf.style.format(precision=0, thousands=","), width="stretch", hide_index=True)
    with tabs[2]:
        a, b = st.columns(2)
        with a:
            f = run["figs"]["capex"]
            if f:
                st.plotly_chart(f, width="stretch", theme=None, key="f_capex")
            else:
                st.info("No CAPEX items entered.")
        with b:
            f = run["figs"]["opex"]
            if f:
                st.plotly_chart(f, width="stretch", theme=None, key="f_opex")
            else:
                st.info("No operating costs entered.")
        f = run["figs"]["be"]
        if f:
            st.plotly_chart(f, width="stretch", theme=None, key="f_be")
        else:
            st.info("Break-even needs capacity and price.")
        with st.expander("Calculation trace: CAPEX, OPEX, depreciation"):
            for t in ("capex", "variable", "fixed", "depreciation"):
                st.dataframe(res.trace[t], hide_index=True, width="stretch")
    with tabs[3]:
        base, tdf = run["tornado"]
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            st.plotly_chart(run["figs"]["tor"], width="stretch", theme=None, key="f_tor")
        with c2:
            sobol_panel(run)
        st.caption("**Local vs global.** The tornado moves one input at a time and holds every other input "
                   "at its base value, so it shows how much each input matters on its own. The Sobol indices "
                   "vary every input together over the same ± range and split the variance of the result "
                   "between them: S1 is what an input explains on its own, ST adds everything it explains "
                   "through interactions with the other inputs. When the S1 values add up to about 1 the "
                   "inputs act almost independently; a sum well below 1 means interactions matter.")
        result_table(tdf.sort_values("NPV swing", ascending=False), cur, unit)
        sobol_table(run)
        st.plotly_chart(run["figs"]["spider"], width="stretch", theme=None, key="f_sp")
        beu = run["beu"]
        st.info("Capacity utilisation giving NPV = 0: " + ("not reached within 0-100 %" if beu is None else f"{beu*100:.1f} %"))
        st.plotly_chart(run["figs"]["sc"], width="stretch", theme=None, key="f_sc")
        result_table(run["scenarios"], cur, unit)
        st.caption("Change the sensitivity range and scenario multipliers in Project inputs → Advanced settings.")
    with tabs[4]:
        ldf, logs = run["locations"]
        st.caption("Same project assumptions at each location. Only inputs with published location data change "
                   "(land rate, utility tariffs, and tax/incentive data when taxes are on). Incentives are applied only "
                   "if eligibility is marked as documented.")
        st.plotly_chart(run["figs"]["loc"], width="stretch", theme=None, key="f_loc")
        result_table(ldf, cur, unit, drop=["id"])
        with st.expander("What changes at each location"):
            for lid, log in logs.items():
                st.markdown(f"**{LOCS[lid]['name']}**")
                st.dataframe(pd.DataFrame(log, columns=["Input", "Value used", "Source"]).astype(str), hide_index=True)
    with tabs[5]:
        st.markdown("Definition, unit, value, status and source of every input used in this run.")
        it = report.inputs_table(p, SOURCES)
        st.dataframe(it, hide_index=True, width="stretch", column_config={"Link": st.column_config.LinkColumn("Link")})
        st.caption(" · ".join(f"{kk}: {vv}" for kk, vv in it["Status"].value_counts().items()))
        with st.expander("Source registry"):
            st.dataframe(pd.DataFrame([{"id": kk, **vv} for kk, vv in SOURCES.items() if not kk.startswith("_")]),
                         hide_index=True, width="stretch", column_config={"url": st.column_config.LinkColumn("url")})
    with tabs[6]:
        ai_tab(run)
    with tabs[7]:
        downloads(run, changed)
    with tabs[8]:
        methods()


def ai_tab(run):
    p, res = run["inputs"], run["res"]
    st.caption(f"Model {ai.MODEL}. The assistant reads this run's inputs, labels and results. It cannot change inputs "
               "or calculations, and its text may be wrong: verify before use. Project data are sent to Anthropic's API "
               "only when you click a button.")
    if not ai.Assistant.available():
        st.warning("No Anthropic credentials found on this server. All calculations work without the AI assistant.")
        return
    A = ai.Assistant()
    a, b = st.columns(2)
    if a.button("Explain these results"):
        with st.spinner("Asking the AI assistant..."):
            try:
                _, tdf = run["tornado"]
                R["ai_text"] = A.interpret(p, res, {"sensitivity_npv": tdf[["Parameter", "NPV (low)", "NPV (high)"]]})
            except Exception as exc:
                st.error(f"AI request failed: {exc}")
    if b.button("Suggest scenarios"):
        with st.spinner("Asking the AI assistant..."):
            try:
                R["ai_scen"] = A.suggest_scenarios(p, res)
            except Exception as exc:
                st.error(f"AI request failed: {exc}")
    q = st.text_area("Ask for input guidance", placeholder="e.g. What maintenance cost is typical for an extrusion plant?")
    if st.button("Ask") and q.strip():
        with st.spinner("Asking the AI assistant..."):
            try:
                R["ai_guidance"] = A.guidance(p, res, q)
            except Exception as exc:
                st.error(f"AI request failed: {exc}")
    if R["ai_text"]:
        st.markdown("**AI interpretation** :orange[AI-generated - verify]")
        st.markdown(R["ai_text"])
    if R["ai_guidance"]:
        st.markdown("**AI input guidance** :orange[AI-generated estimates - verify]")
        st.markdown(R["ai_guidance"])
    for i, s in enumerate(R["ai_scen"]):
        st.markdown(f"**{s['name']}** :orange[AI suggestion] - {s['rationale']}  \n*Uncertainty:* {s['uncertainty']}  \n"
                    f"Multipliers: {', '.join(f'{a2} ×{b2:g}' for a2, b2 in s['multipliers'].items())}")
        if st.button(f"Add '{s['name']}' to my scenarios (takes effect at the next run)", key=f"addscen{i}"):
            sc = D.setdefault("analysis_settings", {}).setdefault("scenarios", copy.deepcopy(analysis.DEFAULT_SCENARIOS))
            sc[f"AI: {s['name']}"] = s["multipliers"]
            R["V"] += 1
            st.rerun()


def downloads(run, changed):
    p, res = run["inputs"], run["res"]
    st.markdown(f"Downloads represent **Run {run['id']} ({run['time']})**: the same inputs, results and charts shown "
                "in this Results view.")
    if changed:
        st.warning("Your inputs have changed since this run. These files do not include the changes; click Run "
                   "Assessment first if you want them included.")
    inc_ai = st.checkbox("Include the AI interpretation (if generated)", value=bool(R["ai_text"]))
    sob = run.get("sobol")
    has_sobol = bool(sob and sob.get("indices") is not None)
    if has_sobol:
        st.caption("The Sobol global sensitivity you ran is included in both files.")
    else:
        st.caption("Run the Sobol global sensitivity on the Sensitivity tab first if you want it in these files.")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Build PDF report", type="primary"):
            with st.spinner("Rendering charts and PDF (about 20-40 s)..."):
                extras = {"Scenario results": run["scenarios"],
                          "Location comparison": run["locations"][0].drop(columns=["id"]),
                          "Rule-based input checks": pd.DataFrame(run["checks"])}
                figs = dict(run["figs"])
                if has_sobol:
                    figs["sobol"] = charts.sobol_chart(sob["indices"], sob["meta"])
                    extras["Global sensitivity (Sobol indices)"] = report.sobol_sheet(sob)
                R["pdf"] = (run["id"], report.build_pdf(p, res, figs, extras,
                                                        R["ai_text"] if inc_ai else None, run_info=run))
        if R["pdf"] and R["pdf"][0] == run["id"]:
            st.download_button(f"Download PDF (Run {run['id']})", R["pdf"][1],
                               f"feasibility_assessment_run{run['id']}.pdf", "application/pdf")
    with c2:
        if st.button("Build Excel workbook"):
            sheets = {"Scenario results": run["scenarios"]}
            if has_sobol:
                sheets["Sobol sensitivity"] = report.sobol_sheet(sob)
            R["xlsx"] = (run["id"], report.build_xlsx(p, res, sheets, run_info=run))
        if R["xlsx"] and R["xlsx"][0] == run["id"]:
            st.download_button(f"Download Excel (Run {run['id']})", R["xlsx"][1], f"feasibility_model_run{run['id']}.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def methods():
    st.markdown("#### Key equations")
    st.markdown("Annual periods, end-of-year cash flows. $k = 0$ is the end of the first construction year; "
                "operating year $j$ falls at $k = C - 1 + j$ and the last year is $T = C - 1 + N$.")
    st.latex(r"\text{NPV} = \sum_{k=0}^{T} \frac{CF_k}{(1+i)^k}")
    st.latex(r"\sum_{k=0}^{T} \frac{CF_k}{(1+\text{IRR})^k} = 0")
    st.latex(r"CF_k = R_k - E_k - \text{Tax}_k - \text{FCI}_k - \text{WC}_k + MV_k + \text{WC recovery}_k")
    st.latex(r"\text{Tax}_k = t \,(R_k - E_k - d_k + \text{gain}_k), \qquad \text{gain} = MV_T - BV_T")
    st.latex(r"Q_{BE} = \frac{F}{p - v} \qquad Q_{BE,\,dep} = \frac{F + D}{p - v}")
    st.latex(r"\text{MSP}: \; \text{NPV}(p) = 0 \qquad \text{ROI} = \frac{\overline{\text{net profit}}}{\text{TCI}}")
    st.markdown("Global (Sobol) sensitivity splits the variance of the NPV between the inputs: "
                "$S_i$ is what input $i$ explains on its own and $S_{Ti}$ adds its interactions, "
                "so $S_{Ti} - S_i$ is the interaction-only part.")
    st.latex(r"S_i = \frac{\operatorname{Var}_{x_i}\!\left(\mathbb{E}[\,Y \mid x_i\,]\right)}{\operatorname{Var}(Y)}"
             r"\qquad S_{Ti} = 1 - \frac{\operatorname{Var}_{x_{\sim i}}\!\left(\mathbb{E}[\,Y \mid x_{\sim i}\,]\right)}{\operatorname{Var}(Y)}")
    st.caption("With taxes switched off, t = 0 and no VAT or customs are added. With loan financing switched off, "
               "the equity cash flow equals the project cash flow.")
    with st.expander("Full method notes"):
        st.markdown((ROOT / "docs" / "METHODS.md").read_text())


# ---------------------------------------------------------------------------
if ss.view == "project" and ss.cur in ss.projects:
    project_view()
else:
    home()
