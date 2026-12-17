# Data Decisions Affecting the Weibull Fit

**CF34-8E5 / E175 soft-life (Weibull) project — what the data means, what was decided, and what was left out of the fit**

| | |
|---|---|
| **Data as of** | 2026-12-07 (table `qx_ppmtx_gold_component_lives`, rebuilt after the SCV GRT41340 "N.F.F." change). B18 and the C2 provisional column refreshed 2026-12-15. B12, B18 results, B21, B23 and C2 age columns refreshed 2026-12-16 (engine TSN back-calculation). |
| **Decision source** | `DATA_DECISIONS`, `EXCLUDED_RECORDS`, `WEIBULL_PN_SCOPE` and switches in `n_archibald_ppmtx_dab/src/ppmtx_gold/component_lives.py`; Copilot chat sessions of 2026-11-30 → 2026-12-04 |
| **Decided by** | Nathan Archibald (QX reliability engineering), unless marked *assumed* (proposed by Copilot, not yet confirmed) |
| **Why these 12 parts** | Leadership's list of the propulsion parts with the most impact on the budget. Only 3 have a soft time today: **Fuel Pump 20,000 h, FMU 18,000 h, FADEC 18,000 h**. |
| **Companion document** | `01_FS_Rules_in_Priority_Order.md` (how each removal becomes F or S) |
| **Kept in sync** | Hand-written. Ask Copilot to "refresh the soft life project docs" after a change. |

**Contents**
- Part A — Definitions
- Part B — Decisions
- Part C — What was removed from the fit and why
- Part D — Items that need your input

---

## Part A — Definitions

### The unit and its history

| Term | Meaning | Example |
|---|---|---|
| **Component** | One part type tracked as its own timeline, keyed by component + S/N. Holds every interchangeable P/N of that part (vendor P/N, GE P/N, dash-number mods). | FUEL PUMP = 829500-7, 829500-9, 4120T04P07, 4120T04P09. |
| **Population** | The group fed to one Weibull fit. Usually the same as the component. The exception is the ignition leads: black and gray are two components (they share a placeholder S/N) but one population. | IGNITION LEADS = IGNITION LEAD BLACK + IGNITION LEAD GRAY. |
| **Removal** | One TRAX REMOVE transaction of a unit from an aircraft or engine. One row in the lives table (`row_type = REMOVAL`). | Fuel Pump ATC57501 removed 2024-03-19. |
| **Installed unit** | A unit on an aircraft today. One row per unit (`row_type = INSTALLED`), aged as of today. | Fuel Pump ATC55200, installed, TSO 20,277 h. |
| **Overhaul** | Shop work that resets **TSO** to 0. It starts a **new life**. | ATC57483: overhauled after its 2023-02-19 failure; its next removal (2024-08-28) is at TSO 1,725 h. |
| **Repair** | Shop work that resets **TSR** (time since repair) but **not** TSO. The unit is fixed and the same life continues. | SCV GRT42270 (2020-08-06): repaired, TSO kept counting. |
| **Life** | Overhaul to overhaul (or observation start to overhaul) for one S/N. Numbered `life_number` 1, 2, 3… Only the time up to the **first failure** in a life counts toward the soft time (see decision B2). | ATC57483 life 1 ends at its 2023 failure; life 2 starts after that overhaul. |
| **Placeholder S/N** | A made-up S/N from the TRAX initial load: tail + side (620QXLH), tail + side + ENG (627LHENG), ESN + side (902699LH), ESN + exciter slot (902606EX2) or ESN + S (ignition leads, 902836S). Never in inventory. | ATS 902699LH. |
| **Observation start (TRAX load)** | The `INT/INST` transaction when the unit was loaded into TRAX (~2017–2019). It is **not** a real install: we start watching there, and the age comes from the TRAX time counters. | Most units on the original fleet. |
| **INTERCHG** | A left/right position swap of two units on the same tail. Not a removal; the life continues. | 647QX 2020-08-06: GRT42268 ↔ GRT42270. |
| **SOS / robbery / troubleshooting swap** | A unit taken off and put back (same or another tail) with TSO carried forward and no shop work. Not a life end. | Fuel Pump ATC57621 on 2023-09-27. |

### Clocks (ages)

| Term | Meaning | Example |
|---|---|---|
| **TSO / CSO** | Time (hours) / cycles **since overhaul**. **The primary clock**: the age at which each life ends. | ATC57501 failed at TSO 13,981 h. |
| **TSN / CSN** | Time / cycles **since new**. Never resets. Used only for checks (TSO can never exceed TSN). | |
| **TSR / CSR** | Time / cycles **since repair**. Resets at a repair. Used to detect repairs and repeat failures. | OTLI ABP0159E: TSO 2,779 h but TSR 957 h, so it was repaired inside this life. |
| **Soft-time clock** | The unit the soft time is set in. Both hours and cycles are fitted. The soft time defaults to **cycles** for starting-system parts (ATS, SCV, Exciter, Ignition Leads) and **hours** for the rest (decision B20). | |

### Outcomes

| Term | Meaning | Example |
|---|---|---|
| **Failure (F)** | The removal ended the life because the unit was faulty, was condemned by engineering (ECMP / precautionary), or needed shop repair. | ATC57501: "Gears seized inside bearings". |
| **Suspension (S)** | The observation ended without a failure: still installed, removed with the engine, NFF, etc. The unit survived **at least** this long. | SCV 627LHENG removed with its engine at TSO 14,446 h. |
| **Provisional F** | F assumed until the shop report is read (`event_status = PROVISIONAL`), e.g. sent out and not back, or the records conflict. Queued for the shop-report check. | ATS 902701LH, unscheduled removal 2021, nothing since. |
| **event vs event_seen** | `event` is the main F/S used for the soft time. `event_seen` additionally counts NFF / "unable to duplicate" removals as F (the fault was **seen** in service), for a second, "removal rate" view. | FADEC LMDAG909: event S, event_seen F. |
| **Teardown confirm code** | The shop's verdict in TRAX: CONFIRMD, EXCHANGE, TIME, O/HAUL, NFF, MOD, or blank / UNKNOWN / OTHER. TIME proved unreliable. | |
| **ECMP** | Engine condition monitoring programme action: a removal directed by engineering because of poor performance. Counted as F. | SCV GRT26788. |

### Age certainty (`age_certainty`)

| Value | Meaning | In the fit? |
|---|---|---|
| **KNOWN** | The TRAX age is trusted. | Yes |
| **MIN_ONLY** | Placeholder unit whose TRAX clock started at the load date, so the true age is **at least** the TRAX age and at most the engine's TSN (`age_upper_hours`). 213 in the fit, 13 of them F. | Yes, F or S at the TRAX (minimum) age: conservative (B12). |
| **UNVERIFIED** | Placeholder unit with no engine time to compare against, so we cannot tell if the age is complete. **0 rows since 2026-12-16** (engine TSN back-calculation, B23). | Yes, but always fitted **with and without** (decision B21). |
| **UNKNOWN_100K** | Exchange unit entered at 100,000 h (TSO ≥ 99,999): a placeholder, not a real age. Example: SCV GRTS3854 at TSO 102,788 h. | **No** (switch `EXCLUDE_UNKNOWN_100K_FROM_WEIBULL = True`). |

### Statistics

| Term | Meaning | Example |
|---|---|---|
| **Right-censoring** | A suspension tells the fit "survived to at least age t". Ignoring suspensions would make parts look much less reliable than they are. | Every installed unit is right-censored at its current TSO. |
| **Weibull beta (β), shape** | β < 1: early-life failures (infant mortality). β ≈ 1: random failures (a soft time does **not** help). β > 1: wear-out (a soft time **can** help). | |
| **Weibull eta (η), scale** | The characteristic life: the age by which 63.2 % of units are expected to have failed. | |
| **B10 life** | The age by which 10 % of units are expected to have failed. A common starting point for a soft time. | |
| **Soft time** | A recommended (not mandatory) removal age, used to decide whether a unit that is off-wing anyway should be overhauled before reinstall. It assumes the unit is in its **original life with no failures so far**. | Fuel Pump existing soft time: 20,000 h (FMU and FADEC: 18,000 h). |
| **weibull_include** | Column in the lives table: `true` = this row feeds the fit. `weibull_exclude_reason` says why a row is out. | |
| **Engine filter (NHA)** | Only removals whose next-higher assembly is a CF34-8E5 engine are used. Airframe-mounted parts (FADEC, T2) have no engine filter. | |

---

## Part B — Decisions

Status key: **Decided** = confirmed by you. **Applied** = decided and live in the table. **Assumed** = proposed by Copilot, never explicitly confirmed. **To-do** = decided, work not done yet. ⚠ = reasoning not found in the code or chat; please supply it (Part D).

### B1 — The life clock is TSO/CSO (time since overhaul)

| | |
|---|---|
| **Question** | Which age should the fit use: since new, since overhaul, or since repair? |
| **Options** | TSN/CSN · **TSO/CSO** · TSR/CSR |
| **Chosen** | TSO/CSO. An overhaul starts a new life; a repair does not. |
| **Why** | A soft time is a "time since overhaul" decision: should this unit be overhauled now? Overhaul restores it to "as new" condition; a repair fixes one fault only. |
| **Decided** | 2026-11-30 · **Applied** |
| **Effect** | No rows removed. Defines how every age in the table is measured. |

### B2 — One row per life: only the first failure counts

| | |
|---|---|
| **Question** | When a life has several failures (fail → repair → reinstall → fail again, with no overhaul), which rows feed the fit? |
| **Options** | (A) every removal · **(B) the first F per life** · (C) the last row per life · (D) redefine "life" as install-to-removal |
| **Chosen** | **(B).** Each life feeds exactly one row: its **first F**, or, if it never failed, its last row (removal or still installed). Later rows → `AFTER_FIRST_F_IN_LIFE`; earlier non-failure rows of a life that later fails → `BEFORE_FIRST_F_IN_LIFE`. |
| **Why** | The soft time is for units in their original life with no prior failures, which is the case for most units considered for removal. After the first failure, the remaining life measures repair quality, not wear-out. A quick repeat failure is most likely a shop issue. Counting repeats would add many short lives and drag the soft time down. Repeat failures stay in the table for a separate TSR "repair quality" view. |
| **Decided** | Option chosen 2026-12-03; applied 2026-12-04 (commit `c4e0411`) · **Applied** |
| **Effect** | **159 rows** left out — FADEC 29, OBV 35, SCV 32, OTLI 21, Fuel Pump 15, Seal PRV 8, ATS 7, FMU 7, OBS 2, T2 2, Exciter 1, Leads 0. Of those, **42 are repeat failures** (OTLI 13, OBV 12, SCV 10, FADEC 3, Fuel Pump 3, Seal PRV 1); the rest are S rows after a first F. Failures: 405 in the table → 359 in the fit (the other 4 are 100K-age failures, B13). |

### B3 — Units repaired before TRAX history began (`PRIOR_REPAIR_IN_LIFE`)

| | |
|---|---|
| **Question** | Some units arrive in TRAX already repaired (TSR < TSO on the very first record), so their "original life" may already include an unseen failure. Keep them? |
| **Options** | **Keep + flag** · exclude |
| **Chosen** | Keep them in the fit, flag them, and fit **with and without** them. |
| **Why** | We cannot see the earlier failure, so we don't know whether it would have ended the life. Excluding would also drop good data. |
| **Decided** | 2026-12-04 · **Applied** (flag); the with/without fit is **to-do** |
| **Effect** | 0 removed. 17 included rows flagged: Exciter UNLAE327, UNLEY075 · FMU WYGC2433 · Fuel Pump ATC55200 · OBV PFBCCN68 · OTLI ABP0136E, ABP0159E (F), ABP0177E, ABP0184E (F), ABP0201E (F), ABP0256E, EEDE0565 · SCV GRT26675 (F), GRT29245, GRT29390 (F) · T2 AUTD3869, AUTD5678. |

### B4 — Populations: which P/Ns are grouped

| | |
|---|---|
| **Question** | Should dash numbers, mods and vendor/GE alternates be fitted separately or together? |
| **Options** | Split by P/N · **one population per component, P/N kept as a column** |
| **Chosen** | One population per component:<br>• Fuel Pump -7 and -9 merged (52 pumps were modded -7 → -9 on the same S/N).<br>• OBV -101/-102/-103 (+ GE P04/P05/P06) are one population.<br>• GE and vendor alternates share one timeline.<br>• Ignition lead black + gray = one population (two components, because they share the placeholder S/N ESN+S).<br>• The two exciters per engine (EX1/EX2) are separate units. |
| **Why** | A mod on the same S/N does not start a new population. Splitting would leave too few failures per fit. |
| **Decided** | 2026-11-30 → 2026-12-03 (Fuel Pump merge and OBV grouping 2026-12-03) · **Applied** |
| **Effect** | 0 removed. |

### B5 — P/N scope (which P/Ns are in)

| | |
|---|---|
| **Question** | Which TRAX P/Ns belong to each of the 12 components? |
| **Chosen** | The list in `WEIBULL_PN_SCOPE` (31 P/Ns), confirmed by you per component. ATS P/N is 3505953-6 ("350593-6" was a typo). |
| **Left out on purpose** | • **Q400 look-alikes** (next-higher assembly 3121627-01): oil bypass switch 3122428-03 (956 removals) and FMU 819800-x (719 removals; confirmed out of scope 2026-12-04).<br>• **Alternates with no TRAX history** (0 records): R-7910-1-0000 (OTLI), R-7721-5-0003 (T2), 4060T64P03 (OBS), 4123T61P01 / 421645 / 4126T95P06 (Seal PRV), 4120T00P50 / 111E9320G51 (FADEC). |
| **Decided** | 2026-12-01 → 2026-12-03 · **Decided** |
| **Effect** | Those P/Ns never enter the table. The alternates remove 0 rows; the Q400 parts remove 1,675 removals that are not E175 data. |

### B6 — Engine filter (only CF34-8E5 removals)

| | |
|---|---|
| **Question** | Removals of in-scope P/Ns can be recorded against other assemblies or the airframe. Which count? |
| **Chosen** | Only removals whose next-higher assembly is a CF34-8E5 engine (`nha_pn LIKE 'CF34-8E5%'`). **No filter** for FADEC and T2: both are airframe components (T2 is a propulsion-team part but does not come off with the engine, and its next-higher assembly is not the engine). **OTLI and SCV** also keep real removals with a blank assembly (B7). |
| **Why** | Keeps the fit to the E175 engine position. |
| **Decided** | 2026-12-01; T2 reasoning confirmed 2026-12-04 · **Applied** |
| **Effect** | 0 removals dropped by the filter today. SCV's 57 blank-assembly removals are handled by B7 instead (56 record moves excluded, 1 real removal kept). |

### B7 — OTLI and SCV removals recorded on the airframe (blank assembly)

| | |
|---|---|
| **Question** | Some units sat on the airframe record instead of the engine: OTLI from Oct 2022 to Mar 2023, SCV from 2017 to 2019. Keep their removals? |
| **Chosen** | Keep real removals; drop the FOM "re-parenting" records (record moves onto the engine assembly): OTLI 65, SCV 56. |
| **Why** | The FOM rows are record moves, not removals. Real removals would otherwise be lost: OTLI 5 (GFUE0348, GFUE0414, GFUE0418, EEDE4153, EEDE4539) and SCV 1. The SCV one is **GRT28926** (629QX, 2018-08-02, troubleshooting, unscheduled), removed at 2,806 h and repaired. It is now that life's first failure, replacing the 2025-03-05 failure at 16,416 h. |
| **Decided** | OTLI 2026-12-03; SCV 2026-12-04 · **Applied** |
| **Effect** | OTLI: 65 removals dropped (`REPARENT_FOM_4121T65P02`). SCV: 56 dropped (`REPARENT_FOM_SCV`), 1 added. |

### B8 — Hand-excluded FADEC records

| | |
|---|---|
| **Question** | Some FADEC TRAX records are bookkeeping, not real events. |
| **Chosen** | • `DUP_PN_RECORD_111E9320G61`: each FADEC loaded in 2017 had a second record under the GE P/N 111E9320G61. These duplicates were removed in May 2020 as a records cleanup ("per email from N. Elbagouri"), so their INT/INST and FOM removals are dropped.<br>• `SWAP_LMDAG949_2023_05_06`: LMDAG949 moved to the opposite side of 622QX (TRAX transaction 414774). Its life continues; the installed age is hand-set (`INSTALLED_TIME_OVERRIDES`: 25,167 h / 17,446 cyc as of 2026-12-01, from ERP). |
| **Decided** | 2026-12-01 · **Applied** |
| **Effect** | FADEC: 5 removals dropped (4 duplicate FOM + 1 swap), plus 4 duplicate INT/INST records. |

### B9 — TRAX initial load (INT/INST) is the start of observation

| | |
|---|---|
| **Chosen** | INT/INST = "we start watching here", not a new install. The age comes from the TRAX counters. |
| **Decided** | 2026-11-30 · **Applied** |
| **Effect** | 0 removed. |

### B10 — INTERCHG (left/right swap) continues the life

| | |
|---|---|
| **Options** | Treat as removal + install (new observation) · ignore · **swap, life continues** |
| **Chosen** | The life continues through the swap; INTERCHG is read as an install of the unit in its new position. |
| **Why** | Paired transactions on the same tail; nothing was wrong with the unit. GRT42270 was removed on the same day as its swap (647QX, 2020-08-06); that removal is a real F via R05 (repaired), with TSO 4,327 h continuous. |
| **Decided** | 2026-12-03 · **Applied** |
| **Effect** | 0 removed. Affects SCV GRT29248, GRT40658, GRT42268, GRT42270 and FADEC LMDBG875. |

### B11 — Placeholder S/Ns are real units

| | |
|---|---|
| **Options** | Drop them · **treat as units** |
| **Chosen** | Treated as normal units, but excluded from R03 (they were never in inventory). |
| **Decided** | 2026-12-03 · **Applied** |
| **Effect** | 0 removed. |

### B12 — Placeholder ages that start at the TRAX load date (MIN_ONLY)

| | |
|---|---|
| **Question** | Ignition leads were only serialized in TRAX from about May 2025, and some placeholder units started counting at the load date. Their true age is unknown. |
| **Options** | **Keep the TRAX age + flag** · use the engine TSN · exclude these lives |
| **Chosen** | Keep the TRAX age as the minimum, with `age_certainty = MIN_ONLY` and `age_upper_hours` = the engine's TSN. Gap tolerance 100 h, compared on the unit's original engine only. Where there is no engine time to compare, `UNVERIFIED`. **Failures too (decision `MIN_ONLY_F_AT_TRAX_AGE`, 2026-12-16):** a MIN_ONLY F is fit as F at its TRAX age, which assumes the life started when TRAX began tracking that S/N. |
| **Why** | An understated age, for an F or an S, makes the soft time conservative (shorter), which is safe. The data gap can't be closed, and the only alternative would be to drop real failures from the fit. |
| **Decided** | 2026-12-03 (S) · 2026-12-16 (F) · **Applied** |
| **Effect** | 0 removed. In the fit: MIN_ONLY Leads 110, OTLI 53, OBS 46, Exciter 4 (213; 13 are F: OBS 9, Leads 2, Exciter 1, OTLI 1). |

### B13 — 100,000-hour exchange placeholders are excluded

| | |
|---|---|
| **Options** | Keep · **exclude** · replace with an estimate |
| **Chosen** | Exclude from the fit (switch `EXCLUDE_UNKNOWN_100K_FROM_WEIBULL = True`). The rows stay in the table, tagged `UNKNOWN_100K`. |
| **Why** | Exchange units with unknown times are entered at 100,000 h/cyc; that is not a real age. |
| **Decided** | 2026-12-03 · **Applied** |
| **Effect** | **38 rows** — Leads 12, OBS 9, SCV 7, OBV 3, ATS 2, T2 2, FMU 1, Fuel Pump 1, OTLI 1 (3 more 100K rows were already out for reason B14). |

### B14 — A removal followed by a plain reinstall is not a life end

| | |
|---|---|
| **Question** | A unit taken off and put back with TSO carried forward and no shop work (troubleshooting, robbery/SOS, access). Is that a suspension in the fit? |
| **Chosen** | No. It is S in the table but **left out of the fit**. The same life continues and is counted once at its real end. |
| **Why** | Counting it would add a fake "survived to t" point and double-count the life. |
| **Decided** | 2026-12-01 · **Applied** |
| **Effect** | **297 rows** — ATS 58, FMU 55, SCV 44, Fuel Pump 37, Seal PRV 34, Exciter 23, FADEC 23, OTLI 8, T2 8, OBV 5, OBS 2, Leads 0. |

### B15 — How to read shop results (summary; details in document 01)

| Decision | Chosen | Decided | Rules |
|---|---|---|---|
| Which shop field to trust | `confirm_code`, not `fault_confirm` (CONFIRM on nearly every row, even NFFs) | 2026-11-30 | R10 |
| NFF / unable to duplicate | **S** (not a wear-out failure); `event_seen` counts it as F for a second view | 2026-12-01/02 | R10, R15 |
| EXCHANGE code | **F** (the shop returned a different unit because a fault was found) | 2026-12-01 | R10 |
| Repair | **Always F**, whatever the code | 2026-12-02 | R05 |
| TIME code | Not trusted on its own: TIME + failure finding = F; part-only removal later overhauled = F; engine-change units overhauled at the shop visit stay S | 2026-12-02/03 | R08, R11 |
| Overhaul after the shop found no fault | **S**: the overhaul was shop policy, not a failure. Exciter UNLAE313 (742 h, 2026-12-04); SCV GRT41340 ("N.F.F.", 5,611 h, 2026-12-07 — "N.F.F." added to the no-fault-found words). | 2026-12-04/07 | R11 exception |
| "Customer reported failure not confirmed" | **Kept F** (OTLI GFUE0414, 2023-03-05 and 2023-06-08) | 2026-12-04 | R08, R12 |
| ECMP / precautionary / "SEAL PRV R/R" | **F** (poor performance, engineering-directed) | 2026-12-02 | R02, R04 |
| FADEC ECM annealing (no TSR reset) | **S** (not a repair) | 2026-12-02 | R15 |
| Damage | In operation = **F**; shop/transit damage = S (decided on SCV GRT61372) | 2026-12-03 | R07, R12 |
| S/N not in inventory | Last removal = **provisional F** (presumed exchanged) | 2026-12-02 | R03 |
| Scheduled removals | Only **engine changes** are truly scheduled (switch `NON_ENGINE_SCHEDULED_IS_UNSCHEDULED = True`) | 2026-12-03 | R30 |
| OBS functional test at C-check | **S** | 2026-12-03 | R13 |
| SOS moves | Not F (not counted even in `event_seen`) | 2026-12-02 | R20 |
| Teardown matching | Match by order number first, then S/N + date window. Reject an RO created after the unit's next removal. | 2026-12-03 | all |

Effect: these decide F vs S; they do not remove rows from the fit.

### B16 — Installed-unit ages come from `part_live_tso` (with the S/N + P/N fix)

| | |
|---|---|
| **Chosen** | Installed TSO hours come from `qx_ppmtx_gold_part_live_tso`. Cycles = inventory TSO cycles + cycles the tail has flown since. Fallback: last TRAX TSO + hours flown since install. `merge_part_live_tso()` was fixed to key on S/N + P/N (26,606 rows changed fleet-wide). |
| **Decided** | 2026-11-30 (source); fix 2026-12-02/03 · **Applied** |
| **Effect** | 0 removed. The cycles derivation for installed units still needs a spot-check (to-do). |

### B17 — `part_live_times` S/N-only key

| | |
|---|---|
| **Chosen** | Fix later as its own PR (GitHub issue drafted). Today these rows are flagged `LIVE_TIMES_PN_MISMATCH` (189 installed rows). |
| **Decided** | 2026-12-03 · **To-do** |
| **Effect** | None on the fit (installed ages come from `part_live_tso`). |

### B18 — Provisional failures are fit both ways (F and S); review only on disagreement

| | |
|---|---|
| **Question** | A removal whose shop result is unknown (provisional F): confirm every one by hand, drop it from the fit, or something else? |
| **Options** | (a) confirm all by hand; (b) drop from the fit; (c) fit as F *and* as S, and confirm by hand only where the two fits disagree. |
| **Chosen** | **(c), rule `PROVISIONAL_F_BRACKET`.** Every provisional F is fit twice:<br>• **Pessimistic** (`weibull_include`, `event`): provisional F = F. This stays the main fit.<br>• **Optimistic** (`weibull_include_optimistic`, `event_optimistic`): provisional F = S, and its life carries on to its next row or first confirmed F.<br>**Exception, rule `IN_SHOP_ASSUMED_F` (2026-12-16):** units still in the shop (TRAX in-repair flag) count as F in *both* fits. They stay F until a returned shop report proves otherwise, and they are not put on the to-confirm list. They were left out of the fit 2026-12-10 → 12-15, and bracketed 12-15 → 12-16. Each pair is also run with and without UNVERIFIED ages (B21). Script: `soft_life_project/weibull_bracket_fit.py`, output `weibull_bracket_results.csv`. |
| **Discrepancy test** (set before seeing results) | **DISCREPANCY** if any of these hold: point β on opposite sides of 1; wear-out significance differs (β 90% lower bound > 1 in one fit only); B10 differs by more than 20%. **TOO_FEW_F** if either fit has fewer than 5 F. Otherwise **AGREE**: no hand checks needed. |
| **Why** | (b) biases the soft time long: unscheduled removals are mostly real failures. (a) costs a lot: 38 of the 43 had no RO in TRAX, so a report may not exist. It also doesn't carry over to non-propulsion parts. (c) is rule-based and targets hand work only where it changes the answer. |
| **Decided** | 2026-12-15 · **Decided** (replaces the 2026-12-04 "F in the main fit, sensitivity fit without them") |
| **Effect** | 0 removed. **54 provisional F in the fit**: Exciter 17, OTLI 11, OBS 7, Fuel Pump 5, Leads 3, T2 3, ATS 2, OBV 2, SCV 2, Seal PRV 2. The fit grew 1,945 → 1,956 lives (in-shop units back in). |

**Bracket results 2026-12-16** (primary clock; no UNVERIFIED rows remain after B23):

| Population | Verdict | Why | Provisional F to confirm |
|---|---|---|---|
| ATS, FADEC, FMU, Fuel Pump, OBV, SCV, Seal PRV, T2 Sensor | AGREE | — | none |
| Exciter | DISCREPANCY | B10 12,577 vs 15,398 cyc (+22%) | 13 (2 in shop → F; 1 RO, no record → F; 1 verified F) |
| Oil Tank Level Ind. | DISCREPANCY | B10 3,539 vs 6,297 h (+78%) | 9 (2 in shop → F) |
| Oil Bypass Switch | DISCREPANCY | B10 4,703 vs 6,173 h (+31%) | 5 (2 verified S) |
| Ignition Leads | TOO_FEW_F | 4 F (1 if provisional = S) | — |

On 2026-12-15 the Exciter, OTLI and OBS fits agreed once UNVERIFIED rows were dropped. That only happened because dropping them removed real failures. With their ages now confirmed (B23), the disagreement is purely about the shop result. List: `soft_life_project/provisional_f_to_confirm.csv` (27 rows, none with an RO). Once `IN_SHOP_ASSUMED_F` and `RO_NO_REPORT_ASSUMED_F` were applied, plus 3 results found 2026-12-17 through the real S/N in the removal note (902606EX2 = UNLN3680 F; 902876S = APFP5279 S; 902849S = APFN0993 S; automatic since then, see B24), the optimistic fit has 314 F (was 298) and the pessimistic fit 350. The other 27 were searched by hand on 2026-12-17: no record exists for any placeholder S/N, nor for real S/Ns UNLT6153 and APFM3194. They count as F under B25, so no hand confirmations remain. T2 moved to AGREE; the Exciter and OTLI gaps narrowed (from +43% and +110%).

**Rule `RO_NO_REPORT_ASSUMED_F` (2026-12-16):** a removal with an RO but no shop record found is treated as an exchanged unit and counted as F (entered in `VERIFIED_RESULTS`). Applied to Exciter UNLAD290 (RO 674818) and T2 AUTD6235 (RO 509906), AUTD5920 (RO 518908) and AUTD6215 (RO 689198). Precedent: ABP0159E (2026-12-10).

### B19 — Shop-report verify queue

| | |
|---|---|
| **Chosen** | One persistent to-do list of removals whose shop report should be read (provisional F + `tdr_verify_reason` rows), across all dates, batched for Nelson's teardown-report tool. Only you enter verified F/S results. A top-priority rule will read them, so they survive daily rebuilds; R01 will move there. |
| **Decided** | 2026-12-03 · **To-do** |
| **Effect** | Will change F/S on verified rows; no rows removed. |

### B20 — Fit both hours and cycles

| | |
|---|---|
| **Chosen** | Fit both. The soft time defaults to **cycles** for ATS, SCV, Exciter and Ignition Leads (starting system: wear follows starts), and **hours** for the rest. Pick the clock with the better fit per component. |
| **Decided** | 2026-12-03 · **Decided** (fits to-do) |
| **Effect** | 0 removed. |

### B21 — Sensitivity fits that must always be run

| Variant | What changes | Why |
|---|---|---|
| UNVERIFIED in vs out | Drop `age_certainty = UNVERIFIED` (0 rows since 2026-12-16; was 48 before B23). Kept as a standing check for other parts. | Ages may be incomplete |
| PRIOR_REPAIR in vs out | Drop the 17 rows in B3 | Unseen earlier failure |
| Provisional F as F vs as S | B18 (rule `PROVISIONAL_F_BRACKET`, automated) | Shop result unknown |
| `event` vs `event_seen` | NFF counted as F | "Removal rate" view |
| Switch `NON_ENGINE_SCHEDULED_IS_UNSCHEDULED` on/off | Part-only "scheduled" removals | Trust in reason codes |
| 100K in vs out | B13 | Check its influence |

Decided 2026-12-03 (UNVERIFIED) / 2026-12-04 (PRIOR_REPAIR); others planned · **To-do**.

### B22 — Engineering tolerances

| Setting | Value | What it does, in plain words |
|---|---|---|
| `_RESET_TOL_HRS` | 1 h | Two times closer than 1 h count as "equal". Used to spot a reset (TSO/TSR set back to zero) and the PRIOR_REPAIR test (TSR < TSO − 1 h). |
| `_LIVE_TSO_TOL_HRS` | 50 h | Flags an installed unit whose live age and TRAX age differ by more than 50 h. |
| `_CYC_TOL` | 5 cycles | Allows TSO cycles to exceed TSN cycles by up to 5 before flagging (different cycle sources). |
| `_AGE_GAP_TOL_HRS` | 100 h | A placeholder S/N whose age is more than 100 h below its engine's TSN is marked MIN_ONLY (true age is at least this). |

Status: **Decided** 2026-12-07 (you confirmed the values). They only set flags and age_certainty; they do not change F/S directly.

### B23 — Engine TSN on the removal date is back-calculated

| | |
|---|---|
| **Question** | TRAX stores engine TSN only when the engine itself is installed or removed. An on-wing part removal has no engine TSN, so a placeholder S/N's age could not be checked (UNVERIFIED). |
| **Options** | Engine TSN only when the engine came off in the same transaction · **back-calculate** |
| **Chosen** | Back-calculate (decision `ENGINE_TSN_BACKCALC`): take the engine's next recorded TSN (its next TRAX REMOVE, or today's live TSN from `part_live_times` if it hasn't come off since), then subtract the tail's flight hours between the part removal and that point. Column `engine_tsn_source` = ENGINE_REMOVED_SAME_TXN / BACKCALC_TAIL_FLIGHTS / LIVE_TIMES. Reusable method: `skills/parent-assembly-time-backcalc/SKILL.md`. |
| **Why** | The engine stays on one tail between those two points, so tail hours = engine hours. Validated: 29 of 48 UNVERIFIED units matched their engine TSN within ~10 h (the part was original to the engine). |
| **Decided** | 2026-12-16 · **Applied** |
| **Effect** | 0 removed. UNVERIFIED 48 → 0: 29 KNOWN, 19 MIN_ONLY (13 F, 6 S). Every engine-mounted removal in the fit now has an engine TSN, except 5 removals with no engine recorded (OTLI 4, SCV 1). FADEC and T2 aren't mounted on the engine, so they don't need one. |

### B24 — Real S/N from the removal note is searched automatically

| | |
|---|---|
| **Question** | A placeholder S/N (e.g. 902606EX2) never has a repair order or shop report. TRAX sometimes gives the unit's real S/N in the removal note. Should that real S/N be searched? |
| **Chosen** | Yes, automatically (decision `REAL_SN_FROM_NOTE`). The code reads the real S/N from the note ("Actual S/N X", "Physical serial number on component is X", "with S/N# X"). If the removal has no shop report of its own, it uses the report on a repair order for the real S/N opened within 60 days of the removal (`_REAL_SN_RO_DAYS`). `teardown_match_method` = `REAL_SN_FROM_NOTE (<real S/N> RO <no>)`. |
| **Why** | Your hand search found 3 results this way. Run without the hand entries, the code reproduced all 3 (902606EX2 = UNLN3680 F, spark rate; 902876S = APFP5279 S; 902849S = APFN0993 S). |
| **Decided** | 2026-12-17 · **Applied** |
| **Effect** | 0 removed. 1 F confirmed, 2 provisional F → S. In the TRAX data, 5 notes give a real S/N; UNLT6153 and APFM3194 have no repair order. |

### B25 — Removals with no record count as F

| | |
|---|---|
| **Question** | What happens to a provisional F when the search finds nothing at all: no repair order, no shop report (by S/N, date window or real S/N), and not in the shop? |
| **Options** | hand search · keep fitting both ways · S · **F** |
| **Chosen** | **F** (decision `NO_RECORD_ASSUMED_F`). The soft time uses the main (pessimistic) fit. The optimistic fit (these removals as S) is reported only as a sensitivity check. Column `provisional_f_basis` records why each provisional F counts as F: `IN_SHOP_ASSUMED_F` / `RO_NO_REPORT_ASSUMED_F` / `NO_RECORD_ASSUMED_F`. |
| **Why** | You searched all 27 by hand on 2026-12-17 (Exciter 13, OBS 5, OTLI 9). Every placeholder S/N returned no record, or only unrelated parts sharing the same placeholder. The hand search found nothing the automatic search (B24) doesn't, so hand checks are no longer part of the process. F is the conservative choice and matches B18's in-shop and RO-with-no-report rules. |
| **Decided** | 2026-12-17 · **Decided** |
| **Effect** | 0 removed. No hand confirmations remain. Exciter, OBS and OTLI are still DISCREPANCY: their soft time is sensitive to the unconfirmed removals. The pessimistic fit is used, and the gap is reported (Exciter B10 +22%, OBS +31%, OTLI +78%). `provisional_f_to_confirm.csv` (27 rows) is now the record of what was searched. |

---

## Part C — What was removed from the fit and why

### C1 — Reconciliation per population

Read left to right: TRAX removals → the lives table → the fit. Each row adds up:
- **Lives removals** = TRAX removals − hand-excluded − engine filter
- **Table rows** = lives removals + installed
- **In fit** = table rows − reinstalled − 100K − after/before first F

| Population | TRAX removals (in-scope P/Ns) | − Hand-excluded records (B7, B8) | − Engine filter (B6) | = Lives removals | + Installed | = Table rows | − Reinstalled, not a life end (B14) | − 100K age (B13) | − After/before first F (B2) | = **In fit** | F / S in fit |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ATS | 97 | 0 | 0 | 97 | 100 | 197 | 58 | 2 | 7 | **130** | 31 / 99 |
| Exciter | 164 | 0 | 0 | 164 | 200 | 364 | 23 | 0 | 1 | **340** | 27 / 313 |
| FADEC | 64 | 5 | 0 | 59 | 100 | 159 | 23 | 0 | 29 | **107** | 27 / 80 |
| FMU | 74 | 0 | 0 | 74 | 100 | 174 | 55 | 1 | 7 | **111** | 11 / 100 |
| Fuel Pump | 107 | 0 | 0 | 107 | 100 | 207 | 37 | 1 | 15 | **154** | 39 / 115 |
| Ignition Leads | 22 | 0 | 0 | 22 | 200 | 222 | 0 | 12 | 0 | **210** | 4 / 206 |
| OBV | 106 | 0 | 0 | 106 | 100 | 206 | 5 | 3 | 35 | **163** | 31 / 132 |
| Oil Bypass Switch | 41 | 0 | 0 | 41 | 100 | 141 | 2 | 9 | 2 | **128** | 21 / 107 |
| Oil Tank Level Ind. | 151 | 65 | 0 | 86 | 100 | 186 | 8 | 1 | 21 | **156** | 26 / 130 |
| SCV | 173 | 56 | 0 | 117 | 100 | 217 | 44 | 7 | 32 | **134** | 38 / 96 |
| Seal PRV | 154 | 0 | 0 | 154 | 100 | 254 | 34 | 0 | 8 | **212** | 89 / 123 |
| T2 Sensor | 23 | 0 | 0 | 23 | 100 | 123 | 8 | 2 | 2 | **111** | 15 / 96 |
| **Total** | **1,176** | **126** | **0** | **1,050** | **1,400** | **2,450** | **297** | **38** | **159** | **1,956** | **359 / 1,597** |

Notes:
- **"Installed"** = 100 per population (50 aircraft, 100 engines); Exciter and Leads have 2 per engine.
- **Exclusion order.** When a row has several reasons, it is counted under the first one, in column order. Example: 3 UNKNOWN_100K rows (ATS 2, SCV 1) are counted under "Reinstalled".
- **Not in the table at all** (P/N scope, B5): Q400 oil bypass switch 3122428-03 (956 removals) and Q400 FMU 819800-x (719 removals). Alternate P/Ns with zero TRAX records remove nothing.
- **Engine filter:** drops 0 removals today. SCV's blank-assembly removals are handled in B7 (56 record moves hand-excluded, GRT28926 kept).
- **Hand-excluded removals:**
  - FADEC 5: 4 × 111E9320G61 duplicate FOM + 1 × LMDAG949 swap. The 4 duplicate INT/INST records are also dropped, but they are not removals.
  - OTLI 65: FOM re-parenting.
  - SCV 56: FOM re-parenting (2017–2019).

### C2 — Kept in the fit but flagged (run with/without)

| Population | Provisional F (B18, as of 2026-12-15) | UNVERIFIED age (B21, 2026-12-16) | MIN_ONLY age (B12, 2026-12-16) | PRIOR_REPAIR (B3) |
|---|---|---|---|---|
| ATS | 2 | 0 | 0 | 0 |
| Exciter | 17 | 0 | 4 | 2 |
| FADEC | 0 | 0 | 0 | 0 |
| FMU | 0 | 0 | 0 | 1 |
| Fuel Pump | 5 | 0 | 0 | 1 |
| Ignition Leads | 3 | 0 | 110 | 0 |
| OBV | 2 | 0 | 0 | 1 |
| Oil Bypass Switch | 7 | 0 | 46 | 0 |
| Oil Tank Level Ind. | 11 | 0 | 53 | 7 |
| SCV | 2 | 0 | 0 | 3 |
| Seal PRV | 2 | 0 | 0 | 0 |
| T2 Sensor | 3 | 0 | 0 | 2 |
| **Total** | **54** | **0** (was 48) | **213** | **17** |

### C3 — Small-sample warning

Ignition Leads have only **4 failures** in the fit, and FMU only **11**. A Weibull fit with fewer than ~5–10 failures has very wide confidence bounds; treat any soft time from it as indicative only.

---

## Part D — Open items

### Answered 2026-12-04

| # | Item | Answer |
|---|---|---|
| D1 | Why these 12 components | Leadership's list of the propulsion parts with the most impact on the budget. Only 3 of them have a soft time today, which is why the project exists. |
| D3 | SCV GRT28926 (2018 removal dropped by the engine filter) | Include it → B7. |
| D4 | Provisional F = F in the main fit | Yes, with an "excluded" sensitivity fit. Revised 2026-12-15: fit as F and as S, review only on disagreement → B18. |
| D6 | Q400 FMU 819800-x | Not in scope → B5. |
| D7 | OTLI GFUE0414 "failure not confirmed" | Keep as F → B15. |
| D8 | Exciter UNLAE313 NFF but overhauled | S (shop policy) → B15. |
| D9 | FADEC and T2 engine filter | Both are airframe components → B6. |

### Answered 2026-12-07

| # | Item | Answer |
|---|---|---|
| D2 | Existing soft times | Fuel Pump 20,000 h, FMU 18,000 h, FADEC 18,000 h. Compare the new fits against these. |
| D5 | Engineering tolerances | Values confirmed → B22. |
| D10 | SCV GRT41340 "N.F.F." | S; "N.F.F." added to the no-fault-found words → B15. |

No open items right now.
