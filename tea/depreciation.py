"""Depreciation schedules used by the calculation engine.

All functions are deterministic and return a list of annual deductions for
operating years 1..n_years, plus the book value remaining at the end of year
n_years (before disposal).

Methods
-------
sl      Straight line: (basis - salvage) / life, for `life` years.
        A rate (e.g. 4 %/yr for permanent buildings in Oman) is converted
        to life = 1 / rate.
db      Declining balance on net book value (Oman "pool" method):
        d_k = rate * BV_{k-1}. No switch-over; remaining BV at the end of
        the study period is written off on disposal.
macrs   US MACRS (GDS) with half-year convention, from Sullivan et al.
        (2019) Table 7-3. If the study period ends before the recovery
        period, only half of the normal rate is claimed in the disposal
        year (Sullivan et al. 2019, Sec. 7.10, Example 7-17/7-18).
expense Whole amount deducted in operating year 1 (or year of spend).
none    Not depreciable (e.g. land).
"""
from __future__ import annotations

# Sullivan, Wicks & Koelling (2019), Table 7-3, GDS recovery rates (IRS Pub. 946)
MACRS_GDS = {
    3: [0.3333, 0.4445, 0.1481, 0.0741],
    5: [0.2000, 0.3200, 0.1920, 0.1152, 0.1152, 0.0576],
    7: [0.1429, 0.2449, 0.1749, 0.1249, 0.0893, 0.0892, 0.0893, 0.0446],
    10: [0.1000, 0.1800, 0.1440, 0.1152, 0.0922, 0.0737, 0.0655, 0.0655,
         0.0656, 0.0655, 0.0328],
    15: [0.0500, 0.0950, 0.0855, 0.0770, 0.0693, 0.0623, 0.0590, 0.0590,
         0.0591, 0.0590, 0.0591, 0.0590, 0.0591, 0.0590, 0.0591, 0.0295],
    20: [0.0375, 0.0722, 0.0668, 0.0618, 0.0571, 0.0528, 0.0489, 0.0452,
         0.0447, 0.0447, 0.0446, 0.0446, 0.0446, 0.0446, 0.0446, 0.0446,
         0.0446, 0.0446, 0.0446, 0.0446, 0.0223],
}

METHODS = ("sl", "db", "macrs", "expense", "none")


def schedule(basis: float, n_years: int, method: str, rate: float | None = None,
             life: float | None = None, salvage_for_sl: float = 0.0,
             macrs_class: int = 5, half_year_on_disposal: bool = True):
    """Return (deductions[list, len n_years], book_value_end)."""
    d = [0.0] * n_years
    if basis <= 0 or n_years <= 0 or method == "none":
        return d, max(basis, 0.0)
    if method == "expense":
        d[0] = basis
        return d, 0.0
    if method == "sl":
        if life is None:
            if not rate:
                raise ValueError("Straight-line needs a life or a rate")
            life = 1.0 / rate
        annual = (basis - salvage_for_sl) / life
        remaining = basis - salvage_for_sl
        for k in range(n_years):
            take = min(annual, remaining)
            d[k] = take
            remaining -= take
            if remaining <= 1e-9:
                break
        return d, basis - sum(d)
    if method == "db":
        if not rate:
            raise ValueError("Declining balance needs a rate")
        bv = basis
        for k in range(n_years):
            d[k] = rate * bv
            bv -= d[k]
        return d, bv
    if method == "macrs":
        rates = MACRS_GDS[int(macrs_class)]
        for k in range(n_years):
            if k < len(rates):
                r = rates[k]
                # disposal before the end of the recovery period: half-year rule
                if half_year_on_disposal and k == n_years - 1 and n_years < len(rates):
                    r = r / 2.0
                d[k] = r * basis
        return d, basis - sum(d)
    raise ValueError(f"Unknown depreciation method {method!r}")
