---
name: parent-assembly-time-backcalc
description: Reconstruct a parent assembly's time (TSN/CSN, e.g. an engine, APU or landing gear) on a past date when TRAX only recorded it at the parent's own install/remove transactions. Anchors on the parent's next recorded time (or today's live time) and subtracts the carrier tail's flight hours/cycles in between. Use when a component removal has no engine/parent time, to verify placeholder-S/N ages (age_certainty UNVERIFIED -> KNOWN / MIN_ONLY), to tell whether a part was original to its parent, or any time a historical parent time is needed for reliability work.
metadata:
  author: nathan archibald
  version: "1.0"
  domain: reliability
  last_verified: "2026-12-16"
  reference_impl: "n_archibald_ppmtx_dab/src/ppmtx_gold/component_lives.py (CTEs eng_rm_hist, eng_next, eng_bc)"
---
# Parent-Assembly Time Back-Calculation

## The problem

TRAX (`qx_trax_ac_pn_transaction_control`) stores a part's own time controls (TSN/TSO/TSR) on every transaction of that part.
It stores the **parent's** time (for example, the engine a starter sits on) only on the **parent's own** install/remove transactions.
A part removed on-wing therefore has no parent time for that date.
The app's live tables (`qx_ppmtx_gold_part_live_times`) give only **today's** parent time.

## The method

Between two points where nothing moved the parent, the parent flew exactly what its tail flew:

```
parent_TSN(event_date) = parent_TSN(anchor) - (tail_hours(anchor_date) - tail_hours(event_date))
```

- **Anchor** = the parent's **first REMOVE on or after** the event date that carries a TSN control.
  - If the parent has not been removed since, use the **live TSN today** (`part_live_times`, joined on parent S/N + P/N) with anchor date = today.
  - If the next REMOVE exists but has **no TSN** → result is NULL. Do not fall through to the live value: the parent may have changed tails.
- **Tail hours** = `qx_trax_ac_actual_flights.total_ac_flight_hours` (cumulative airframe counter) on the event's tail, `void <> 'Y'`.
  - Use `max()` for flights `<= anchor_date` minus `max()` for flights `<= event_date`. The event day's flights count as before the removal; the error is at most one day's flying.
  - Cycles: same formula with `total_ac_cycles` and the CSN control.
- **Why "next" and not "previous" anchor:** the parent's previous install TSN would also work (`prev_TSN + tail hours since install`). But installs are often the TRAX initial load (INT/INST), where the TSN is blank or 0. The next removal or live value is almost always populated. If both exist, compute both and compare as a sanity check.

## SQL template (Databricks SQL)

```sql
parent_rm AS (            -- every parent REMOVE with its TSN
  SELECT upper(trim(e.pn)) p_pn, upper(trim(e.sn)) p_sn, CAST(e.transaction_date AS DATE) d,
         max(CASE WHEN c.control = 'TSN' THEN c.actual_hours + coalesce(c.actual_minutes, 0) / 60 END) tsn
  FROM {bronze}.qx_trax_ac_pn_transaction_history e
  LEFT JOIN {bronze}.qx_trax_ac_pn_transaction_control c
    ON c.pn = e.pn AND c.sn = e.sn AND c.transaction = e.transaction AND c.transaction_item = e.transaction_item
  WHERE e.transaction_type = 'REMOVE' AND upper(trim(e.sn)) IN (SELECT parent_sn FROM events)
  GROUP BY 1, 2, 3
),
nxt AS (                  -- first parent removal on/after each event
  SELECT ev.event_id, ev.ac, ev.parent_pn, ev.parent_sn, ev.event_date,
         min(x.d) nx_d, min_by(x.tsn, x.d) nx_tsn
  FROM events ev
  LEFT JOIN parent_rm x ON x.p_sn = ev.parent_sn AND x.p_pn = ev.parent_pn AND x.d >= ev.event_date
  GROUP BY ALL
),
parent_at_event AS (
  SELECT n.event_id,
         CASE WHEN n.nx_d IS NOT NULL THEN n.nx_tsn ELSE max(plt.live_tsn) END
           - (max(f.total_ac_flight_hours)
              - max(CASE WHEN f.flight_date <= n.event_date THEN f.total_ac_flight_hours END)) parent_tsn_hours
  FROM nxt n
  LEFT JOIN {gold}.qx_ppmtx_gold_part_live_times plt
    ON n.nx_d IS NULL AND plt.sn = n.parent_sn AND upper(trim(plt.pn)) = n.parent_pn
  JOIN {bronze}.qx_trax_ac_actual_flights f
    ON f.ac = n.ac AND f.void <> 'Y'
   AND f.flight_date >= date_sub(n.event_date, 365)          -- bound the scan
   AND f.flight_date <= coalesce(n.nx_d, current_date())
  GROUP BY n.event_id, n.nx_d, n.nx_tsn, n.event_date
)
```

`events` needs: a unique event id, `ac` (tail at the event), `parent_pn`, `parent_sn` (TRAX `nha_pn` / `nha_sn`) and `event_date`.

## Always record the source

Add a column like `engine_tsn_source` with these values:
- `ENGINE_REMOVED_SAME_TXN`: the parent came off in the same transaction, so its TSN was read directly.
- `BACKCALC_TAIL_FLIGHTS`: this method.
- `LIVE_TIMES`: installed rows, today's value.

Downstream rules can then treat back-calculated values differently if ever needed.

## Validate before trusting it

1. **Spot check.** Pick events where the part is known to be original to the parent (a placeholder S/N built from the ESN, like `902699EX1`). The part's TSN should match the back-calculated parent TSN within a few hours. On 2026-12-16, 29 of 48 matched within ~10 h.
2. **Gap check.** Count rows that are still NULL after the back-calculation, grouped by reason: no `nha_sn`, no `ac`, next REMOVE without TSN, or no flights. Parts that are not mounted on the parent (FADEC and T2 sit on the airframe) are expected to be NULL.
3. **Rebuild check.** Compare row counts and fit inclusion before and after. Back-calculation should only change `age_certainty`, never the row count.

## Using it for age certainty (placeholder S/Ns)

For a placeholder S/N, the part's own TRAX clock may have started counting at the TRAX load date. Compare it with the parent's time on the **part's original parent only**:
- `part_TSN >= parent_TSN - tolerance` (100 h) → **KNOWN**: the part was original to the parent, so the age is real.
- `part_TSN < parent_TSN - tolerance` → **MIN_ONLY**: true age is between part_TSN and parent_TSN.
  - Fit it at the TRAX age, F or S (decision `MIN_ONLY_F_AT_TRAX_AGE`). This understates age, which is conservative.
- Parent time still NULL → **UNVERIFIED**: fit with and without (`UNVERIFIED_SENSITIVITY`).

## Pitfalls

- **Parent changed tails without a TRAX REMOVE** (bad records): the result will be wrong, and usually far off. The spot check catches this.
- **Parent P/N format**: join on `upper(trim(pn))`. `part_live_times` is currently keyed by S/N only (known issue `PART_LIVE_TIMES_SN_PN_FIX`), so join on S/N + P/N to avoid cross-P/N matches.
- **`transaction` is a STRING** with legacy values. Never compare it to a numeric literal.
- **Airframe-mounted parts** don't need this method: the tail's own counter at the event date *is* the parent time.
- **Cycles vs hours**: run the same formula separately for each clock. Don't convert between them.
