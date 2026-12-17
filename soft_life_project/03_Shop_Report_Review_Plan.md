# 03 - Shop Report Review Plan (Nelson's OCR tool)

As of 2026-12-08. Files in this folder:
- `shop_report_review_list.sql` - paste into the Databricks SQL editor to get the current list (read-only).
- `shop_report_review_list.csv` - today's result (140 removals).

## 1. What needs a report (140 removals)

A removal is on the list when its F/S is **provisional** or it has a **tdr_verify_reason**.
Every row also shows whether TRAX already holds a PDF for it.

| Population | Removals | File in TRAX (RO match / after removal) | RO but no file | No RO in TRAX |
|---|---|---|---|---|
| ATS | 3 | 0 | 1 | 2 |
| Exciter | 28 | 5 / 2 | 4 | 17 |
| FADEC | 16 | 15 / 1 | 0 | 0 |
| FMU | 3 | 1 / 1 | 0 | 1 |
| Fuel Pump | 9 | 1 / 1 | 4 | 3 |
| Ignition Leads | 3 | 0 | 0 | 3 |
| OBV | 5 | 1 / 1 | 1 | 2 |
| Oil Bypass Switch | 22 | 5 / 0 | 4 | 13 |
| OTLI | 18 | 2 / 0 | 6 | 10 |
| SCV | 9 | 5 / 1 | 1 | 2 |
| Seal PRV | 11 | 4 / 0 | 6 | 1 |
| T2 Sensor | 13 | 3 / 2 | 8 | 0 |
| **Total** | **140** | **42 / 9 = 51** | **35** | **54** |

- 0 of the 140 S/Ns have been through Nelson's tool yet: none appear in `gold_qx_extracted_entities_flat` (or its archive) or in `tdr_user_upload_queue`.
- 40 of the 51 files are for removals before July 2026. The files exist; they just haven't been sent through the tool.
- **No RO in TRAX (54):** 36 of these are R50 "open unscheduled" removals, meaning the unit came off but TRAX has no shop order. Possible reasons: an exchange or a warranty return handled outside TRAX, or the unit is still sitting in stores. There may be **no shop report at all**. For these, the answer may come from purchasing or stores, not from OCR.
- **RO but no file (35):** 20 of these are R03 "exchanged, not in inventory". The vendor report probably exists but was never attached in TRAX. Ask purchasing or the vendor portal for it, using the RO number.

## 2. Where the documents live (found)

```
unit S/N -> qx_trax_pn_inventory_detail.document_no  (also qx_trax_pn_tear_down_report.document_no)
         -> qx_trax_document_control (document_no -> traxdoc_no + traxdoc_line, file name e.g. "RO_689564_0001")
         -> qx_trax_traxdoc_detail (traxdoc_no + traxdoc_line -> the PDF bytes)
```

- So the documents **are attached to the unit's batch** in TRAX, as you thought.
- `traxdoc_detail` (the table holding the PDF bytes) returns **0 rows for your login**. Nelson's job reads it with its own permissions. You can see *which* files exist, but not open them from Databricks.
- The file name usually contains the RO number. That is how the SQL picks the best file for each removal.

## 3. Nelson's tool vs. the Databricks agent's reference repo

| | Nelson's tool (`reliability-shop-reports-ocr`) | Agent's repo (`OCR_Use_Case ... v4`) |
|---|---|---|
| What it is | Working QX production pipeline, connected to TRAX | Reference example / template |
| Input | TRAX PDFs: daily scan of new `PRTSCERT` docs (1-day lookback), plus an **on-demand queue** (`tdr_user_upload_queue`) keyed `traxdoc_<no>_line_<line>`, filled by the QX Shop Reports app | PDFs you drop into a UC volume folder |
| Reading the PDF | `ai_parse_document` | `ai_parse_document` (same) |
| Extracting fields | `ai_query` with Claude Sonnet and a prompt that asks for JSON | `ai_extract` with a YAML field spec, "precision" mode |
| Fields | P/N, S/N, removal reason, shop finding, work done, **fault_confirm (Yes / No / not provided)**, parts replaced, repair code | Similar set, plus a **confidence score per field**, **citations** (page and box where each value was found) and **needs_attention** flags |
| Quality controls | Error and status tracking, retry through the queue, raw AI response kept | Confidence threshold, review flags, spec versioning, unit tests |
| Gives F/S? | No. `fault_confirm` is the closest field. | No. |
| Human review queue | No | No (it only flags) |

**Is the agent's repo more advanced?** Only in extraction *quality controls*: confidence, citations and flags. It is *less* complete operationally: it has no TRAX connection, no queue and no history.

**Will the results differ?** The PDF reading step is the same. Text answers will be close. The main gain from the agent's approach is that it tells you **how sure it is and where on the page** it found the answer, which makes checking faster.

**Do you need to add the agent's features first? No.**
- You will personally decide F/S for every unit anyway.
- At 51 reports with files, confidence scores and citations save little time.
- Run what exists now.
- Send Nelson a feature request for later (it is his tool, so I have not changed it):
  1. Add confidence scores and citations (switch to `ai_extract`, or add them to the current prompt).
  2. Add fields **overhaul / repair / test-only** and **TSO reset Y/N**. These are exactly what our F/S and life rules need.
  3. Let the QX on-demand path accept PDFs dropped in a UC volume, like his AS path does. This would cover reports obtained outside TRAX (the 35 RO-but-no-file cases).

## 3b. Update 2026-12-08 - blocker found and revised recommendation

- **The TRAX PDF table (`qx_trax_traxdoc_detail`) was emptied on 2026-11-15 and hasn't been reloaded since.**
  - Its last change was a TRUNCATE that removed 2,518 files; the table now holds 0 files and 0 bytes.
  - This is not a permissions issue.
  - Nelson's queue has logged `PDF_NOT_FOUND` failures as recently as 2026-12-02.
  - Until it is reloaded, *no one's* TRAX-based OCR can fetch PDFs. Ask Nelson whether he knows about it and when it will be reloaded.
- Nelson's QX on-demand path only accepts TRAX document keys. It has **no way to take PDFs you have on hand**. (His AS path reads from a fixed AS network share via Power Automate.)
- Your clone's `ods_test` target writes to the **same schema and table names Nelson uses**, including his queue. Do not deploy it unchanged.
- The agent's repo takes **PDFs dropped into a UC volume**. That is exactly the "files on hand" case. `ai_extract` works on our warehouse (tested 2026-12-08).
- **Revised:** use the agent's repo for reports you collect yourself. Use Nelson's tool for TRAX-attached reports once the table is reloaded.

### Steps to stand up the agent's repo (about half a day)
1. Copy the repo and edit `databricks.yml`:
   - set the workspace host (same as `n_archibald_ppmtx_dab`);
   - set `catalog: subject_maintenanceengineering_test` and all three schemas to `an_maintenanceengineering_ods`, or to a schema of your own;
   - set `warehouse_id`, or drop the Genie part;
   - rename tables with a `softlife_` prefix so they don't clash with anything else.
2. Edit `extraction_spec.yaml` (bump `spec_version`):
   - add fields: RO number, received date, fault confirmed (Yes/No/NFF), work type (overhaul/repair/test-only), TSO reset Y/N;
   - keep removal reason, shop finding and parts replaced.
3. Run `databricks bundle deploy -t <target>` and then run the setup job. It creates the `raw_documents` volume.
4. Upload PDFs named `RO<no>_<SN>.pdf` to the volume. Use the Catalog Explorer "Upload" button or `databricks fs cp`. The file-arrival job then runs the pipeline.
5. Results land in `gold_shop_report_extractions` with confidence scores and page citations. Join them to the review list on S/N and RO.

## 3c. Update 2026-12-09 - own OCR set up (hand-downloaded PDFs)

- **Status of the TRAX PDF table:** AS Data Services runs `qx_trax_traxdoc_detail`. Because of a software-vendor problem they purged its PDF (blob) column, and reloads are on hold with no date.
  - Agreed with Nelson: download the reports by hand and run them through our own copy of his extraction.
- **What was built**, all in `n_archibald_ppmtx_dab` with the prefix `qx_ppmtx_`:
  - Volume `qx_ppmtx_shop_reports`: drop the PDFs here.
  - Job **"qx_ppmtx Shop Report OCR (soft life)"** (`src/shop_reports/shop_report_ocr.py`), manual trigger.
    - Uses Nelson's v3.1 prompt with `ai_parse_document` and `ai_query` (Claude Sonnet 4.6).
    - Added fields: date received, work type (OVERHAUL / REPAIR / TEST_ONLY / BER / MODIFIED), TSO reset, TSN/CSN/TSO/CSO/TSR/CSR as received, customer-induced damage, and `NFF` as a fault-confirm value.
    - It skips files it has already read. Set `reprocess = true` to redo everything.
  - Table `qx_ppmtx_shop_report_extract`: one row per file per run.
  - View **`qx_ppmtx_shop_report_review`**: each report matched to its removal in the lives table.
    - Match order: RO_MATCH, then DATE_MATCH (removal ≤ 365 days before the shop received it), then SN_ONLY, then NO_MATCH.
    - Shows `ocr_suggested_event`: F if the fault was confirmed, S if NFF, otherwise REVIEW. Any customer-induced damage is also REVIEW.
- **Tested 2026-12-09** with a made-up report for ATS GRT29511 / RO 641244. Every field was extracted correctly and the report matched by RO. The test file and its row were then deleted.
- **How to run it**
  1. Work through `shop_reports_to_download.csv`: 51 reports are TRAX attachments (the file name is given), 35 have an RO but no TRAX file, and 54 have no RO.
     - Save each report as `RO<number>_<SN>.pdf` in `C:\Users\narchibald\Documents\Shop Reports`.
     - File and folder names must not start with `_` or `.`, because Spark skips them.
  2. Run `.\soft_life_project\upload_shop_reports.ps1 -Run` from the repo root. You can also upload in Catalog Explorer and click Run on the job.
  3. Review with `SELECT * FROM subject_maintenanceengineering_test.an_maintenanceengineering_ods.qx_ppmtx_shop_report_review`.
  4. Enter your F/S decisions. These go into the planned verified-results table, which is not built yet.

## 4. Steps

| # | Step | Who | Notes |
|---|---|---|---|
| 1 | Run `shop_report_review_list.sql` in Databricks; review the CSV | You | Yes, it runs straight from the SQL editor |
| 2 | Submit the 51 `tool_document_key`s to Nelson's on-demand queue | You / Nelson | Normally via the QX Shop Reports app. Ask Nelson whether you can paste a list in bulk. I will not write to his queue table. |
| 3 | Results land in `gold_qx_extracted_entities_flat` | Tool | Join back on S/N + file name |
| 4 | Chase the 35 RO-but-no-file reports from purchasing / vendor portal | You | Save as `RO<no>_<SN>.pdf` in one folder; send through the tool once feature 3 exists, or read manually |
| 5 | Decide the 54 no-RO removals from stores / purchasing records | You | Many may stay provisional F |
| 6 | Record your F/S decision per removal in a verified-results table that only you can edit; a top-priority rule reads it | Me (build) + you (enter) | Planned verify-queue design; survives daily rebuilds |
| 7 | Re-run the list; removals you have verified drop off | Auto | |
