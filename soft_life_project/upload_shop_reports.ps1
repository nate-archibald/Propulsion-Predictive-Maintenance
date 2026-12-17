# Upload shop-report PDFs to Databricks and (optionally) run the OCR job.
#
# Usage (from PowerShell, in the repo root):
#   .\soft_life_project\upload_shop_reports.ps1            # upload only
#   .\soft_life_project\upload_shop_reports.ps1 -Run       # upload, then run the OCR job and wait
#
# Copies every PDF in the local folder to the UC volume qx_ppmtx_shop_reports (overwrites files
# with the same name). The OCR job skips files it has already read, so re-running is cheap.
# Name files RO<number>_<SN>.pdf. Do NOT start a file or folder name with "_" or "." -
# Spark treats those as hidden and skips them.

param(
    [string]$Folder = "C:\Users\narchibald\Documents\Shop Reports",
    [string]$CliProfile = "adb-620317033646362",
    [switch]$Run
)

$volume = "dbfs:/Volumes/subject_maintenanceengineering_test/an_maintenanceengineering_ods/qx_ppmtx_shop_reports"
$pdfs = Get-ChildItem -Path $Folder -Filter *.pdf -File
if ($pdfs.Count -eq 0) { Write-Host "No PDFs found in $Folder"; exit 1 }

$bad = $pdfs | Where-Object { $_.Name -match '^[_.]' }
if ($bad) { Write-Warning ("These will be ignored by Spark (rename them): " + ($bad.Name -join ', ')) }
$noRo = $pdfs | Where-Object { $_.Name -notmatch '^RO[ _-]?\d+' }
if ($noRo) { Write-Warning ("Not named RO<number>_<SN>.pdf (will be matched on the S/N read from the report): " + ($noRo.Name -join ', ')) }

foreach ($f in $pdfs) {
    databricks fs cp $f.FullName "$volume/$($f.Name)" --overwrite -p $CliProfile
}
Write-Host "Uploaded $($pdfs.Count) PDF(s) to $volume"

if ($Run) {
    Push-Location (Join-Path $PSScriptRoot "..\n_archibald_ppmtx_dab")
    databricks bundle run qx_ppmtx_shop_report_ocr_job -t dev -p $CliProfile
    Pop-Location
    Write-Host "Results: SELECT * FROM subject_maintenanceengineering_test.an_maintenanceengineering_ods.qx_ppmtx_shop_report_review"
}
