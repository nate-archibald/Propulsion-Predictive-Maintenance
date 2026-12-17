# Databricks notebook source
# MAGIC %md
# MAGIC # qx_ppmtx Shop Report OCR (soft-life project)
# MAGIC
# MAGIC Reads shop / teardown report PDFs that were **downloaded by hand** and uploaded to the
# MAGIC UC volume `qx_ppmtx_shop_reports`, and extracts the fields needed to confirm F/S for the
# MAGIC CF34-8E5 component-lives Weibull dataset.
# MAGIC
# MAGIC Why a volume: `qx_trax_traxdoc_detail` (TRAX PDF blobs) was purged by AS Data Services in
# MAGIC Nov 2026 with no reload date, so Nelson's TRAX-based OCR cannot fetch PDFs.
# MAGIC
# MAGIC The extraction logic is adapted from Nelson Robles' `reliability-shop-reports-ocr`
# MAGIC (`qx_on_demand_ocr.py`, prompt v3.1): `ai_parse_document` -> `ai_query` (Claude Sonnet 4.6).
# MAGIC Additions for the soft-life project: date received, work type, TSO/CSO reset, times as
# MAGIC received, customer-induced damage, and fault_confirm can be `NFF`.
# MAGIC Writes only `qx_ppmtx_shop_report_*` objects; never touches Nelson's tables or queue.
# MAGIC
# MAGIC **Flow**
# MAGIC 1. List `*.pdf` in the volume (file name ideally `RO<no>_<SN>.pdf`).
# MAGIC 2. Skip files already extracted OK (same path + modified time) unless `reprocess = true`.
# MAGIC 3. `ai_parse_document` -> `ai_query` -> append one row per file to `qx_ppmtx_shop_report_extract`.
# MAGIC 4. Rebuild view `qx_ppmtx_shop_report_review`: latest extraction per file matched to its
# MAGIC    removal in `qx_ppmtx_gold_component_lives` (RO match > date match > S/N only).

# COMMAND ----------

import json
from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "subject_maintenanceengineering_test")
dbutils.widgets.text("schema", "an_maintenanceengineering_ods")
dbutils.widgets.text("volume", "qx_ppmtx_shop_reports")
dbutils.widgets.dropdown("reprocess", "false", ["false", "true"])
dbutils.widgets.text("job_run_id", "")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
VOLUME = dbutils.widgets.get("volume")
REPROCESS = dbutils.widgets.get("reprocess") == "true"
JOB_RUN_ID = dbutils.widgets.get("job_run_id").strip() or None

NS = f"{CATALOG}.{SCHEMA}"
VOLUME_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}"
EXTRACT_TABLE = f"{NS}.qx_ppmtx_shop_report_extract"
REVIEW_VIEW = f"{NS}.qx_ppmtx_shop_report_review"
LIVES_TABLE = f"{NS}.qx_ppmtx_gold_component_lives"

MODEL_ENDPOINT = "databricks-claude-sonnet-4-6"
SCHEMA_VERSION = "qx_ppmtx_v1 (from nelson v3.1)"

print(f"Volume: {VOLUME_PATH}\nExtract table: {EXTRACT_TABLE}\nReview view: {REVIEW_VIEW}\nReprocess: {REPROCESS}")

# COMMAND ----------

# MAGIC %md ## Extraction prompt and response schema

# COMMAND ----------

PROMPT = (
    "You are an aviation maintenance document analyst specializing in MRO Teardown Reports (TDR) "
    "and FAA Form 8130-3 Airworthiness Approval Tags.\n\n"
    "Extract the entities below from the document. Return ONLY valid JSON - no markdown fences, "
    "no preamble, no explanation.\n"
    "- For narrative fields (pn_description, document_rev, order_number, fault_confirm, removal_reason, "
    "shop_finding, work_done, work_type, tso_reset, customer_induced_damage, induced_damage_text): "
    "if the value is not found in the document, return the string \"not provided\" (never JSON null).\n"
    "- For identifier, date and time fields (organization_name, pn, sn, repair_code, vendor_work_order, "
    "date_received, completion_date, tsn, csn, tso, cso, tsr, csr): return null if not found.\n"
    "- Return every date as YYYY-MM-DD.\n"
    "- For the parts_replaced array: return [] if no parts data is found.\n\n"
    "IMPORTANT: Different MRO vendors use different section headings for the same data. "
    "Use the synonym lists below to locate each entity regardless of vendor format. "
    "A file may contain several documents for the same unit (teardown report, 8130-3, invoice); "
    "combine them.\n\n"
    "=== OCR CORRECTION RULES ===\n"
    "The source document was scanned and OCR may introduce errors. Apply these corrections:\n"
    "- The abbreviation for Component Maintenance Manual is ALWAYS 'CMM'. "
    "If the parsed text shows 'CM-1', 'CM ', 'CMH', 'CM-', or similar garbled variants, correct it to 'CMM'.\n"
    "- Common aviation term corrections: 'ANTLICE' or 'ANTHE' -> 'ANTI-ICE'; "
    "'ACAS' (in the context of an ACSS repair shop) -> 'ACSS'; 'Foker' -> 'Fokker'.\n"
    "- Part descriptions: remove leading numeric prefixes (e.g. '001 VALVE...' -> 'VALVE...'), "
    "replace underscores with proper punctuation, fix truncated words using aviation context.\n\n"
    "=== SECTION 1: form_8130_fields (from the FAA 8130-3 form) ===\n"
    "- organization_name: The MRO repair station name (full legal name as shown).\n"
    "- organization_address: The MRO repair station full mailing address.\n"
    "- pn: Part Number. Look for 'PART NUMBER' or 'P/N'.\n"
    "- sn: Serial Number. Look for 'SERIAL NUMBER' or 'S/N'.\n"
    "- pn_description: Part description. Look for 'DESCRIPTION'.\n"
    "- repair_code: The status/work code exactly as on the 8130 (e.g., REPAIRED, OVERHAULED, "
    "INSPECTED/TESTED). Look for 'STATUS/WORK'.\n"
    "- document_rev: Technical document references used (CMM first, then OEM manuals, then airline "
    "supplements): identifier, revision number and date only; separate with semicolons. Exclude "
    "time/cycle data, ADs/SBs (unless the sole authority) and internal procedure references.\n\n"
    "=== SECTION 2: tdr_fields (from the shop report body - VARIES vendor-to-vendor) ===\n"
    "- order_number: Customer purchase order / repair order number issued by the airline (Horizon / QX), "
    "typically a short numeric code. Do NOT confuse with the shop's own work order or shipper number. "
    "Synonyms: 'CUSTOMER PO', 'CUSTOMER P/O', 'PURCHASE ORDER', 'CUSTOMER RO', 'CUST REF'.\n"
    "- fault_confirm: Whether the customer-reported fault was confirmed by the shop. "
    "Normalize to EXACTLY one of: 'Yes', 'No', 'NFF', or 'not provided'. "
    "'Yes' = the reported fault was confirmed, verified, duplicated, or the unit failed test / a defect "
    "explaining the removal was found. "
    "'NFF' = no fault found, could not duplicate, CND, tested OK / passed test as received with no defect. "
    "'No' = the reported fault was not confirmed but the report does not say NFF (e.g. other unrelated "
    "findings only). "
    "'not provided' = no mention of fault confirmation or test result. "
    "Synonyms: 'CUSTOMER CONFIRMED REMOVAL REASON', 'CONFIRMED CUST COMPLAIN?', 'FAULT VERIFIED', "
    "'PRE-TEST RESULTS', 'AS RECEIVED TEST'.\n"
    "- removal_reason: The reason the customer removed the component - verbatim text. "
    "Synonyms: 'REPORTED BY CUSTOMER', 'CUSTOMER REASON FOR RETURN', 'CUSTOMERS REMOVAL REASON', "
    "'REASON FOR REMOVAL', 'COMPLAINT'.\n"
    "- shop_finding: As-received condition first, then inspection / disassembly / test findings. "
    "Exclude parts lists (parts_replaced), corrective actions (work_done) and cosmetic/prep notes. "
    "Synonyms: 'INSPECTION', 'FINDINGS', 'PRETEST RESULTS', 'DISASSEMBLY FINDINGS', 'EVALUATION SUMMARY', "
    "'CONDITION AS RECEIVED'.\n"
    "- work_done: All work performed, chronologically. Exclude trailing compliance statements "
    "('OVERHAULED AND TESTED IAW...'). Synonyms: 'ACTION TAKEN', 'WORK PERFORMED', 'WORKSCOPE PERFORMED', "
    "'CORRECTIVE ACTION TAKEN'.\n\n"
    "=== SECTION 3: parts_replaced (table - VARIES vendor-to-vendor) ===\n"
    "List parts that failed or were replaced. For each entry extract ONLY: failed_part_number, "
    "failed_part_name, failed_part_condition (e.g. Worn, Degraded, Leaking, Replaced), and "
    "primary_failure ('Y' if this is the primary failure, else 'N'; always exactly 'Y' or 'N'). "
    "Look for 'PARTS REPLACED', 'FAILED PARTS', 'MATERIAL USED', 'BILL OF MATERIALS'. If only materials "
    "are listed, treat each as replaced with condition 'Replaced' and primary_failure 'N'. "
    "Do NOT include quantities or prices.\n\n"
    "=== SECTION 4: soft_life_fields (used to classify the removal as failure or suspension) ===\n"
    "- vendor_work_order: The repair shop's own work order / repair order number, or null.\n"
    "- date_received: Date the shop received the unit (YYYY-MM-DD) or null. "
    "Synonyms: 'DATE RECEIVED', 'RECEIVED DATE', 'RECEIPT DATE', 'DATE IN'.\n"
    "- completion_date: Date work was completed / 8130 signed / unit shipped (YYYY-MM-DD) or null.\n"
    "- work_type: Normalize to EXACTLY one of 'OVERHAUL', 'REPAIR', 'TEST_ONLY', 'BER', 'MODIFIED', "
    "or 'not provided'. OVERHAUL = 8130 status OVERHAULED or full overhaul workscope. "
    "REPAIR = REPAIRED / parts replaced without overhaul. TEST_ONLY = inspected and/or tested only, "
    "no repair. BER = beyond economical repair, scrapped, rejected, or returned unrepaired as unserviceable. "
    "MODIFIED = modification only (SB embodiment) with no repair.\n"
    "- tso_reset: Whether time/cycles since overhaul were reset to zero by this shop visit: "
    "'Yes' (overhauled, or the report states TSO/CSO reset or zero time since overhaul), "
    "'No' (repair / test only, or times since overhaul carried forward), or 'not provided'.\n"
    "- tsn, csn, tso, cso, tsr, csr: Time (hours) and cycles since new, since overhaul and since repair "
    "AS RECEIVED, exactly as printed (digits and decimal point only), or null. Synonyms: 'TSN', 'CSN', "
    "'TSO', 'CSO', 'TSR', 'CSR', 'TIME SINCE NEW', 'HOURS SINCE OVERHAUL', 'TSLSV', 'CSLSV'.\n"
    "- customer_induced_damage: 'Yes' if the shop attributes damage to the operator / handling / "
    "installation / FOD / shipping (customer induced damage, mishandling, impact damage), 'No' if the "
    "report says no induced damage, else 'not provided'.\n"
    "- induced_damage_text: The verbatim text describing the induced damage, or 'not provided'."
)

_S = {"type": "string"}
_SN = {"type": ["string", "null"]}
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "form_8130_fields": {"type": "object", "properties": {
            "organization_name": _SN, "organization_address": _SN, "pn": _SN, "sn": _SN,
            "pn_description": _S, "repair_code": _SN, "document_rev": _S}},
        "tdr_fields": {"type": "object", "properties": {
            "order_number": _S, "fault_confirm": _S, "removal_reason": _S,
            "shop_finding": _S, "work_done": _S}},
        "parts_replaced": {"type": "array", "items": {"type": "object", "properties": {
            "failed_part_number": _SN, "failed_part_name": _SN,
            "failed_part_condition": _SN, "primary_failure": _SN}}},
        "soft_life_fields": {"type": "object", "properties": {
            "vendor_work_order": _SN, "date_received": _SN, "completion_date": _SN,
            "work_type": _S, "tso_reset": _S,
            "tsn": _SN, "csn": _SN, "tso": _SN, "cso": _SN, "tsr": _SN, "csr": _SN,
            "customer_induced_damage": _S, "induced_damage_text": _S}},
    },
}
RESPONSE_FORMAT = json.dumps({"type": "json_schema", "json_schema": {
    "name": "qx_ppmtx_shop_report_v1", "schema": RESPONSE_SCHEMA, "strict": True}})
assert "'" not in RESPONSE_FORMAT and "\\" not in RESPONSE_FORMAT

ENTITIES_SCHEMA = """STRUCT<
  form_8130_fields: STRUCT<organization_name: STRING, organization_address: STRING, pn: STRING, sn: STRING,
                           pn_description: STRING, repair_code: STRING, document_rev: STRING>,
  tdr_fields: STRUCT<order_number: STRING, fault_confirm: STRING, removal_reason: STRING,
                     shop_finding: STRING, work_done: STRING>,
  parts_replaced: ARRAY<STRUCT<failed_part_number: STRING, failed_part_name: STRING,
                               failed_part_condition: STRING, primary_failure: STRING>>,
  soft_life_fields: STRUCT<vendor_work_order: STRING, date_received: STRING, completion_date: STRING,
                           work_type: STRING, tso_reset: STRING, tsn: STRING, csn: STRING, tso: STRING,
                           cso: STRING, tsr: STRING, csr: STRING, customer_induced_damage: STRING,
                           induced_damage_text: STRING>
>"""

# COMMAND ----------

# MAGIC %md ## Output table (created once)

# COMMAND ----------

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {EXTRACT_TABLE} (
  file_path STRING, file_name STRING, file_modified_ts TIMESTAMP, file_size_bytes BIGINT,
  ro_from_filename STRING, sn_from_filename STRING,
  page_count INT, parse_status STRING, parse_error STRING, parsed_text STRING,
  ocr_organization_name STRING, ocr_pn STRING, ocr_sn STRING, ocr_pn_description STRING,
  ocr_repair_code STRING, ocr_document_rev STRING,
  ocr_order_number STRING, ocr_vendor_work_order STRING,
  ocr_date_received DATE, ocr_completion_date DATE,
  ocr_removal_reason STRING, ocr_shop_finding STRING, ocr_work_done STRING,
  ocr_fault_confirm STRING, ocr_work_type STRING, ocr_tso_reset STRING,
  ocr_tsn DOUBLE, ocr_csn DOUBLE, ocr_tso DOUBLE, ocr_cso DOUBLE, ocr_tsr DOUBLE, ocr_csr DOUBLE,
  ocr_customer_induced_damage STRING, ocr_induced_damage_text STRING,
  ocr_parts_replaced ARRAY<STRUCT<failed_part_number: STRING, failed_part_name: STRING,
                                  failed_part_condition: STRING, primary_failure: STRING>>,
  extraction_error STRING, raw_ai_response STRING,
  extraction_model STRING, extraction_schema_version STRING, job_run_id STRING, extracted_ts TIMESTAMP
) COMMENT 'Soft-life project: one row per shop-report PDF per extraction run (latest row per file_path wins). Source: volume qx_ppmtx_shop_reports. Built by n_archibald_ppmtx_dab/src/shop_reports/shop_report_ocr.py.'
""")

# COMMAND ----------

# MAGIC %md ## 1. Find new PDFs in the volume

# COMMAND ----------

def _blank_to_null(c):
    return F.when(F.trim(c) == "", F.lit(None)).otherwise(F.trim(c))

files = (
    spark.read.format("binaryFile")
    .option("pathGlobFilter", "*.[pP][dD][fF]")
    .option("recursiveFileLookup", "true")
    .load(VOLUME_PATH)
    .select(
        F.col("path").alias("file_path"),
        F.element_at(F.split("path", "/"), -1).alias("file_name"),
        F.col("modificationTime").alias("file_modified_ts"),
        F.col("length").alias("file_size_bytes"),
        F.col("content").alias("pdf_binary"),
    )
)

if not REPROCESS:
    done = (spark.table(EXTRACT_TABLE)
            .filter((F.col("parse_status") == "success") & F.col("extraction_error").isNull()
                    & F.col("ocr_fault_confirm").isNotNull())
            .select("file_path", "file_modified_ts").distinct())
    files = files.join(done, ["file_path", "file_modified_ts"], "left_anti")

# File name convention RO<number>_<SN>.pdf (also accepts "RO-123456 SN.pdf"; a TRAX-style
# "RO_123456_0001.pdf" gives the RO but no S/N).
_name = F.regexp_replace("file_name", r"(?i)\.pdf$", "")
files = (files
         .withColumn("ro_from_filename", _blank_to_null(F.regexp_extract(_name, r"(?i)^RO[ _-]?(\d+)", 1)))
         .withColumn("sn_from_filename", F.upper(_blank_to_null(
             F.regexp_extract(_name, r"(?i)^RO[ _-]?\d+[ _-]+(?!\d{1,4}$)(.+)$", 1)))))

to_do = files.count()
print(f"PDFs to process: {to_do}")
if to_do == 0:
    print("Nothing new in the volume.")

# COMMAND ----------

# MAGIC %md ## 2. Parse (ai_parse_document) and extract (ai_query)

# COMMAND ----------

if to_do > 0:
    parsed = (
        files
        .withColumn("raw_parsed", F.expr(
            "ai_parse_document(pdf_binary, map('version', '2.0', 'descriptionElementTypes', ''))"))
        .withColumn("parsed_text", F.expr("""
            CONCAT_WS('\\n\\n', TRANSFORM(
              FROM_JSON(TO_JSON(variant_get(raw_parsed, '$.document.elements')),
                        'ARRAY<STRUCT<content: STRING, type: STRING, description: STRING>>'),
              x -> COALESCE(x.content, x.description)))"""))
        .withColumn("page_count", F.expr("variant_get(raw_parsed, '$.document.page_count', 'INT')"))
        .withColumn("_has_text", F.coalesce(F.length(F.trim("parsed_text")) > 0, F.lit(False)))
        .withColumn("parse_status", F.when(F.col("_has_text"), "success").otherwise("error"))
        .withColumn("parse_error", F.when(F.col("_has_text"), F.lit(None).cast("string")).otherwise(
            F.coalesce(F.expr("TO_JSON(variant_get(raw_parsed, '$.error_status'))"),
                       F.lit("No text could be extracted from the PDF."))))
        .drop("pdf_binary", "raw_parsed", "_has_text")
        .withColumn("_prompt", F.lit(PROMPT + "\n\nDocument:\n"))
    )

    extracted = (
        parsed
        .withColumn("ai_result", F.expr(f"""
            ai_query('{MODEL_ENDPOINT}', CONCAT(_prompt, coalesce(parsed_text, '')),
                     responseFormat => '{RESPONSE_FORMAT}',
                     modelParameters => named_struct('max_tokens', 4096, 'temperature', 0.0),
                     failOnError => false)"""))
        .withColumn("_json", F.coalesce(F.get_json_object("ai_result.result", "$.properties"),
                                        F.col("ai_result.result")))
        .withColumn("e", F.from_json("_json", ENTITIES_SCHEMA))
    )

    def _num(c):
        return F.expr(f"try_cast(regexp_replace({c}, '[^0-9.]', '') AS DOUBLE)")

    def _txt(c):
        # 'not provided' -> NULL so blanks are easy to filter
        return F.when(F.lower(F.trim(c)) == "not provided", F.lit(None)).otherwise(F.trim(c))

    out = extracted.select(
        "file_path", "file_name", "file_modified_ts", "file_size_bytes",
        "ro_from_filename", "sn_from_filename",
        "page_count", "parse_status", "parse_error", "parsed_text",
        F.col("e.form_8130_fields.organization_name").alias("ocr_organization_name"),
        F.col("e.form_8130_fields.pn").alias("ocr_pn"),
        F.upper(F.trim("e.form_8130_fields.sn")).alias("ocr_sn"),
        _txt(F.col("e.form_8130_fields.pn_description")).alias("ocr_pn_description"),
        F.col("e.form_8130_fields.repair_code").alias("ocr_repair_code"),
        _txt(F.col("e.form_8130_fields.document_rev")).alias("ocr_document_rev"),
        _txt(F.col("e.tdr_fields.order_number")).alias("ocr_order_number"),
        F.col("e.soft_life_fields.vendor_work_order").alias("ocr_vendor_work_order"),
        F.expr("try_cast(e.soft_life_fields.date_received AS DATE)").alias("ocr_date_received"),
        F.expr("try_cast(e.soft_life_fields.completion_date AS DATE)").alias("ocr_completion_date"),
        _txt(F.col("e.tdr_fields.removal_reason")).alias("ocr_removal_reason"),
        _txt(F.col("e.tdr_fields.shop_finding")).alias("ocr_shop_finding"),
        _txt(F.col("e.tdr_fields.work_done")).alias("ocr_work_done"),
        F.col("e.tdr_fields.fault_confirm").alias("ocr_fault_confirm"),
        F.col("e.soft_life_fields.work_type").alias("ocr_work_type"),
        F.col("e.soft_life_fields.tso_reset").alias("ocr_tso_reset"),
        _num("e.soft_life_fields.tsn").alias("ocr_tsn"),
        _num("e.soft_life_fields.csn").alias("ocr_csn"),
        _num("e.soft_life_fields.tso").alias("ocr_tso"),
        _num("e.soft_life_fields.cso").alias("ocr_cso"),
        _num("e.soft_life_fields.tsr").alias("ocr_tsr"),
        _num("e.soft_life_fields.csr").alias("ocr_csr"),
        F.col("e.soft_life_fields.customer_induced_damage").alias("ocr_customer_induced_damage"),
        _txt(F.col("e.soft_life_fields.induced_damage_text")).alias("ocr_induced_damage_text"),
        F.col("e.parts_replaced").alias("ocr_parts_replaced"),
        F.when(F.col("parse_status") != "success", F.lit(None).cast("string"))
         .otherwise(F.coalesce(F.col("ai_result.errorMessage"),
                               F.when(F.col("e").isNull(), F.lit("AI response could not be parsed as JSON"))))
         .alias("extraction_error"),
        F.col("ai_result.result").alias("raw_ai_response"),
        F.lit(MODEL_ENDPOINT).alias("extraction_model"),
        F.lit(SCHEMA_VERSION).alias("extraction_schema_version"),
        F.lit(JOB_RUN_ID).cast("string").alias("job_run_id"),
        F.current_timestamp().alias("extracted_ts"),
    )
    out.write.mode("append").saveAsTable(EXTRACT_TABLE)
    print(f"Appended {to_do} rows to {EXTRACT_TABLE}")

# COMMAND ----------

# MAGIC %md ## 3. Review view: each report matched to its removal

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE VIEW {REVIEW_VIEW}
COMMENT 'Soft-life project: latest OCR extraction per shop-report PDF, matched to its removal in qx_ppmtx_gold_component_lives (RO_MATCH > DATE_MATCH > SN_ONLY > NO_MATCH). ocr_suggested_event is a suggestion only - the reliability engineer decides F/S.'
AS
WITH x AS (
  SELECT *,
         coalesce(sn_from_filename, ocr_sn) AS match_sn,
         coalesce(ro_from_filename, nullif(regexp_extract(ocr_order_number, '([0-9]{{5,7}})', 1), '')) AS match_ro,
         coalesce(ocr_date_received, ocr_completion_date) AS shop_date
  FROM {EXTRACT_TABLE}
  QUALIFY row_number() OVER (PARTITION BY file_path ORDER BY extracted_ts DESC) = 1
),
r AS (
  SELECT component, population, pn, sn, event_date AS removal_date, tso_hours, cso_cycles,
         event AS current_event, event_rule, event_status, tdr_verify_reason, weibull_include,
         order_type, CAST(CAST(order_no AS BIGINT) AS STRING) AS ro_no, transaction, transaction_item
  FROM {LIVES_TABLE}
  WHERE row_type = 'REMOVAL'
),
m AS (
  SELECT x.*, r.*,
         CASE WHEN r.sn IS NULL THEN 'NO_MATCH'
              WHEN x.match_ro IS NOT NULL AND r.ro_no = x.match_ro THEN 'RO_MATCH'
              WHEN x.shop_date IS NOT NULL AND r.removal_date <= x.shop_date
                   AND datediff(x.shop_date, r.removal_date) <= 365 THEN 'DATE_MATCH'
              ELSE 'SN_ONLY' END AS match_quality
  FROM x LEFT JOIN r
    ON upper(trim(r.sn)) IN (x.match_sn, x.ocr_sn)
)
SELECT
  match_quality, component, population, pn, sn, removal_date, round(tso_hours) AS tso_hours,
  round(cso_cycles) AS cso_cycles, current_event, event_rule, event_status, tdr_verify_reason,
  weibull_include, ro_no,
  CASE WHEN parse_status <> 'success' OR extraction_error IS NOT NULL THEN 'READ_FAILED'
       WHEN ocr_customer_induced_damage = 'Yes' THEN 'REVIEW (induced damage)'
       WHEN ocr_fault_confirm = 'Yes' THEN 'F'
       WHEN ocr_fault_confirm = 'NFF' THEN 'S'
       ELSE 'REVIEW' END AS ocr_suggested_event,
  ocr_fault_confirm, ocr_work_type, ocr_tso_reset, ocr_repair_code,
  ocr_removal_reason, ocr_shop_finding, ocr_work_done,
  ocr_customer_induced_damage, ocr_induced_damage_text,
  ocr_date_received, ocr_completion_date, ocr_tsn, ocr_csn, ocr_tso, ocr_cso, ocr_tsr, ocr_csr,
  ocr_pn, ocr_sn, ocr_order_number, ocr_vendor_work_order, ocr_organization_name, ocr_parts_replaced,
  file_name, ro_from_filename, sn_from_filename, page_count, parse_status, parse_error, extraction_error,
  transaction, transaction_item, file_path, extracted_ts
FROM m
QUALIFY row_number() OVER (
  PARTITION BY file_path
  ORDER BY CASE match_quality WHEN 'RO_MATCH' THEN 1 WHEN 'DATE_MATCH' THEN 2 WHEN 'SN_ONLY' THEN 3 ELSE 4 END,
           CASE WHEN match_quality = 'DATE_MATCH' THEN datediff(shop_date, removal_date) END,
           removal_date DESC) = 1
""")
print(f"View rebuilt: {REVIEW_VIEW}")

# COMMAND ----------

display(spark.sql(f"""
  SELECT match_quality, ocr_suggested_event, count(*) AS files
  FROM {REVIEW_VIEW} GROUP BY ALL ORDER BY ALL"""))

# COMMAND ----------

# Files to look at by hand: no matching removal, matched on S/N only, or unreadable.
display(spark.sql(f"""
  SELECT file_name, match_quality, parse_status, parse_error, extraction_error
  FROM {REVIEW_VIEW}
  WHERE match_quality IN ('NO_MATCH', 'SN_ONLY') OR parse_status <> 'success' OR extraction_error IS NOT NULL"""))
