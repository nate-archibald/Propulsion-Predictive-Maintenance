# F/S Rules in Priority Order

**CF34-8E5 / E175 soft-life (Weibull) project — how every removal is classified as a Failure (F) or a Suspension (S)**

| | |
|---|---|
| **Data as of** | 2026-12-04 (table `qx_ppmtx_gold_component_lives`, rebuilt after the 2026-12-04 SCV GRT28926 / Exciter UNLAE313 change) |
| **Rules source** | `n_archibald_ppmtx_dab/src/ppmtx_gold/component_lives.py` → `EVENT_RULES` |
| **Rules table** | `subject_maintenanceengineering_test.an_maintenanceengineering_ods.qx_ppmtx_gold_component_lives_rules` (rule_group `1_EVENT_RULE`) |
| **Scope of this document** | The 20 F/S rules only. Weibull include/exclude choices, hand-excluded records and P/N scope are in `02_Data_Decisions_Affecting_the_Weibull_Fit.md`. |
| **Kept in sync** | Hand-written. Ask Copilot to "refresh the soft life project docs" after any rule change. |

---

## How to read this document

- **Every row in the lives table** (one per removal plus one per unit still installed) is checked against the rules **from the top down. The first rule that matches decides** F or S. Lower rules are never consulted for that row.
- **Priority ≠ rule ID.** IDs were assigned when a rule was created; priority is the order the rules run in. For example, R11 runs before R10, and R03 runs late (13th).
- **FINAL vs PROVISIONAL.** A PROVISIONAL result is a best guess until the shop report is read. Only R03, R09 and R50 give PROVISIONAL results.
- **"Runner-up"** = the rule that would have decided the row if this rule did not exist (the next rule down that also matches). "None" means no other rule matches: without this rule the row would be unclassified (needs review). When the runner-up gives the **same** F/S, the rule changes only the label or the status, not the fit.
- **Population short names** used in the counts: ATS, Exciter, FADEC, FMU, Fuel Pump, Leads (black + gray ignition leads), OBS (oil bypass switch), OBV, OTLI (oil tank level indicator), SCV, Seal PRV, T2.
- **Counts** are for the whole table (2,450 rows = 1,050 removals + 1,400 installed units). "In fit" = rows with `weibull_include = true` after the first-failure-per-life change.

### Text patterns referred to below (plain-English version)

| Pattern name | Words it looks for (case-insensitive) |
|---|---|
| **Failure-finding words** (shop finding) | fail, worn, ruptur(ed), unable to calibrate, erod(ed), stripped, damag(ed), leak, crack, faulty, seiz(ed), flats, missing, loss, stuck/stucked, out of spec, out of tol, did not operate |
| **Failure-removal-reason words** (mechanic's removal reason) | flow loss, loss of, leak, puddle, seiz(ed), fail, inop, fluctuat(ion), high oil consumption, vibrat(ion), smoke |
| **No-fault-found words** | unable to duplicate, no fault found, could not verify, unable to verify, could not duplicate |
| **Failed-test words** | "fail… functional/function/func/ops/test", did not operate, did not pass, test fail |
| **Functional-test-due words** | "functional/function/func test/check due", "due functional/function/func test/check" |
| **Engineering-directed words** | precaution(ary), "seal prv r/r" |

"**Shop said NFF**" = the teardown confirm code is NFF, **or** the shop finding contains no-fault-found words.

---

## Summary — all 20 rules

| Pri | Rule ID | Plain name | Result | Rows | Units | F / S | In fit | Components caught |
|---|---|---|---|---|---|---|---|---|
| 1 | R00_INSTALLED | Still installed | S | 1,400 | 1,400 | 0 / 1,400 | 1,274 | all 12 populations |
| 2 | R01_MANUAL_F_RO_IN_ERP | Manual F: FMU WYGU7839 repair found in ERP | F | 1 | 1 | 1 / 0 | 1 | FMU only |
| 3 | R02_ECMP_REMOVAL | Removed per an ECMP | F | 6 | 5 | 6 / 0 | 5 | FADEC, SCV, Seal PRV |
| 4 | R04_ENGINEERING_DIRECTED_REMOVAL | Precautionary / campaign removal | F | 29 | 29 | 29 / 0 | 23 | 8 populations |
| 5 | R05_REPAIR_FOLLOWED | Shop repaired it afterwards | F | 136 | 113 | 136 / 0 | 108 | 10 populations |
| 6 | R07_FAILURE_IN_REMOVAL_REASON | Mechanic described a failure | F | 26 | 26 | 26 / 0 | 25 | 6 populations |
| 7 | R08_TIME_WITH_FAILURE_FINDING | Coded TIME, but the shop found a failure | F | 24 | 23 | 24 / 0 | 23 | 5 populations |
| 8 | R09_FAILED_TEST_VS_SHOP_CODE | Failed a functional test, shop coded TIME/NFF | F (prov.) | 3 | 3 | 3 / 0 | 3 | OBS only |
| 9 | R11_OVERHAUL_AFTER_TIME_NFF | Part-only removal overhauled despite TIME/NFF code | F | 27 | 26 | 27 / 0 | 27 | 4 populations |
| 10 | R10_TEARDOWN_CODE | Shop teardown confirm code | F or S | 55 | 53 | 34 / 21 | 36 | 10 populations |
| 11 | R12_UNMAPPED_CODE_FAILURE_FINDING | No usable code, but the shop found a failure | F | 23 | 23 | 23 / 0 | 20 | 8 populations |
| 12 | R13_HEAVY_CHECK_FUNCTIONAL_TEST | Removed for a C-check functional test | S | 7 | 7 | 0 / 7 | 7 | OBS only |
| 13 | R03_NOT_IN_INVENTORY_EXCHANGED | S/N disappeared from inventory (presumed exchanged) | F (prov.) | 23 | 23 | 23 / 0 | 23 | 10 populations |
| 14 | R15_UNABLE_TO_DUPLICATE | Shop could not reproduce the fault | S | 9 | 9 | 0 / 9 | 3 | FADEC, OBS, Seal PRV |
| 15 | R20_REINSTALLED_NO_SHOP | Put back on with no shop work | S | 277 | 256 | 0 / 277 | 0 | 11 populations |
| 16 | R30_SCHEDULED_REASON | Scheduled removal with its engine | S | 319 | 318 | 0 / 319 | 299 | 10 populations |
| 17 | R40_SHOP_WORK_AFTER_UNSCHED | Unscheduled removal, then shop repair/overhaul | F | 15 | 14 | 15 / 0 | 15 | 5 populations |
| 18 | R45_RETURNED_TO_SERVICE_NO_RO | Returned to service from stock, no RO | S | 3 | 3 | 0 / 3 | 2 | Exciter, Fuel Pump |
| 19 | R31_REMOVED_WITH_ENGINE_NO_FAILURE | Came off with its engine, nothing else known | S | 8 | 8 | 0 / 8 | 8 | Exciter, OTLI |
| 20 | R50_OPEN_UNSCHED | Unscheduled removal, shop result not back | F (prov.) | 59 | 59 | 59 / 0 | 54 | 11 populations |
| | **Total** | | | **2,450** | | **406 / 2,044** | **1,956** | |

**Coverage check:** every one of the 2,450 rows is caught by a rule (0 rows with no rule). No rule catches 0 rows.

---

## The rules, one by one

### Priority 1 — R00_INSTALLED — Still installed

- **What it does:** Every unit still on an aircraft today is a suspension (S) at its current age.
- **Why it exists:** Standard Weibull practice. A unit that has not failed yet still tells us "it survived at least this long" (right-censored).
- **Caught:** 1,400 rows — 100 per population, except Exciter 200 (2 per engine) and Ignition Leads 200 (black + gray). 1,274 are in the fit. The other 126 are left out because the unit's current life already ended at a failure (see the first-F decision in document 02) or the age is the 100,000-hr placeholder.
- **Example:** Fuel Pump ATC55200 — installed, TSO 20,277 h on 2026-12-04 → S at 20,277 h.
- **Runner-up:** none (no other rule looks at installed rows).

### Priority 2 — R01_MANUAL_F_RO_IN_ERP — Manual F for one FMU

- **What it does:** Forces one specific removal to F: FMU WYGU7839, removed 2026-07-12.
- **Why it exists:** The TRAX teardown was blank/UNKNOWN ("The tear down report did not contain any Findings"), but ERP showed a repair RO. Decided 2026-12-02.
- **Caught:** 1 row (FMU 1 F).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| FMU | 4120T01P02 | WYGU7839 | 2026-07-12 | 8,298 | Reason: "Fluctuations in FFPH during cruise"; code UNKNOWN | F | **R07 → F** |

- **Note:** R07 (failure wording "fluctuat…") would now also make this row F, so R01 is currently redundant. The plan is to move manual results like this into a "verified results" table read by a top-priority rule, and then delete R01.

### Priority 3 — R02_ECMP_REMOVAL — Removed per an ECMP

- **What it does:** If the removal reason mentions "ECMP" → F.
- **Why it exists:** ECMPs are issued because of poor performance, so the removal is not a normal end of life. Decided 2026-12-02.
- **Caught:** 6 rows / 5 units — FADEC 1 F, SCV 3 F, Seal PRV 2 F.

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| FADEC | 4120T00P60 | LMDAG778 | 2025-06-13 | 20,298 | "removed for troubleshooting per ECMP-cf34 FADEC R/R"; code TIME; shop: "Unable to duplicate reported field fault" | F | **R10 → S** (TIME code) |
| SCV | 4120T05P04 | GRT26788 | 2025-03-10 | 19,627 | "SCHD REMOVAL … ECMP-CF34 SCV R/R … deteriorated performance of SCV" | F | R05 → F (repaired) |

- **Effect on F/S:** changes 1 row (LMDAG778 S → F). The other 5 would be F anyway.

### Priority 4 — R04_ENGINEERING_DIRECTED_REMOVAL — Precautionary / campaign removal

- **What it does:** If the removal reason contains "precaution…" or "seal prv r/r" → F. **Not applied** if the unit was just reinstalled with no shop work (no time reset): it was not condemned.
- **Why it exists:** "Precautionary replacement" and "SEAL PRV R/R" match ECMP campaign wording, so they are treated the same as R02. Decided 2026-12-02.
- **Caught:** 29 rows — Exciter 2, FADEC 2, FMU 1, Leads 1, OBV 5, SCV 4, Seal PRV 12, T2 2 (all F). 23 in the fit.

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| Seal PRV | 421645-2 | WCP5124P | 2021-12-27 | 12,474 | "Precautionary replacement…"; code TIME; then overhauled | F | R11 → F |
| Seal PRV | 421645-2 | WCP5327P | 2026-05-03 | 8,393 | "SEAL PRV R/R"; no shop result yet | F (final) | R50 → F (provisional) |

- **Effect on F/S:** none today. Wherever another rule matches, it also says F. R04 changes the label and turns 8 provisional F's (5 from R50, 3 from R03) into final F's.

### Priority 5 — R05_REPAIR_FOLLOWED — Shop repaired it afterwards

- **What it does:** If the next shop action after the removal was a **repair** (TSR reset, TSO carried on) → F, whatever the teardown code says.
- **Why it exists:** You only repair something that is broken. The TIME code proved unreliable. Decided 2026-12-02.
- **Caught:** 136 rows / 113 units — ATS 7, Exciter 1, FADEC 17, FMU 7, Fuel Pump 15, OBV 32, OTLI 18, SCV 30, Seal PRV 8, T2 1 (all F). 108 in the fit; the other 28 are second or later failures in the same life.

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| FADEC | 4120T00P60 | LMDBG234 | 2024-02-29 | 11,986 | Code TIME, category SCHD; next shop action REPAIR | F | **R10 → S** (TIME) |
| SCV | 4120T05P04 | GRT42270 | 2020-08-06 | 4,327 | Removed the same day as an L/R INTERCHG swap; repaired (came back as 3291339-4) | F | R40 → F |
| SCV | 4120T05P04 | GRT28926 | 2018-08-02 | 2,806 | Troubleshooting, unscheduled; recorded on the airframe (blank assembly) but a real removal; repaired, reinstalled 2019 | F | R40 → F (expected: unscheduled + shop work; not audited) |

- **Effect on F/S:** changes 16 rows from S to F (7 against R10 TIME/NFF codes, 9 against R30 scheduled-with-engine).

### Priority 6 — R07_FAILURE_IN_REMOVAL_REASON — Mechanic described a failure

- **What it does:** If the removal reason contains failure-removal-reason words → F. **Not applied** if the shop said NFF, or the unit was reinstalled with no shop work.
- **Why it exists:** The mechanic's description ("flow loss", "leak", "fuel puddle", "seized") is better evidence than a SCHD/INST category or a TIME code. Decided 2026-12-02.
- **Caught:** 26 rows — ATS 3, Fuel Pump 8, OBS 8, OTLI 1, Seal PRV 5, T2 1 (all F).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| Fuel Pump | 829500-7 | ATC57483 | 2023-02-19 | 12,730 | "PUMP REMOVED DUE TO FLOW LOSS AT TAKEOFF CONDITIONS"; category INST; code TIME; overhauled | F | R11 → F |
| Fuel Pump | 829500-9 | ATC57774 | 2025-04-07 | 14,865 | "Ramp reports leak under #1 engine"; no shop record | F (final) | R03 → F (provisional) |

- **Effect on F/S:** none today (every runner-up is also F). It records the reason and makes the result final.
- **Watch:** ATS GRT29506 "Oil dripping from … drain mast" is **not** caught ("drip" is not in the word list). R40 still makes it F.

### Priority 7 — R08_TIME_WITH_FAILURE_FINDING — Coded TIME, but the shop found a failure

- **What it does:** Teardown code TIME **and** the shop finding contains failure-finding words → F.
- **Why it exists:** TIME is a shop code, not proof of a normal life; most of these parts have no hard limit. Decided 2026-12-02. The word list was extended on 2026-12-03 after SCV GRT40996 ("Stucked in closed position. Switch resistant out of spec" had been S).
- **Caught:** 24 rows / 23 units — FADEC 1, Fuel Pump 1, OTLI 1, SCV 2, Seal PRV 19 (all F).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| Fuel Pump | 829500-7 | ATC57501 | 2024-03-19 | 13,981 | TIME; "Flange bracket missing. Motive shaft has flats. Gears seized inside bearings." | F | R11 → F |
| FADEC | 4120T00P60 | LMDBG023 | 2023-05-28 | 15,523 | TIME; "Faulty ECMs (U38)"; reason "repeated posting of maintenance messages" | F | **R10 → S** |

- **Effect on F/S:** changes 3 rows from S to F (vs R10). The other 21 would be F via R11.
- ⚠ **Possible false positive — reviewed 2026-12-04, kept as F:** OTLI GFUE0414 (2023-06-08, TSO 168 h). Code TIME; shop finding "Customer reported **failure not confirmed** as indicated". R08 says F because of the word "failure". R08 does **not** check "shop said NFF" (R07 and R12 do). Without R08 this row would be S (R10). The user decided to keep it (and the 2023-03-05 R12 row with the same wording) as F.

### Priority 8 — R09_FAILED_TEST_VS_SHOP_CODE — Failed a functional test, but the shop coded TIME/NFF

- **What it does:** → F, **PROVISIONAL**, when either:
  - the code is TIME and the removal reason says the unit failed a test; or
  - the code is NFF and the shop's own finding says it failed a test.
- **Why it exists:** The records contradict each other. F until the shop report is read (queued for the teardown-report tool). Decided 2026-12-03. NFF where only the line mechanic says "failed" stays a normal NFF (S).
- **Caught:** 3 rows — OBS 3 F (only one component).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| OBS | 4060T64P04 | APFP5161 | 2026-10-06 | 4,608 | Reason "FAILED FUNCTIONAL TEST"; code NFF; shop: "Failed functional test." | F (prov.) | **R10 → S** |
| OBS | 4060T64P04 | APFT2068 | 2026-01-06 | 2,824 | "PERFORMED FUNCTIONAL TEST, DID NOT OPERATE"; code TIME | F (prov.) | **R10 → S** |

- **Effect on F/S:** changes all 3 rows from S to F.

### Priority 9 — R11_OVERHAUL_AFTER_TIME_NFF — Part-only removal overhauled despite a TIME/NFF code

- **What it does:** → F when the part came off **by itself** (not with its engine), the code is TIME or NFF, and the shop then **overhauled** it. **Not applied** when the shop finding contains no-fault-found words (that overhaul is shop policy, not a failure).
- **Why it exists:** TIME codes proved unreliable (ECMP removals were coded TIME). A part-only removal that ends in an overhaul means something was wrong. Overhauls of units that came off **with the engine** stay S (engine shop visit / soft time). Decided 2026-12-03 ("a time reset is not a trump"). The NFF-finding exception was added 2026-12-04 after Exciter UNLAE313.
- **Caught:** 27 rows / 26 units — Exciter 1, Fuel Pump 4, SCV 2, Seal PRV 20 (all F).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| Fuel Pump | 829500-9 | ATC57576 | 2025-10-04 | 17,054 | Category INOP; code TIME; no finding text; overhauled | F | **R10 → S** |
| Seal PRV | 421645-2 | WCP5060P | 2023-10-23 | 2,710 | Category INST; code TIME; no finding text; overhauled | F | **R10 → S** |

- **Effect on F/S:** changes all 27 rows from S to F.
- **Not caught (exception):** Exciter UNLAE313 (2025-02-03, 742 h): code TIME, shop "Fault not confirmed. No fault found.", overhauled → now **S via R10** (user decision 2026-12-04: overhaul after NFF = shop policy).
- ⚠ **Same pattern, still F:** SCV GRT41340 (2020-12-24, 5,611 h): code NFF, finding "N.F.F.", overhauled. "N.F.F." is not in the no-fault-found word list, so R11 still calls it F. Decide whether it should also be S.

### Priority 10 — R10_TEARDOWN_CODE — Shop teardown confirm code

- **What it does:** Uses the shop's confirm code: **CONFIRMD / EXCHANGE → F; TIME / O/HAUL / NFF / MOD → S.** Codes not in this list (blank, UNKNOWN, OTHER, BENCHCK, BER, WRNTY…) fall through to the rules below.
- **Why it exists:** It is the shop's own verdict and was the original core rule. Decided 2026-11-30/12-01 (NFF = S, EXCHANGE = F).
- **Caught:** 54 rows / 53 units — 34 F / 20 S:
  - ATS 10F; Exciter 2F/2S; FADEC 9F/8S; Fuel Pump 7F/1S; Leads 1F; OBS 1S;
  - OBV 1F; SCV 2F/4S; Seal PRV 2F/1S; T2 3S.

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| ATS | 4120T06P10 | GRT26874 | 2026-03-06 | 22,334 | CONFIRMD; "Heavy fuzz on mag plug. Metal frags found in turbine inlet." | F | R40 → F |
| Fuel Pump | 829500-7 | ACT57520 | 2023-05-05 | 13,027 | Code TIME; no finding; category INST | S | **R03 → F** (provisional) |

- **Effect on F/S:** 1 row would change (ACT57520). 36 rows have no other matching rule, so without R10 they would be unclassified.

### Priority 11 — R12_UNMAPPED_CODE_FAILURE_FINDING — No usable code, but the shop found a failure

- **What it does:** → F when a teardown was found, its code is blank/UNKNOWN/OTHER (not in the code map), the shop finding contains failure-finding words, and the shop did not say NFF.
- **Why it exists:** SCV shop repairs are often returned "time continued" with no TSR reset, so R05 misses them; the finding text decides. Decided 2026-12-03.
- **Caught:** 23 rows — ATS 4, Exciter 1, Fuel Pump 1, Leads 1, OTLI 2, SCV 4, Seal PRV 9, T2 1 (all F).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| SCV | 4120T05P04 | GRT61372 | 2026-07-17 | 10,138 | Code OTHER; category DAMAGE; "COVER DENTED, DAMAGED … parts require repair" | F | none |
| ATS | 3505953-6 | GRT29508 | 2025-09-25 | 8,493 | Code UNKNOWN; "Turbine bearing surface is out of spec."; overhauled | F | R40 → F |

- **Note:** GRT61372 is the case behind the decision "damage in operation = F; shop/transit damage = S" (2026-12-03).

### Priority 12 — R13_HEAVY_CHECK_FUNCTIONAL_TEST — Removed for a C-check functional test

- **What it does:** → S when the part came off by itself, nothing says the test failed, and either:
  - the reason says "functional test/check due"; or
  - the work order is a C-check and the reason is blank.
- **Why it exists:** The oil bypass switch is removed for a functional test at the C-check (user-confirmed 2026-12-03). A defect that is actually described at a C-check is not treated as scheduled.
- **Caught:** 7 rows — OBS 7 S (only one component).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| OBS | 4060T64P04 | 908260S | 2025-11-16 | 2,543 | "Due functional check"; category SCHD | S | **R50 → F** (provisional) |
| OBS | 4060T64P04 | 908264S | 2025-10-28 | 2,340 | Blank reason on a C-check WO | S | **R50 → F** (provisional) |

- **Effect on F/S:** changes all 7 rows from F to S.

### Priority 13 — R03_NOT_IN_INVENTORY_EXCHANGED — S/N disappeared from inventory

- **What it does:** On the **last** removal of an S/N that no longer appears anywhere in ERP inventory → F, **PROVISIONAL**. Placeholder S/Ns (e.g. 620QXLH, 902699LH, 902606EX2) are skipped because they were never in inventory.
- **Why it exists:** An S/N that vanished was most likely sent out and exchanged. Decided 2026-12-02; placeholder exemption added 2026-12-03.
- **Caught:** 23 rows — ATS 1, Exciter 2, FMU 1, Fuel Pump 1, OBS 3, OBV 1, OTLI 1, SCV 1, Seal PRV 4, T2 8 (all F, provisional).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| ATS | 3505953-6 | GRT29511 | 2024-06-28 | 16,627 | No reason, no shop record; S/N not in inventory | F (prov.) | R50 → F (prov.) |
| FMU | 8061-926 | WYGL2904 | 2025-09-09 | 16,424 | Category SCHD, came off with engine; not in inventory | F (prov.) | **R30 → S** |

- **Effect on F/S:** changes 2 rows from S to F (vs R30).

### Priority 14 — R15_UNABLE_TO_DUPLICATE — Shop could not reproduce the fault

- **What it does:** → S (treated like NFF) when the code is blank/unmapped, the shop finding has no-fault-found words, and no repair or overhaul followed.
- **Why it exists:**
  - NFF is not a wear-out failure. Counting it as F would pull beta toward 1 and lower eta, giving an over-conservative soft time.
  - The "seen" column (`event_seen`) counts these as F, for a second "fault seen in service" rate.
  - FADEC ECM annealing without a TSR reset is not a repair.
  - Decided 2026-12-01/02.
- **Caught:** 9 rows — FADEC 7, OBS 1, Seal PRV 1 (all S). 3 in the fit.

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| FADEC | 4120T00P60 | LMDAG909 | 2026-06-02 | 22,074 | "ENG 1 INTERMITTENT INDICATIONS"; shop: "Unable to duplicate the reported field fault" | S | none |
| FADEC | 4120T00P60 | LMDBG034 | 2026-08-15 | 19,094 | "#2 engine gauges flickered … AT FAIL caution"; shop: unable to duplicate | S | none |

### Priority 15 — R20_REINSTALLED_NO_SHOP — Put back on with no shop work

- **What it does:** → S when there is no teardown and the unit's next TRAX event is a reinstall with TSO/TSR simply carried forward.
- **Why it exists:** Troubleshooting swaps, robbery/SOS moves and access removals are not failures. The life simply continues, so these rows are **left out of the fit**; the same life is counted at its real end. Decided 2026-12-01.
- **Caught:** 277 rows / 256 units — ATS 58, Exciter 21, FADEC 14, FMU 55, Fuel Pump 37, OBS 1, OBV 5, OTLI 8, SCV 41, Seal PRV 32, T2 5 (all S). 0 in the fit.

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| Fuel Pump | 829500-7 | ATC57621 | 2023-09-27 | 12,976 | Category UNSC; reinstalled later with TSO carried forward | S | R45 → S |
| Fuel Pump | 829500-9 | ATC57483 | 2024-08-28 | 1,725 | Category SCHD; reinstalled | S | R30 → S |

- **Effect on F/S:** none. Wherever another rule matches it also says S; 19 rows would otherwise be unclassified. Its main job is to label the rows that leave the fit.

### Priority 16 — R30_SCHEDULED_REASON — Scheduled removal with its engine

- **What it does:** → S when there is no teardown, the category is SCHD / INST / LIFE / SRVCABLE, **and** (switch ON) the part came off with its engine.
- **Why it exists:** It is the original "scheduled = suspension" rule. On 2026-12-03 the switch `NON_ENGINE_SCHEDULED_IS_UNSCHEDULED` was turned on, because for these parts only engine changes are truly scheduled. A "scheduled" part-only removal now falls through to R40/R45/R50.
- **Caught:** 319 rows / 318 units — ATS 8, Exciter 107, FMU 8, Fuel Pump 25, Leads 16, OBS 10, OBV 57, OTLI 36, SCV 22, Seal PRV 30 (all S). 299 in the fit.

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| SCV | 4120T05P04 | 627LHENG | 2022-12-13 | 14,446 | Category INST, with engine (placeholder S/N) | S | R31 → S |
| ATS | 4120T06P10 | GRT26021 | 2022-02-17 | 13,332 | Category INST, with engine; then **overhauled** | S | **R40 → F** |

- **Effect on F/S:** 105 rows would be F (via R40) if R30 ran later. They are engine-change removals overhauled during the engine shop visit. Keeping them S is deliberate ("overhauls of units that came off with the engine stay S").

### Priority 17 — R40_SHOP_WORK_AFTER_UNSCHED — Unscheduled removal, then shop repair/overhaul

- **What it does:** Anything still unclassified that was followed by a repair or overhaul → F.
- **Why it exists:** The shop reset TSR or TSO after a non-scheduled removal, so something was fixed. Decided 2026-12-01.
- **Caught:** 15 rows / 14 units — ATS 5, Exciter 1, Fuel Pump 1, OBV 3, Seal PRV 5 (all F).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| ATS | 3505953-6 | GRT29506 | 2024-06-18 | 6,796 | "Oil dripping from eng #2 drain mast"; overhauled | F | none |
| OBV | 5080046-101 | PFBCCP36 | 2023-09-27 | 12,976 | Category UNSC; overhauled | F | **R45 → S** |

- **Effect on F/S:** changes 3 rows from S to F (vs R45).

### Priority 18 — R45_RETURNED_TO_SERVICE_NO_RO — Returned to service from stock without an RO

- **What it does:** → S when there is no teardown and inventory shows the unit was issued again with no repair order (e.g. RTS U/S → INSPTEST → ISSUED).
- **Why it exists:** Engineering signed it off as serviceable without shop work. Decided 2026-12-01.
- **Caught:** 3 rows — Exciter 1, Fuel Pump 2 (all S).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| Fuel Pump | 829500-9 | ATC57621 | 2025-07-05 | 15,916 | Category **FAILED**; issued from stock, no RO | S | **R50 → F** (prov.) |
| Exciter | 10-631045-3 | UNLN3680 | 2024-10-02 | 11 | Category INST; re-issued | S | **R50 → F** (prov.) |

- **Effect on F/S:** changes all 3 rows from F to S.
- ⚠ ATC57621 is categorised FAILED but ends up S. It is on the follow-up list with ATC57774 / ATC57587.

### Priority 19 — R31_REMOVED_WITH_ENGINE_NO_FAILURE — Came off with its engine, nothing else known

- **What it does:** → S when the part came off with its engine and there is no teardown, no RO, and nothing recorded since.
- **Why it exists:** The engine removal ended the observation, not a failure of the part. The category on these rows describes the engine. Decided 2026-12-03.
- **Caught:** 8 rows — Exciter 5, OTLI 3 (all S).

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| Exciter | 10-631045-3 | 902776EX2 | 2024-07-13 | 5,680 | "REMOVED ENGINE DUE TO HOT SECTION REPAIR"; category FAILED (the engine) | S | **R50 → F** (prov.) |
| Exciter | 10-631045-3 | 902863EX1 | 2025-02-04 | 16,119 | Removed with engine, blank reason | S | **R50 → F** (prov.) |

- **Effect on F/S:** changes all 8 rows from F to S.

### Priority 20 — R50_OPEN_UNSCHED — Unscheduled removal, shop result not back yet

- **What it does:** Last rule (catch-all). Not scheduled, no teardown, nothing recorded since removal → F, **PROVISIONAL**.
- **Why it exists:** The unit was sent out and the result is not back, so it is F until the shop says otherwise. These rows feed the shop-report verify queue. Decided 2026-12-01.
- **Caught:** 59 rows — ATS 1, Exciter 17, FMU 1, Fuel Pump 4, Leads 3, OBS 7, OBV 2, OTLI 16, SCV 2, Seal PRV 4, T2 2 (all F, provisional). 54 in the fit.

| Component | P/N | S/N | Removed | TSO h | Key text | Rule says | Runner-up says |
|---|---|---|---|---|---|---|---|
| ATS | 3505953-6 | 902701LH | 2021-09-14 | 11,817 | Category UNSC; nothing since | F (prov.) | none |
| Exciter | 10-631045-3 | 902606EX2 | 2023-12-11 | 16,754 | "Actual SN UNLN3680"; category TRBL-UNS | F (prov.) | none |

---

## Rules to watch

### Rules that catch 0 rows (candidates to delete)

None.

### Rules that catch only one component (possible over-fit)

| Rule | Component | Rows | Comment |
|---|---|---|---|
| R01_MANUAL_F_RO_IN_ERP | FMU | 1 | Hard-coded S/N. R07 now gives the same F, so it is a candidate to retire into the planned verified-results table. |
| R09_FAILED_TEST_VS_SHOP_CODE | OBS | 3 | Generic wording; only the bypass switch has functional-test removals today. Keep. |
| R13_HEAVY_CHECK_FUNCTIONAL_TEST | OBS | 7 | Built for the bypass switch C-check test. Re-validate if a new component has C-check removals. |

### Rules that never change F/S today (they only change the label or make a result final)

R04, R07 and R20 (wherever another rule matches, it gives the same F/S). They are still useful: they record **why**, and R04/R07 turn provisional results into final ones.

### Order conflicts that DO change F/S (winner vs runner-up)

| Winner | Runner-up | Rows | Effect of the order |
|---|---|---|---|
| R30 Scheduled with engine (S) | R40 Shop work (F) | 105 | Engine-change units overhauled at the shop visit stay S — deliberate. |
| R11 Overhaul after TIME/NFF (F) | R10 Code (S) | 27 | The TIME/NFF code is overridden by the overhaul. |
| R05 Repair (F) | R30 Scheduled (S) / R10 Code (S) | 9 / 7 | A repair beats the category or the code. |
| R31 With engine (S) | R50 Open (F) | 8 | An engine removal is not counted as a part failure. |
| R13 C-check test (S) | R50 Open (F) / R03 (F) | 6 / 1 | Functional-test removals are not counted as failures. |
| R08 TIME + failure finding (F) | R10 Code (S) | 3 | Includes the possible false positive GFUE0414 (see R08). |
| R09 Failed test (F) | R10 Code (S) | 3 | Conflicting records → provisional F. |
| R40 Shop work (F) | R45 Returned, no RO (S) | 3 | |
| R45 Returned, no RO (S) | R50 Open (F) | 3 | |
| R03 Not in inventory (F) | R30 Scheduled (S) | 2 | |
| R10 Code (S) | R03 Not in inventory (F) | 1 | |
| R02 ECMP (F) | R10 Code (S) | 1 | |

---

## Appendix — exact rule conditions (technical)

The columns come from the lives builder (see the column list above `EVENT_RULES` in `component_lives.py`). Pattern constants:

```text
_FAILURE_FINDING_RX          = fail|worn|ruptur|unable to calibrate|erod|stripped|damag|leak|crack|faulty|seiz|flats|missing|loss|stuck|stucked|out of spec|out of tol|did not operate
_FAILURE_REMOVAL_REASON_RX   = flow loss|loss of|leak|puddle|seiz|fail|inop|fluctuat|high oil consumption|vibrat|smoke
_NFF_FINDING_RX              = unable to duplicate|no fault found|could not verify|unable to verify|could not duplicate
_FAILED_TEST_RX              = fail[a-z]* (functional|function|func|ops|test)|did not (operate|pass)|test fail
_FUNC_TEST_DUE_RX            = (functional|function|func) (test|check) due|due (functional|function|func) (test|check)
_ENGINEERING_DIRECTED_RX     = precaution|seal prv r/r
_SHOP_SAID_NFF               = (confirm_code = 'NFF' OR lower(shop_finding) RLIKE _NFF_FINDING_RX)
CONFIRM_CODE_EVENT_MAP       = CONFIRMD→F, EXCHANGE→F, TIME→S, O/HAUL→S, NFF→S, MOD→S
NO_TEARDOWN_REASON_EVENT_MAP = SCHD→S, INST→S, LIFE→S, SRVCABLE→S
```

| Pri | Rule | Condition | Event | Status |
|---|---|---|---|---|
| 1 | R00 | `row_type = 'INSTALLED'` | S | FINAL |
| 2 | R01 | `row_type = 'REMOVAL' AND sn = 'WYGU7839' AND event_date = DATE'2026-07-12'` | F | FINAL |
| 3 | R02 | `row_type = 'REMOVAL' AND upper(removal_reason) LIKE '%ECMP%'` | F | FINAL |
| 4 | R04 | `row_type = 'REMOVAL' AND lower(removal_reason) RLIKE _ENGINEERING_DIRECTED_RX AND next_shop_action <> 'NO_TIME_RESET'` | F | FINAL |
| 5 | R05 | `row_type = 'REMOVAL' AND next_shop_action = 'REPAIR'` | F | FINAL |
| 6 | R07 | `row_type = 'REMOVAL' AND lower(removal_reason) RLIKE _FAILURE_REMOVAL_REASON_RX AND NOT _SHOP_SAID_NFF AND next_shop_action <> 'NO_TIME_RESET'` | F | FINAL |
| 7 | R08 | `teardown_matched AND confirm_code = 'TIME' AND lower(shop_finding) RLIKE _FAILURE_FINDING_RX` | F | FINAL |
| 8 | R09 | `teardown_matched AND ((confirm_code = 'TIME' AND lower(removal_reason) RLIKE _FAILED_TEST_RX) OR (confirm_code = 'NFF' AND lower(shop_finding) RLIKE _FAILED_TEST_RX))` | F | PROVISIONAL |
| 9 | R11 | `row_type = 'REMOVAL' AND teardown_matched AND NOT removed_with_engine AND next_shop_action = 'OVERHAUL' AND confirm_code IN ('TIME','NFF') AND NOT lower(shop_finding) RLIKE <no-fault-found words>` | F | FINAL |
| 10 | R10 | `teardown_matched AND confirm_event IS NOT NULL` | CONFIRM map | FINAL |
| 11 | R12 | `teardown_matched AND confirm_event IS NULL AND lower(shop_finding) RLIKE _FAILURE_FINDING_RX AND NOT _SHOP_SAID_NFF` | F | FINAL |
| 12 | R13 | `row_type = 'REMOVAL' AND NOT removed_with_engine AND (lower(removal_reason) RLIKE _FUNC_TEST_DUE_RX OR (wo_category RLIKE '^C[0-9]* CHECK' AND trim(removal_reason) = '')) AND NOT lower(removal_reason) RLIKE _FAILED_TEST_RX` | S | FINAL |
| 13 | R03 | `row_type = 'REMOVAL' AND sn_not_in_inventory AND is_last_removal AND NOT sn RLIKE _PLACEHOLDER_SN_RX` | F | PROVISIONAL |
| 14 | R15 | `teardown_matched AND confirm_event IS NULL AND lower(shop_finding) RLIKE _NFF_FINDING_RX AND next_shop_action NOT IN ('REPAIR','OVERHAUL')` | S | FINAL |
| 15 | R20 | `NOT teardown_matched AND next_shop_action = 'NO_TIME_RESET'` | S | FINAL |
| 16 | R30 | `NOT teardown_matched AND reason_event IS NOT NULL AND removed_with_engine` (the last part only while `NON_ENGINE_SCHEDULED_IS_UNSCHEDULED = True`) | REASON map | FINAL |
| 17 | R40 | `next_shop_action IN ('REPAIR','OVERHAUL')` | F | FINAL |
| 18 | R45 | `NOT teardown_matched AND post_removal_path = 'ISSUED_NO_RO'` | S | FINAL |
| 19 | R31 | `row_type = 'REMOVAL' AND removed_with_engine AND NOT teardown_matched AND NOT has_ro AND next_shop_action IS NULL` | S | FINAL |
| 20 | R50 | `NOT teardown_matched AND next_shop_action IS NULL` | F | PROVISIONAL |

Notes:
- In the code, every text column is wrapped in `coalesce(…, '')`. It is left out above for readability.
- A rule whose event comes from a map (R10, R30) fires only when the map returns a value. An unmapped code or category falls through to the next rule.
- `_PLACEHOLDER_SN_RX` matches TRAX initial-load S/Ns:
  - tail + side (620QXLH);
  - tail + side + ENG (627LHENG);
  - ESN + side (902699LH);
  - ESN + exciter slot (902606EX2);
  - ESN + S (902836S).
