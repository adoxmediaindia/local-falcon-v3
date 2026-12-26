# Non-destructive PostgreSQL + PostGIS backup script for Windows PowerShell.
param(
    [string]$ContainerName = "local-falcon-v3-postgis",
    [string]$DbName = "local_falcon_v3",
    [string]$DbUser = "local_falcon_dev",
    [string]$BackupDir = ".\backups"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$timestamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$outFile = Join-Path $BackupDir "${DbName}_${timestamp}.dump"

Write-Host "Creating compressed custom-format dump: $outFile"
docker exec $ContainerName pg_dump -U $DbUser -d $DbName -Fc > $outFile
Write-Host "Backup complete."
