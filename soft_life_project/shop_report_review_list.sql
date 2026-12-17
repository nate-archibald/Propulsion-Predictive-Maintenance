-- Shop-report review list for the CF34-8E5 soft-life project
-- One row per removal that still needs its shop (teardown) report reviewed:
--   event_status = 'PROVISIONAL'  OR  tdr_verify_reason is not blank.
-- For each removal it finds the PDFs attached to that S/N in TRAX (document_control)
-- and picks the best candidate report:
--   1. RO_MATCH        - file name contains the removal's RO number
--   2. AFTER_REMOVAL   - first file attached on/after the removal date
--   3. NONE            - nothing attached in TRAX (must be found another way)
-- tool_document_key is the exact format Nelson's on-demand OCR queue expects
-- (traxdoc_<no>_line_<line>).
-- Read-only. Paste into the Databricks SQL editor (any warehouse) and run.

WITH u AS (
  SELECT population, component, pn, sn, event_date AS removal_date,
         tso_hours, event, event_rule, event_status, tdr_verify_reason,
         weibull_include, order_type, order_no, confirm_code, shop_finding
  FROM subject_maintenanceengineering_test.an_maintenanceengineering_ods.qx_ppmtx_gold_component_lives
  WHERE row_type = 'REMOVAL'
    AND (event_status = 'PROVISIONAL' OR coalesce(tdr_verify_reason, '') <> '')
),
sn_docs AS (
  SELECT DISTINCT upper(trim(i.sn)) AS sn, i.document_no
  FROM subject_maintenanceengineering.ds_maintenanceengineering_ods.qx_trax_pn_inventory_detail i
  WHERE i.document_no IS NOT NULL AND upper(trim(i.sn)) IN (SELECT upper(trim(sn)) FROM u)
  UNION
  SELECT DISTINCT upper(trim(t.sn)), t.document_no
  FROM subject_maintenanceengineering.ds_maintenanceengineering_ods.qx_trax_pn_tear_down_report t
  WHERE t.document_no IS NOT NULL AND upper(trim(t.sn)) IN (SELECT upper(trim(sn)) FROM u)
),
docs AS (
  SELECT s.sn, dc.document AS doc_name, CAST(dc.created_date AS DATE) AS doc_date,
         concat('traxdoc_', CAST(CAST(dc.traxdoc_no AS BIGINT) AS STRING),
                '_line_', CAST(CAST(dc.traxdoc_line AS BIGINT) AS STRING)) AS tool_document_key
  FROM sn_docs s
  JOIN subject_maintenanceengineering.ds_maintenanceengineering_ods.qx_trax_document_control dc
    ON dc.document_no = s.document_no
  WHERE dc.traxdoc_no IS NOT NULL
),
cand AS (
  SELECT u.*, d.doc_name, d.doc_date, d.tool_document_key,
         CASE
           WHEN u.order_no IS NOT NULL
                AND regexp_replace(d.doc_name, '[^0-9]', '') LIKE concat('%', CAST(CAST(u.order_no AS BIGINT) AS STRING), '%')
             THEN 'RO_MATCH'
           WHEN d.doc_date >= u.removal_date THEN 'AFTER_REMOVAL'
         END AS match_quality
  FROM u LEFT JOIN docs d ON d.sn = upper(trim(u.sn))
),
ranked AS (
  SELECT *,
         count(match_quality) OVER (PARTITION BY component, sn, removal_date) AS n_candidate_files,
         row_number() OVER (
           PARTITION BY component, sn, removal_date
           ORDER BY CASE match_quality WHEN 'RO_MATCH' THEN 1 WHEN 'AFTER_REMOVAL' THEN 2 ELSE 3 END,
                    doc_date) AS rk
  FROM cand
)
SELECT population, component, pn, sn, removal_date, round(tso_hours) AS tso_hours,
       event AS current_event, event_rule, event_status, tdr_verify_reason, weibull_include,
       order_type, CAST(order_no AS BIGINT) AS ro_or_order_no, confirm_code, shop_finding,
       CASE WHEN match_quality IS NULL THEN 'NONE' ELSE match_quality END AS best_match,
       CASE WHEN match_quality IS NOT NULL THEN doc_name END AS best_file_name,
       CASE WHEN match_quality IS NOT NULL THEN doc_date END AS best_file_date,
       CASE WHEN match_quality IS NOT NULL THEN tool_document_key END AS tool_document_key,
       n_candidate_files,
       CASE WHEN removal_date < DATE'2026-07-01' THEN 'Y' ELSE 'N' END AS pre_jul_2026
FROM ranked
WHERE rk = 1
ORDER BY population, removal_date;
