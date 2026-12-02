# Windows PowerShell 5.1. Full 24-site input preparation is the only mode.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0
& (Join-Path $PSScriptRoot 'INSTALL_SOURCE.ps1')
$r1HostFix = 'C:\BigData\R1_Work\R1_XML_BATCH_v1\PREPARE_REMAINING_HOSTFIX1.ps1'
Write-Host 'R1_FULL24_RELEASE=R1_FULL24_REPRO_v1'
Write-Host 'R1_FULL24_HOST_TARGET=24_SITES'
& $r1HostFix -All24
