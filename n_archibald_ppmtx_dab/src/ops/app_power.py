# Databricks notebook source
# Starts or stops a Databricks App on a schedule to save compute cost.
# Called by the jobs in resources/ops/app_schedule_jobs.yml.
# Parameters: app_name, action ("start" or "stop").

# COMMAND ----------

from datetime import timedelta

from databricks.sdk import WorkspaceClient

dbutils.widgets.text("app_name", "nathan-a-ppmtx")
dbutils.widgets.dropdown("action", "start", ["start", "stop"])
APP_NAME = dbutils.widgets.get("app_name").strip()
ACTION = dbutils.widgets.get("action").strip().lower()

w = WorkspaceClient()
state = w.apps.get(APP_NAME).compute_status.state.value
print(f"{APP_NAME}: compute state before = {state}, action = {ACTION}")

if ACTION == "start":
    if state in ("ACTIVE", "STARTING"):
        print("Already running/starting - nothing to do.")
    else:
        app = w.apps.start(APP_NAME).result(timeout=timedelta(minutes=20))
        print(f"Started. compute={app.compute_status.state.value}, app={app.app_status.state.value}")
elif ACTION == "stop":
    if state in ("STOPPED", "STOPPING"):
        print("Already stopped/stopping - nothing to do.")
    else:
        app = w.apps.stop(APP_NAME).result(timeout=timedelta(minutes=20))
        print(f"Stopped. compute={app.compute_status.state.value}")
else:
    raise ValueError(f"Unknown action '{ACTION}' (use start or stop)")
