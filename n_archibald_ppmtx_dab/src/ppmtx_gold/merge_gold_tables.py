# Databricks notebook source
# MAGIC %md
# MAGIC # Gold Layer — Merge Silver to Gold
# MAGIC Populates Gold tables from Silver using YAML-driven column mappings.
# MAGIC Dimensions merged first (SCD Type 1), then facts (FK dependency order).

# COMMAND ----------

# MAGIC %pip install pyyaml>=6.0
# MAGIC %restart_python

# COMMAND ----------

import yaml
import os
from pathlib import Path
from pyspark.sql import functions as F
from pyspark.sql.functions import col, lit, md5, concat_ws, row_number, current_timestamp
from pyspark.sql.window import Window
from functools import reduce

# COMMAND ----------

dbutils.widgets.text("catalog", "subject_maintenanceengineering", "Catalog")
dbutils.widgets.text("schema", "an_maintenanceengineering_ods", "Schema")
dbutils.widgets.text("silver_catalog", "subject_maintenanceengineering_test", "Silver Catalog")
dbutils.widgets.text("silver_schema", "an_maintenanceengineering_ods", "Silver Schema")
dbutils.widgets.text("bronze_catalog", "subject_maintenanceengineering", "Bronze Catalog")
dbutils.widgets.text("bronze_schema", "ds_maintenanceengineering_ods", "Bronze Schema")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
silver_catalog = dbutils.widgets.get("silver_catalog")
silver_schema = dbutils.widgets.get("silver_schema")
bronze_catalog = dbutils.widgets.get("bronze_catalog")
bronze_schema = dbutils.widgets.get("bronze_schema")

print(f"Gold target: {catalog}.{schema}")
print(f"Silver source: {silver_catalog}.{silver_schema}")
print(f"Bronze source: {bronze_catalog}.{bronze_schema}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Utilities

# COMMAND ----------

def find_yaml_base():
    """Discover YAML schema directory."""
    cwd = os.getcwd()
    search = Path(cwd)
    for _ in range(5):
        candidate = search / "gold_layer_design" / "yaml"
        if candidate.exists():
            return str(candidate)
        search = search.parent
    bundle_root = os.environ.get("BUNDLE_ROOT", "")
    if bundle_root:
        candidate = Path(bundle_root) / "gold_layer_design" / "yaml"
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError("Cannot find gold_layer_design/yaml directory.")


def load_all_yaml_schemas(yaml_base_path):
    """Load all YAML schema files."""
    schemas = {}
    base = Path(yaml_base_path)
    for yaml_file in sorted(base.rglob("*.yaml")):
        with open(yaml_file, "r") as f:
            schema_def = yaml.safe_load(f)
        schemas[schema_def["table_name"]] = schema_def
    return schemas


def get_gold_table(table_name):
    """Get full Gold table path."""
    return f"{catalog}.{schema}.{table_name}"


def get_silver_table(table_name):
    """Get full Silver table path."""
    return f"{silver_catalog}.{silver_schema}.{table_name}"


yaml_base = find_yaml_base()
schemas = load_all_yaml_schemas(yaml_base)
print(f"Loaded {len(schemas)} Gold schemas")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Dimension Merge Functions

# COMMAND ----------

def merge_dim_part():
    """Merge dim_part from Silver pn_master + override fallback (SCD Type 1)."""
    source_table = get_silver_table("qx_ppmtx_pn_master")
    target_table = get_gold_table("qx_ppmtx_gold_dim_part")
    overrides_table = f"{catalog}.{schema}.qx_ppmtx_prop_part_overrides"

    print(f"Merging: {target_table}")
    print(f"  Source: {source_table}")
    print(f"  Overrides: {overrides_table}")

    # Read and deduplicate Silver
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["pn"])
    )

    # Map columns and generate surrogate key
    primary_df = (
        silver_df
        .withColumn("dim_part_key", F.xxhash64(col("pn")))
        .select(
            col("dim_part_key"),
            col("pn"),
            col("pn_description"),
            col("category"),
            col("sub_category"),
            col("expenditure"),
            col("stock_uom"),
            col("shelf_life_flag"),
            col("shelf_life_days"),
            col("tool_calibration_flag"),
            col("tool_life_days"),
            col("ri_flag"),
            col("pn_supersede"),
            col("standard_cost"),
            col("average_cost"),
            col("gl_company"),
            col("gl_expenditure"),
        )
    )

    # Read overrides table (lives in same catalog/schema as gold)
    overrides_df = (
        spark.table(overrides_table)
        .select(
            F.xxhash64(col("pn")).alias("dim_part_key"),
            col("pn"),
            col("pn_description"),
            lit(None).cast("string").alias("category"),
            lit(None).cast("string").alias("sub_category"),
            lit(None).cast("string").alias("expenditure"),
            lit(None).cast("string").alias("stock_uom"),
            lit(None).cast("string").alias("shelf_life_flag"),
            lit(None).cast("decimal(10,2)").alias("shelf_life_days"),
            lit(None).cast("string").alias("tool_calibration_flag"),
            lit(None).cast("decimal(10,2)").alias("tool_life_days"),
            lit(None).cast("string").alias("ri_flag"),
            lit(None).cast("string").alias("pn_supersede"),
            lit(None).cast("decimal(10,2)").alias("standard_cost"),
            lit(None).cast("decimal(10,2)").alias("average_cost"),
            lit(None).cast("string").alias("gl_company"),
            lit(None).cast("string").alias("gl_expenditure"),
        )
    )

    # Only include override PNs not already in pn_master
    silver_pns = primary_df.select("pn")
    overrides_new = overrides_df.join(silver_pns, on="pn", how="left_anti")
    print(f"  Override PNs added: {overrides_new.count()}")

    # Include any PNs from inventory_detail not in pn_master or overrides.
    # These are parts installed on engines/APUs whose PN master data hasn't been
    # populated yet. Without a dim_part row their fact snapshot rows get
    # dim_part_key = NULL, and the INNER JOIN in the app query silently drops them.
    inventory_source = get_silver_table("qx_ppmtx_pn_inventory_detail")
    known_pns = primary_df.select("pn").union(overrides_df.select("pn"))
    orphaned_df = (
        spark.table(inventory_source)
        .select("pn")
        .distinct()
        .join(known_pns, on="pn", how="left_anti")
        .filter(col("pn").isNotNull())
        .withColumn("dim_part_key", F.xxhash64(col("pn")))
        .withColumn("pn_description", lit(None).cast("string"))
        .withColumn("category", lit(None).cast("string"))
        .withColumn("sub_category", lit(None).cast("string"))
        .withColumn("expenditure", lit(None).cast("string"))
        .withColumn("stock_uom", lit(None).cast("string"))
        .withColumn("shelf_life_flag", lit(None).cast("string"))
        .withColumn("shelf_life_days", lit(None).cast("decimal(10,2)"))
        .withColumn("tool_calibration_flag", lit(None).cast("string"))
        .withColumn("tool_life_days", lit(None).cast("decimal(10,2)"))
        .withColumn("ri_flag", lit(None).cast("string"))
        .withColumn("pn_supersede", lit(None).cast("string"))
        .withColumn("standard_cost", lit(None).cast("decimal(10,2)"))
        .withColumn("average_cost", lit(None).cast("decimal(10,2)"))
        .withColumn("gl_company", lit(None).cast("string"))
        .withColumn("gl_expenditure", lit(None).cast("string"))
    )
    print(f"  Orphaned inventory PNs added: {orphaned_df.count()}")

    # Combine primary + overrides + orphaned inventory PNs
    gold_df = primary_df.unionByName(overrides_new).unionByName(orphaned_df)

    # SCD Type 1 MERGE
    gold_df.createOrReplaceTempView("source_dim_part")
    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_dim_part AS source
        ON target.pn = source.pn
        WHEN MATCHED THEN UPDATE SET
            target.dim_part_key = source.dim_part_key,
            target.pn_description = source.pn_description,
            target.category = source.category,
            target.sub_category = source.sub_category,
            target.expenditure = source.expenditure,
            target.stock_uom = source.stock_uom,
            target.shelf_life_flag = source.shelf_life_flag,
            target.shelf_life_days = source.shelf_life_days,
            target.tool_calibration_flag = source.tool_calibration_flag,
            target.tool_life_days = source.tool_life_days,
            target.ri_flag = source.ri_flag,
            target.pn_supersede = source.pn_supersede,
            target.standard_cost = source.standard_cost,
            target.average_cost = source.average_cost,
            target.gl_company = source.gl_company,
            target.gl_expenditure = source.gl_expenditure
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ dim_part: {count} rows")
    return count

# COMMAND ----------

def merge_dim_aircraft():
    """Merge dim_aircraft from Silver transaction + defect tables (SCD Type 1)."""
    target_table = get_gold_table("qx_ppmtx_gold_dim_aircraft")
    source1 = get_silver_table("qx_ppmtx_ac_pn_transaction_history")
    source2 = get_silver_table("qx_ppmtx_defect_report")

    print(f"Merging: {target_table}")

    # Get distinct aircraft from both sources
    ac_df = (
        spark.table(source1).select("ac")
        .union(spark.table(source2).select("ac"))
        .filter(col("ac").isNotNull())
        .dropDuplicates(["ac"])
    )

    # Generate Gold columns
    gold_df = (
        ac_df
        .withColumn("dim_aircraft_key", F.abs(F.hash(col("ac"))).cast("bigint"))
        .withColumn("aircraft_type", lit("E175"))
        .select("dim_aircraft_key", "ac", "aircraft_type")
    )

    # SCD Type 1 MERGE
    gold_df.createOrReplaceTempView("source_dim_aircraft")
    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_dim_aircraft AS source
        ON target.ac = source.ac
        WHEN MATCHED THEN UPDATE SET
            target.dim_aircraft_key = source.dim_aircraft_key,
            target.aircraft_type = source.aircraft_type
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ dim_aircraft: {count} rows")
    return count

# COMMAND ----------

def merge_dim_station():
    """Merge dim_station from Silver transaction + inventory tables (SCD Type 1)."""
    target_table = get_gold_table("qx_ppmtx_gold_dim_station")
    source1 = get_silver_table("qx_ppmtx_ac_pn_transaction_history")
    source2 = get_silver_table("qx_ppmtx_pn_inventory_detail")

    print(f"Merging: {target_table}")

    # Get distinct stations from transaction history and inventory
    station_df = (
        spark.table(source1).select(col("station").alias("station_code"))
        .union(spark.table(source2).select(col("location").alias("station_code")))
        .filter(col("station_code").isNotNull())
        .filter(col("station_code") != "")
        .dropDuplicates(["station_code"])
    )

    # Generate Gold columns
    gold_df = (
        station_df
        .withColumn("dim_station_key", F.abs(F.hash(col("station_code"))).cast("bigint"))
        .withColumn("station_name", col("station_code"))  # Station name = code initially
        .select("dim_station_key", "station_code", "station_name")
    )

    # SCD Type 1 MERGE
    gold_df.createOrReplaceTempView("source_dim_station")
    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_dim_station AS source
        ON target.station_code = source.station_code
        WHEN MATCHED THEN UPDATE SET
            target.dim_station_key = source.dim_station_key,
            target.station_name = source.station_name
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ dim_station: {count} rows")
    return count

# COMMAND ----------

def merge_dim_ata_chapter():
    """Merge dim_ata_chapter from Silver defect + transaction tables (SCD Type 1)."""
    target_table = get_gold_table("qx_ppmtx_gold_dim_ata_chapter")
    source1 = get_silver_table("qx_ppmtx_defect_report")
    source2 = get_silver_table("qx_ppmtx_ac_pn_transaction_history")

    print(f"Merging: {target_table}")

    # Get distinct chapter/section/paragraph combinations
    # Coalesce NULLs to 0 since section/paragraph are part of composite PK (NOT NULL)
    ata_df = (
        spark.table(source1).select("chapter", "section", "paragraph")
        .union(spark.table(source2).select("chapter", "section", "paragraph"))
        .filter(col("chapter").isNotNull())
        .withColumn("section", F.coalesce(col("section"), lit(0)))
        .withColumn("paragraph", F.coalesce(col("paragraph"), lit(0)))
        .dropDuplicates(["chapter", "section", "paragraph"])
    )

    # Generate Gold columns with ATA chapter descriptions
    gold_df = (
        ata_df
        .withColumn(
            "dim_ata_chapter_key",
            F.abs(F.hash(concat_ws("||", col("chapter"), col("section"), col("paragraph")))).cast("bigint")
        )
        .withColumn(
            "chapter_description",
            F.when(col("chapter") == 49, lit("Auxiliary Power Unit"))
            .when(col("chapter") == 70, lit("Standard Practices - Engine"))
            .when(col("chapter") == 71, lit("Power Plant"))
            .when(col("chapter") == 72, lit("Engine"))
            .when(col("chapter") == 73, lit("Engine Fuel and Control"))
            .when(col("chapter") == 74, lit("Ignition"))
            .when(col("chapter") == 75, lit("Air"))
            .when(col("chapter") == 76, lit("Engine Controls"))
            .when(col("chapter") == 77, lit("Engine Indicating"))
            .when(col("chapter") == 78, lit("Exhaust"))
            .when(col("chapter") == 79, lit("Oil"))
            .when(col("chapter") == 80, lit("Starting"))
            .otherwise(F.concat(lit("ATA "), col("chapter").cast("string")))
        )
        .select("dim_ata_chapter_key", "chapter", "section", "paragraph", "chapter_description")
    )

    # SCD Type 1 MERGE
    gold_df.createOrReplaceTempView("source_dim_ata_chapter")
    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_dim_ata_chapter AS source
        ON target.chapter = source.chapter
           AND target.section = source.section
           AND target.paragraph = source.paragraph
        WHEN MATCHED THEN UPDATE SET
            target.dim_ata_chapter_key = source.dim_ata_chapter_key,
            target.chapter_description = source.chapter_description
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ dim_ata_chapter: {count} rows")
    return count

# COMMAND ----------

def merge_dim_date():
    """Populate dim_date with generated calendar dates."""
    target_table = get_gold_table("qx_ppmtx_gold_dim_date")

    print(f"Merging: {target_table}")

    # Check if already populated
    existing_count = spark.table(target_table).count()
    if existing_count > 0:
        print(f"  ⏭ dim_date already populated: {existing_count} rows")
        return existing_count

    # Generate date range 2015-01-01 to 2030-12-31
    date_df = spark.sql("""
        SELECT explode(sequence(DATE'2015-01-01', DATE'2030-12-31', INTERVAL 1 DAY)) AS calendar_date
    """)

    gold_df = (
        date_df
        .withColumn("dim_date_key", F.date_format(col("calendar_date"), "yyyyMMdd").cast("int"))
        .withColumn("year", F.year(col("calendar_date")))
        .withColumn("quarter", F.quarter(col("calendar_date")))
        .withColumn("month", F.month(col("calendar_date")))
        .withColumn("week_of_year", F.weekofyear(col("calendar_date")))
        .withColumn("day_of_month", F.dayofmonth(col("calendar_date")))
        .withColumn("day_name", F.date_format(col("calendar_date"), "EEEE"))
        .withColumn("month_name", F.date_format(col("calendar_date"), "MMMM"))
        .select(
            "dim_date_key", "calendar_date", "year", "quarter",
            "month", "week_of_year", "day_of_month", "day_name", "month_name"
        )
    )

    gold_df.write.mode("append").saveAsTable(target_table)

    count = spark.table(target_table).count()
    print(f"  ✓ dim_date: {count} rows")
    return count

# COMMAND ----------

# MAGIC %md
# MAGIC ## Fact Merge Functions

# COMMAND ----------

def merge_fact_component_removal():
    """Merge fact_component_removal from Silver transaction history."""
    source_table = get_silver_table("qx_ppmtx_ac_pn_transaction_history")
    target_table = get_gold_table("qx_ppmtx_gold_fact_component_removal")
    dim_part_table = get_gold_table("qx_ppmtx_gold_dim_part")
    dim_aircraft_table = get_gold_table("qx_ppmtx_gold_dim_aircraft")
    dim_station_table = get_gold_table("qx_ppmtx_gold_dim_station")
    dim_ata_table = get_gold_table("qx_ppmtx_gold_dim_ata_chapter")

    print(f"Merging: {target_table}")

    # Read and deduplicate Silver
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["transaction", "transaction_item"])
    )

    # Load dimension lookup tables
    dim_part = spark.table(dim_part_table).select("dim_part_key", "pn")
    dim_ac = spark.table(dim_aircraft_table).select("dim_aircraft_key", "ac")
    dim_station = spark.table(dim_station_table).select("dim_station_key", "station_code")
    dim_ata = spark.table(dim_ata_table).select("dim_ata_chapter_key", "chapter", "section", "paragraph")

    # Join dimensions and build Gold columns
    gold_df = (
        silver_df
        .join(dim_part, silver_df["pn"] == dim_part["pn"], "left")
        .join(dim_ac, silver_df["ac"] == dim_ac["ac"], "left")
        .join(dim_station, silver_df["station"] == dim_station["station_code"], "left")
        .join(
            dim_ata,
            (silver_df["chapter"] == dim_ata["chapter"]) &
            (F.coalesce(silver_df["section"], lit(0)) == dim_ata["section"]) &
            (F.coalesce(silver_df["paragraph"], lit(0)) == dim_ata["paragraph"]),
            "left"
        )
        .withColumn(
            "fact_component_removal_key",
            F.xxhash64(concat_ws("||", silver_df["transaction"], silver_df["transaction_item"].cast("string")))
        )
        .withColumn(
            "transaction_date_key",
            F.when(
                silver_df["transaction_date"].isNotNull(),
                F.date_format(silver_df["transaction_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .select(
            "fact_component_removal_key",
            col("dim_part_key"),
            col("dim_aircraft_key"),
            col("dim_station_key"),
            col("dim_ata_chapter_key"),
            col("transaction_date_key"),
            silver_df["transaction"],
            silver_df["transaction_item"],
            silver_df["transaction_type"],
            silver_df["transaction_type_control"],
            silver_df["sn"],
            silver_df["nha_pn"],
            silver_df["nha_sn"],
            silver_df["position"],
            silver_df["reason_category"],
            silver_df["schedule_category"],
            silver_df["hours_installed"],
            silver_df["minutes_installed"],
            silver_df["cycles_installed"],
            silver_df["days_installed"],
            silver_df["qty"],
            silver_df["defect_type"],
            silver_df["defect"],
            silver_df["wo"],
            silver_df["tag_no"],
            silver_df["removal_reason"],
            silver_df["status"],
        )
    )

    # MERGE
    gold_df.createOrReplaceTempView("source_fact_component_removal")
    merge_cols = list(gold_df.columns)
    update_set = ", ".join([f"target.`{c}` = source.`{c}`" for c in merge_cols])

    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_fact_component_removal AS source
        ON target.transaction = source.transaction
           AND target.transaction_item = source.transaction_item
        WHEN MATCHED THEN UPDATE SET {update_set}
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ fact_component_removal: {count} rows")
    return count

# COMMAND ----------

def merge_fact_defect():
    """Merge fact_defect from Silver defect_report."""
    source_table = get_silver_table("qx_ppmtx_defect_report")
    target_table = get_gold_table("qx_ppmtx_gold_fact_defect")
    dim_aircraft_table = get_gold_table("qx_ppmtx_gold_dim_aircraft")
    dim_ata_table = get_gold_table("qx_ppmtx_gold_dim_ata_chapter")

    print(f"Merging: {target_table}")

    # Read and deduplicate Silver
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["defect_type", "defect", "defect_item"])
    )

    # Load dimension lookups
    dim_ac = spark.table(dim_aircraft_table).select("dim_aircraft_key", "ac")
    dim_ata = spark.table(dim_ata_table).select("dim_ata_chapter_key", "chapter", "section", "paragraph")

    # Join and build Gold columns
    gold_df = (
        silver_df
        .join(dim_ac, silver_df["ac"] == dim_ac["ac"], "left")
        .join(
            dim_ata,
            (silver_df["chapter"] == dim_ata["chapter"]) &
            (F.coalesce(silver_df["section"], lit(0)) == dim_ata["section"]) &
            (F.coalesce(silver_df["paragraph"], lit(0)) == dim_ata["paragraph"]),
            "left"
        )
        .withColumn(
            "fact_defect_key",
            F.xxhash64(concat_ws("||", silver_df["defect_type"], silver_df["defect"], silver_df["defect_item"].cast("string")))
        )
        .withColumn(
            "reported_date_key",
            F.when(
                silver_df["reported_date"].isNotNull(),
                F.date_format(silver_df["reported_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .withColumn(
            "resolved_date_key",
            F.when(
                silver_df["resolved_date"].isNotNull(),
                F.date_format(silver_df["resolved_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .select(
            "fact_defect_key",
            col("dim_aircraft_key"),
            col("dim_ata_chapter_key"),
            col("reported_date_key"),
            col("resolved_date_key"),
            silver_df["defect_type"],
            silver_df["defect"],
            silver_df["defect_item"],
            silver_df["status"],
            silver_df["defect_description"],
            silver_df["defect_category"],
            silver_df["resolution_description"],
            silver_df["resolution_category"],
            silver_df["delay"],
            silver_df["delays_hours"],
            silver_df["delay_minutes"],
            silver_df["cancellation"],
            silver_df["i_f_s_d"],
            silver_df["fuel"],
            silver_df["mel"],
            silver_df["mel_number"],
            silver_df["defer"],
            silver_df["fault_confirm"],
            silver_df["wo"],
            silver_df["flight"],
        )
    )

    # MERGE
    gold_df.createOrReplaceTempView("source_fact_defect")
    merge_cols = list(gold_df.columns)
    update_set = ", ".join([f"target.`{c}` = source.`{c}`" for c in merge_cols])

    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_fact_defect AS source
        ON target.defect_type = source.defect_type
           AND target.defect = source.defect
           AND target.defect_item = source.defect_item
        WHEN MATCHED THEN UPDATE SET {update_set}
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ fact_defect: {count} rows")
    return count

# COMMAND ----------

def merge_fact_defect_delay():
    """Merge fact_defect_delay from Silver defect_report_delay.

    This is the authoritative per-event source for delay minutes and
    cancellation counts — NOT the rolled-up delay/cancellation columns on
    fact_defect, which only reflect the last-known state per defect and
    undercount/miss delay events tracked at this finer grain.
    """
    source_table = get_silver_table("qx_ppmtx_defect_report_delay")
    target_table = get_gold_table("qx_ppmtx_gold_fact_defect_delay")
    dim_aircraft_table = get_gold_table("qx_ppmtx_gold_dim_aircraft")

    print(f"Merging: {target_table}")

    # Read and deduplicate Silver (id is unique per row, but guard against
    # any accidental bronze duplicates the same way other merges do).
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["id"])
    )

    # Load dimension lookup
    dim_ac = spark.table(dim_aircraft_table).select("dim_aircraft_key", "ac")

    # Join and build Gold columns
    gold_df = (
        silver_df
        .join(dim_ac, silver_df["ac"] == dim_ac["ac"], "left")
        .withColumn("fact_defect_delay_key", silver_df["id"].cast("long"))
        .withColumn(
            "delay_date_key",
            F.when(
                silver_df["delay_date"].isNotNull(),
                F.date_format(silver_df["delay_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .select(
            "fact_defect_delay_key",
            col("dim_aircraft_key"),
            col("delay_date_key"),
            silver_df["defect_type"],
            silver_df["defect"],
            silver_df["defect_item"],
            silver_df["delay_item"],
            silver_df["delay_type"],
            silver_df["delay_hour"],
            silver_df["delay_minutes"],
            silver_df["cancellation"],
            silver_df["canx"],
            silver_df["delay_reason"],
            silver_df["delay_code"],
            silver_df["flight"],
            silver_df["station"],
            silver_df["destination"],
        )
    )

    # MERGE
    gold_df.createOrReplaceTempView("source_fact_defect_delay")
    merge_cols = list(gold_df.columns)
    update_set = ", ".join([f"target.`{c}` = source.`{c}`" for c in merge_cols])

    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_fact_defect_delay AS source
        ON target.fact_defect_delay_key = source.fact_defect_delay_key
        WHEN MATCHED THEN UPDATE SET {update_set}
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ fact_defect_delay: {count} rows")
    return count

# COMMAND ----------

def merge_bridge_defect_part():
    """Merge bridge_defect_part from Silver defect_report_pn."""
    source_table = get_silver_table("qx_ppmtx_defect_report_pn")
    target_table = get_gold_table("qx_ppmtx_gold_bridge_defect_part")
    dim_part_table = get_gold_table("qx_ppmtx_gold_dim_part")

    print(f"Merging: {target_table}")

    # Read and deduplicate Silver
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["defect_type", "defect", "defect_item", "item"])
    )

    # Load dimension lookup
    dim_part = spark.table(dim_part_table).select("dim_part_key", "pn")

    # Join and build Gold columns
    gold_df = (
        silver_df
        .join(dim_part, silver_df["pn"] == dim_part["pn"], "left")
        .withColumn(
            "bridge_defect_part_key",
            F.abs(F.hash(concat_ws("||",
                silver_df["defect_type"],
                silver_df["defect"],
                silver_df["defect_item"].cast("string"),
                silver_df["item"].cast("string")
            ))).cast("bigint")
        )
        .select(
            "bridge_defect_part_key",
            col("dim_part_key"),
            silver_df["defect_type"],
            silver_df["defect"],
            silver_df["defect_item"],
            silver_df["item"],
            silver_df["qty"],
            silver_df["qty_reserved"],
            silver_df["spare"],
            silver_df["ipc"],
            silver_df["reserved"],
        )
    )

    # MERGE
    gold_df.createOrReplaceTempView("source_bridge_defect_part")
    merge_cols = [c for c in gold_df.columns if c != "bridge_defect_part_key"]
    update_set = ", ".join([f"target.`{c}` = source.`{c}`" for c in merge_cols])

    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_bridge_defect_part AS source
        ON target.defect_type = source.defect_type
           AND target.defect = source.defect
           AND target.defect_item = source.defect_item
           AND target.item = source.item
        WHEN MATCHED THEN UPDATE SET {update_set}
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ bridge_defect_part: {count} rows")
    return count


# COMMAND ----------

def merge_bridge_part_interchangeable():
    """Merge bridge_part_interchangeable from Silver two-way + one-way sources.

    Directed-pair bridge (base pn -> interchangeable pn):
      * two-way source (qx_ppmtx_pn_interchangeable): emit BOTH directions
      * one-way source (qx_ppmtx_pn_interchg_one_way): emit base->alt ONLY
    Self-pairs are dropped. Each directed pair is deduped, preferring two_way
    over one_way (then most recently modified). Both PNs are LEFT-joined to
    dim_part; the alternate may not exist in pn_master, so its key is nullable.
    """
    two_way_table = get_silver_table("qx_ppmtx_pn_interchangeable")
    one_way_table = get_silver_table("qx_ppmtx_pn_interchg_one_way")
    target_table = get_gold_table("qx_ppmtx_gold_bridge_part_interchangeable")
    dim_part_table = get_gold_table("qx_ppmtx_gold_dim_part")

    print(f"Merging: {target_table}")

    def _norm(df):
        # Normalize the PN key columns (trim) and drop self / empty pairs.
        return (
            df.withColumn("pn", F.trim(col("pn")))
              .withColumn("pn_interchangeable", F.trim(col("pn_interchangeable")))
              .filter(col("pn").isNotNull() & col("pn_interchangeable").isNotNull())
              .filter(F.length(col("pn")) > 0)
              .filter(F.length(col("pn_interchangeable")) > 0)
              .filter(col("pn") != col("pn_interchangeable"))
        )

    # ── Two-way: both directions ───────────────────────────────────────
    tw = _norm(spark.table(two_way_table))
    tw_fwd = tw.select(
        col("pn"), col("pn_interchangeable"),
        lit("two_way").alias("interchange_class"),
        col("interchangeable_type"), col("prefer"),
        col("manufacturer"), col("vendor"), col("status").alias("source_status"),
        col("modified_date"),
    )
    tw_rev = tw.select(
        col("pn_interchangeable").alias("pn"), col("pn").alias("pn_interchangeable"),
        lit("two_way").alias("interchange_class"),
        col("interchangeable_type"), col("prefer"),
        col("manufacturer"), col("vendor"), col("status").alias("source_status"),
        col("modified_date"),
    )

    # ── One-way: stated direction only ─────────────────────────────────
    ow = _norm(spark.table(one_way_table))
    ow_fwd = ow.select(
        col("pn"), col("pn_interchangeable"),
        lit("one_way").alias("interchange_class"),
        col("interchangeable_type"), col("prefer"),
        lit(None).cast("string").alias("manufacturer"),
        col("vendor"), lit(None).cast("string").alias("source_status"),
        col("modified_date"),
    )

    pairs = tw_fwd.unionByName(tw_rev).unionByName(ow_fwd)

    # Dedupe per directed pair: prefer two_way, then most recently modified.
    dedup_win = Window.partitionBy("pn", "pn_interchangeable").orderBy(
        F.when(col("interchange_class") == "two_way", 0).otherwise(1).asc(),
        col("modified_date").desc_nulls_last(),
    )
    deduped = (
        pairs.withColumn("_rn", row_number().over(dedup_win))
             .filter(col("_rn") == 1)
             .drop("_rn")
    )

    # Resolve both sides to dim_part keys.
    dim_base = spark.table(dim_part_table).select(
        col("dim_part_key"), col("pn").alias("_base_pn")
    )
    dim_alt = spark.table(dim_part_table).select(
        col("dim_part_key").alias("dim_part_key_interchangeable"),
        col("pn").alias("_alt_pn"),
    )

    gold_df = (
        deduped
        .join(dim_base, deduped["pn"] == dim_base["_base_pn"], "left")
        .join(dim_alt, deduped["pn_interchangeable"] == dim_alt["_alt_pn"], "left")
        .withColumn(
            "bridge_part_interchangeable_key",
            F.xxhash64(concat_ws("||", col("pn"), col("pn_interchangeable"))),
        )
        .select(
            "bridge_part_interchangeable_key",
            "dim_part_key",
            "dim_part_key_interchangeable",
            "pn",
            "pn_interchangeable",
            "interchange_class",
            "interchangeable_type",
            "prefer",
            "manufacturer",
            "vendor",
            "source_status",
            "modified_date",
        )
    )

    # MERGE on the directed natural pair.
    gold_df.createOrReplaceTempView("source_bridge_part_interchangeable")
    merge_cols = [c for c in gold_df.columns if c not in ("pn", "pn_interchangeable")]
    update_set = ", ".join([f"target.`{c}` = source.`{c}`" for c in merge_cols])

    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_bridge_part_interchangeable AS source
        ON target.pn = source.pn
           AND target.pn_interchangeable = source.pn_interchangeable
        WHEN MATCHED THEN UPDATE SET {update_set}
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ bridge_part_interchangeable: {count} rows")
    return count

# COMMAND ----------

def merge_fact_inventory_transaction():
    """Merge fact_inventory_transaction from Silver inventory_history."""
    source_table = get_silver_table("qx_ppmtx_pn_inventory_history")
    target_table = get_gold_table("qx_ppmtx_gold_fact_inventory_transaction")
    dim_part_table = get_gold_table("qx_ppmtx_gold_dim_part")
    dim_aircraft_table = get_gold_table("qx_ppmtx_gold_dim_aircraft")
    dim_station_table = get_gold_table("qx_ppmtx_gold_dim_station")

    print(f"Merging: {target_table}")

    # Read and deduplicate Silver
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["transaction_no", "batch"])
    )

    # Load dimension lookups
    dim_part = spark.table(dim_part_table).select("dim_part_key", "pn")
    dim_ac = spark.table(dim_aircraft_table).select("dim_aircraft_key", "ac")
    dim_station = spark.table(dim_station_table).select("dim_station_key", "station_code")

    # Join and build Gold columns
    gold_df = (
        silver_df
        .join(dim_part, silver_df["pn"] == dim_part["pn"], "left")
        .join(dim_ac, silver_df["ac"] == dim_ac["ac"], "left")
        .join(dim_station, silver_df["location"] == dim_station["station_code"], "left")
        .withColumn(
            "fact_inventory_transaction_key",
            F.xxhash64(concat_ws("||", silver_df["transaction_no"].cast("string"), silver_df["batch"].cast("string")))
        )
        .withColumn(
            "transaction_date_key",
            F.when(
                silver_df["modified_date"].isNotNull(),
                F.date_format(silver_df["modified_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .select(
            "fact_inventory_transaction_key",
            col("dim_part_key"),
            col("dim_aircraft_key"),
            col("dim_station_key"),
            col("transaction_date_key"),
            silver_df["transaction_no"],
            silver_df["batch"],
            silver_df["transaction_type"],
            silver_df["sn"],
            silver_df["condition"],
            silver_df["qty"],
            silver_df["order_type"],
            silver_df["order_no"],
            silver_df["wo"],
        )
    )

    # MERGE
    gold_df.createOrReplaceTempView("source_fact_inv_txn")
    merge_cols = list(gold_df.columns)
    update_set = ", ".join([f"target.`{c}` = source.`{c}`" for c in merge_cols])

    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_fact_inv_txn AS source
        ON target.transaction_no = source.transaction_no
           AND target.batch = source.batch
        WHEN MATCHED THEN UPDATE SET {update_set}
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ fact_inventory_transaction: {count} rows")
    return count

# COMMAND ----------

def merge_fact_inventory_snapshot():
    """Merge fact_inventory_snapshot from Silver inventory_detail (periodic snapshot)."""
    source_table = get_silver_table("qx_ppmtx_pn_inventory_detail")
    target_table = get_gold_table("qx_ppmtx_gold_fact_inventory_snapshot")
    dim_part_table = get_gold_table("qx_ppmtx_gold_dim_part")
    dim_aircraft_table = get_gold_table("qx_ppmtx_gold_dim_aircraft")
    dim_station_table = get_gold_table("qx_ppmtx_gold_dim_station")

    print(f"Merging: {target_table}")

    # Read and deduplicate Silver (one row per batch)
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["batch"])
    )

    # Load dimension lookups
    dim_part = spark.table(dim_part_table).select("dim_part_key", "pn")
    dim_ac = spark.table(dim_aircraft_table).select("dim_aircraft_key", "ac")
    dim_station = spark.table(dim_station_table).select("dim_station_key", "station_code")

    # Join and build Gold columns
    gold_df = (
        silver_df
        .join(dim_part, silver_df["pn"] == dim_part["pn"], "left")
        .join(dim_ac, silver_df["installed_ac"] == dim_ac["ac"], "left")
        .join(dim_station, silver_df["location"] == dim_station["station_code"], "left")
        .withColumn(
            "fact_inventory_snapshot_key",
            F.xxhash64(silver_df["batch"].cast("string"))
        )
        .withColumn(
            "snapshot_date_key",
            F.when(
                silver_df["modified_date"].isNotNull(),
                F.date_format(silver_df["modified_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .select(
            "fact_inventory_snapshot_key",
            col("dim_part_key"),
            col("dim_aircraft_key"),
            col("dim_station_key"),
            col("snapshot_date_key"),
            silver_df["batch"],
            silver_df["sn"],
            silver_df["nha_pn"],
            silver_df["nha_sn"],
            silver_df["condition"],
            silver_df["owner"],
            silver_df["unit_cost"],
            silver_df["currency"],
            silver_df["location"],
            silver_df["installed_ac"],
            silver_df["installed_position"],
            silver_df["bin"],
        )
    )

    # Periodic snapshot: truncate and insert (preserves Gold table schema)
    spark.sql(f"TRUNCATE TABLE {target_table}")
    gold_df.write.mode("append").insertInto(target_table)

    count = spark.table(target_table).count()
    print(f"  ✓ fact_inventory_snapshot: {count} rows")
    return count

# COMMAND ----------

def merge_fact_inventory_control():
    """Merge fact_inventory_control from Silver inventory_control (accumulating snapshot)."""
    source_table = get_silver_table("qx_ppmtx_pn_inventory_control")
    target_table = get_gold_table("qx_ppmtx_gold_fact_inventory_control")
    dim_part_table = get_gold_table("qx_ppmtx_gold_dim_part")

    print(f"Merging: {target_table}")

    # Read and deduplicate Silver
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["pn", "sn", "control"])
    )

    # Load dimension lookup
    dim_part = spark.table(dim_part_table).select("dim_part_key", "pn")

    # Join and build Gold columns with derived remaining measures
    gold_df = (
        silver_df
        .join(dim_part, silver_df["pn"] == dim_part["pn"], "left")
        .withColumn(
            "fact_inventory_control_key",
            F.xxhash64(concat_ws("||", silver_df["pn"], silver_df["sn"], silver_df["control"]))
        )
        .withColumn(
            "schedule_date_key",
            F.when(
                silver_df["schedule_date"].isNotNull(),
                F.date_format(silver_df["schedule_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .withColumn(
            "reset_date_key",
            F.when(
                silver_df["reset_date"].isNotNull(),
                F.date_format(silver_df["reset_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .withColumn("remaining_hours", col("schedule_hours") - col("actual_hours"))
        .withColumn("remaining_cycles", col("schedule_cycles") - col("actual_cycles"))
        .withColumn("remaining_days", col("schedule_days") - col("actual_days"))
        .select(
            "fact_inventory_control_key",
            col("dim_part_key"),
            col("schedule_date_key"),
            col("reset_date_key"),
            silver_df["pn"],
            silver_df["sn"],
            silver_df["control"],
            silver_df["schedule_hours"],
            silver_df["schedule_cycles"],
            silver_df["schedule_days"],
            silver_df["actual_hours"],
            silver_df["actual_minutes"],
            silver_df["actual_cycles"],
            silver_df["actual_days"],
            col("remaining_hours"),
            col("remaining_cycles"),
            col("remaining_days"),
        )
    )

    # MERGE (accumulating snapshot — update existing, insert new)
    gold_df.createOrReplaceTempView("source_fact_inv_control")
    merge_cols = list(gold_df.columns)
    update_set = ", ".join([f"target.`{c}` = source.`{c}`" for c in merge_cols])

    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_fact_inv_control AS source
        ON target.pn = source.pn
           AND target.sn = source.sn
           AND target.control = source.control
        WHEN MATCHED THEN UPDATE SET {update_set}
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ fact_inventory_control: {count} rows")
    return count

# COMMAND ----------

def merge_engine_live_times():
    """Reconstruct LIVE engine TSN/TSC from bronze prod flight log + component
    transaction history (airframe cumulative-counter delta over each on-wing
    period). See n_archibald_ppmtx_dab/skills/trax-live-times-reconstruction.
    Full-refresh via INSERT OVERWRITE so the table's declared PRIMARY KEY and CDF
    (required by the Lakebase synced table qx_ppmtx_synced_gold_engine_live_times)
    are preserved across runs."""
    target_table = get_gold_table("qx_ppmtx_gold_engine_live_times")
    txn = f"{bronze_catalog}.{bronze_schema}.qx_trax_ac_pn_transaction_history"
    flt = f"{bronze_catalog}.{bronze_schema}.qx_trax_ac_actual_flights"

    print(f"Merging: {target_table}")

    spark.sql(f"""
        CREATE TABLE IF NOT EXISTS {target_table} (
            engine_sn STRING NOT NULL,
            pn STRING,
            live_tsn INT,
            live_tsc INT,
            on_wing_periods INT,
            as_of_date DATE,
            computed_at TIMESTAMP,
            CONSTRAINT pk_engine_live_times PRIMARY KEY (engine_sn)
        ) TBLPROPERTIES (delta.enableChangeDataFeed = true)
    """)

    spark.sql(f"""
        INSERT OVERWRITE TABLE {target_table}
        WITH ev AS (
          SELECT DISTINCT sn, pn, ac,
            CASE WHEN transaction_type='REMOVE' THEN 'END' ELSE 'START' END AS kind,
            CAST(transaction_date AS DATE) AS d
          FROM {txn}
          WHERE pn LIKE 'CF34-8E5G%' AND sn IS NOT NULL AND ac IS NOT NULL
        ),
        ordered AS (
          SELECT sn, pn, ac, kind, d,
            LEAD(d) OVER (PARTITION BY sn ORDER BY d, CASE WHEN kind='END' THEN 0 ELSE 1 END) AS next_d
          FROM ev
        ),
        periods AS (
          SELECT sn, pn, ac AS tail, d AS s, COALESCE(next_d, DATE_ADD(CURRENT_DATE(), 1)) AS e
          FROM ordered WHERE kind = 'START'
        ),
        per_period AS (
          SELECT p.sn, MAX(p.pn) AS pn,
            MAX(f.total_ac_flight_hours) - MIN(f.total_ac_flight_hours) AS hrs,
            MAX(f.total_ac_cycles)       - MIN(f.total_ac_cycles)       AS cyc
          FROM periods p
          JOIN {flt} f ON f.ac = p.tail AND f.void <> 'Y'
                     AND f.flight_date >= p.s AND f.flight_date < p.e
          GROUP BY p.sn, p.tail, p.s, p.e
        )
        SELECT sn AS engine_sn,
               MAX(pn) AS pn,
               CAST(ROUND(SUM(hrs)) AS INT) AS live_tsn,
               CAST(ROUND(SUM(cyc)) AS INT) AS live_tsc,
               CAST(COUNT(*) AS INT) AS on_wing_periods,
               CURRENT_DATE() AS as_of_date,
               CURRENT_TIMESTAMP() AS computed_at
        FROM per_period GROUP BY sn
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ engine_live_times: {count} rows")
    return count

# COMMAND ----------

def merge_engine_tshsi():
    """Reconstruct LIVE engine TSHSI (Time Since Heavy Shop / HSR) for the whole
    CF34-8E5 fleet — the core input to the Engine Removal Plan.

    TSHSI = airframe flight-hours accumulated since the engine's LAST HSR / soft-
    time reset. TRAX stores this as control='RS-SOFT' in inventory_control, but the
    frozen `actual_hours` is zeroed at the reset and never re-posted (the same
    frozen-posting bug documented in skills/trax-live-times-reconstruction). So the
    live value must be reconstructed: sum the airframe cumulative-counter delta over
    every on-wing period, with each period clipped to START at the RS-SOFT reset
    date. This differs from merge_engine_live_times (which anchors on original
    install = TSN) and from merge_part_live_tso (which anchors on the TSO reset) —
    the anchor here is the RS-SOFT reset specifically.

    Validated against the manual Engine Removal Plan HSR Data export: median abs
    error 33 hrs, all 96 in-service engines within 50 hrs (see session validation).

    Engines currently off-wing (last event = REMOVE) with no on-wing period since
    their reset return tshsi = 0 (freshly overhauled / in shop) — the removal-plan
    author overwrites these manually, consistent with the Word SOP.

    Full-refresh via INSERT OVERWRITE so the declared PRIMARY KEY + CDF (required by
    the Lakebase synced table qx_ppmtx_synced_gold_engine_tshsi) are preserved."""
    try:
        target_table = get_gold_table("qx_ppmtx_gold_engine_tshsi")
        inv = get_gold_table("qx_ppmtx_gold_fact_inventory_control")
        snap = get_gold_table("qx_ppmtx_gold_fact_inventory_snapshot")
        dpart = get_gold_table("qx_ppmtx_gold_dim_part")
        plt = get_gold_table("qx_ppmtx_gold_part_live_times")
        txn = f"{bronze_catalog}.{bronze_schema}.qx_trax_ac_pn_transaction_history"
        flt = f"{bronze_catalog}.{bronze_schema}.qx_trax_ac_actual_flights"

        # Authoritative LLP life-limit catalog (cycles). Kept in sync with the app's
        # LLP_LIFE_LIMITS (nathan-a-ppmtx/server/server.ts). The binding LLP per
        # engine (fewest cycles remaining) is precomputed HERE so the live removal-
        # plan endpoint only reads one synced table instead of running a heavy
        # multi-CTE self-join in Lakebase Postgres on every request.
        llp_life_limits = {
            "4114T16G02": 25000, "4118T61P01": 25000, "4129T60P02": 25000,
            "4128T91G05": 25000, "4129T40P01": 25000, "4129T50G04": 25000,
            "4129T28P05": 25000, "4124T93P04": 25000, "4124T92P02": 25000,
            "4125T30P02": 25000, "4125T22P04": 24200, "4125T37P02": 25000,
            "4125T23P04": 24100, "4124T95P03": 25000, "4118T63P02": 25000,
            "4117T16P01": 25000, "4117T13P05": 25000, "4117T17P01": 25000,
            "4118T62P01": 25000, "4117T14P02": 25000, "4117T14P03": 25000,
            "4117T18P01": 25000, "4117T15P02": 25000, "4180T27G03": 41100,
            "4180T27G07": 25000, "4129T59P02": 25000,
        }
        llp_values = ", ".join(
            f"('{pn}', {lim})" for pn, lim in llp_life_limits.items()
        )

        print(f"Merging: {target_table}")

        spark.sql(f"""
            CREATE TABLE IF NOT EXISTS {target_table} (
                engine_sn STRING NOT NULL,
                pn STRING,
                reset_date DATE,
                tshsi INT,
                hsr_target INT,
                tshsr_remaining INT,
                currently_installed BOOLEAN,
                installed_ac STRING,
                on_wing_periods INT,
                hrs_per_day DOUBLE,
                cycles_per_day DOUBLE,
                util_window_days INT,
                min_cyc_remaining INT,
                binding_llp_pn STRING,
                binding_llp_sn STRING,
                as_of_date DATE,
                computed_at TIMESTAMP,
                CONSTRAINT pk_engine_tshsi PRIMARY KEY (engine_sn)
            ) TBLPROPERTIES (delta.enableChangeDataFeed = true)
        """)

        spark.sql(f"""
            INSERT OVERWRITE TABLE {target_table} BY NAME
            WITH rs AS (
              -- Last HSR / soft-time reset per engine (the anchor for TSHSI).
              SELECT sn,
                     MAX(to_date(CAST(reset_date_key AS STRING), 'yyyyMMdd')) AS reset_d,
                     MAX(pn) AS pn
              FROM {inv}
              WHERE control = 'RS-SOFT' AND pn LIKE 'CF34-8E5G%' AND sn IS NOT NULL
              GROUP BY sn
            ),
            ev AS (
              SELECT DISTINCT sn, ac,
                CASE WHEN transaction_type='REMOVE' THEN 'END' ELSE 'START' END AS kind,
                CAST(transaction_date AS DATE) AS d
              FROM {txn}
              WHERE pn LIKE 'CF34-8E5G%' AND sn IS NOT NULL AND ac IS NOT NULL
            ),
            ordered AS (
              SELECT sn, ac, kind, d,
                LEAD(d) OVER (PARTITION BY sn ORDER BY d, CASE WHEN kind='END' THEN 0 ELSE 1 END) AS next_d
              FROM ev
            ),
            periods AS (
              SELECT sn, ac AS tail, d AS s, COALESCE(next_d, DATE_ADD(CURRENT_DATE(), 1)) AS e
              FROM ordered WHERE kind = 'START'
            ),
            clipped AS (
              -- Clip each on-wing window to begin no earlier than the HSR reset.
              SELECT p.sn, p.tail, GREATEST(p.s, rs.reset_d) AS s, p.e
              FROM periods p JOIN rs ON rs.sn = p.sn
              WHERE p.e > rs.reset_d
            ),
            per_period AS (
              SELECT c.sn,
                MAX(f.total_ac_flight_hours) - MIN(f.total_ac_flight_hours) AS hrs
              FROM clipped c
              JOIN {flt} f ON f.ac = c.tail AND f.void <> 'Y'
                         AND f.flight_date >= c.s AND f.flight_date < c.e
              GROUP BY c.sn, c.tail, c.s, c.e
            ),
            recon AS (
              SELECT sn,
                     CAST(ROUND(SUM(hrs)) AS INT) AS tshsi,
                     CAST(COUNT(*) AS INT) AS on_wing_periods
              FROM per_period GROUP BY sn
            ),
            last_ev AS (
              SELECT sn, ac, kind,
                ROW_NUMBER() OVER (
                  PARTITION BY sn
                  ORDER BY d DESC, CASE WHEN kind='END' THEN 0 ELSE 1 END DESC
                ) AS rn
              FROM ev
            ),
            cur AS (
              SELECT sn, ac AS installed_ac, kind FROM last_ev WHERE rn = 1
            ),
            -- Trailing-90-day utilization on each engine's CURRENT tail, used to
            -- convert hours-to-HSR and LLP cycles-remaining into projected removal
            -- dates (date math itself is done in the app layer so removal-order
            -- scenarios can re-parameterize it cheaply). Off-wing engines have no
            -- current tail, so they get NULL rates.
            util AS (
              SELECT c.sn,
                     (MAX(f.total_ac_flight_hours) - MIN(f.total_ac_flight_hours)) AS win_hrs,
                     (MAX(f.total_ac_cycles) - MIN(f.total_ac_cycles)) AS win_cyc,
                     DATEDIFF(MAX(f.flight_date), MIN(f.flight_date)) AS win_days
              FROM cur c
              JOIN {flt} f ON f.ac = c.installed_ac AND f.void <> 'Y'
                         AND f.flight_date >= DATE_SUB(CURRENT_DATE(), 90)
              WHERE c.kind = 'START'
              GROUP BY c.sn
            ),
            -- Binding LLP per engine: among all catalogued life-limited parts
            -- anywhere under the engine, the one with the FEWEST cycles remaining
            -- (life_limit - live CSN). LLPs hang off an intermediate '{{esn}}LLPS'
            -- node whose nha_sn is the engine, so link lp -> grp (one hop up).
            -- live CSN = COALESCE(part_live_times.live_tsc, control TSN max).
            llp_limits AS (
              SELECT * FROM VALUES {llp_values} AS t(pn, life_limit)
            ),
            snap_pn AS (
              SELECT s.sn, s.nha_sn, p.pn
              FROM {snap} s
              JOIN {dpart} p ON s.dim_part_key = p.dim_part_key
            ),
            tscn AS (
              SELECT sn, MAX(actual_cycles) AS csn
              FROM {inv} WHERE control = 'TSN' AND sn IS NOT NULL
              GROUP BY sn
            ),
            llp_ranked AS (
              SELECT grp.nha_sn AS engine_sn,
                     lp.pn AS binding_llp_pn,
                     lp.sn AS binding_llp_sn,
                     (l.life_limit - COALESCE(pl.live_tsc, tscn.csn)) AS cyc_remaining,
                     ROW_NUMBER() OVER (
                       PARTITION BY grp.nha_sn
                       ORDER BY (l.life_limit - COALESCE(pl.live_tsc, tscn.csn)) ASC NULLS LAST
                     ) AS rn
              FROM snap_pn lp
              JOIN snap_pn grp ON lp.nha_sn = grp.sn
              JOIN llp_limits l ON l.pn = lp.pn
              LEFT JOIN {plt} pl ON pl.sn = lp.sn
              LEFT JOIN tscn ON tscn.sn = lp.sn
              WHERE grp.nha_sn IS NOT NULL
            ),
            llp AS (
              SELECT engine_sn,
                     CAST(ROUND(cyc_remaining) AS INT) AS min_cyc_remaining,
                     binding_llp_pn, binding_llp_sn
              FROM llp_ranked WHERE rn = 1
            )
            SELECT rs.sn AS engine_sn,
                   rs.pn,
                   rs.reset_d AS reset_date,
                   COALESCE(recon.tshsi, 0) AS tshsi,
                   15000 AS hsr_target,
                   15000 - COALESCE(recon.tshsi, 0) AS tshsr_remaining,
                   CASE WHEN cur.kind = 'START' THEN TRUE ELSE FALSE END AS currently_installed,
                   CASE WHEN cur.kind = 'START' THEN cur.installed_ac ELSE NULL END AS installed_ac,
                   COALESCE(recon.on_wing_periods, 0) AS on_wing_periods,
                   CASE WHEN util.win_days > 0 THEN util.win_hrs / util.win_days END AS hrs_per_day,
                   CASE WHEN util.win_days > 0 THEN util.win_cyc / util.win_days END AS cycles_per_day,
                   util.win_days AS util_window_days,
                   llp.min_cyc_remaining,
                   llp.binding_llp_pn,
                   llp.binding_llp_sn,
                   CURRENT_DATE() AS as_of_date,
                   CURRENT_TIMESTAMP() AS computed_at
            FROM rs
            LEFT JOIN recon ON rs.sn = recon.sn
            LEFT JOIN cur ON rs.sn = cur.sn
            LEFT JOIN util ON rs.sn = util.sn
            LEFT JOIN llp ON rs.sn = llp.engine_sn
        """)

        count = spark.table(target_table).count()
        print(f"  OK engine_tshsi: {count} rows")
        return count
    except Exception as e:
        print(f"  ERROR merge_engine_tshsi: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return 0

# COMMAND ----------

def merge_part_live_tso():
    """Reconstruct LIVE part TSO (Time Since Overhaul) from bronze prod flight log +
    component transaction history. The ERP's actual_hours (TSO) is frozen at the time
    of the part's LAST transaction event (install or remove) and does not reflect
    flight hours flown since then. So:
      - If the part's last event was a REMOVE (currently off-wing), it is not
        accumulating hours -> live_tso = baseline_tso_hours (no addition).
      - If the part's last event was an INSTALL (currently on-wing), add the
        airframe flight-hour delta for that tail from the install date to now.
    IMPORTANT: only the single most-recent on-wing period is added - NOT every
    on-wing period since the part's original overhaul/reset. Summing across all
    historical on-wing periods double/triple counts hours that are already baked
    into baseline_tso_hours (validated against TRAX: ATC57587 baseline 18411 ==
    ERP TSO 18411 after this fix, vs. 36821 with the old full-history sum).
    Full-refresh via INSERT OVERWRITE to preserve PRIMARY KEY and CDF for Lakebase sync."""
    try:
        target_table = get_gold_table("qx_ppmtx_gold_part_live_tso")
        inv = f"{catalog}.{schema}.qx_ppmtx_gold_fact_inventory_control"
        txn = f"{bronze_catalog}.{bronze_schema}.qx_trax_ac_pn_transaction_history"
        flt = f"{bronze_catalog}.{bronze_schema}.qx_trax_ac_actual_flights"

        print(f"Merging: {target_table}")

        # Create the table if it doesn't exist
        spark.sql(f"""
            CREATE TABLE IF NOT EXISTS {target_table} (
                pn STRING,
                sn STRING NOT NULL,
                reset_date DATE,
                baseline_tso_hours INT,
                flight_hours_since_reset INT,
                live_tso INT,
                on_wing_periods INT,
                as_of_date DATE,
                computed_at TIMESTAMP,
                CONSTRAINT pk_part_live_tso PRIMARY KEY (sn, pn)
            ) TBLPROPERTIES (delta.enableChangeDataFeed = true)
        """)

        spark.sql(f"""
            INSERT OVERWRITE TABLE {target_table}
            WITH inv_baseline AS (
              SELECT sn, pn, actual_hours AS baseline_tso_hours,
                     CAST(COALESCE(d.calendar_date, CURRENT_DATE()) AS DATE) AS reset_date
              FROM {inv} ic
              LEFT JOIN {catalog}.{schema}.qx_ppmtx_gold_dim_date d
                ON ic.reset_date_key = d.dim_date_key
              WHERE ic.control = 'TSO' AND sn IS NOT NULL
            ),
            ev AS (
              -- Transactions for this part SN: mark INSTALL/INT/INST as START, REMOVE as END
              SELECT DISTINCT sn, pn, ac,
                CASE WHEN transaction_type='REMOVE' THEN 'END' ELSE 'START' END AS kind,
                CAST(transaction_date AS DATE) AS d,
                transaction_date AS ts
              FROM {txn}
              WHERE sn IS NOT NULL AND ac IS NOT NULL
            ),
            last_event AS (
              -- Only the SINGLE most-recent transaction event per SN+PN determines
              -- whether the part is currently on-wing (INSTALL) or off-wing (REMOVE).
              -- PN is required: placeholder SNs (e.g. 620QXLH, 902599S) are shared across PNs.
              SELECT sn, pn, ac, kind, d,
                ROW_NUMBER() OVER (PARTITION BY sn, pn ORDER BY ts DESC) AS rn
              FROM ev
            ),
            current_state AS (
              SELECT sn, pn, ac, kind, d AS event_date
              FROM last_event WHERE rn = 1
            ),
            since_last_install AS (
              -- Airframe flight-hour delta from the most recent install to today,
              -- only for parts whose last event was an install (currently on-wing)
              SELECT cs.sn, cs.pn,
                CAST(ROUND(COALESCE(MAX(f.total_ac_flight_hours) - MIN(f.total_ac_flight_hours), 0)) AS INT) AS hrs_since_install
              FROM current_state cs
              JOIN {flt} f ON f.ac = cs.ac AND f.void <> 'Y' AND f.flight_date >= cs.event_date
              WHERE cs.kind = 'START'
              GROUP BY cs.sn, cs.pn
            )
            SELECT ib.pn,
                   ib.sn,
                   ib.reset_date,
                   ib.baseline_tso_hours,
                   COALESCE(sli.hrs_since_install, 0) AS flight_hours_since_reset,
                   ib.baseline_tso_hours + COALESCE(sli.hrs_since_install, 0) AS live_tso,
                   CASE WHEN cs.kind = 'START' THEN 1 ELSE 0 END AS on_wing_periods,
                   CURRENT_DATE() AS as_of_date,
                   CURRENT_TIMESTAMP() AS computed_at
            FROM inv_baseline ib
            LEFT JOIN current_state cs ON ib.sn = cs.sn AND ib.pn = cs.pn
            LEFT JOIN since_last_install sli ON ib.sn = sli.sn AND ib.pn = sli.pn
        """)

        count = spark.table(target_table).count()
        print(f"  OK part_live_tso: {count} rows")
        return count
    except Exception as e:
        print(f"  ERROR merge_part_live_tso: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return 0

# COMMAND ----------

def merge_part_live_times():
    """Reconstruct LIVE per-part TSN/TSC (Time Since New / cycles) for EVERY
    serialized component.

    TSN/TSC are ACCUMULATING counters that TRAX freezes at the part's most-recent
    shop/install transaction (qx_ppmtx_gold_fact_inventory_control, control='TSN');
    they do NOT advance with flight hours flown since. So — mirroring
    merge_part_live_tso — the live value is the frozen inventory_control TSN
    baseline PLUS the airframe flight-hour/cycle delta accrued since the part's
    most-recent install, and only while the part is currently on-wing (last
    transaction = install). Off-wing parts (last transaction = remove) are not
    accumulating, so live = baseline.

    The previous implementation SUMMED every historical on-wing period and omitted
    the frozen baseline entirely. Whenever a component's transaction history was
    incomplete (the common case — only the latest install is recorded,
    on_wing_periods = 1) this dropped the part's whole pre-install life and badly
    undercounted. Validated against TRAX: UNLBE666 now returns baseline 14244 +
    5972 since-install = 20216 TSN / 14173 TSC (ERP: 20219 / 14174), vs. the old
    5965 / 4815.

    For sub-components TRAX leaves with NO TSN baseline (actual_hours 0 / no row —
    the original motivation for this table), there is nothing to seed, so we fall
    back to the full on-wing-period sum to retain a best-effort total-since-new.

    See n_archibald_ppmtx_dab/skills/trax-live-times-reconstruction.
    Full-refresh via INSERT OVERWRITE to preserve PRIMARY KEY + CDF for Lakebase
    synced table qx_ppmtx_synced_gold_part_live_times."""
    try:
        target_table = get_gold_table("qx_ppmtx_gold_part_live_times")
        inv = get_gold_table("qx_ppmtx_gold_fact_inventory_control")
        txn = f"{bronze_catalog}.{bronze_schema}.qx_trax_ac_pn_transaction_history"
        flt = f"{bronze_catalog}.{bronze_schema}.qx_trax_ac_actual_flights"

        print(f"Merging: {target_table}")

        spark.sql(f"""
            CREATE TABLE IF NOT EXISTS {target_table} (
                sn STRING NOT NULL,
                pn STRING,
                live_tsn INT,
                live_tsc INT,
                on_wing_periods INT,
                as_of_date DATE,
                computed_at TIMESTAMP,
                CONSTRAINT pk_part_live_times PRIMARY KEY (sn)
            ) TBLPROPERTIES (delta.enableChangeDataFeed = true)
        """)

        spark.sql(f"""
            INSERT OVERWRITE TABLE {target_table}
            WITH inv_baseline AS (
              -- Frozen TSN/TSC counter baseline per serial (control='TSN' carries
              -- both hours and cycles). SN is not unique across PNs, so collapse to
              -- the greatest accumulated baseline for the serial.
              SELECT sn,
                     MAX(actual_hours)  AS baseline_tsn,
                     MAX(actual_cycles) AS baseline_tsc,
                     MAX(pn)            AS pn
              FROM {inv}
              WHERE control = 'TSN' AND sn IS NOT NULL
              GROUP BY sn
            ),
            base_ev AS (
              SELECT DISTINCT sn, pn, ac,
                CASE WHEN transaction_type='REMOVE' THEN 'END' ELSE 'START' END AS kind,
                CAST(transaction_date AS DATE) AS d,
                transaction_date AS ts
              FROM {txn}
              WHERE sn IS NOT NULL AND ac IS NOT NULL
            ),
            last_event AS (
              -- The single most-recent transaction decides whether the part is
              -- currently on-wing (INSTALL) or off-wing (REMOVE).
              SELECT sn, pn, ac, kind, d,
                ROW_NUMBER() OVER (PARTITION BY sn ORDER BY ts DESC) AS rn
              FROM base_ev
            ),
            current_state AS (
              SELECT sn, pn, ac, kind, d AS event_date
              FROM last_event WHERE rn = 1
            ),
            since_last_install AS (
              -- Airframe flight-hour/cycle delta from the most-recent install to
              -- today, only for parts whose last event was an install (on-wing).
              SELECT cs.sn,
                CAST(ROUND(COALESCE(MAX(f.total_ac_flight_hours) - MIN(f.total_ac_flight_hours), 0)) AS INT) AS hrs_since_install,
                CAST(ROUND(COALESCE(MAX(f.total_ac_cycles)       - MIN(f.total_ac_cycles),       0)) AS INT) AS cyc_since_install
              FROM current_state cs
              JOIN {flt} f ON f.ac = cs.ac AND f.void <> 'Y' AND f.flight_date >= cs.event_date
              WHERE cs.kind = 'START'
              GROUP BY cs.sn
            ),
            ordered AS (
              SELECT sn, pn, ac, kind, d,
                LEAD(d) OVER (PARTITION BY sn ORDER BY d, CASE WHEN kind='END' THEN 0 ELSE 1 END) AS next_d
              FROM base_ev
            ),
            periods AS (
              SELECT sn, pn, ac AS tail, d AS s, COALESCE(next_d, DATE_ADD(CURRENT_DATE(), 1)) AS e
              FROM ordered WHERE kind = 'START'
            ),
            per_period AS (
              SELECT p.sn,
                MAX(f.total_ac_flight_hours) - MIN(f.total_ac_flight_hours) AS hrs,
                MAX(f.total_ac_cycles)       - MIN(f.total_ac_cycles)       AS cyc
              FROM periods p
              JOIN {flt} f ON f.ac = p.tail AND f.void <> 'Y'
                         AND f.flight_date >= p.s AND f.flight_date < p.e
              GROUP BY p.sn, p.tail, p.s, p.e
            ),
            full_hist AS (
              -- Fallback total-since-new (full on-wing-period sum) for parts with
              -- no inventory_control TSN baseline to seed from.
              SELECT sn,
                     CAST(ROUND(SUM(hrs)) AS INT) AS full_tsn,
                     CAST(ROUND(SUM(cyc)) AS INT) AS full_tsc,
                     CAST(COUNT(*) AS INT)        AS periods_count
              FROM per_period GROUP BY sn
            ),
            base AS (
              SELECT sn FROM inv_baseline
              UNION
              SELECT sn FROM full_hist
            )
            SELECT b.sn,
                   COALESCE(ib.pn, cs.pn, fh_pn.pn) AS pn,
                   CASE
                     WHEN ib.baseline_tsn IS NOT NULL AND ib.baseline_tsn > 0
                       THEN ib.baseline_tsn + COALESCE(sli.hrs_since_install, 0)
                     ELSE COALESCE(fh.full_tsn, 0)
                   END AS live_tsn,
                   CASE
                     WHEN ib.baseline_tsc IS NOT NULL AND ib.baseline_tsc > 0
                       THEN ib.baseline_tsc + COALESCE(sli.cyc_since_install, 0)
                     ELSE COALESCE(fh.full_tsc, 0)
                   END AS live_tsc,
                   COALESCE(fh.periods_count, CASE WHEN cs.kind = 'START' THEN 1 ELSE 0 END) AS on_wing_periods,
                   CURRENT_DATE() AS as_of_date,
                   CURRENT_TIMESTAMP() AS computed_at
            FROM base b
            LEFT JOIN inv_baseline ib ON b.sn = ib.sn
            LEFT JOIN current_state cs ON b.sn = cs.sn
            LEFT JOIN since_last_install sli ON b.sn = sli.sn
            LEFT JOIN full_hist fh ON b.sn = fh.sn
            LEFT JOIN current_state fh_pn ON b.sn = fh_pn.sn
        """)

        count = spark.table(target_table).count()
        print(f"  OK part_live_times: {count} rows")
        return count
    except Exception as e:
        print(f"  ERROR merge_part_live_times: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return 0

# COMMAND ----------

def merge_component_lives():
    """Rebuild qx_ppmtx_gold_component_lives (Weibull lives: one row per removal + per installed unit).

    SQL, P/N scope and the editable F/S mappings live in component_lives.py (same folder).
    Depends on part_live_tso, part_live_times and fact_inventory_control.
    """
    import sys
    sys.path.insert(0, os.getcwd())
    import component_lives

    target_table = get_gold_table(component_lives.TARGET_TABLE)
    print(f"Rebuilding: {target_table}")
    try:
        spark.sql(component_lives.build_create_sql(
            f"{catalog}.{schema}",
            f"{silver_catalog}.{silver_schema}",
            f"{bronze_catalog}.{bronze_schema}",
        ))
        count = spark.table(target_table).count()
        print(f"  OK component_lives: {count} rows")
        spark.sql(component_lives.build_rules_table_sql(f"{catalog}.{schema}"))
        print(f"  OK component_lives rules: {get_gold_table(component_lives.RULES_TABLE)}")
        return count
    except Exception as e:
        print(f"  ERROR merge_component_lives: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return 0

# COMMAND ----------

def merge_fact_order():
    """Merge fact_order from Silver order_detail."""
    source_table = get_silver_table("qx_ppmtx_order_detail")
    target_table = get_gold_table("qx_ppmtx_gold_fact_order")
    dim_part_table = get_gold_table("qx_ppmtx_gold_dim_part")

    print(f"Merging: {target_table}")

    # Read and deduplicate Silver
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["order_type", "order_number", "order_line"])
    )

    # Load dimension lookup
    dim_part = spark.table(dim_part_table).select("dim_part_key", "pn")

    # Join and build Gold columns
    gold_df = (
        silver_df
        .join(dim_part, silver_df["pn"] == dim_part["pn"], "left")
        .withColumn(
            "fact_order_key",
            F.xxhash64(concat_ws("||",
                silver_df["order_type"],
                silver_df["order_number"].cast("string"),
                silver_df["order_line"].cast("string")
            ))
        )
        .withColumn(
            "order_date_key",
            F.when(
                silver_df["modified_date"].isNotNull(),
                F.date_format(silver_df["modified_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .select(
            "fact_order_key",
            col("dim_part_key"),
            col("order_date_key"),
            silver_df["order_type"],
            silver_df["order_number"],
            silver_df["order_line"],
            silver_df["status"],
            silver_df["sn"],
            silver_df["batch"],
            silver_df["pn_description"],
            silver_df["exchange_pn"],
            silver_df["exchange_sn"],
            silver_df["exchange_repair_cost"],
            silver_df["qty_require"],
            silver_df["qty_received"],
            silver_df["qty_available"],
            silver_df["lead_days"].alias("lead_time"),
        )
    )

    # MERGE
    gold_df.createOrReplaceTempView("source_fact_order")
    merge_cols = list(gold_df.columns)
    update_set = ", ".join([f"target.`{c}` = source.`{c}`" for c in merge_cols])

    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_fact_order AS source
        ON target.order_type = source.order_type
           AND target.order_number = source.order_number
           AND target.order_line = source.order_line
        WHEN MATCHED THEN UPDATE SET {update_set}
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ fact_order: {count} rows")
    return count

# COMMAND ----------

def merge_fact_teardown():
    """Merge fact_teardown from Silver tear_down_report."""
    source_table = get_silver_table("qx_ppmtx_pn_tear_down_report")
    target_table = get_gold_table("qx_ppmtx_gold_fact_teardown")
    dim_part_table = get_gold_table("qx_ppmtx_gold_dim_part")

    print(f"Merging: {target_table}")

    # Read and deduplicate Silver
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["order_type", "order_number", "order_line"])
    )

    # Load dimension lookups
    dim_part = spark.table(dim_part_table).select("dim_part_key", "pn")

    # Join and build Gold columns
    gold_df = (
        silver_df
        .join(dim_part, silver_df["pn"] == dim_part["pn"], "left")
        .withColumn(
            "fact_teardown_key",
            F.xxhash64(concat_ws("||",
                silver_df["order_type"],
                silver_df["order_number"].cast("string"),
                silver_df["order_line"].cast("string")
            ))
        )
        .withColumn(
            "created_date_key",
            F.when(
                silver_df["created_date"].isNotNull(),
                F.date_format(silver_df["created_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .select(
            "fact_teardown_key",
            col("dim_part_key"),
            lit(None).cast("bigint").alias("dim_ata_chapter_key"),
            col("created_date_key"),
            silver_df["order_type"],
            silver_df["order_number"],
            silver_df["order_line"],
            silver_df["sn"],
            silver_df["batch"],
            silver_df["fault_confirm"],
            silver_df["status"],
            silver_df["pn_description"],
            silver_df["work_done"],
            silver_df["shop_finding"],
            silver_df["defect_type"],
            silver_df["defect"],
            silver_df["defect_item"],
        )
    )

    # Transaction fact — full refresh (truncate + insert) rather than MERGE.
    # The prior grain-based MERGE accumulated duplicate rows (~248x fan-out),
    # producing non-unique surrogate keys that break the Lakebase synced table.
    # A truncate+insert of the deduped, single-grain source guarantees exactly
    # one row per (order_type, order_number, order_line) with a unique key.
    spark.sql(f"TRUNCATE TABLE {target_table}")
    gold_df.write.mode("append").insertInto(target_table)

    count = spark.table(target_table).count()
    print(f"  ✓ fact_teardown: {count} rows")
    return count

# COMMAND ----------

def merge_fact_engineering_order():
    """Merge fact_engineering_order from Silver engineering_order."""
    source_table = get_silver_table("qx_ppmtx_engineering_order")
    target_table = get_gold_table("qx_ppmtx_gold_fact_engineering_order")
    dim_ata_table = get_gold_table("qx_ppmtx_gold_dim_ata_chapter")

    print(f"Merging: {target_table}")

    # Read and deduplicate Silver
    silver_df = (
        spark.table(source_table)
        .orderBy(col("modified_date").desc())
        .dropDuplicates(["eo"])
    )

    # Load dimension lookup
    dim_ata = spark.table(dim_ata_table).select("dim_ata_chapter_key", "chapter", "section", "paragraph")

    # Join and build Gold columns
    gold_df = (
        silver_df
        .join(
            dim_ata,
            (silver_df["chapter"] == dim_ata["chapter"]) &
            (F.coalesce(silver_df["section"], lit(0)) == dim_ata["section"]) &
            (F.coalesce(silver_df["paragraph"], lit(0)) == dim_ata["paragraph"]),
            "left"
        )
        .withColumn("fact_engineering_order_key", F.xxhash64(silver_df["eo"]))
        .withColumn(
            "authorized_date_key",
            F.when(
                silver_df["authorized_date"].isNotNull(),
                F.date_format(silver_df["authorized_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .withColumn(
            "revised_date_key",
            F.when(
                silver_df["revised_date"].isNotNull(),
                F.date_format(silver_df["revised_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .withColumn(
            "effective_date_key",
            F.when(
                silver_df["effective_date"].isNotNull(),
                F.date_format(silver_df["effective_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .withColumn(
            "schedule_date_key",
            F.when(
                silver_df["schedule_date"].isNotNull(),
                F.date_format(silver_df["schedule_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .withColumn(
            "issued_date_key",
            F.when(
                silver_df["issued_date"].isNotNull(),
                F.date_format(silver_df["issued_date"].cast("date"), "yyyyMMdd").cast("int")
            )
        )
        .select(
            "fact_engineering_order_key",
            col("dim_ata_chapter_key"),
            col("authorized_date_key"),
            col("revised_date_key"),
            col("effective_date_key"),
            col("schedule_date_key"),
            col("issued_date_key"),
            silver_df["eo"],
            silver_df["eo_category"],
            silver_df["eo_description"],
            silver_df["status"],
            silver_df["authorization"],
            silver_df["authorized_by"],
            silver_df["revision"],
            silver_df["revised_by"],
            silver_df["manditory"],
            silver_df["applicable"],
            silver_df["schedule_hours"],
            silver_df["schedule_cycles"],
            silver_df["schedule_days"],
            silver_df["repeat_number"],
            silver_df["next_eo"],
        )
    )

    # MERGE
    gold_df.createOrReplaceTempView("source_fact_engineering_order")
    merge_cols = list(gold_df.columns)
    update_set = ", ".join([f"target.`{c}` = source.`{c}`" for c in merge_cols])

    spark.sql(f"""
        MERGE INTO {target_table} AS target
        USING source_fact_engineering_order AS source
        ON target.eo = source.eo
        WHEN MATCHED THEN UPDATE SET {update_set}
        WHEN NOT MATCHED THEN INSERT *
    """)

    count = spark.table(target_table).count()
    print(f"  ✓ fact_engineering_order: {count} rows")
    return count

# COMMAND ----------

# MAGIC %md
# MAGIC ## Execute All Merges (Dependency Order)

# COMMAND ----------

print("=" * 60)
print("GOLD LAYER MERGE — Starting")
print("=" * 60)
print(f"Gold: {catalog}.{schema}")
print(f"Silver: {silver_catalog}.{silver_schema}")
print()

results = {}

# Phase 1: Dimensions (no FK dependencies)
print("--- Phase 1: Dimensions ---")
results["dim_part"] = merge_dim_part()
results["dim_aircraft"] = merge_dim_aircraft()
results["dim_station"] = merge_dim_station()
results["dim_ata_chapter"] = merge_dim_ata_chapter()
results["dim_date"] = merge_dim_date()

# Phase 2: Facts (depend on dimensions)
print("\n--- Phase 2: Facts ---")
results["fact_component_removal"] = merge_fact_component_removal()
results["fact_defect"] = merge_fact_defect()
results["fact_defect_delay"] = merge_fact_defect_delay()
results["fact_inventory_transaction"] = merge_fact_inventory_transaction()
results["fact_inventory_snapshot"] = merge_fact_inventory_snapshot()
results["fact_inventory_control"] = merge_fact_inventory_control()
results["engine_live_times"] = merge_engine_live_times()
results["engine_tshsi"] = merge_engine_tshsi()
results["part_live_tso"] = merge_part_live_tso()
results["part_live_times"] = merge_part_live_times()
results["component_lives"] = merge_component_lives()
results["fact_order"] = merge_fact_order()
results["fact_teardown"] = merge_fact_teardown()
results["fact_engineering_order"] = merge_fact_engineering_order()

# Phase 3: Bridges (depend on facts + dimensions)
print("\n--- Phase 3: Bridges ---")
results["bridge_defect_part"] = merge_bridge_defect_part()
results["bridge_part_interchangeable"] = merge_bridge_part_interchangeable()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Final Summary

# COMMAND ----------

print("=" * 60)
print("GOLD LAYER MERGE COMPLETE")
print("=" * 60)
print(f"\n{'Table':<40} {'Rows':>10}")
print("-" * 52)
total_rows = 0
for table, count in results.items():
    print(f"{table:<40} {count:>10,}")
    total_rows += count
print("-" * 52)
print(f"{'TOTAL':<40} {total_rows:>10,}")

# Some merges catch their own errors and return 0; fail the job so the on_failure email fires.
failed = [table for table, count in results.items() if not count]
if failed:
    raise RuntimeError(f"Gold merge failed or wrote 0 rows for: {', '.join(failed)}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Verify Override Parts

# COMMAND ----------

# Verify override PNs landed in dim_part
target = get_gold_table("qx_ppmtx_gold_dim_part")
check = spark.sql(f"""
    SELECT pn, pn_description, dim_part_key 
    FROM {target}
    WHERE pn IN ('4120T01P02','4120T06P10','4953193','4954309','9238M66P11')
""")
print("Override PNs verification:")
check.show(truncate=False)
override_count = check.count()
assert override_count == 5, f"Expected 5 override PNs, got {override_count}"
print(f"✓ All {override_count} override PNs present in dim_part")
