"""Component "lives" dataset for CF34-8E5 soft-time (Weibull) analysis.

Grain: one row per REMOVAL event + one row per currently INSTALLED unit, for the
P/Ns in WEIBULL_PN_SCOPE. Each row carries the age at the end of the observation
(TSO/CSO primary clock), an F/S event classification, overhaul-life bookkeeping
(life_number, repairs since overhaul) and data-quality flags.

This module is plain Python (no Spark dependency) so the SQL can be generated and
run either from the gold merge notebook (merge_component_lives) or ad hoc via the
SQL Statement Execution API. EDIT THE CONSTANTS BELOW to change scope or the F/S
mapping - nothing else needs to change.
"""

# ---------------------------------------------------------------------------
# Population scope. One entry per P/N. `component` is the Weibull population:
# all interchangeable P/Ns of a part (vendor + GE P/Ns, dash-number conversions)
# are listed under one component, and overhaul lives are chained per
# (component, S/N). `pn` is kept on every row for information only.
# `nha_pn_like` restricts rows to units on these engines; use None for airframe-
# mounted units (e.g. FADEC, T2 sensor) that have no NHA - every QX tail counts.
# ---------------------------------------------------------------------------
WEIBULL_PN_SCOPE = [
    {"component": "FUEL PUMP", "pn": "829500-7", "nha_pn_like": "CF34-8E5%"},
    {"component": "FUEL PUMP", "pn": "4120T04P07", "nha_pn_like": "CF34-8E5%"},
    {"component": "FUEL PUMP", "pn": "829500-9", "nha_pn_like": "CF34-8E5%"},
    {"component": "FUEL PUMP", "pn": "4120T04P09", "nha_pn_like": "CF34-8E5%"},
    # FADEC is airframe-mounted (no NHA engine) - every QX tail counts.
    {"component": "FADEC", "pn": "4120T00P60", "nha_pn_like": None},
    {"component": "FADEC", "pn": "111E9320G61", "nha_pn_like": None},
    {"component": "FADEC", "pn": "4120T00P63", "nha_pn_like": None},
    {"component": "FADEC", "pn": "4120T00P59", "nha_pn_like": None},
    {"component": "FMU", "pn": "8061-926", "nha_pn_like": "CF34-8E5%"},
    {"component": "FMU", "pn": "4120T01P02", "nha_pn_like": "CF34-8E5%"},
    {"component": "SEAL PRV", "pn": "421645-2", "nha_pn_like": "CF34-8E5%"},
    {"component": "SEAL PRV", "pn": "4123T61P03", "nha_pn_like": "CF34-8E5%"},
    # Starter Control Valve: GE P/N + Honeywell vendor P/N (same S/Ns move between them).
    # 2017-2019 some SCVs sat on the airframe record (blank NHA): the real removal (GRT28926 2018-08-02)
    # is kept, the FOM "reinstall onto NHA" record moves are in EXCLUDED_RECORDS.
    {"component": "SCV", "pn": "4120T05P04", "nha_pn_like": "CF34-8E5%", "keep_blank_nha_removals": True},
    {"component": "SCV", "pn": "3291339-4", "nha_pn_like": "CF34-8E5%", "keep_blank_nha_removals": True},
    # Air Turbine Starter: Honeywell P/N + GE P/N (user-confirmed 2026-12-03).
    {"component": "ATS", "pn": "3505953-6", "nha_pn_like": "CF34-8E5%"},
    {"component": "ATS", "pn": "4120T06P10", "nha_pn_like": "CF34-8E5%"},
    # Ignition Exciter: GE P/N + vendor P/N (user-confirmed 2026-12-03).
    {"component": "EXCITER", "pn": "9238M66P11", "nha_pn_like": "CF34-8E5%"},
    {"component": "EXCITER", "pn": "10-631045-3", "nha_pn_like": "CF34-8E5%"},
    # Ignition Leads: black + gray (and GE alternates) are ONE Weibull population, but the two leads
    # on an engine share a placeholder S/N (ESN+S), so each colour is its own component (timeline key).
    # `population` groups them for Weibull (user-confirmed 2026-12-03).
    {"component": "IGNITION LEAD BLACK", "population": "IGNITION LEADS", "pn": "9048120-9", "nha_pn_like": "CF34-8E5%"},
    {"component": "IGNITION LEAD BLACK", "population": "IGNITION LEADS", "pn": "4096T96P09", "nha_pn_like": "CF34-8E5%"},
    {"component": "IGNITION LEAD GRAY", "population": "IGNITION LEADS", "pn": "9048120-10", "nha_pn_like": "CF34-8E5%"},
    {"component": "IGNITION LEAD GRAY", "population": "IGNITION LEADS", "pn": "4096T96P10", "nha_pn_like": "CF34-8E5%"},
    # Oil Tank Level Indicator: alternate R-7910-1-0000 has no TRAX history (user-confirmed 2026-12-03).
    # Before Mar 2023 the indicator sat on the airframe record (blank NHA); real removals from that
    # period are kept (`keep_blank_nha_removals`), FOM re-parenting cleanups are in EXCLUDED_RECORDS.
    {"component": "OIL TANK LEVEL INDICATOR", "pn": "4121T65P02", "nha_pn_like": "CF34-8E5%",
     "keep_blank_nha_removals": True},
    # T2 sensor: airframe-mounted (no NHA) - no engine filter. Alternate R-7721-5-0003 has no TRAX history.
    {"component": "T2 SENSOR", "pn": "4119T30P07", "nha_pn_like": None},
    # Oil impending bypass switch = "SENSOR OIL FILTER BYPASS". Alternate 4060T64P03 has no TRAX history.
    # (3122428-03 "SWITCH, OIL FILTER IMPENDING BYPASS" is the Q400 part - not in scope.)
    {"component": "OIL BYPASS SWITCH", "pn": "4060T64P04", "nha_pn_like": "CF34-8E5%"},
    # Operability Bleed Valve: all dash numbers = one population (user-confirmed 2026-12-03). -101/-102
    # (GE P04/P05) are mostly the same S/Ns before the shop mod to -103 (GE P06); pn column keeps them filterable.
    {"component": "OBV", "pn": "5080046-101", "nha_pn_like": "CF34-8E5%"},
    {"component": "OBV", "pn": "4123T71P04", "nha_pn_like": "CF34-8E5%"},
    {"component": "OBV", "pn": "5080046-102", "nha_pn_like": "CF34-8E5%"},
    {"component": "OBV", "pn": "4123T71P05", "nha_pn_like": "CF34-8E5%"},
    {"component": "OBV", "pn": "5080046-103", "nha_pn_like": "CF34-8E5%"},
    {"component": "OBV", "pn": "4123T71P06", "nha_pn_like": "CF34-8E5%"},
]

# Teardown confirm_code -> event. Codes not listed (BENCHCK, OTHER, EXCHANGE,
# UNKNOWN, BER, WRNTY, blank, ...) -> event NULL + needs_review.
CONFIRM_CODE_EVENT_MAP = {
    "CONFIRMD": "F",
    "TIME": "S",
    "O/HAUL": "S",
    "NFF": "S",  # Confirmed 2026-12-01: NFF is not a wear-out failure; keep as suspension.
    # EXCHANGE = shop returned a different unit because a fault was found (confirmed 2026-12-01).
    "EXCHANGE": "F",
    "MOD": "S",
}

# Removals with NO matching TRAX teardown: reason_category -> event. Anything not
# listed (DAMAGE, FAILED, INOP, UNSC, TRBL-UNS, BAD, WORN, blank, ...) -> NULL +
# needs_review.
NO_TEARDOWN_REASON_EVENT_MAP = {
    "SCHD": "S",
    "INST": "S",
    "LIFE": "S",
    "SRVCABLE": "S",
}

# SWITCH (decided 2026-12-03, default ON): the only truly scheduled removals for these parts are
# engine changes. When True, a scheduled reason_category is trusted (R30 -> S) only if the part came
# off with its engine; otherwise the row is treated as unscheduled and falls through to R40/R45/R50.
# Set False to trust reason_category as entered.
NON_ENGINE_SCHEDULED_IS_UNSCHEDULED = True

# SWITCH (decided 2026-12-03, default ON): exchange units entered at 100,000 hrs (TSO >= 99,999,
# age_certainty = UNKNOWN_100K) have no real age. When True they stay in the table but
# weibull_include = false. Set False to feed them to the fit as-is.
EXCLUDE_UNKNOWN_100K_FROM_WEIBULL = True

# SETTING (decided 2026-12-10, revised 2026-12-15): a provisional removal whose unit TRAX still shows
# as out for repair (pn_inventory_detail.qty_in_repair > 0 = ERP orange wrench icon, latest removal
# only) has no shop result yet. It is left off the review list until TRAX receives the unit back.
# Since 2026-12-16 it is F in BOTH bracket fits until a returned shop report proves otherwise
# (IN_SHOP_ASSUMED_F) - it is excluded from _PROV_F_WHEN below.
_IN_REPAIR_WHEN = "row_type = 'REMOVAL' AND event_status = 'PROVISIONAL' AND in_repair_now"

# RULE (decided 2026-12-15): every unconfirmed (provisional) F is fit both ways.
#   weibull_include / event            = pessimistic: provisional F counts as F (main fit)
#   weibull_include_optimistic / event_optimistic = optimistic: provisional F counts as S and the
#     life carries on to its next row (or its first confirmed F)
# Further review is only needed where the two fits disagree (see soft_life_project/weibull_bracket_fit.py).
# Units still in the shop are not bracketed: F in both fits (IN_SHOP_ASSUMED_F, 2026-12-16).
_PROV_F_WHEN = ("row_type = 'REMOVAL' AND event = 'F' AND event_status = 'PROVISIONAL' "
                "AND NOT coalesce(in_repair_now, false)")

# ---------------------------------------------------------------------------
# F/S RULES - ordered, first match wins. Rows matching no rule get event NULL +
# needs_review. Each row records the rule id that classified it (event_rule).
#   when   : SQL predicate over the row's columns (see list below)
#   event  : 'F' / 'S', '@confirm' (CONFIRM_CODE_EVENT_MAP), '@reason'
#            (NO_TEARDOWN_REASON_EVENT_MAP); a NULL map result falls through.
#   status : 'FINAL' or 'PROVISIONAL' (re-check when the shop result arrives)
# Columns usable in `when`: row_type, teardown_matched, teardown_match_method,
#   confirm_code, confirm_event, reason_category, reason_event, has_ro,
#   removed_with_engine, next_shop_action (OVERHAUL | REPAIR | NO_TIME_RESET |
#   NO_INSTALL_RECORDED | NULL = nothing recorded since removal), ro_status,
#   ro_condition, ro_fault_found, removal_reason, shop_finding, work_done,
#   post_removal_path (inventory history between removal and next TRAX event:
#   SENT_TO_SHOP | ISSUED_NO_RO | SCRAPPED | NULL), post_removal_issue_condition,
#   sn_not_in_inventory, wo_category (qx_trax_wo.wo_category, e.g. C1 CHECK / ENGINE / ELINE).
# ---------------------------------------------------------------------------
# Shared text patterns (lower-case regex) used by several rules below.
_NFF_FINDING_RX = ("unable to duplicate|no fault found|could not verify|unable to verify|could not duplicate"
                   "|n[.]f[.]f")  # 'N.F.F.' added 2026-12-07 (SCV GRT41340)
_FAILURE_FINDING_RX = ("fail|worn|ruptur|unable to calibrate|erod|stripped|damag|leak|crack|faulty"
                       "|seiz|flats|missing|loss|stuck|stucked|out of spec|out of tol|did not operate")
_FAILURE_REMOVAL_REASON_RX = ("flow loss|loss of|leak|puddle|seiz|fail|inop|fluctuat"
                              "|high oil consumption|vibrat|smoke")
_ENGINEERING_DIRECTED_RX = "precaution|seal prv r/r"
# Wording for a functional test the unit did not pass (line or shop).
_FAILED_TEST_RX = "fail[a-z]* (functional|function|func|ops|test)|did not (operate|pass)|test fail"
# Scheduled functional-test removal (done at the C-check / heavy check).
_FUNC_TEST_DUE_RX = "(functional|function|func) (test|check) due|due (functional|function|func) (test|check)"
# TRAX initial-load placeholder S/Ns: tail + side (620QXLH, 627QXRHENG, 627LHENG), ESN + side (902699LH) or
# ESN + exciter slot (902606EX2), ESN + S (ignition leads, 902836S). Most carry the engine's time since
# new; where TRAX started counting at the load date instead, age_certainty = MIN_ONLY.
_PLACEHOLDER_SN_RX = ("^(([0-9][0-9][0-9](QX|MK)|9[0-9][0-9][0-9][0-9][0-9])(LH|RH|EX[12])|[0-9][0-9][0-9](LH|RH)ENG"
                      "|9[0-9][0-9][0-9][0-9][0-9]S$)")
# REAL_SN_FROM_NOTE (decided 2026-12-17): the removal note names the unit's real S/N ("Actual S/N X",
# "Physical serial number on component is X", "with S/N# X"). Group 7 = the real S/N. When the row has
# no teardown of its own, an RO on the real S/N opened within _REAL_SN_RO_DAYS of the removal supplies it.
_REAL_SN_RX = ("((actual|physical|real) +(s/?n|serial +number)|with +s/?n *#?)[^a-z0-9]*"
               "(on +(unit|component)[^a-z0-9]*)?(is +)?([a-z]*[0-9][a-z0-9]*)")
_REAL_SN_RO_DAYS = 60
# Shop said "nothing wrong" (NFF code or NFF wording): failure-wording rules must not override it.
_SHOP_SAID_NFF = (f"(coalesce(confirm_code, '') = 'NFF' OR lower(coalesce(shop_finding, '')) "
                  f"RLIKE '{_NFF_FINDING_RX}')")

# ---------------------------------------------------------------------------
# VERIFIED RESULTS - F/S decided by the engineer from the shop report / RO / RSB tag.
# Top priority (rules R01_VERIFIED_F / R01_VERIFIED_S): beats every other rule, clears the
# review flags, and survives the daily rebuild. One line per removal (S/N + removal date).
# ---------------------------------------------------------------------------
VERIFIED_RESULTS = [
    {"sn": "WYGU7839", "event_date": "2026-07-12", "event": "F", "verified": "2026-12-02",
     "source": "ERP repair RO", "note": "FMU: TRAX teardown blank/UNKNOWN; ERP shows a repair RO."},
    {"sn": "ABP0159E", "event_date": "2026-02-24", "event": "F", "verified": "2026-12-10",
     "source": "outgoing RO 677164", "note": "Oil tank level indicator: no teardown report found, only the "
                                             "outgoing RO - treated as F."},
    {"sn": "AUTD6735", "event_date": "2026-05-05", "event": "S", "verified": "2026-12-10",
     "source": "RSB1875481", "note": "T2 sensor: RSB tag = passed the SOS program, returned to stock."},
    {"sn": "AUTD6738", "event_date": "2026-10-21", "event": "S", "verified": "2026-12-10",
     "source": "RSB B#1821216", "note": "T2 sensor: RSB tag = passed the SOS program, returned to stock."},
    {"sn": "WYGW3476", "event_date": "2026-06-02", "event": "F", "verified": "2026-12-10",
     "source": "RO 683208 shop report", "note": "FMU: fault confirmed, repaired."},
    {"sn": "ABP0184E", "event_date": "2025-10-20", "event": "F", "verified": "2026-12-10",
     "source": "RO 669050 shop report", "note": "Oil tank level indicator: push-button switch faulty, repaired."},
    {"sn": "6140P", "event_date": "2026-07-11", "event": "F", "verified": "2026-12-10",
     "source": "RO 684684 shop report", "note": "Seal PRV: failed functional test, worn parts, overhauled."},
    {"sn": "WCP5430P", "event_date": "2026-08-23", "event": "F", "verified": "2026-12-10",
     "source": "RO 687151 shop report", "note": "Seal PRV: failed test, worn parts, overhauled. Customer-induced "
                                                "stripped inserts noted, but removed for high oil consumption."},
    {"sn": "PFBCER27", "event_date": "2026-09-02", "event": "F", "verified": "2026-12-10",
     "source": "RO 687800 shop report", "note": "OBV: failed LVDT calibration test, repaired."},
    {"sn": "UNLCB673", "event_date": "2026-10-01", "event": "S", "verified": "2026-12-10",
     "source": "RO 689564 shop report", "note": "Exciter: no fault found, test only."},
    {"sn": "APFT2068", "event_date": "2026-01-06", "event": "S", "verified": "2026-12-10",
     "source": "RO 672876 shop report", "note": "Oil bypass switch: could not duplicate, bench tested good."},
    {"sn": "APFR9048", "event_date": "2026-03-20", "event": "S", "verified": "2026-12-10",
     "source": "RO 678016 shop report", "note": "Oil bypass switch: removed for due functional check, tested good."},
    {"sn": "APFP5161", "event_date": "2026-10-06", "event": "S", "verified": "2026-12-10",
     "source": "RO 689729 shop report", "note": "Oil bypass switch: could not duplicate failed check, tested good."},
    # RO_NO_REPORT_ASSUMED_F (2026-12-16): RO exists but no shop record found -> exchanged unit, F.
    {"sn": "UNLAD290", "event_date": "2026-02-01", "event": "F", "verified": "2026-12-16",
     "source": "RO 674818, no shop record", "note": "Exciter: exchanged, no shop report found - treated as F."},
    {"sn": "AUTD6235", "event_date": "2019-03-14", "event": "F", "verified": "2026-12-16",
     "source": "RO 509906, no shop record", "note": "T2 sensor: exchanged, no shop report found - treated as F."},
    {"sn": "AUTD5920", "event_date": "2019-06-29", "event": "F", "verified": "2026-12-16",
     "source": "RO 518908, no shop record", "note": "T2 sensor: exchanged, no shop report found - treated as F."},
    {"sn": "AUTD6215", "event_date": "2026-09-28", "event": "F", "verified": "2026-12-16",
     "source": "RO 689198, no shop record", "note": "T2 sensor: exchanged, no shop report found - treated as F."},
    # 902606EX2 / 902876S / 902849S (real S/N in the removal note) are found automatically since
    # 2026-12-17 (REAL_SN_FROM_NOTE) - no manual entry needed.
]


def _verified_when(event):
    keys = [f"(sn = '{v['sn']}' AND event_date = DATE'{v['event_date']}')"
            for v in VERIFIED_RESULTS if v["event"] == event]
    return "row_type = 'REMOVAL' AND (" + (" OR ".join(keys) or "false") + ")"


# Each rule: id, when (SQL), event, status, basis (row text), decided (date), note (rationale).
EVENT_RULES = [
    {"id": "R00_INSTALLED", "when": "row_type = 'INSTALLED'",
     "event": "S", "status": "FINAL", "basis": "still installed",
     "decided": "2026-11-30", "note": "Weibull convention: a unit still flying is a suspension at its current age."},
    {"id": "R01_VERIFIED_F", "when": _verified_when("F"),
     "event": "F", "status": "FINAL", "basis": "verified by engineer (see VERIFIED_RESULTS)",
     "decided": "2026-12-10", "note": "Manual F from the shop report / RO. Edit VERIFIED_RESULTS to add rows."},
    {"id": "R01_VERIFIED_S", "when": _verified_when("S"),
     "event": "S", "status": "FINAL", "basis": "verified by engineer (see VERIFIED_RESULTS)",
     "decided": "2026-12-10", "note": "Manual S from the shop report / RSB tag. Edit VERIFIED_RESULTS to add rows."},
    {"id": "R02_ECMP_REMOVAL",
     "when": "row_type = 'REMOVAL' AND upper(coalesce(removal_reason, '')) LIKE '%ECMP%'",
     "event": "F", "status": "FINAL", "basis": "removed per ECMP (engineering-directed, poor performance)",
     "decided": "2026-12-02", "note": "ECMPs are issued because of poor performance - not a normal life end."},
    {"id": "R04_ENGINEERING_DIRECTED_REMOVAL",
     "when": f"row_type = 'REMOVAL' AND lower(coalesce(removal_reason, '')) RLIKE '{_ENGINEERING_DIRECTED_RX}' "
             "AND coalesce(next_shop_action, '') <> 'NO_TIME_RESET'",
     "event": "F", "status": "FINAL", "basis": "precautionary / campaign R/R removal (same intent as ECMP)",
     "decided": "2026-12-02",
     "note": "'Precautionary replacement' and 'SEAL PRV R/R' match ECMP campaign wording. Not applied if the "
             "unit was reinstalled with no shop work (SOS)."},
    {"id": "R05_REPAIR_FOLLOWED", "when": "row_type = 'REMOVAL' AND next_shop_action = 'REPAIR'",
     "event": "F", "status": "FINAL", "basis": "followed by shop repair (TSR reset, TSO carried forward)",
     "decided": "2026-12-02", "note": "A repair is always a failure, whatever the teardown code says (incl. TIME)."},
    {"id": "R07_FAILURE_IN_REMOVAL_REASON",
     "when": f"row_type = 'REMOVAL' AND lower(coalesce(removal_reason, '')) RLIKE '{_FAILURE_REMOVAL_REASON_RX}' "
             f"AND NOT {_SHOP_SAID_NFF} AND coalesce(next_shop_action, '') <> 'NO_TIME_RESET'",
     "event": "F", "status": "FINAL", "basis": "removal reason describes an operational fault",
     "decided": "2026-12-02",
     "note": "Mechanic's text (flow loss, leak, fuel puddle, seized...) beats a SCHD/INST tag or a TIME code. "
             "Not applied when the shop found no fault, or the unit was reinstalled with no shop work."},
    {"id": "R08_TIME_WITH_FAILURE_FINDING",
     "when": f"teardown_matched AND confirm_code = 'TIME' AND lower(coalesce(shop_finding, '')) "
             f"RLIKE '{_FAILURE_FINDING_RX}'",
     "event": "F", "status": "FINAL", "basis": "teardown code TIME but shop finding shows failure/wear/failed test",
     "decided": "2026-12-02",
     "note": "TIME is a shop code, not proof of a normal life (most parts have no hard limit)."},
    {"id": "R09_FAILED_TEST_VS_SHOP_CODE",
     "when": f"teardown_matched AND ((confirm_code = 'TIME' AND lower(coalesce(removal_reason, '')) "
             f"RLIKE '{_FAILED_TEST_RX}') OR (confirm_code = 'NFF' AND lower(coalesce(shop_finding, '')) "
             f"RLIKE '{_FAILED_TEST_RX}'))",
     "event": "F", "status": "PROVISIONAL",
     "basis": "unit failed a functional test but the shop coded it TIME/NFF - conflicting records",
     "decided": "2026-12-03",
     "note": "Special case: TIME + removal says the test failed, or NFF + the shop's own finding says it "
             "failed. F until the shop report is read (batch with the teardown tool). NFF + only the "
             "line's text saying 'failed' stays the normal NFF (S)."},
    {"id": "R11_OVERHAUL_AFTER_TIME_NFF",
     "when": "row_type = 'REMOVAL' AND teardown_matched AND NOT removed_with_engine "
             "AND next_shop_action = 'OVERHAUL' AND confirm_code IN ('TIME', 'NFF') "
             f"AND NOT lower(coalesce(shop_finding, '')) RLIKE '{_NFF_FINDING_RX}'",
     "event": "F", "status": "FINAL",
     "basis": "part-only removal overhauled by the shop although coded TIME/NFF",
     "decided": "2026-12-03",
     "note": "TIME codes proved unreliable (ECMP removals coded TIME) and most parts have no hard limit. "
             "An overhaul after a removal that was not an engine change = F. Overhauls of units that came "
             "off with the engine stay S (engine shop visit / soft time). Not applied when the shop "
             "finding says no fault found - that overhaul is shop policy (Exciter UNLAE313, 2026-12-04)."},
    {"id": "R10_TEARDOWN_CODE", "when": "teardown_matched AND confirm_event IS NOT NULL",
     "event": "@confirm", "status": "FINAL", "basis": "teardown confirm_code",
     "decided": "2026-12-01", "note": "Uses CONFIRM_CODE_EVENT_MAP (CONFIRMD/EXCHANGE=F; TIME/O-HAUL/NFF/MOD=S)."},
    {"id": "R12_UNMAPPED_CODE_FAILURE_FINDING",
     "when": f"teardown_matched AND confirm_event IS NULL AND lower(coalesce(shop_finding, '')) "
             f"RLIKE '{_FAILURE_FINDING_RX}' AND NOT {_SHOP_SAID_NFF}",
     "event": "F", "status": "FINAL",
     "basis": "teardown code blank/UNKNOWN/OTHER but shop finding shows failure/wear/damage",
     "decided": "2026-12-03",
     "note": "SCV shop repairs 'with time continued' (no TSR reset), so R05 misses them; the finding text decides."},
    {"id": "R13_HEAVY_CHECK_FUNCTIONAL_TEST",
     "when": "row_type = 'REMOVAL' AND NOT removed_with_engine AND "
             f"(lower(coalesce(removal_reason, '')) RLIKE '{_FUNC_TEST_DUE_RX}' OR "
             "(coalesce(wo_category, '') RLIKE '^C[0-9]* CHECK' AND trim(coalesce(removal_reason, '')) = '')) "
             f"AND NOT lower(coalesce(removal_reason, '')) RLIKE '{_FAILED_TEST_RX}'",
     "event": "S", "status": "FINAL",
     "basis": "scheduled removal at heavy (C) check / functional test due - no failure recorded",
     "decided": "2026-12-03",
     "note": "Oil bypass sensor is removed for a functional test at the C-check (user-confirmed). Applies to "
             "'functional test/check due' text, or a C-check WO (qx_trax_wo.wo_category) with a blank reason - "
             "a described defect found at a C-check (e.g. 'exciter box swelled') is NOT scheduled. Failure "
             "evidence (R05/R07/R08/R09/R10/R12) ranks higher."},
    {"id": "R03_EXCHANGED_FAULT_FOUND",
     "when": f"row_type = 'REMOVAL' AND sn_not_in_inventory AND is_last_removal AND NOT sn RLIKE '{_PLACEHOLDER_SN_RX}' "
             "AND upper(coalesce(ro_fault_found, '')) = 'YES'",
     "event": "F", "status": "FINAL",
     "basis": "S/N gone from ERP inventory (exchanged/scrapped) and the RO says fault found",
     "decided": "2026-12-10",
     "note": "User-approved 2026-12-10: exchanged units never come back, so no shop report will exist. "
             "RO fault_found = YES (with RO converted to an exchange, scrapped, or warranty) is enough for a "
             "final F. RO fault_found = NO stays R03 provisional."},
    {"id": "R03_NOT_IN_INVENTORY_EXCHANGED",
     "when": f"row_type = 'REMOVAL' AND sn_not_in_inventory AND is_last_removal AND NOT sn RLIKE '{_PLACEHOLDER_SN_RX}'",
     "event": "F", "status": "PROVISIONAL",
     "basis": "last removal of an S/N not in ERP inventory - presumed sent out and exchanged",
     "decided": "2026-12-02",
     "note": "S/N absent from ERP = likely sent for repair and exchanged. Earlier removals of the same S/N "
             "use the normal rules. Not applied to placeholder S/Ns (tail+side e.g. 620QXLH, ESN+side "
             "e.g. 902699LH, ESN+exciter slot e.g. 902606EX2) - never in inventory by definition (2026-12-03)."},
    {"id": "R15_UNABLE_TO_DUPLICATE",
     "when": f"teardown_matched AND confirm_event IS NULL AND lower(coalesce(shop_finding, '')) "
             f"RLIKE '{_NFF_FINDING_RX}' AND coalesce(next_shop_action, '') NOT IN ('REPAIR', 'OVERHAUL')",
     "event": "S", "status": "FINAL", "basis": "teardown: fault not reproduced / no fault found (treated as NFF)",
     "decided": "2026-12-01",
     "note": "Same as NFF. Loses to repair/overhaul (R05/R40). Annealing with no TSR reset stays S."},
    {"id": "R20_REINSTALLED_NO_SHOP", "when": "NOT teardown_matched AND next_shop_action = 'NO_TIME_RESET'",
     "event": "S", "status": "FINAL", "basis": "reinstalled with TSO/TSR carried forward - no shop work",
     "decided": "2026-12-01", "note": "No time reset and no RO = troubleshooting/SOS/access - not a failure."},
    {"id": "R30_SCHEDULED_REASON",
     "when": "NOT teardown_matched AND reason_event IS NOT NULL"
             + (" AND removed_with_engine" if NON_ENGINE_SCHEDULED_IS_UNSCHEDULED else ""),
     "event": "@reason", "status": "FINAL", "basis": "scheduled reason_category, no teardown",
     "decided": "2026-11-30",
     "note": "Uses NO_TEARDOWN_REASON_EVENT_MAP (SCHD/INST/LIFE/SRVCABLE=S). Switch "
             f"NON_ENGINE_SCHEDULED_IS_UNSCHEDULED={NON_ENGINE_SCHEDULED_IS_UNSCHEDULED} (2026-12-03): "
             "when on, only engine-change removals count as scheduled."},
    {"id": "R40_SHOP_WORK_AFTER_UNSCHED", "when": "next_shop_action IN ('REPAIR', 'OVERHAUL')",
     "event": "F", "status": "FINAL", "basis": "unscheduled removal followed by shop repair/overhaul",
     "decided": "2026-12-01", "note": "Shop reset TSR or TSO after a non-scheduled removal = something was fixed."},
    {"id": "R45_RETURNED_TO_SERVICE_NO_RO",
     "when": "NOT teardown_matched AND post_removal_path = 'ISSUED_NO_RO'",
     "event": "S", "status": "FINAL", "basis": "returned to service from stock without a repair order",
     "decided": "2026-12-01", "note": "Engineering signed it off serviceable (e.g. RTS U/S -> INSPTEST -> ISSUED)."},
    {"id": "R31_REMOVED_WITH_ENGINE_NO_FAILURE",
     "when": "row_type = 'REMOVAL' AND removed_with_engine AND NOT teardown_matched AND NOT has_ro "
             "AND next_shop_action IS NULL",
     "event": "S", "status": "FINAL", "basis": "came off with its engine - no RO, no part-specific failure",
     "decided": "2026-12-03",
     "note": "Engine removal ended the life, not the part. Failure text (R07), ECMP/precaution (R02/R04) and "
             "shop evidence (R05/R40) rank higher. reason_category on these rows describes the engine."},
    {"id": "R50_OPEN_UNSCHED", "when": "NOT teardown_matched AND next_shop_action IS NULL",
     "event": "F", "status": "PROVISIONAL", "basis": "unscheduled removal, shop result pending",
     "decided": "2026-12-01", "note": "Sent out and not back yet: F until the shop result says otherwise."},
]

# 2nd soft time ("seen" rate): removals the shop called NFF / not reproduced become F because the
# fault was seen in operation. Everything else keeps `event`. SOS moves (reinstalled, no shop
# paperwork) are deliberately NOT included. Decided 2026-12-02.
EVENT_SEEN_F_WHEN = ("row_type = 'REMOVAL' AND event = 'S' "
                     "AND (event_rule = 'R15_UNABLE_TO_DUPLICATE' OR confirm_code = 'NFF')")

# Removals whose shop report should be read directly (batch for the teardown OCR tool later).
# Informational only - they do not change `event`.
TDR_VERIFY_RULES = [
    {"id": "PROVISIONAL_EVENT", "when": "event_status = 'PROVISIONAL'",
     "note": "F assumed until the shop result is known."},
    {"id": "SCHED_WITHOUT_ENGINE_REMOVAL",
     "when": "row_type = 'REMOVAL' AND event = 'S' AND NOT removed_with_engine "
             "AND upper(trim(coalesce(reason_category, ''))) IN ('SCHD', 'INST', 'LIFE', 'SRVCABLE')",
     "note": "Only engine changes are truly scheduled for these parts."},
    {"id": "TIME_NO_FINDING_TEXT",
     "when": "row_type = 'REMOVAL' AND confirm_code = 'TIME' AND event = 'S' "
             "AND trim(coalesce(shop_finding, '')) = ''",
     "note": "TIME code with no findings text - cannot tell if it failed."},
    {"id": "NFF_EQUIVALENT", "when": "row_type = 'REMOVAL' AND event_seen <> event",
     "note": "S in event, F in event_seen - confirm the shop really found nothing."},
    {"id": "ECMP_IN_WORK_ORDER",
     "when": "row_type = 'REMOVAL' AND event = 'S' AND upper(coalesce(wo_description, '')) LIKE '%ECMP%'",
     "note": "Work order mentions an ECMP but the removal reason doesn't - WOs bundle tasks, so check "
             "whether the ECMP was for this part (would make it F via R02)."},
]

TARGET_TABLE = "qx_ppmtx_gold_component_lives"
RULES_TABLE = "qx_ppmtx_gold_component_lives_rules"

# ---------------------------------------------------------------------------
# Records dropped from the TRAX history before anything else is computed.
# `when` is a SQL predicate over alias `h` (qx_trax_ac_pn_transaction_history).
# ---------------------------------------------------------------------------
EXCLUDED_RECORDS = [
    # Each FADEC loaded in 2017 has two records for the same physical unit (GE P/N
    # 111E9320G61 and QX P/N 4120T00P60). In May 2020 the G61 duplicates were removed
    # as a records cleanup ("per email from N. Elbagouri") - not real removals.
    {"id": "DUP_PN_RECORD_111E9320G61",
     "when": "upper(trim(h.pn)) = '111E9320G61' AND (h.transaction_type = 'INT/INST' "
             "OR (h.transaction_type = 'REMOVE' AND upper(trim(h.reason_category)) = 'FOM'))",
     "decided": "2026-12-01",
     "note": "FADEC: GE P/N duplicate of 4120T00P60 records; FOM removals were a records cleanup."},
    # LMDAG949 was swapped to the opposite engine of 622QX on 2023-05-06; same life continues.
    {"id": "SWAP_LMDAG949_2023_05_06",
     "when": "upper(trim(h.sn)) = 'LMDAG949' AND h.transaction_type = 'REMOVE' AND h.transaction = '414774'",
     "decided": "2026-12-01", "note": "FADEC LMDAG949 swapped L/R on 622QX - not a life end."},
    # Oct 2022-Mar 2023: oil tank level indicators moved from the airframe record onto the
    # engine assembly ("Part should be installed on engine assy") - records re-parenting only.
    {"id": "REPARENT_FOM_4121T65P02",
     "when": "upper(trim(h.pn)) = '4121T65P02' AND h.transaction_type = 'REMOVE' "
             "AND coalesce(trim(h.nha_pn), '') = '' AND upper(trim(h.reason_category)) = 'FOM'",
     "decided": "2026-12-03",
     "note": "Oil Tank Level Indicator: 65 FOM removals moving records onto the engine assy - not real removals."},
    # 2017-2019: SCVs on the airframe record moved onto the engine ("Removed to reinstall onto NHA per IMR").
    {"id": "REPARENT_FOM_SCV",
     "when": "upper(trim(h.pn)) IN ('4120T05P04', '3291339-4') AND h.transaction_type = 'REMOVE' "
             "AND coalesce(trim(h.nha_pn), '') = '' AND upper(trim(h.reason_category)) = 'FOM'",
     "decided": "2026-12-04",
     "note": "SCV: 56 FOM removals moving records onto the engine assy - not real removals."},
]

# ---------------------------------------------------------------------------
# Manual times for installed units whose TRAX/ERP records are broken. The age is
# `hours` / `cycles` as of `as_of_date`, then grows automatically with the tail's
# flight hours/cycles from qx_trax_ac_actual_flights - no manual upkeep needed.
# The unit's installed tail comes from pn_inventory_detail.
# ---------------------------------------------------------------------------
INSTALLED_TIME_OVERRIDES = [
    {"sn": "LMDAG949", "as_of_date": "2026-12-01", "hours": 25167, "cycles": 17446,
     "note": "ERP TSN/TSO/TSR; original life, swapped 2023-05-06"},
]

# Tolerances (hours) used for reset / consistency checks.
_RESET_TOL_HRS = 1
_LIVE_TSO_TOL_HRS = 50
_CYC_TOL = 5  # TSO-vs-TSN cycle slack (installed rows mix TRAX + airframe cycle sources)
# Placeholder unit whose TSN is this far below its engine's TSN = TRAX started counting at the load
# date, so the true age is unknown (age_certainty = MIN_ONLY, engine TSN = upper bound).
_AGE_GAP_TOL_HRS = 100

# ---------------------------------------------------------------------------
# DATA DECISIONS ("forks"): choices that shape the data but are not F/S rules. Review these in the
# total rule/decision review. status: DECIDED (user) | ASSUMED (needs confirmation) | OPEN |
# TODO (decided, work not done yet).
# Published to the rules table as group 9_DATA_DECISION.
# ---------------------------------------------------------------------------
DATA_DECISIONS = [
    {"id": "PRIMARY_CLOCK_TSO", "applies_to": "all", "decided": "2026-11-30", "status": "DECIDED",
     "options": "TSO/CSO | TSN/CSN | TSR/CSR", "choice": "TSO/CSO",
     "note": "Overhaul (TSO reset) starts a new life; a repair (TSR reset) does not."},
    {"id": "PN_POPULATIONS", "applies_to": "all", "decided": "2026-11-30", "status": "DECIDED",
     "options": "merge P/Ns | keep pn column", "choice": "one population per component; pn column kept for filtering",
     "note": "Fuel Pump -7 / -9 merged into one population (user 2026-12-03; was split on pn) - 52 pumps were "
             "modded -7 -> -9 on the same S/N. GE/vendor alternates of the same unit share one timeline. "
             "Ignition Leads black+gray = one population (population column)."},
    {"id": "PN_LIST_PER_COMPONENT", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "-", "choice": "WEIBULL_PN_SCOPE",
     "note": "P/Ns confirmed by user per component. ATS P/N 3505953-6 confirmed by user 2026-12-03 "
             "('350593-6' was a typo)."},
    {"id": "ENGINE_FILTER", "applies_to": "all", "decided": "2026-12-01", "status": "DECIDED",
     "options": "on | off per component", "choice": "on (nha_pn LIKE 'CF34-8E5%'); off for FADEC and T2",
     "note": "FADEC and T2 are airframe components (T2 does not come off with the engine; NHA is not the "
             "engine) - user-confirmed 2026-12-04."},
    {"id": "BLANK_NHA_REMOVALS_KEPT", "applies_to": "OIL TANK LEVEL INDICATOR, SCV", "decided": "2026-12-03",
     "status": "DECIDED", "options": "drop all blank-NHA removals | keep real ones, drop FOM cleanups",
     "choice": "keep real ones (scope key keep_blank_nha_removals); FOM cleanups in EXCLUDED_RECORDS",
     "note": "OTLI: Oct 2022-Mar 2023 the indicator was on the airframe record; 5 real removals "
             "(GFUE0348, GFUE0414, GFUE0418, EEDE4153, EEDE4539) would otherwise be lost. "
             "SCV (2026-12-04): GRT28926 2018-08-02 TRBL-UNS removal (repaired at ~2,806 h) kept; "
             "56 FOM record moves 2017-2019 excluded (REPARENT_FOM_SCV)."},
    {"id": "NFF_OVERHAUL_IS_SHOP_POLICY", "applies_to": "all", "decided": "2026-12-04", "status": "DECIDED",
     "options": "F (R11) | S", "choice": "S when the shop finding says no fault found",
     "note": "Exciter UNLAE313 2025-02-03 (742 h): 'No fault found' but overhauled -> S. SCV GRT41340 "
             "2020-12-24 (code NFF, finding 'N.F.F.', overhauled) -> S: 'N.F.F.' added to the NFF wording "
             "(2026-12-07)."},
    {"id": "ENGINEERING_TOLERANCES", "applies_to": "all", "decided": "2026-12-07", "status": "DECIDED",
     "options": "values", "choice": f"reset {_RESET_TOL_HRS} h, live TSO {_LIVE_TSO_TOL_HRS} h, "
                                    f"cycles {_CYC_TOL}, age gap {_AGE_GAP_TOL_HRS} h",
     "note": "User-confirmed. They only set flags and age_certainty; they do not change F/S directly."},
    {"id": "R12_NOT_CONFIRMED_WORDING", "applies_to": "OIL TANK LEVEL INDICATOR", "decided": "2026-12-04",
     "status": "DECIDED", "options": "F | S", "choice": "keep F",
     "note": "OTLI GFUE0414 2023-03-05 (R12) and 2023-06-08 (R08): 'customer reported failure not confirmed' "
             "- kept F by user decision."},
    {"id": "PROVISIONAL_F_IN_MAIN_FIT", "applies_to": "all", "decided": "2026-12-04", "status": "SUPERSEDED",
     "options": "provisional F = F | excluded", "choice": "F in the main fit; sensitivity fit without them",
     "note": "Superseded 2026-12-15 by PROVISIONAL_F_BRACKET (provisional F fit as both F and S)."},
    {"id": "PROVISIONAL_F_BRACKET", "applies_to": "all", "decided": "2026-12-15", "status": "DECIDED",
     "options": "confirm all by hand | drop from fit | fit as F and as S, review only on disagreement",
     "choice": "fit as F (weibull_include) and as S (weibull_include_optimistic); units still in the shop "
               "are F in both (IN_SHOP_ASSUMED_F)",
     "note": "Rule-based so it carries to non-propulsion parts. DISCREPANCY if: point beta on opposite sides "
             "of 1, or wear-out significance (beta 90% lower bound > 1) differs, or B10 differs > 20%. "
             "Thresholds set before seeing results. Since 2026-12-17 (NO_RECORD_ASSUMED_F) a DISCREPANCY "
             "means the soft time uses the pessimistic fit and the optimistic fit is reported as sensitivity; "
             "hand confirmation is optional."},
    {"id": "IN_SHOP_ASSUMED_F", "applies_to": "all", "decided": "2026-12-16", "status": "DECIDED",
     "options": "bracket (F and S) | exclude | F until the shop report proves otherwise",
     "choice": "F in both bracket fits while TRAX shows the unit out for repair (in_repair_now)",
     "note": "No shop result can exist yet, so nothing to confirm by hand. Once TRAX receives the unit back it "
             "becomes a normal provisional F (bracketed, on the review list) until its report is read."},
    {"id": "RO_NO_REPORT_ASSUMED_F", "applies_to": "all", "decided": "2026-12-16", "status": "DECIDED",
     "options": "keep bracketed | S | F",
     "choice": "removal with an RO but no shop record found = exchanged unit, F (entered in VERIFIED_RESULTS)",
     "note": "An RO means the unit was sent out for repair and replaced by an exchange; with no report to "
             "prove NFF it is treated as a failure. Precedent ABP0159E (2026-12-10). Since 2026-12-17 any "
             "remaining provisional F with an RO is labelled provisional_f_basis = RO_NO_REPORT_ASSUMED_F."},
    {"id": "REAL_SN_FROM_NOTE", "applies_to": "all", "decided": "2026-12-17", "status": "DECIDED",
     "options": "manual lookup | automatic",
     "choice": "read the real S/N from the removal note (_REAL_SN_RX); if the row has no teardown, use the "
               "teardown on an RO for the real S/N opened within 60 days of the removal",
     "note": "Placeholder S/Ns never get shop records; the real S/N does. Validated 2026-12-17: the automatic "
             "match reproduced all 3 hand-found results (902606EX2 F, 902876S S, 902849S S). "
             "teardown_match_method = REAL_SN_FROM_NOTE (<real S/N> RO <no>)."},
    {"id": "NO_RECORD_ASSUMED_F", "applies_to": "all", "decided": "2026-12-17", "status": "DECIDED",
     "options": "hand search | keep bracketed | S | F",
     "choice": "a provisional F with no RO, no teardown (by S/N, date window or real S/N) and not in the shop "
               "is F; the soft time uses the main (pessimistic) fit, the optimistic fit is reported as sensitivity",
     "note": "Hand search of all 27 such removals 2026-12-17 (Exciter 13, OBS 5, OTLI 9) found nothing beyond "
             "what the automatic search finds, so hand checks are no longer part of the process. Conservative. "
             "Column provisional_f_basis = NO_RECORD_ASSUMED_F."},
    {"id": "FAILURE_WORDING_EXTENDED", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "original list | + stuck / out of spec / out of tol / did not operate",
     "choice": "extended (_FAILURE_FINDING_RX, used by R08 and R12)",
     "note": "SCV GRT40996 TIME teardown 'Stucked in closed position. Switch resistant out of spec' was S."},
    {"id": "TIME_RESET_NOT_A_TRUMP", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "any TSR/TSO reset = F (trump) | REPAIR = F only | REPAIR + part-only TIME/NFF overhaul = F",
     "choice": "REPAIR = F (R05); overhaul after a part-only TIME/NFF removal = F (R11)",
     "note": "A TSR reset is already F in 100% of rows. Overhauls of units that came off with the engine "
             "(engine shop visit / soft time) stay S - 55 rows on 2026-12-03."},
    {"id": "SWITCH_NON_ENGINE_SCHEDULED_IS_UNSCHEDULED", "applies_to": "all", "decided": "2026-12-03",
     "status": "DECIDED", "options": "True | False", "choice": str(NON_ENGINE_SCHEDULED_IS_UNSCHEDULED),
     "note": "When on, SCHD/INST/LIFE/SRVCABLE removals without an engine change are treated as unscheduled."},
    {"id": "INT_INST_IS_OBSERVATION_START", "applies_to": "all", "decided": "2026-11-30", "status": "DECIDED",
     "options": "real install | start of observed history", "choice": "start of observed history",
     "note": "TRAX initial load (~2017-2019). Age comes from the TRAX time controls, not the load date."},
    {"id": "INTERCHG_AS_INSTALL", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "install | ignore", "choice": "treated as a START (install) event; life continues through the swap",
     "note": "INTERCHG = L/R position swap on the same tail (paired transactions). Not a removal, no new life. "
             "Seen: 647QX 2020-08-06 GRT42268<->GRT42270 (GRT42270 then REMOVED the same day = F via R05, "
             "TSO 4,327 continuous); 642QX 2023-05-11 GRT29248<->GRT40658; 622QX 2023-05-06 FADEC LMDBG875."},
    {"id": "PLACEHOLDER_SN_AS_UNIT", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "drop | treat as unit", "choice": "treat as a normal unit; excluded from R03",
     "note": "TRAX initial-load S/Ns (620QXLH, 627LHENG, 902699LH, 902606EX2, 902836S)."},
    {"id": "PLACEHOLDER_AGE_MIN_ONLY", "applies_to": "all (Ignition Leads today)", "decided": "2026-12-03",
     "status": "DECIDED", "options": "keep TRAX age + flag | use engine TSN | exclude placeholder lives",
     "choice": "keep TRAX age; age_certainty = MIN_ONLY, age_upper_hours = engine TSN",
     "note": "Leads were serialized in TRAX ~May 2025; placeholder ages start at the TRAX load date. "
             f"Gap tolerance {_AGE_GAP_TOL_HRS} hrs, compared on the unit's original engine only. "
             "Understated age = conservative soft time. UNVERIFIED = placeholder with no engine time to compare."},
    {"id": "ENGINE_TSN_BACKCALC", "applies_to": "all engine-mounted components", "decided": "2026-12-16",
     "status": "DECIDED", "options": "engine TSN only when engine removed in same txn | back-calculate",
     "choice": "back-calculate: engine's next recorded TSN (next engine REMOVE, else live TSN) minus tail flight "
               "hours between the part removal and that anchor (engine_tsn_source)",
     "note": "TRAX stores engine TSN only on engine install/remove transactions. Validated 2026-12-16: 29 of 48 "
             "UNVERIFIED rows matched their engine TSN within ~10 h (part original to engine). Reusable method: "
             "skills/parent-assembly-time-backcalc."},
    {"id": "MIN_ONLY_F_AT_TRAX_AGE", "applies_to": "all", "decided": "2026-12-16", "status": "DECIDED",
     "options": "fit at TRAX age | interval-censored (TRAX age .. engine TSN) | exclude",
     "choice": "fit MIN_ONLY rows (F and S) at the TRAX age",
     "note": "Assumes the part's life started when TRAX began tracking that S/N. Understates age = conservative "
             "(shorter soft time). The data gap cannot be closed, and excluding would drop real failures."},
    {"id": "TSO_100000_UNKNOWN_AGE", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "keep | exclude from Weibull | replace with estimate",
     "choice": f"exclude from Weibull (switch EXCLUDE_UNKNOWN_100K_FROM_WEIBULL={EXCLUDE_UNKNOWN_100K_FROM_WEIBULL})",
     "note": "Exchange units entered at 100,000 hrs carry TSO >= 99,999 - not a real age. "
             "Rows kept and tagged age_certainty = UNKNOWN_100K; see 8_WEIBULL_INCLUDE."},
    {"id": "IGNITION_LEAD_COLOUR_SPLIT", "applies_to": "IGNITION LEADS", "decided": "2026-12-03",
     "status": "DECIDED", "options": "one component | one per colour", "choice": "one component per colour",
     "note": "Black and gray leads share the placeholder S/N (ESN+S); one timeline per colour keeps them apart."},
    {"id": "EXCITER_SLOTS_SEPARATE_UNITS", "applies_to": "EXCITER", "decided": "2026-12-03", "status": "DECIDED",
     "options": "-", "choice": "2 exciters per engine = 2 units", "note": "200 installed rows is expected."},
    {"id": "TEARDOWN_MATCH", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "order_no | S/N + date window", "choice": "order_no first, S/N date window fallback",
     "note": "An RO created after the unit's next removal is rejected (TRAX writes later RO numbers onto "
             "old removals)."},
    {"id": "USE_CONFIRM_CODE", "applies_to": "all", "decided": "2026-11-30", "status": "DECIDED",
     "options": "fault_confirm | confirm_code", "choice": "confirm_code",
     "note": "fault_confirm is CONFIRM on nearly every row, including NFFs."},
    {"id": "INSTALLED_AGE_SOURCE", "applies_to": "INSTALLED rows", "decided": "2026-11-30", "status": "DECIDED",
     "options": "-", "choice": "qx_ppmtx_gold_part_live_tso; cycles = inventory TSO cycles + tail cycles flown",
     "note": "Fallback: last TRAX TSO + tail hours flown since install."},
    {"id": "TSN_100000_PLACEHOLDER", "applies_to": "all", "decided": "2026-12-02", "status": "DECIDED",
     "options": "flag | ignore", "choice": "not flagged as implausible",
     "note": "Exchange units with unknown times are entered at 100,000 hrs/cyc."},
    {"id": "ANNEALING_IS_NOT_REPAIR", "applies_to": "FADEC", "decided": "2026-12-02", "status": "DECIDED",
     "options": "F | S", "choice": "S", "note": "ECM annealing (SIB) with no TSR reset."},
    {"id": "OPERATIONAL_DAMAGE_IS_F", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "F | S", "choice": "damage in operation = F; shop/transit damage = S",
     "note": "Decided on SCV GRT61372. Applied via failure wording in R07/R12 - not its own rule."},
    {"id": "SN_NORMALIZATION", "applies_to": "all", "decided": "2026-11-30", "status": "DECIDED",
     "options": "-", "choice": "upper + trim; raw kept in pn_raw/sn_raw",
     "note": "Near-duplicate S/Ns are flagged (SN_KEY_COLLISION, SN_ALPHA_PREFIX_VARIANT), never merged."},
    {"id": "MULTI_FAILURE_LIFE_ROWS", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "every removal | first F per life | last row per life",
     "choice": "first F per life feeds the TSO fit; repeat F after a repair -> separate TSR repair-quality view",
     "note": "A quick re-failure after repair is likely a shop-quality issue, not wear-out; the soft time is "
             "for units in their original life. APPLIED 2026-12-04: one row per life in weibull_include "
             "(AFTER_FIRST_F_IN_LIFE / BEFORE_FIRST_F_IN_LIFE). Lives repaired before TRAX history are "
             "flagged PRIOR_REPAIR_IN_LIFE - kept in, fit with and without."},
    {"id": "FIT_CLOCK_HOURS_AND_CYCLES", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "hours | cycles | both", "choice": "fit both; soft time unit defaults to cycles for "
     "starting-system parts (ATS, SCV, EXCITER, IGNITION LEADS), hours for the rest",
     "note": "Pick the clock with the better fit/lower scatter per component; check INSTALLED cso_cycles derivation."},
    {"id": "UNVERIFIED_SENSITIVITY", "applies_to": "all", "decided": "2026-12-03", "status": "DECIDED",
     "options": "include | exclude | both", "choice": "always fit twice: with and without age_certainty = UNVERIFIED; "
     "MIN_ONLY stays in as right-censored at the minimum age",
     "note": "UNVERIFIED rows: 0 since ENGINE_TSN_BACKCALC (2026-12-16; was 48, mostly F). Kept as a standing "
             "check for other parts - report both fits when they differ."},
    {"id": "PART_LIVE_TIMES_SN_PN_FIX", "applies_to": "part_live_times (upstream)", "decided": "2026-12-03",
     "status": "TODO", "options": "keep S/N key | key on S/N + P/N (like part_live_tso)",
     "choice": "fix later as its own PR (see GitHub issue)",
     "note": "merge_part_live_times groups by S/N only; 18,486 S/Ns exist under >1 P/N. Needs PK (sn, pn), "
             "synced Lakebase table PK, and server.ts sn-only joins updated. Today: LIVE_TIMES_PN_MISMATCH flag."},
]


def _q(v):
    return "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"


def _values(rows):
    return ",\n    ".join("(" + ", ".join(_q(v) for v in r) + ")" for r in rows)


def _rules_sql(rules):
    """Render EVENT_RULES as CASE expressions for event, status, rule id and basis."""
    ev_expr = {"@confirm": "a.confirm_event", "@reason": "a.reason_event"}
    ev, st, rid, basis = [], [], [], []
    for r in rules:
        e = ev_expr.get(r["event"], _q(r["event"]))
        # a map lookup that returns NULL must fall through to the next rule
        cond = f"({r['when']})" + (f" AND {e} IS NOT NULL" if r["event"] in ev_expr else "")
        ev.append(f"WHEN {cond} THEN {e}")
        st.append(f"WHEN {cond} THEN {_q(r['status'])}")
        rid.append(f"WHEN {cond} THEN {_q(r['id'])}")
        basis.append(f"WHEN {cond} THEN {_q(r['basis'])}")
    j = "\n      ".join
    return {"rule_event": j(ev), "rule_status": j(st), "rule_id": j(rid), "rule_basis": j(basis)}


def build_select_sql(gold_ns, silver_ns, bronze_ns,
                     pn_scope=None, confirm_map=None, reason_map=None, rules=None):
    """Return the SELECT statement for the lives dataset.

    gold_ns / silver_ns / bronze_ns are `catalog.schema` strings.
    """
    pn_scope = pn_scope or WEIBULL_PN_SCOPE
    confirm_map = confirm_map or CONFIRM_CODE_EVENT_MAP
    reason_map = reason_map or NO_TEARDOWN_REASON_EVENT_MAP
    rules_sql = _rules_sql(rules or EVENT_RULES)

    scope_vals = _values(
        [(s["component"], s.get("population") or s["component"], s["pn"].strip().upper(),
          s.get("nha_pn_like", "CF34-8E5%")) for s in pn_scope])
    code_vals = _values([(k, v) for k, v in confirm_map.items()])
    reason_vals = _values([(k, v) for k, v in reason_map.items()])
    ovr_rows = [(o["sn"].strip().upper(), o["as_of_date"], o["hours"], o["cycles"])
                for o in INSTALLED_TIME_OVERRIDES] or [("", "1900-01-01", 0, 0)]
    ovr_vals = _values(ovr_rows)
    excluded_filter = "\n    ".join(f"AND NOT ({e['when']})" for e in EXCLUDED_RECORDS)
    blank_nha_comps = sorted({s["component"] for s in pn_scope if s.get("keep_blank_nha_removals")})
    blank_nha_ok = ("OR (coalesce(trim(t.nha_pn), '') = '' AND t.component IN ("
                    + ", ".join(_q(c) for c in blank_nha_comps) + "))") if blank_nha_comps else ""

    sql = """
WITH
-- ==== editable configuration (rendered from component_lives.py constants) ====
scope AS (
  SELECT component, population, pn, CAST(nha_pn_like AS STRING) AS nha_pn_like FROM VALUES
    {scope_vals}
  AS scope(component, population, pn, nha_pn_like)
),
confirm_code_map AS (
  SELECT * FROM VALUES
    {code_vals}
  AS m(confirm_code, event)
),
reason_map AS (
  SELECT * FROM VALUES
    {reason_vals}
  AS m(reason_category, event)
),
ovr AS (
  SELECT sn, CAST(as_of_date AS DATE) AS as_of_date, CAST(hours AS DOUBLE) AS hours,
         CAST(cycles AS DOUBLE) AS cycles
  FROM VALUES
    {ovr_vals}
  AS o(sn, as_of_date, hours, cycles)
),

-- ==== component transactions (filtered to scope P/Ns early) ====
h AS (
  SELECT s.component, s.nha_pn_like,
         h.pn AS pn_raw, upper(trim(h.pn)) AS pn,
         h.sn AS sn_raw, upper(trim(h.sn)) AS sn,
         h.transaction, h.transaction_item, h.transaction_type,
         CASE WHEN h.transaction_type = 'REMOVE' THEN 'END' ELSE 'START' END AS kind,
         h.transaction_date, h.ac, h.position, h.nha_pn, h.nha_sn,
         h.reason_category, h.schedule_category, h.removal_reason, h.defect,
         h.wo, h.order_type, h.order_no,
         h.hours_installed + coalesce(h.minutes_installed, 0) / 60 AS txn_tsi_hours,
         h.cycles_installed AS txn_csi_cycles,
         count(*) OVER (PARTITION BY upper(trim(h.pn)), upper(trim(h.sn)), h.transaction) AS dup_cnt
  FROM {bronze}.qx_trax_ac_pn_transaction_history h
  JOIN scope s ON upper(trim(h.pn)) = s.pn
  WHERE h.sn IS NOT NULL AND trim(h.sn) <> ''
    {excluded_filter}
),

-- ==== component times at each transaction (pivot of TSO/TSN/TSR/TSI controls) ====
ctl AS (
  SELECT upper(trim(c.pn)) AS pn, upper(trim(c.sn)) AS sn, c.transaction, c.transaction_item,
    max(CASE WHEN c.control = 'TSO' THEN c.actual_hours + coalesce(c.actual_minutes, 0) / 60 END) AS tso_hours,
    -- TRAX leaves cycles NULL when hours were just reset to 0 (post-overhaul/repair install)
    coalesce(max(CASE WHEN c.control = 'TSO' THEN c.actual_cycles END),
             max(CASE WHEN c.control = 'TSO' AND c.actual_hours = 0 AND coalesce(c.actual_minutes, 0) = 0 THEN 0 END)) AS cso_cycles,
    max(CASE WHEN c.control = 'TSO' THEN CAST(c.reset_date AS DATE) END)                       AS tso_reset_date,
    max(CASE WHEN c.control = 'TSN' THEN c.actual_hours + coalesce(c.actual_minutes, 0) / 60 END) AS tsn_hours,
    max(CASE WHEN c.control = 'TSN' THEN c.actual_cycles END)                                  AS csn_cycles,
    max(CASE WHEN c.control = 'TSR' THEN c.actual_hours + coalesce(c.actual_minutes, 0) / 60 END) AS tsr_hours,
    coalesce(max(CASE WHEN c.control = 'TSR' THEN c.actual_cycles END),
             max(CASE WHEN c.control = 'TSR' AND c.actual_hours = 0 AND coalesce(c.actual_minutes, 0) = 0 THEN 0 END)) AS csr_cycles,
    max(CASE WHEN c.control = 'TSR' THEN CAST(c.reset_date AS DATE) END)                       AS tsr_reset_date,
    max(CASE WHEN c.control = 'TSI' THEN c.actual_hours + coalesce(c.actual_minutes, 0) / 60 END) AS ctl_tsi_hours,
    max(CASE WHEN c.control = 'TSI' THEN c.actual_cycles END)                                  AS ctl_csi_cycles
  FROM {bronze}.qx_trax_ac_pn_transaction_control c
  WHERE upper(trim(c.pn)) IN (SELECT pn FROM scope)
  GROUP BY 1, 2, 3, 4
),

-- ==== ordered timeline per (component, S/N), spanning all P/Ns of the component ====
tl AS (
  SELECT h.*,
         ctl.tso_hours, ctl.cso_cycles, ctl.tso_reset_date,
         ctl.tsn_hours, ctl.csn_cycles,
         ctl.tsr_hours, ctl.csr_cycles, ctl.tsr_reset_date,
         coalesce(ctl.ctl_tsi_hours, h.txn_tsi_hours)   AS tsi_hours,
         coalesce(ctl.ctl_csi_cycles, h.txn_csi_cycles) AS csi_cycles,
         row_number() OVER (PARTITION BY h.component, h.sn
                            ORDER BY h.transaction_date, try_cast(h.transaction AS BIGINT), h.transaction_item) AS seq
  FROM h
  LEFT JOIN ctl
    ON ctl.pn = h.pn AND ctl.sn = h.sn
   AND ctl.transaction = h.transaction AND ctl.transaction_item = h.transaction_item
),
tl_prev AS (
  SELECT tl.*,
    last(tso_hours, true)      OVER w_prev AS prev_tso_hours,
    last(tso_reset_date, true) OVER w_prev AS prev_tso_reset_date,
    last(tsr_hours, true)      OVER w_prev AS prev_tsr_hours,
    last(tsr_reset_date, true) OVER w_prev AS prev_tsr_reset_date,
    last(tsn_hours, true)      OVER w_prev AS prev_tsn_hours,
    last(CASE WHEN tsn_hours IS NOT NULL THEN transaction_date END, true) OVER w_prev AS prev_tsn_date,
    lag(kind)             OVER w_ord AS prev_kind,
    lag(transaction_type) OVER w_ord AS prev_transaction_type,
    lag(transaction_date) OVER w_ord AS prev_date,
    lag(ac)               OVER w_ord AS prev_ac,
    lag(pn)               OVER w_ord AS prev_pn
  FROM tl
  WINDOW w_ord  AS (PARTITION BY component, sn ORDER BY seq),
         w_prev AS (PARTITION BY component, sn ORDER BY seq ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
),
tl_reset AS (
  SELECT tl_prev.*,
    coalesce(tso_hours < prev_tso_hours - {reset_tol}, false)
      -- TSO ~0 on a used unit with no prior TSO to compare (e.g. first event after INT/INST)
      OR coalesce(prev_tso_hours IS NULL AND tso_hours <= {reset_tol}
                  AND tsn_hours > {reset_tol}, false)                                       AS tso_drop,
    coalesce(tso_reset_date > prev_tso_reset_date, false)                                  AS tso_reset_date_advanced,
    coalesce(tsr_hours < prev_tsr_hours - {reset_tol}, false)
      OR coalesce(tsr_reset_date > prev_tsr_reset_date, false)                             AS tsr_reset
  FROM tl_prev
),
tl_life AS (
  SELECT tl_reset.*,
    -- Overhaul = TSO value dropped, or TRAX advanced the TSO reset date where no TSO
    -- value is available to compare.
    (tso_drop OR (tso_reset_date_advanced AND (tso_hours IS NULL OR prev_tso_hours IS NULL))) AS tso_reset_detected,
    tsr_reset AND NOT (tso_drop OR (tso_reset_date_advanced AND (tso_hours IS NULL OR prev_tso_hours IS NULL))) AS repair_detected
  FROM tl_reset
),
tl_life2 AS (
  SELECT tl_life.*,
    1 + sum(CASE WHEN tso_reset_detected THEN 1 ELSE 0 END)
          OVER (PARTITION BY component, sn ORDER BY seq ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS life_number
  FROM tl_life
),
tl_final AS (
  SELECT tl_life2.*,
    sum(CASE WHEN repair_detected THEN 1 ELSE 0 END)
      OVER (PARTITION BY component, sn, life_number ORDER BY seq
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS repair_count_since_overhaul,
    max(tso_reset_date) OVER (PARTITION BY component, sn, life_number)  AS life_tso_reset_date,
    size(collect_set(pn) OVER (PARTITION BY component, sn, life_number)) AS pns_in_life,
    -- what happened next (shop outcome of a removal)
    lead(transaction_type)   OVER (PARTITION BY component, sn ORDER BY seq) AS next_transaction_type,
    lead(transaction_date)   OVER (PARTITION BY component, sn ORDER BY seq) AS next_date,
    lead(pn)                 OVER (PARTITION BY component, sn ORDER BY seq) AS next_pn,
    lead(nha_sn)             OVER (PARTITION BY component, sn ORDER BY seq) AS next_esn,
    lead(tso_reset_detected) OVER (PARTITION BY component, sn ORDER BY seq) AS next_tso_reset,
    lead(repair_detected)    OVER (PARTITION BY component, sn ORDER BY seq) AS next_repair,
    min(CASE WHEN kind = 'END' THEN transaction_date END)
      OVER (PARTITION BY component, sn ORDER BY seq ROWS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING) AS next_end_date
  FROM tl_life2
),

-- ==== engine removed in the same transaction (part rode along on the engine) ====
eng_rm AS (
  SELECT e.transaction, upper(trim(e.pn)) AS eng_pn, upper(trim(e.sn)) AS eng_sn,
         max(CASE WHEN c.control = 'TSN' THEN c.actual_hours + coalesce(c.actual_minutes, 0) / 60 END) AS eng_tsn_hours
  FROM {bronze}.qx_trax_ac_pn_transaction_history e
  LEFT JOIN {bronze}.qx_trax_ac_pn_transaction_control c
    ON c.pn = e.pn AND c.sn = e.sn AND c.transaction = e.transaction AND c.transaction_item = e.transaction_item
   AND c.transaction IN (SELECT transaction FROM h WHERE kind = 'END')
  WHERE e.transaction_type = 'REMOVE'
    AND e.transaction IN (SELECT transaction FROM h WHERE kind = 'END')
  GROUP BY 1, 2, 3
),
 
-- ==== engine TSN on the part-removal date (ENGINE_TSN_BACKCALC) ====
-- TRAX records engine TSN only when the engine itself is removed. For an on-wing part removal:
-- engine's next recorded TSN (its next REMOVE, or today's live TSN if it has not come off since)
-- minus the tail's flight hours between the part removal and that anchor.
eng_rm_hist AS (
  SELECT upper(trim(e.pn)) AS eng_pn, upper(trim(e.sn)) AS eng_sn, CAST(e.transaction_date AS DATE) AS d,
         max(CASE WHEN c.control = 'TSN' THEN c.actual_hours + coalesce(c.actual_minutes, 0) / 60 END) AS tsn
  FROM {bronze}.qx_trax_ac_pn_transaction_history e
  LEFT JOIN {bronze}.qx_trax_ac_pn_transaction_control c
    ON c.pn = e.pn AND c.sn = e.sn AND c.transaction = e.transaction AND c.transaction_item = e.transaction_item
  WHERE e.transaction_type = 'REMOVE'
    AND upper(trim(e.sn)) IN (SELECT DISTINCT upper(trim(nha_sn)) FROM h WHERE kind = 'END')
  GROUP BY 1, 2, 3
),
eng_next AS (
  SELECT t.component, t.sn, t.transaction, t.transaction_item, t.ac,
         upper(trim(t.nha_pn)) AS eng_pn, upper(trim(t.nha_sn)) AS eng_sn,
         CAST(t.transaction_date AS DATE) AS ev_d,
         min(x.d) AS nx_d, min_by(x.tsn, x.d) AS nx_tsn
  FROM tl_final t
  LEFT JOIN eng_rm_hist x
    ON x.eng_sn = upper(trim(t.nha_sn)) AND x.eng_pn = upper(trim(t.nha_pn))
   AND x.d >= CAST(t.transaction_date AS DATE)
  WHERE t.kind = 'END' AND coalesce(trim(t.nha_sn), '') <> '' AND t.ac IS NOT NULL
  GROUP BY ALL
),
eng_bc AS (
  SELECT n.component, n.sn, n.transaction, n.transaction_item,
         CASE WHEN n.nx_d IS NOT NULL THEN n.nx_tsn ELSE max(plt.live_tsn) END
           - (max(f.total_ac_flight_hours)
              - max(CASE WHEN f.flight_date <= n.ev_d THEN f.total_ac_flight_hours END)) AS eng_tsn_hours
  FROM eng_next n
  LEFT JOIN {gold}.qx_ppmtx_gold_part_live_times plt
    ON n.nx_d IS NULL AND plt.sn = n.eng_sn AND upper(trim(plt.pn)) = n.eng_pn
  JOIN {bronze}.qx_trax_ac_actual_flights f
    ON f.ac = n.ac AND f.void <> 'Y'
   AND f.flight_date >= date_sub(n.ev_d, 365) AND f.flight_date <= coalesce(n.nx_d, current_date())
  GROUP BY n.component, n.sn, n.transaction, n.transaction_item, n.nx_d, n.nx_tsn, n.ev_d
),

-- ==== real S/N named in the removal note (REAL_SN_FROM_NOTE) ====
real_sn AS (
  SELECT component, sn, transaction, transaction_item, CAST(transaction_date AS DATE) AS rm_d, real_sn
  FROM (SELECT t.*, upper(regexp_extract(lower(coalesce(t.removal_reason, '')), '{real_sn_rx}', 7)) AS real_sn
        FROM tl_final t WHERE t.kind = 'END')
  WHERE length(real_sn) >= 5 AND real_sn <> sn
),

-- ==== TRAX teardown findings (F/S source) ====
td AS (
  SELECT t.order_type, t.order_number, upper(trim(t.sn)) AS sn,
         upper(trim(t.confirm_code)) AS confirm_code,
         t.shop_finding, t.work_done, t.customer_induced_damage, t.repair_code,
         count(*) OVER (PARTITION BY t.order_type, t.order_number, upper(trim(t.sn))) AS n_teardown,
         size(collect_set(coalesce(upper(trim(t.confirm_code)), ''))
              OVER (PARTITION BY t.order_type, t.order_number, upper(trim(t.sn)))) AS n_confirm_codes,
         row_number() OVER (PARTITION BY t.order_type, t.order_number, upper(trim(t.sn))
                            ORDER BY t.modified_date DESC, t.order_line DESC) AS rn,
         CAST(coalesce(t.created_date, t.modified_date) AS DATE) AS td_date
  FROM {silver}.qx_ppmtx_pn_tear_down_report t
  WHERE upper(trim(t.sn)) IN (SELECT sn FROM h WHERE kind = 'END' UNION SELECT real_sn FROM real_sn)
),
-- Fallback: removal's order_no doesn't match, but a teardown for the same S/N was
-- written after the removal and before the S/N's next transaction.
td_win AS (
  SELECT t.component, t.sn, t.transaction, t.transaction_item,
         d.order_type, d.order_number, d.confirm_code, d.shop_finding, d.work_done,
         d.customer_induced_damage, d.repair_code, d.n_teardown, d.n_confirm_codes
  FROM tl_final t
  JOIN td d ON d.rn = 1 AND d.sn = t.sn
           AND d.td_date > CAST(t.transaction_date AS DATE)
           AND d.td_date <= coalesce(CAST(t.next_date AS DATE), DATE'2999-12-31')
  WHERE t.kind = 'END'
  QUALIFY row_number() OVER (PARTITION BY t.component, t.sn, t.transaction, t.transaction_item
                             ORDER BY d.td_date) = 1
),

-- ==== repair order status (RO line for the removal) ====
ro AS (
  SELECT o.order_number, upper(trim(o.sn)) AS sn, o.status AS ro_status,
         o.condition AS ro_condition, o.fault_found AS ro_fault_found,
         CAST(o.last_date_received AS DATE) AS ro_received_date,
         CAST(o.created_date AS DATE) AS ro_created_date
  FROM {silver}.qx_ppmtx_order_detail o
  WHERE o.order_type = 'RO' AND upper(trim(o.sn)) IN (SELECT sn FROM h WHERE kind = 'END' UNION SELECT real_sn FROM real_sn)
  QUALIFY row_number() OVER (PARTITION BY o.order_number, upper(trim(o.sn))
                             ORDER BY o.modified_date DESC, o.order_line DESC) = 1
),
-- Fallback 2: teardown on the real S/N from the removal note, via an RO opened soon after the removal.
td_real AS (
  SELECT r.component, r.sn, r.transaction, r.transaction_item, r.real_sn,
         d.order_type, d.order_number, d.confirm_code, d.shop_finding, d.work_done,
         d.customer_induced_damage, d.repair_code, d.n_teardown, d.n_confirm_codes
  FROM real_sn r
  JOIN ro o ON o.sn = r.real_sn AND o.ro_created_date BETWEEN r.rm_d AND date_add(r.rm_d, {real_sn_days})
  JOIN td d ON d.rn = 1 AND d.sn = r.real_sn AND d.order_type = 'RO' AND d.order_number = o.order_number
  QUALIFY row_number() OVER (PARTITION BY r.component, r.sn, r.transaction, r.transaction_item
                             ORDER BY o.ro_created_date) = 1
),

-- ==== what stores did with the unit after removal (inventory history) ====
-- Between the removal and the S/N's next TRAX transaction, which came first:
-- a repair order (RO/CREATE), a non-U/S issue/install (engineering return to
-- service without a shop visit), or a scrap.
inv_ev AS (
  SELECT t.component, t.sn, t.transaction, t.transaction_item,
    min(CASE WHEN ih.transaction_type = 'RO/CREATE' THEN ih.created_date END) AS first_ro_ts,
    min(CASE WHEN ih.transaction_type IN ('ISSUED', 'N/L/A INSTALLED', 'A/C INSTALL')
              AND coalesce(upper(trim(ih.condition)), '') NOT IN ('U/S', 'REPAIR')
             THEN ih.created_date END) AS first_issue_ts,
    min_by(upper(trim(ih.condition)),
           CASE WHEN ih.transaction_type IN ('ISSUED', 'N/L/A INSTALLED', 'A/C INSTALL')
                 AND coalesce(upper(trim(ih.condition)), '') NOT IN ('U/S', 'REPAIR')
                THEN ih.created_date END) AS first_issue_condition,
    min(CASE WHEN ih.transaction_type = 'SCRAP' THEN ih.created_date END) AS first_scrap_ts
  FROM tl_final t
  JOIN scope s ON s.component = t.component
  JOIN {silver}.qx_ppmtx_pn_inventory_history ih
    ON upper(trim(ih.sn)) = t.sn
   AND upper(trim(ih.pn)) = s.pn
   AND CAST(ih.created_date AS DATE) >= CAST(t.transaction_date AS DATE)
   AND CAST(ih.created_date AS DATE) <= coalesce(CAST(t.next_date AS DATE), DATE'2999-12-31')
  WHERE t.kind = 'END'
    AND ih.transaction_type IN ('RO/CREATE', 'ISSUED', 'N/L/A INSTALLED', 'A/C INSTALL', 'SCRAP')
  GROUP BY ALL
),

-- ==== S/N formatting / identity checks per (component, S/N) ====
inv_all AS (
  SELECT s.component, upper(trim(i.pn)) AS pn, i.pn AS pn_raw, upper(trim(i.sn)) AS sn, i.sn AS sn_raw,
         i.installed_ac, i.installed_position, i.nha_pn, i.nha_sn, i.installed_date, i.condition,
         i.qty_in_repair, s.nha_pn_like
  FROM {silver}.qx_ppmtx_pn_inventory_detail i
  JOIN scope s ON upper(trim(i.pn)) = s.pn
  WHERE i.sn IS NOT NULL AND trim(i.sn) <> ''
),
sn_all AS (
  SELECT DISTINCT component, sn FROM h
  UNION
  SELECT DISTINCT component, sn FROM inv_all
),
sn_keys AS (
  SELECT component, sn,
         ltrim('0', regexp_replace(sn, '[^A-Z0-9]', '')) AS sn_key,
         regexp_extract(sn, '([0-9]+)$', 1)              AS sn_num,
         regexp_extract(sn, '^([A-Z]+)', 1)              AS sn_alpha
  FROM sn_all
),
sn_dq AS (
  SELECT k.component, k.sn,
    count(*) OVER (PARTITION BY k.component, k.sn_key) > 1 AS sn_key_collision,
    length(k.sn_num) >= 4 AND k.sn_alpha <> ''
      AND size(collect_set(k.sn_alpha) OVER (PARTITION BY k.component, k.sn_num)) > 1 AS sn_alpha_variant,
    NOT EXISTS (SELECT 1 FROM inv_all i WHERE i.component = k.component AND i.sn = k.sn) AS sn_not_in_inventory,
    EXISTS (SELECT 1 FROM inv_all i WHERE i.component = k.component AND i.sn = k.sn
            AND i.qty_in_repair > 0) AS sn_in_repair
  FROM sn_keys k
),

-- ==== REMOVAL rows ====
rem AS (
  SELECT
    t.component, t.pn, t.pn_raw, t.sn, t.sn_raw,
    'REMOVAL' AS row_type,
    CAST(t.transaction_date AS DATE) AS event_date,
    CAST(t.tso_hours AS DOUBLE) AS tso_hours, CAST(t.cso_cycles AS DOUBLE) AS cso_cycles,
    CAST(t.tsn_hours AS DOUBLE) AS tsn_hours, CAST(t.csn_cycles AS DOUBLE) AS csn_cycles,
    CAST(t.tsr_hours AS DOUBLE) AS tsr_hours, CAST(t.csr_cycles AS DOUBLE) AS csr_cycles,
    CAST(t.tsi_hours AS DOUBLE) AS tsi_hours, CAST(t.csi_cycles AS DOUBLE) AS csi_cycles,
    CASE WHEN t.prev_kind = 'START' THEN CAST(t.prev_date AS DATE) END AS install_date,
    CASE WHEN t.prev_kind = 'START' THEN t.prev_transaction_type END   AS install_transaction_type,
    t.ac, t.nha_sn AS esn, t.nha_pn, t.position,
    t.transaction, t.transaction_item, t.wo, t.order_type, t.order_no, t.defect,
    t.reason_category, t.schedule_category, t.removal_reason,
    upper(trim(wo.wo_category)) AS wo_category, wo.wo_description,
    (t.order_no IS NOT NULL AND t.order_no <> 0) AS has_ro,
    (e.transaction IS NOT NULL) AS removed_with_engine,
    CAST(coalesce(e.eng_tsn_hours, bc.eng_tsn_hours) AS DOUBLE) AS engine_tsn_hours,
    CASE WHEN e.eng_tsn_hours IS NOT NULL THEN 'ENGINE_REMOVED_SAME_TXN'
         WHEN bc.eng_tsn_hours IS NOT NULL THEN 'BACKCALC_TAIL_FLIGHTS' END AS engine_tsn_source,
    (d.sn IS NOT NULL OR w.sn IS NOT NULL OR x.sn IS NOT NULL) AS teardown_matched,
    coalesce(d.confirm_code, w.confirm_code, x.confirm_code) AS confirm_code,
    CASE WHEN d.sn IS NOT NULL THEN d.shop_finding WHEN w.sn IS NOT NULL THEN w.shop_finding ELSE x.shop_finding END AS shop_finding,
    CASE WHEN d.sn IS NOT NULL THEN d.work_done WHEN w.sn IS NOT NULL THEN w.work_done ELSE x.work_done END AS work_done,
    CASE WHEN d.sn IS NOT NULL THEN d.customer_induced_damage WHEN w.sn IS NOT NULL THEN w.customer_induced_damage ELSE x.customer_induced_damage END AS customer_induced_damage,
    CASE WHEN d.sn IS NOT NULL THEN d.repair_code WHEN w.sn IS NOT NULL THEN w.repair_code ELSE x.repair_code END AS repair_code,
    coalesce(d.n_teardown, w.n_teardown, x.n_teardown) AS n_teardown, coalesce(d.n_confirm_codes, w.n_confirm_codes, x.n_confirm_codes) AS n_confirm_codes,
    CASE WHEN d.sn IS NOT NULL THEN 'ORDER_NO'
         WHEN w.sn IS NOT NULL THEN concat('SN_DATE_WINDOW (', w.order_type, ' ', CAST(CAST(w.order_number AS BIGINT) AS STRING), ')')
         WHEN x.sn IS NOT NULL THEN concat('REAL_SN_FROM_NOTE (', x.real_sn, ' RO ', CAST(CAST(x.order_number AS BIGINT) AS STRING), ')')
    END AS teardown_match_method,
    ro.ro_status, ro.ro_condition, ro.ro_fault_found, ro.ro_received_date,
    CASE WHEN iv.first_scrap_ts IS NOT NULL
              AND iv.first_scrap_ts <= least(coalesce(iv.first_ro_ts, TIMESTAMP'2999-12-31'),
                                             coalesce(iv.first_issue_ts, TIMESTAMP'2999-12-31')) THEN 'SCRAPPED'
         WHEN iv.first_ro_ts IS NOT NULL
              AND iv.first_ro_ts <= coalesce(iv.first_issue_ts, TIMESTAMP'2999-12-31') THEN 'SENT_TO_SHOP'
         WHEN iv.first_issue_ts IS NOT NULL THEN 'ISSUED_NO_RO'
    END AS post_removal_path,
    CAST(least(iv.first_scrap_ts, iv.first_ro_ts, iv.first_issue_ts) AS DATE) AS post_removal_path_date,
    iv.first_issue_condition AS post_removal_issue_condition,
    CAST(iv.first_scrap_ts AS DATE) AS scrapped_date,
    cm.event AS confirm_event, rm.event AS reason_event,
    t.life_number, t.life_tso_reset_date, t.repair_count_since_overhaul,
    t.tso_reset_detected, t.repair_detected, t.pns_in_life,
    t.next_transaction_type, CAST(t.next_date AS DATE) AS next_event_date, t.next_pn, t.next_esn,
    CASE WHEN t.next_transaction_type IS NULL THEN NULL
         WHEN t.next_transaction_type = 'REMOVE' THEN 'NO_INSTALL_RECORDED'
         WHEN t.next_tso_reset THEN 'OVERHAUL'
         WHEN t.next_repair THEN 'REPAIR'
         ELSE 'NO_TIME_RESET' END AS next_shop_action,
    t.dup_cnt, t.prev_kind, t.prev_ac, t.prev_pn, t.prev_tso_hours, t.prev_tsn_hours, t.prev_tsn_date,
    t.tso_drop, t.tso_reset_date_advanced,
    CAST(NULL AS BOOLEAN) AS installed_no_live_tso,
    CAST(NULL AS BOOLEAN) AS install_state_mismatch,
    CAST(NULL AS BOOLEAN) AS live_times_pn_mismatch,
    false AS manual_time_override,
    CAST(NULL AS DOUBLE)  AS tso_hours_recon,
    t.seq
  FROM tl_final t
  LEFT JOIN {bronze}.qx_trax_wo wo ON wo.wo = t.wo
  LEFT JOIN eng_rm e
    ON e.transaction = t.transaction AND e.eng_pn = upper(trim(t.nha_pn)) AND e.eng_sn = upper(trim(t.nha_sn))
  LEFT JOIN eng_bc bc
    ON bc.component = t.component AND bc.sn = t.sn
   AND bc.transaction = t.transaction AND bc.transaction_item = t.transaction_item
  -- An RO opened after the unit's NEXT removal belongs to a later life (TRAX RO number written
  -- onto an old removal record), so its teardown can't describe this removal.
  LEFT JOIN ro ON t.order_type = 'RO' AND ro.order_number = t.order_no AND ro.sn = t.sn
  LEFT JOIN td d
    ON d.rn = 1 AND d.order_number = t.order_no AND d.order_type = t.order_type AND d.sn = t.sn
       AND coalesce(ro.ro_created_date, DATE'1900-01-01') <= coalesce(CAST(t.next_end_date AS DATE), DATE'2999-12-31')
  LEFT JOIN td_win w
    ON d.sn IS NULL AND w.component = t.component AND w.sn = t.sn
       AND w.transaction = t.transaction AND w.transaction_item = t.transaction_item
  LEFT JOIN td_real x
    ON d.sn IS NULL AND w.sn IS NULL AND x.component = t.component AND x.sn = t.sn
       AND x.transaction = t.transaction AND x.transaction_item = t.transaction_item
  LEFT JOIN inv_ev iv
    ON iv.component = t.component AND iv.sn = t.sn
       AND iv.transaction = t.transaction AND iv.transaction_item = t.transaction_item
  LEFT JOIN confirm_code_map cm ON cm.confirm_code = coalesce(d.confirm_code, w.confirm_code, x.confirm_code)
  LEFT JOIN reason_map rm ON rm.reason_category = upper(trim(t.reason_category))
  WHERE t.kind = 'END' AND (t.nha_pn_like IS NULL OR t.nha_pn LIKE t.nha_pn_like {blank_nha_ok})
),

-- ==== INSTALLED rows (current location from pn_inventory_detail) ====
inst AS (
  SELECT * FROM inv_all
  WHERE installed_ac IS NOT NULL AND trim(installed_ac) <> ''
    AND (nha_pn_like IS NULL OR nha_pn LIKE nha_pn_like)
),
last_ev AS (
  SELECT * FROM tl_final
  QUALIFY row_number() OVER (PARTITION BY component, sn ORDER BY seq DESC) = 1
),
flown AS (
  -- airframe counter delta since install (same method as qx_ppmtx_gold_part_live_tso)
  SELECT i.component, i.sn,
         max(f.total_ac_flight_hours) - min(f.total_ac_flight_hours) AS hrs,
         max(f.total_ac_cycles)       - min(f.total_ac_cycles)       AS cyc
  FROM inst i
  JOIN {bronze}.qx_trax_ac_actual_flights f
    ON f.ac = i.installed_ac AND f.void <> 'Y' AND f.flight_date >= CAST(i.installed_date AS DATE)
  GROUP BY i.component, i.sn
),
-- flights since the override's as_of_date, from the tail's airframe counters
ovr_flown AS (
  SELECT o.sn,
         max(f.total_ac_flight_hours)
           - coalesce(max(CASE WHEN f.flight_date <= o.as_of_date THEN f.total_ac_flight_hours END),
                      max(f.total_ac_flight_hours)) AS hrs,
         max(f.total_ac_cycles)
           - coalesce(max(CASE WHEN f.flight_date <= o.as_of_date THEN f.total_ac_cycles END),
                      max(f.total_ac_cycles)) AS cyc
  FROM ovr o
  JOIN inst i ON i.sn = o.sn
  JOIN {bronze}.qx_trax_ac_actual_flights f ON f.ac = i.installed_ac AND f.void <> 'Y'
  GROUP BY o.sn
),
ins AS (
  SELECT
    i.component, i.pn, i.pn_raw, i.sn, i.sn_raw,
    'INSTALLED' AS row_type,
    coalesce(lt.as_of_date, current_date()) AS event_date,
    CAST(coalesce(o.hours + coalesce(ovf.hrs, 0), lt.live_tso, le.tso_hours + coalesce(fl.hrs, 0)) AS DOUBLE) AS tso_hours,
    CAST(coalesce(o.cycles + coalesce(ovf.cyc, 0), ic.actual_cycles + coalesce(fl.cyc, 0),
                  le.cso_cycles + coalesce(fl.cyc, 0)) AS DOUBLE)  AS cso_cycles,
    CAST(coalesce(o.hours + coalesce(ovf.hrs, 0), CASE WHEN plt.pn = i.pn THEN plt.live_tsn END) AS DOUBLE) AS tsn_hours,
    CAST(coalesce(o.cycles + coalesce(ovf.cyc, 0), CASE WHEN plt.pn = i.pn THEN plt.live_tsc END) AS DOUBLE) AS csn_cycles,
    CAST(coalesce(o.hours + coalesce(ovf.hrs, 0), le.tsr_hours + coalesce(fl.hrs, 0)) AS DOUBLE)  AS tsr_hours,
    CAST(coalesce(o.cycles + coalesce(ovf.cyc, 0), le.csr_cycles + coalesce(fl.cyc, 0)) AS DOUBLE) AS csr_cycles,
    CAST(fl.hrs AS DOUBLE) AS tsi_hours, CAST(fl.cyc AS DOUBLE) AS csi_cycles,
    CAST(i.installed_date AS DATE) AS install_date,
    le.transaction_type AS install_transaction_type,
    i.installed_ac AS ac, i.nha_sn AS esn, i.nha_pn, i.installed_position AS position,
    le.transaction, le.transaction_item, CAST(NULL AS DECIMAL(38,6)) AS wo,
    CAST(NULL AS STRING) AS order_type, CAST(NULL AS DECIMAL(38,6)) AS order_no, CAST(NULL AS STRING) AS defect,
    CAST(NULL AS STRING) AS reason_category, CAST(NULL AS STRING) AS schedule_category,
    CAST(NULL AS STRING) AS removal_reason, CAST(NULL AS STRING) AS wo_category,
    CAST(NULL AS STRING) AS wo_description,
    false AS has_ro, false AS removed_with_engine, CAST(elt.live_tsn AS DOUBLE) AS engine_tsn_hours,
        CASE WHEN elt.live_tsn IS NOT NULL THEN 'LIVE_TIMES' END AS engine_tsn_source,
    false AS teardown_matched,
    CAST(NULL AS STRING) AS confirm_code, CAST(NULL AS STRING) AS shop_finding, CAST(NULL AS STRING) AS work_done,
    CAST(NULL AS STRING) AS customer_induced_damage, CAST(NULL AS STRING) AS repair_code,
    CAST(NULL AS BIGINT) AS n_teardown, CAST(NULL AS INT) AS n_confirm_codes,
    CAST(NULL AS STRING) AS teardown_match_method,
    CAST(NULL AS STRING) AS ro_status, CAST(NULL AS STRING) AS ro_condition,
    CAST(NULL AS STRING) AS ro_fault_found, CAST(NULL AS DATE) AS ro_received_date,
    CAST(NULL AS STRING) AS post_removal_path, CAST(NULL AS DATE) AS post_removal_path_date,
    CAST(NULL AS STRING) AS post_removal_issue_condition, CAST(NULL AS DATE) AS scrapped_date,
    CAST(NULL AS STRING) AS confirm_event, CAST(NULL AS STRING) AS reason_event,
    coalesce(le.life_number, 1) AS life_number, le.life_tso_reset_date,
    coalesce(le.repair_count_since_overhaul, 0) AS repair_count_since_overhaul,
    le.tso_reset_detected, le.repair_detected, le.pns_in_life,
    CAST(NULL AS STRING) AS next_transaction_type, CAST(NULL AS DATE) AS next_event_date,
    CAST(NULL AS STRING) AS next_pn, CAST(NULL AS STRING) AS next_esn, CAST(NULL AS STRING) AS next_shop_action,
    CAST(1 AS BIGINT) AS dup_cnt, CAST(NULL AS STRING) AS prev_kind, CAST(NULL AS STRING) AS prev_ac,
    le.prev_pn, CAST(NULL AS DECIMAL(38,6)) AS prev_tso_hours, CAST(NULL AS DECIMAL(38,6)) AS prev_tsn_hours,
    CAST(NULL AS TIMESTAMP) AS prev_tsn_date,
    false AS tso_drop, false AS tso_reset_date_advanced,
    (lt.live_tso IS NULL AND o.sn IS NULL) AS installed_no_live_tso,
    (le.sn IS NULL OR le.kind <> 'START' OR coalesce(le.ac, '') <> i.installed_ac) AS install_state_mismatch,
    (plt.sn IS NOT NULL AND plt.pn <> i.pn) AS live_times_pn_mismatch,
    (o.sn IS NOT NULL) AS manual_time_override,
    CAST(coalesce(o.hours + coalesce(ovf.hrs, 0), le.tso_hours + coalesce(fl.hrs, 0)) AS DOUBLE) AS tso_hours_recon,
    le.seq + 1 AS seq
  FROM inst i
  LEFT JOIN last_ev le ON le.component = i.component AND le.sn = i.sn
  LEFT JOIN flown fl   ON fl.component = i.component AND fl.sn = i.sn
  LEFT JOIN ovr o      ON o.sn = i.sn
  LEFT JOIN ovr_flown ovf ON ovf.sn = i.sn
  LEFT JOIN {gold}.qx_ppmtx_gold_part_live_tso lt ON lt.pn = i.pn AND lt.sn = i.sn
  LEFT JOIN {gold}.qx_ppmtx_gold_fact_inventory_control ic
    ON upper(trim(ic.pn)) = i.pn AND upper(trim(ic.sn)) = i.sn AND ic.control = 'TSO'
  LEFT JOIN {gold}.qx_ppmtx_gold_part_live_times plt ON plt.sn = i.sn
  LEFT JOIN {gold}.qx_ppmtx_gold_part_live_times elt ON elt.sn = i.nha_sn AND elt.pn = i.nha_pn
),

allrows AS (
  SELECT * FROM rem
  UNION ALL
  SELECT * FROM ins
),

classified AS (
  SELECT a.*,
    CASE
      {rule_event}
    END AS event,
    CASE
      {rule_status}
    END AS event_status,
    CASE
      {rule_id}
    END AS event_rule,
    concat(
      coalesce(CASE
        {rule_basis}
      END, 'no rule matched - needs review'),
      CASE WHEN a.row_type = 'REMOVAL' THEN concat(' [',
        concat_ws('; ',
          CASE WHEN a.teardown_matched
               THEN concat('confirm_code=', coalesce(nullif(a.confirm_code, ''), '(blank)')) END,
          concat('reason=', coalesce(nullif(trim(a.reason_category), ''), '(blank)')),
          CASE WHEN a.has_ro THEN concat('RO ', coalesce(a.ro_status, '?')) ELSE 'no RO' END,
          concat('next=', coalesce(a.next_shop_action, 'nothing yet'))), ']') ELSE '' END
    ) AS event_basis
  FROM (SELECT ar.*, coalesce(sd.sn_not_in_inventory, false) AS sn_not_in_inventory,
               coalesce(sd.sn_in_repair, false) AS sn_in_repair,
               ar.row_type = 'REMOVAL' AND ar.seq = max(CASE WHEN ar.row_type = 'REMOVAL' THEN ar.seq END)
                 OVER (PARTITION BY ar.component, ar.sn) AS is_last_removal
        FROM allrows ar LEFT JOIN sn_dq sd ON sd.component = ar.component AND sd.sn = ar.sn) a
),

with_dq AS (
  SELECT c.*, (c.sn_in_repair AND c.is_last_removal) AS in_repair_now,
    filter(array(
      named_struct('c', 'MISSING_TSO', 'hit', c.tso_hours IS NULL,
                   'n', 'no TSO at event'),
      named_struct('c', 'MISSING_CSO', 'hit', c.cso_cycles IS NULL,
                   'n', 'no CSO at event'),
      named_struct('c', 'TSO_GT_TSN', 'hit', coalesce(c.tso_hours > c.tsn_hours + {reset_tol}, false)
                                            OR coalesce(c.cso_cycles > c.csn_cycles + {cyc_tol}, false),
                   'n', concat('TSO ', round(c.tso_hours), ' / CSO ', c.cso_cycles,
                               ' > TSN ', round(c.tsn_hours), ' / CSN ', c.csn_cycles)),
      named_struct('c', 'TSO_DECREASE_NO_SHOP_EVIDENCE',
                   'hit', c.row_type = 'REMOVAL' AND c.tso_drop AND c.prev_tso_hours IS NOT NULL
                          AND NOT c.tso_reset_date_advanced,
                   'n', concat('TSO fell ', round(c.prev_tso_hours), ' -> ', round(c.tso_hours),
                               ' but TRAX TSO reset_date unchanged')),
      named_struct('c', 'TSN_IMPLAUSIBLE',
                   'hit', coalesce(c.tsn_hours - c.prev_tsn_hours >
                                      24 * (datediff(c.event_date, CAST(c.prev_tsn_date AS DATE)) + 1), false)
                          AND coalesce(c.prev_tsn_hours, 0) < 99999,
                   'n', concat('TSN ', round(c.tsn_hours), ' (prev ', coalesce(CAST(round(c.prev_tsn_hours) AS STRING), 'n/a'), ')')),
      named_struct('c', 'DUP_PN_SN_TRANSACTION', 'hit', c.dup_cnt > 1,
                   'n', concat(c.dup_cnt, ' rows for (pn, sn, transaction)')),
      named_struct('c', 'NO_PRIOR_INSTALL', 'hit', c.row_type = 'REMOVAL' AND coalesce(c.prev_kind, 'NONE') <> 'START',
                   'n', concat('previous event: ', coalesce(c.prev_kind, 'none'))),
      named_struct('c', 'PRIOR_INSTALL_OTHER_TAIL',
                   'hit', c.row_type = 'REMOVAL' AND c.prev_kind = 'START' AND coalesce(c.prev_ac, '') <> coalesce(c.ac, ''),
                   'n', concat('installed on ', coalesce(c.prev_ac, '?'), ', removed from ', coalesce(c.ac, '?'))),
      named_struct('c', 'INSTALLED_NO_LIVE_TSO', 'hit', coalesce(c.installed_no_live_tso, false),
                   'n', 'no qx_ppmtx_gold_part_live_tso row for (pn, sn); TSO reconstructed from install + flown hrs'),
      named_struct('c', 'LIVE_TSO_VS_RECON',
                   'hit', coalesce(abs(c.tso_hours - c.tso_hours_recon) > {live_tol}, false),
                   'n', concat('live_tso ', round(c.tso_hours), ' vs install TSO + flown ', round(c.tso_hours_recon))),
      named_struct('c', 'INSTALL_STATE_MISMATCH', 'hit', coalesce(c.install_state_mismatch, false),
                   'n', 'inventory says installed but last TRAX transaction is not an install on that tail'),
      named_struct('c', 'LIVE_TIMES_PN_MISMATCH', 'hit', coalesce(c.live_times_pn_mismatch, false),
                   'n', 'part_live_times row for this S/N belongs to another P/N; TSN/CSN left NULL'),
      named_struct('c', 'MANUAL_TIME_OVERRIDE', 'hit', coalesce(c.manual_time_override, false),
                   'n', 'installed times set from INSTALLED_TIME_OVERRIDES (+ flights since as_of_date)'),
      named_struct('c', 'MULTI_TEARDOWN', 'hit', coalesce(c.n_confirm_codes > 1, false),
                   'n', concat(c.n_teardown, ' teardown rows with ', c.n_confirm_codes, ' different confirm_codes')),
      named_struct('c', 'PN_FORMAT', 'hit', c.pn_raw <> c.pn, 'n', concat('raw P/N "', c.pn_raw, '"')),
      named_struct('c', 'SN_FORMAT', 'hit', c.sn_raw <> c.sn, 'n', concat('raw S/N "', c.sn_raw, '"')),
      named_struct('c', 'SN_KEY_COLLISION', 'hit', coalesce(s.sn_key_collision, false),
                   'n', 'another S/N matches after removing dashes/spaces/leading zeros'),
      named_struct('c', 'SN_ALPHA_PREFIX_VARIANT', 'hit', coalesce(s.sn_alpha_variant, false),
                   'n', 'same numeric S/N exists with a different alpha prefix (e.g. ACT vs ATC typo)'),
      named_struct('c', 'SN_NOT_IN_INVENTORY', 'hit', coalesce(s.sn_not_in_inventory, false),
                   'n', 'S/N not found in pn_inventory_detail for this component')
    ), x -> x.hit) AS dq_arr
  FROM classified c
  LEFT JOIN sn_dq s ON s.component = c.component AND s.sn = c.sn
),

final AS (
  SELECT w.*,
    count(*) OVER (PARTITION BY w.component, w.sn, w.life_number)                 AS rows_in_life,
    row_number() OVER (PARTITION BY w.component, w.sn, w.life_number ORDER BY w.seq) AS row_seq_in_life,
    -- Y when an overhaul / repair happened since the previous row of this table for the S/N
    w.life_number > coalesce(lag(w.life_number) OVER (PARTITION BY w.component, w.sn ORDER BY w.seq), 1)
      AS reset_since_prev_row,
    w.repair_count_since_overhaul >
      CASE WHEN lag(w.life_number) OVER (PARTITION BY w.component, w.sn ORDER BY w.seq) = w.life_number
           THEN lag(w.repair_count_since_overhaul) OVER (PARTITION BY w.component, w.sn ORDER BY w.seq)
           ELSE 0 END AS repair_since_prev_row,
    row_number() OVER (PARTITION BY w.component, w.sn, w.life_number ORDER BY w.seq DESC) = 1 AS is_final_row_in_life,
    coalesce(p.population, w.component) AS population,
    -- Placeholder S/N whose TRAX age is well below its engine's TSN: TRAX started counting at the
    -- load date, so the true age is unknown (TRAX age = minimum, engine TSN = maximum).
    CASE WHEN w.tso_hours >= 99999 THEN 'UNKNOWN_100K'
         WHEN NOT w.sn RLIKE '{placeholder_rx}' OR w.life_number > 1 THEN 'KNOWN'
         WHEN w.esn <=> w.first_esn AND greatest(w.tsn_hours, w.tso_hours) < w.engine_tsn_hours - {age_tol}
              THEN 'MIN_ONLY'
         WHEN w.esn <=> w.first_esn AND w.engine_tsn_hours IS NOT NULL THEN 'KNOWN'
         -- no engine time on this row: inherit from other rows of the same life
         WHEN max(CASE WHEN greatest(w.tsn_hours, w.tso_hours) < w.engine_tsn_hours - {age_tol}
                        AND w.esn <=> w.first_esn THEN 1 END)
              OVER (PARTITION BY w.component, w.sn, w.life_number) = 1 THEN 'MIN_ONLY'
         WHEN max(CASE WHEN w.engine_tsn_hours IS NOT NULL AND w.esn <=> w.first_esn THEN 1 END)
              OVER (PARTITION BY w.component, w.sn, w.life_number) = 1 THEN 'KNOWN'
         ELSE 'UNVERIFIED' END AS age_certainty
  FROM (SELECT y.* EXCEPT (dq_arr),
               concat(y.dq_arr, filter(array(named_struct('c', 'PRIOR_REPAIR_IN_LIFE', 'hit', y.prior_repair_in_life,
                 'n', 'first record of life 1 already shows TSR < TSO with no repair seen in TRAX - repaired before TRAX history, so the first visible F may be a repeat failure')), x -> x.hit)) AS dq_arr
        FROM (SELECT x.*, first(x.esn, true) OVER (PARTITION BY x.component, x.sn ORDER BY x.seq
                      ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) AS first_esn,
                     -- one row per life feeds the fit: the first F ends the life (MULTI_FAILURE_LIFE_ROWS)
                     min(CASE WHEN x.row_type = 'REMOVAL' AND x.event = 'F' THEN x.seq END)
                       OVER (PARTITION BY x.component, x.sn, x.life_number) AS first_f_seq,
                     -- optimistic bracket: provisional F counted as S (PROVISIONAL_F_BRACKET)
                     min(CASE WHEN x.row_type = 'REMOVAL' AND x.event = 'F' AND x.event_status = 'FINAL' THEN x.seq END)
                       OVER (PARTITION BY x.component, x.sn, x.life_number) AS first_f_seq_opt,
                     coalesce(first(x.life_number = 1 AND x.repair_count_since_overhaul = 0 AND x.tso_hours < 99999
                                    AND x.tsr_hours < x.tso_hours - {reset_tol})
                       OVER (PARTITION BY x.component, x.sn, x.life_number ORDER BY x.seq
                             ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING), false) AS prior_repair_in_life
              FROM with_dq x) y) w
  LEFT JOIN (SELECT DISTINCT component, population FROM scope) p ON p.component = w.component
)

SELECT
  component, population, pn, sn, pn_raw, sn_raw,
  row_type, event_date,
  round(tso_hours, 1) AS tso_hours, cso_cycles,
  age_certainty,
  CASE WHEN age_certainty = 'MIN_ONLY' THEN round(engine_tsn_hours, 1) END AS age_upper_hours,
  round(engine_tsn_hours, 1) AS engine_tsn_hours, engine_tsn_source,
  event, event_status, event_rule, event_basis,
  CASE WHEN {event_seen_when} THEN 'F' ELSE event END AS event_seen,
  {tdr_verify_expr} AS tdr_verify_reason,
  -- Why a provisional F counts as F in the main fit (decisions IN_SHOP_ASSUMED_F / RO_NO_REPORT_ASSUMED_F /
  -- NO_RECORD_ASSUMED_F). All three are F in the main fit; the optimistic fit still treats the last two as S.
  CASE WHEN row_type = 'REMOVAL' AND event = 'F' AND event_status = 'PROVISIONAL' THEN
    CASE WHEN coalesce(in_repair_now, false) THEN 'IN_SHOP_ASSUMED_F'
         WHEN has_ro THEN 'RO_NO_REPORT_ASSUMED_F'
         ELSE 'NO_RECORD_ASSUMED_F' END END AS provisional_f_basis,
  (event IS NULL OR tso_hours IS NULL) AS needs_review,
  (row_type = 'REMOVAL' AND event IS NULL AND NOT teardown_matched) AS needs_teardown_findings,
  -- Recommended Weibull filter: a suspension only counts where the age stops.
  -- S removals followed by a reinstall with TSO carried forward (engine-level
  -- removals, robberies, access) are not life ends - the same life is counted later.
  -- A life that failed is represented only by its first F (repeat failures -> TSR repair-quality view).
  -- Pessimistic / main fit: provisional F counts as F.
  NOT (row_type = 'REMOVAL' AND coalesce(event, '') = 'S' AND coalesce(next_shop_action, '') = 'NO_TIME_RESET')
    AND NOT ({excl_100k} AND age_certainty = 'UNKNOWN_100K')
    AND NOT coalesce(seq <> first_f_seq, false)
    AS weibull_include,
  -- Optimistic bracket fit: provisional F counts as S (same filters, applied to event_optimistic).
  CASE WHEN {prov_f} THEN 'S' ELSE event END AS event_optimistic,
  NOT (row_type = 'REMOVAL' AND coalesce(CASE WHEN {prov_f} THEN 'S' ELSE event END, '') = 'S'
       AND coalesce(next_shop_action, '') = 'NO_TIME_RESET')
    AND NOT ({excl_100k} AND age_certainty = 'UNKNOWN_100K')
    AND NOT coalesce(seq <> first_f_seq_opt, false)
    AS weibull_include_optimistic,
  CASE WHEN row_type = 'REMOVAL' AND coalesce(event, '') = 'S' AND coalesce(next_shop_action, '') = 'NO_TIME_RESET'
       THEN 'reinstalled with TSO carried forward - not a life end'
       WHEN {excl_100k} AND age_certainty = 'UNKNOWN_100K'
       THEN 'TSO >= 99,999 exchange placeholder - age unknown'
       WHEN seq > first_f_seq
       THEN 'AFTER_FIRST_F_IN_LIFE: life already ended at its first failure'
       WHEN seq < first_f_seq
       THEN 'BEFORE_FIRST_F_IN_LIFE: same life ends later at its first failure' END AS weibull_exclude_reason,
  size(dq_arr) > 0 AS dq_flag,
  transform(dq_arr, x -> x.c) AS dq_flags,
  array_join(transform(dq_arr, x -> concat(x.c, ': ', coalesce(x.n, ''))), '; ') AS dq_notes,
  round(tsn_hours, 1) AS tsn_hours, csn_cycles,
  round(tsr_hours, 1) AS tsr_hours, csr_cycles,
  round(tsi_hours, 1) AS tsi_hours, csi_cycles,
  install_date, install_transaction_type,
  ac, esn, nha_pn, position,
  transaction, transaction_item, wo, order_type, order_no, defect,
  reason_category, schedule_category, removal_reason, wo_category, wo_description,
  has_ro, in_repair_now, removed_with_engine, teardown_matched, teardown_match_method, manual_time_override,
  confirm_code, shop_finding, work_done, customer_induced_damage, repair_code,
  ro_status, ro_condition, ro_fault_found, ro_received_date,
  post_removal_path, post_removal_path_date, post_removal_issue_condition, scrapped_date,
  life_number, life_tso_reset_date, repair_count_since_overhaul,
  CASE WHEN reset_since_prev_row THEN 'Y' ELSE 'N' END AS tso_reset_detected,
  CASE WHEN repair_since_prev_row THEN 'Y' ELSE 'N' END AS repair_detected,
  concat_ws('|', component, sn, CAST(life_number AS STRING)) AS life_id,
  rows_in_life, row_seq_in_life, is_final_row_in_life,
  next_shop_action, next_event_date, next_pn, next_esn,
  current_date() AS as_of_date,
  current_timestamp() AS computed_at
FROM final
"""
    return sql.format(
        scope_vals=scope_vals, code_vals=code_vals, reason_vals=reason_vals,
        ovr_vals=ovr_vals, excluded_filter=excluded_filter,
        event_seen_when=EVENT_SEEN_F_WHEN,
        tdr_verify_expr=f"CASE WHEN event_rule LIKE 'R01_VERIFIED%' OR ({_IN_REPAIR_WHEN}) THEN NULL "
                        "ELSE nullif(concat_ws(', ', " + ", ".join(
            f"CASE WHEN {v['when']} THEN {_q(v['id'])} END" for v in TDR_VERIFY_RULES) + "), '') END",
        prov_f=_PROV_F_WHEN,
        gold=gold_ns, silver=silver_ns, bronze=bronze_ns,
        reset_tol=_RESET_TOL_HRS, live_tol=_LIVE_TSO_TOL_HRS, cyc_tol=_CYC_TOL,
        placeholder_rx=_PLACEHOLDER_SN_RX, age_tol=_AGE_GAP_TOL_HRS,
        real_sn_rx=_REAL_SN_RX, real_sn_days=_REAL_SN_RO_DAYS,
        excl_100k="true" if EXCLUDE_UNKNOWN_100K_FROM_WEIBULL else "false",
        blank_nha_ok=blank_nha_ok,
        **rules_sql,
    )


def build_create_sql(gold_ns, silver_ns, bronze_ns, **kwargs):
    """CREATE OR REPLACE TABLE statement (full rebuild each run)."""
    pns = ", ".join(s["pn"] for s in (kwargs.get("pn_scope") or WEIBULL_PN_SCOPE))
    comment = ("Component lives for Weibull soft-time analysis: one row per removal + one per "
               f"installed unit. Scope: {pns}. Built by component_lives.py.")
    return (f"CREATE OR REPLACE TABLE {gold_ns}.{TARGET_TABLE}\n"
            f"COMMENT {_q(comment)}\nAS\n" + build_select_sql(gold_ns, silver_ns, bronze_ns, **kwargs))


def build_rules_table_sql(gold_ns):
    """CREATE OR REPLACE the master rule list (every decision that shapes the lives table).

    Generated from the constants in this module, so it always matches the logic that ran.
    Event rules are listed in evaluation order (priority 1 = checked first, first match wins).
    """
    rows = []  # (rule_group, priority, rule_id, applies_to, condition_sql, result, status, decided, note)
    for i, s in enumerate(WEIBULL_PN_SCOPE, 1):
        rows.append(("0_SCOPE", i, s["pn"], s["component"],
                     f"nha_pn LIKE '{s['nha_pn_like']}'" if s.get("nha_pn_like") else "no engine filter (airframe)",
                     "in population", None, None,
                     "Interchangeable P/Ns form one population (component); lives chained per (component, S/N)."))
    for i, r in enumerate(EVENT_RULES, 1):
        rows.append(("1_EVENT_RULE", i, r["id"], "all", r["when"], r["event"], r["status"],
                     r.get("decided"), (r["basis"] + ". " + r.get("note", "")).strip()))
    code_notes = {"NFF": ("2026-12-01", "Not a failure of the part; see event_seen for the seen rate."),
                  "EXCHANGE": ("2026-12-01", "Shop sent back a different unit because a fault was found.")}
    for i, (k, v) in enumerate(CONFIRM_CODE_EVENT_MAP.items(), 1):
        d, n = code_notes.get(k, ("2026-11-30", "Initial mapping."))
        rows.append(("2_CONFIRM_CODE_MAP", i, k, "R10_TEARDOWN_CODE", f"confirm_code = '{k}'", v, None, d, n))
    for i, (k, v) in enumerate(NO_TEARDOWN_REASON_EVENT_MAP.items(), 1):
        rows.append(("3_NO_TEARDOWN_REASON_MAP", i, k, "R30_SCHEDULED_REASON", f"reason_category = '{k}'", v,
                     None, "2026-11-30", "Initial mapping."))
    for i, e in enumerate(EXCLUDED_RECORDS, 1):
        rows.append(("4_EXCLUDED_RECORD", i, e["id"], "TRAX history", e["when"], "dropped", None,
                     e.get("decided"), e.get("note")))
    for i, o in enumerate(INSTALLED_TIME_OVERRIDES, 1):
        rows.append(("5_INSTALLED_TIME_OVERRIDE", i, o["sn"], "INSTALLED row",
                     f"as of {o['as_of_date']}: {o['hours']} hrs / {o['cycles']} cyc + tail flights since",
                     "times overridden", None, "2026-12-01", o.get("note")))
    rows.append(("6_EVENT_SEEN", 1, "EVENT_SEEN_F", "event_seen column", EVENT_SEEN_F_WHEN, "F", None,
                 "2026-12-02", "2nd soft time: NFF-type shop results count as F. SOS moves excluded."))
    for i, v in enumerate(TDR_VERIFY_RULES, 1):
        rows.append(("7_TDR_VERIFY_FLAG", i, v["id"], "tdr_verify_reason column", v["when"], "flag", None,
                     "2026-12-02", v["note"]))
    rows.append(("8_WEIBULL_INCLUDE", 1, "EXCLUDE_REINSTALLED_S", "weibull_include column",
                 "row_type = 'REMOVAL' AND event = 'S' AND next_shop_action = 'NO_TIME_RESET'", "excluded", None,
                 "2026-12-01", "Reinstalled with TSO carried forward is not a life end; the life is counted later."))
    rows.append(("8_WEIBULL_INCLUDE", 2, "EXCLUDE_UNKNOWN_100K", "weibull_include column",
                 "age_certainty = 'UNKNOWN_100K' (tso_hours >= 99999)",
                 "excluded" if EXCLUDE_UNKNOWN_100K_FROM_WEIBULL else "included (switch off)", None,
                 "2026-12-03", f"Switch EXCLUDE_UNKNOWN_100K_FROM_WEIBULL={EXCLUDE_UNKNOWN_100K_FROM_WEIBULL}. "
                 "Exchange units at 100,000 hrs have no real age."))
    rows.append(("8_WEIBULL_INCLUDE", 3, "ONE_ROW_PER_LIFE_FIRST_F", "weibull_include column",
                 "life has a REMOVAL with event = 'F' AND this row is not that first F", "excluded", None,
                 "2026-12-04", "A life (overhaul to overhaul) ends at its first failure. Later rows "
                 "(AFTER_FIRST_F_IN_LIFE) and earlier S rows (BEFORE_FIRST_F_IN_LIFE) would count the life twice."))
    rows.append(("8_WEIBULL_INCLUDE", 4, "IN_REPAIR_NO_RESULT", "tdr_verify_reason (review list only)",
                 _IN_REPAIR_WHEN + " (in_repair_now = latest removal AND pn_inventory_detail.qty_in_repair > 0)",
                 "F in both bracket fits, not flagged for review", None, "2026-12-16",
                 "Unit still out for repair (ERP orange wrench) with no shop result yet: assumed F until a returned "
                 "shop report proves otherwise (IN_SHOP_ASSUMED_F). Kept off the review list until TRAX receives it "
                 "back. History: excluded 2026-12-10..15; bracketed 2026-12-15..16."))
    rows.append(("8_WEIBULL_INCLUDE", 5, "PROVISIONAL_F_BRACKET", "weibull_include_optimistic + event_optimistic",
                 _PROV_F_WHEN, "F in weibull_include (pessimistic); S in weibull_include_optimistic", None,
                 "2026-12-15", "Every unconfirmed F is fit both ways. In the optimistic set the life carries on "
                 "to its next row or first FINAL F. Review by hand only where the two fits disagree "
                 "(soft_life_project/weibull_bracket_fit.py)."))
    for i, d in enumerate(DATA_DECISIONS, 1):
        rows.append(("9_DATA_DECISION", i, d["id"], d["applies_to"], "options: " + d["options"], d["choice"],
                     d["status"], d["decided"], d["note"]))

    vals = ",\n  ".join("(" + ", ".join("NULL" if v is None else (str(v) if isinstance(v, int) else _q(v))
                                         for v in r) + ")" for r in rows)
    return (f"CREATE OR REPLACE TABLE {gold_ns}.{RULES_TABLE}\n"
            f"COMMENT 'Master rule list for {TARGET_TABLE}. Generated from component_lives.py - edit there.'\nAS\n"
            "SELECT rule_group, priority, rule_id, applies_to, condition_sql, result, status,\n"
            "       CAST(decided AS DATE) AS decided, note, current_timestamp() AS computed_at\n"
            f"FROM VALUES\n  {vals}\n"
            "AS r(rule_group, priority, rule_id, applies_to, condition_sql, result, status, decided, note)")


if __name__ == "__main__":
    import sys
    ns = sys.argv[1] if len(sys.argv) > 1 else "subject_maintenanceengineering_test.an_maintenanceengineering_ods"
    bronze = sys.argv[2] if len(sys.argv) > 2 else "subject_maintenanceengineering.ds_maintenanceengineering_ods"
    print(build_create_sql(ns, ns, bronze))
