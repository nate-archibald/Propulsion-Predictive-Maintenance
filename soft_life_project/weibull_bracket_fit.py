"""Weibull bracket fit for the soft-life project (rule PROVISIONAL_F_BRACKET, decided 2026-12-15).

Every unconfirmed (provisional) failure is fit both ways:
  PESSIMISTIC - provisional F counts as F         (weibull_include, event)
  OPTIMISTIC  - provisional F counts as S         (weibull_include_optimistic, event_optimistic)
Each pair is also run with and without age_certainty = 'UNVERIFIED' rows (UNVERIFIED_SENSITIVITY).

A DISCREPANCY means the soft time is sensitive to the unconfirmed removals. Since 2026-12-17
(NO_RECORD_ASSUMED_F) the soft time uses the PESSIMISTIC fit, and the OPTIMISTIC fit is reported as a
sensitivity check. No hand confirmation is required (the automatic search covers S/N, date window and the
real S/N from the removal note); hand checks are optional and only worthwhile for DISCREPANCY components.
Thresholds below were set before looking at results - change them deliberately, not per component.

Usage (repo root, Databricks CLI logged in):
    python soft_life_project\\weibull_bracket_fit.py
Writes soft_life_project\\weibull_bracket_results.csv and prints a summary.
"""
import csv
import json
import math
import os
import subprocess
import sys
import tempfile
import time

import numpy as np
from scipy.optimize import minimize

PROFILE = "adb-620317033646362"
WAREHOUSE_ID = "600d6ad41356867b"
TABLE = ("subject_maintenanceengineering_test.an_maintenanceengineering_ods."
         "qx_ppmtx_gold_component_lives")
OUT_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weibull_bracket_results.csv")

# Soft-time clock per population (FIT_CLOCK_HOURS_AND_CYCLES): starting-system parts use cycles.
CYCLE_POPULATIONS = {"ATS", "SCV", "EXCITER", "IGNITION LEADS"}
CURRENT_SOFT_TIME = {"FUEL PUMP": 20000, "FMU": 18000, "FADEC": 18000}

# Discrepancy thresholds (PROVISIONAL_F_BRACKET)
B10_MAX_REL_DIFF = 0.20      # B10 differs by more than 20% (relative to the pessimistic B10)
WEAROUT_BETA = 1.0           # point beta on opposite sides of 1 = different failure pattern
CI_Z = 1.645                 # 90% two-sided interval; wear-out is significant when the lower bound > 1
MIN_FAILURES = 5             # fewer F than this in either case -> TOO_FEW_F (no reliable verdict)


def run_sql(sql):
    body = {"warehouse_id": WAREHOUSE_ID, "statement": sql, "wait_timeout": "50s",
            "format": "JSON_ARRAY", "disposition": "INLINE"}
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(body, f)

    def api(method, url, extra=()):
        r = subprocess.run(["databricks", "api", method, url, "-p", PROFILE, *extra],
                           capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            sys.exit(f"databricks CLI failed: {r.stderr.strip()}")
        return json.loads(r.stdout)

    res = api("post", "/api/2.0/sql/statements", ["--json", "@" + path])
    os.remove(path)
    while res["status"]["state"] in ("PENDING", "RUNNING"):
        time.sleep(4)
        res = api("get", f"/api/2.0/sql/statements/{res['statement_id']}")
    if res["status"]["state"] != "SUCCEEDED":
        sys.exit(res["status"].get("error", {}).get("message", res["status"]["state"]))
    cols = [c["name"] for c in res["manifest"]["schema"]["columns"]]
    return [dict(zip(cols, r)) for r in res["result"].get("data_array", []) or []]


def fit_weibull(t, f):
    """2-parameter Weibull MLE with right-censoring. Returns beta, beta_lo, beta_hi, eta, b10."""
    t = np.asarray(t, float)
    f = np.asarray(f, bool)

    def nll(p):
        b, e = math.exp(p[0]), math.exp(p[1])
        return -(np.sum(np.log(b / e) + (b - 1) * np.log(t[f] / e)) - np.sum((t / e) ** b))

    r = minimize(nll, [0.0, math.log(t.mean() * 2)], method="Nelder-Mead",
                 options={"xatol": 1e-8, "fatol": 1e-8, "maxiter": 5000})
    b, e = math.exp(r.x[0]), math.exp(r.x[1])
    h, H = 1e-4, np.zeros((2, 2))
    for i in range(2):
        for j in range(2):
            def at(di, dj):
                p = r.x.copy()
                p[i] += di
                p[j] += dj
                return nll(p)
            H[i, j] = (at(h, h) - at(h, -h) - at(-h, h) + at(-h, -h)) / (4 * h * h)
    try:
        se = math.sqrt(np.linalg.inv(H)[0, 0])
    except (np.linalg.LinAlgError, ValueError):
        se = float("nan")
    return b, b * math.exp(-CI_Z * se), b * math.exp(CI_Z * se), e, e * (-math.log(0.9)) ** (1 / b)


def compare(p, o):
    """Return (verdict, reasons) for a pessimistic / optimistic fit pair."""
    if p["f"] < MIN_FAILURES or o["f"] < MIN_FAILURES:
        return "TOO_FEW_F", [f"F pess/opt = {p['f']}/{o['f']} (< {MIN_FAILURES})"]
    reasons = []
    if (p["beta"] > WEAROUT_BETA) != (o["beta"] > WEAROUT_BETA):
        reasons.append(f"beta {p['beta']:.2f} vs {o['beta']:.2f} (opposite sides of 1)")
    if (p["beta_lo"] > WEAROUT_BETA) != (o["beta_lo"] > WEAROUT_BETA):
        reasons.append(f"wear-out significance differs (beta 90% low {p['beta_lo']:.2f} vs {o['beta_lo']:.2f})")
    rel = abs(o["b10"] - p["b10"]) / p["b10"]
    if rel > B10_MAX_REL_DIFF:
        reasons.append(f"B10 {p['b10']:,.0f} vs {o['b10']:,.0f} ({rel:+.0%})")
    return ("DISCREPANCY" if reasons else "AGREE"), reasons


def main():
    rows = run_sql(f"""
        SELECT population, event, event_status, event_optimistic, age_certainty,
               tso_hours, cso_cycles, weibull_include, weibull_include_optimistic
        FROM {TABLE} WHERE weibull_include OR weibull_include_optimistic""")
    out = []
    for pop in sorted({r["population"] for r in rows}):
        clock = "cycles" if pop in CYCLE_POPULATIONS else "hours"
        age_col = "cso_cycles" if clock == "cycles" else "tso_hours"
        for with_unverified in (True, False):
            pair = {}
            for case, inc_col, ev_col in (("PESSIMISTIC", "weibull_include", "event"),
                                          ("OPTIMISTIC", "weibull_include_optimistic", "event_optimistic")):
                sel = [r for r in rows if r["population"] == pop and r[inc_col] == "true"
                       and (with_unverified or r["age_certainty"] != "UNVERIFIED")
                       and r[age_col] not in (None, "") and float(r[age_col]) > 0]
                t = [float(r[age_col]) for r in sel]
                f = [r[ev_col] == "F" for r in sel]
                b, lo, hi, e, b10 = fit_weibull(t, f)
                soft = CURRENT_SOFT_TIME.get(pop)
                pair[case] = dict(
                    population=pop, unverified="with" if with_unverified else "without", case=case,
                    clock=clock, n=len(t), f=sum(f),
                    f_provisional=sum(1 for r in sel if r["event"] == "F" and r["event_status"] == "PROVISIONAL"
                                      and case == "PESSIMISTIC"),
                    beta=b, beta_lo=lo, beta_hi=hi, eta=e, b10=b10, current_soft_time=soft,
                    f_at_soft_time=(1 - math.exp(-((soft / e) ** b))) if soft else None)
            verdict, reasons = compare(pair["PESSIMISTIC"], pair["OPTIMISTIC"])
            for c in pair.values():
                c["verdict"] = verdict
                c["reasons"] = "; ".join(reasons)
                out.append(c)

    overall = {}
    for o in out:
        rank = {"AGREE": 0, "TOO_FEW_F": 1, "DISCREPANCY": 2}
        if rank[o["verdict"]] > rank.get(overall.get(o["population"]), -1):
            overall[o["population"]] = o["verdict"]
    for o in out:
        o["overall_verdict"] = overall[o["population"]]

    fields = ["population", "overall_verdict", "unverified", "case", "clock", "n", "f", "f_provisional",
              "beta", "beta_lo", "beta_hi", "eta", "b10", "current_soft_time", "f_at_soft_time",
              "verdict", "reasons"]
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for o in out:
            w.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in o.items() if k in fields})

    print(f"{'population':25s} {'unver':7s} {'case':11s} {'clock':6s} {'n':>4s} {'F':>3s} "
          f"{'beta [90%]':>17s} {'eta':>8s} {'B10':>8s}  verdict")
    for o in out:
        print(f"{o['population']:25s} {o['unverified']:7s} {o['case']:11s} {o['clock']:6s} {o['n']:4d} {o['f']:3d} "
              f"{o['beta']:5.2f} [{o['beta_lo']:4.2f}-{o['beta_hi']:4.2f}] {o['eta']:8,.0f} {o['b10']:8,.0f}  "
              f"{o['verdict'] if o['case'] == 'OPTIMISTIC' else ''} {o['reasons'] if o['case'] == 'OPTIMISTIC' else ''}")
    print("\nOverall:", ", ".join(f"{k}={v}" for k, v in sorted(overall.items())))
    print("Wrote", OUT_CSV)


if __name__ == "__main__":
    main()
