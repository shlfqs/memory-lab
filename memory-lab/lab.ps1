param(
    [Parameter(Mandatory)]
    [ValidateSet('start', 'check', 'test')]
    [string] $Action
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$project = Split-Path -Parent $PSScriptRoot
$local = Join-Path $project '.local'
$kubeconfig = Join-Path $local 'kubeconfig.yaml'
$lab = @('--kubeconfig', $kubeconfig, '-n', 'memory-lab')

function Assert-ExitCode([string] $Message) {
    if ($LASTEXITCODE -ne 0) { throw $Message }
}

if ($Action -eq 'start') {
    docker version --format 'Docker Engine {{.Server.Version}} ({{.Server.Os}})'
    Assert-ExitCode 'Start Docker Desktop and wait for Engine running.'
    Get-Command kubectl -ErrorAction Stop | Out-Null
    New-Item -ItemType Directory -Path $local -Force | Out-Null

    $k3d = Join-Path $local 'k3d.exe'
    $expected = '49d0b9c796f5b8ba6f58a1dd5469e8b7b34bf9b6ce9078633eedb2789680a034'
    if (-not (Test-Path -LiteralPath $k3d)) {
        $release = 'https://github.com/k3d-io/k3d/releases/download/v5.9.0/k3d-windows-amd64.exe'
        $download = Join-Path $local 'k3d.download'
        Write-Host 'Downloading k3d v5.9.0 for Windows x64...'
        Invoke-WebRequest -UseBasicParsing -Uri $release -OutFile $download
        if ((Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash -ne $expected) {
            throw 'The downloaded k3d release failed checksum verification.'
        }
        Move-Item -LiteralPath $download -Destination $k3d
    }
    if ((Get-FileHash -LiteralPath $k3d -Algorithm SHA256).Hash -ne $expected) {
        throw 'Invalid k3d checksum. Replace .local/k3d.exe with the official v5.9.0 Windows x64 build.'
    }
    & (Join-Path $PSScriptRoot 'deploy.ps1') -K3d $k3d -LabKubeconfig $kubeconfig
    return
}

if (-not (Test-Path -LiteralPath $kubeconfig)) {
    throw 'Run .\deploy\lab.ps1 start to create the local cluster configuration.'
}

kubectl @lab get pods
Assert-ExitCode 'Kubernetes is unavailable. Check Docker Desktop and run start.'
$apps = 'adapter','guard','memory','audit','prometheus','grafana'
foreach ($app in $apps) {
    kubectl @lab rollout status "deployment/$app" --timeout=30s
    Assert-ExitCode "Deployment $app is not ready."
}

$services = '/api/v1/namespaces/memory-lab/services'
$targets = kubectl @lab get --raw "$services/http:prometheus:http/proxy/api/v1/targets"
Assert-ExitCode 'Prometheus is unavailable.'
$healthy = ($targets | ConvertFrom-Json).data.activeTargets | Where-Object {
    $_.labels.job -eq 'memory-guard' -and $_.health -eq 'up'
}
if (-not $healthy) { throw 'The memory-guard target is not up in Prometheus.' }
$health = kubectl @lab get --raw "$services/http:grafana:http/proxy/api/health"
Assert-ExitCode 'Grafana is unavailable.'
if (($health | ConvertFrom-Json).database -ne 'ok') { throw 'Grafana is not ready.' }
Write-Host 'OK: 6 deployments ready, Prometheus target up, Grafana healthy.'

if ($Action -eq 'test') {
    $python = @'
import json
import os
from prototype.http_api import call

cases = [
    ("allowed write", "vm1.exchange", 62, 200, None),
    ("range rejected", "vm1.exchange", 63, 403, "range_exceeded"),
    ("ownership rejected", "vm2.config", 0, 403, "write_denied"),
]
report = []
for label, region, offset, expected_status, expected_reason in cases:
    body = {"region": region, "offset": offset, "data_b64": "QUI="}
    status, result = call("http://127.0.0.1:8701", "/write", os.environ["VM1_TOKEN"], body)
    reason = result.get("reason")
    if (status, reason) != (expected_status, expected_reason):
        raise SystemExit(f"{label}: expected {expected_status} {expected_reason}, got {status} {reason}")
    report.append({
        "case": label, "region": region, "status": status,
        "reason": reason, "request_id": result["request_id"],
    })
print(json.dumps(report))
'@
    $report = $python | kubectl @lab exec -i deployment/adapter -- python -
    Assert-ExitCode 'The functional test failed.'
    $audit = @'
import base64
import json
from pathlib import Path

expected = json.loads(base64.b64decode("REPORT_BASE64"))
events = {}
for line in Path("/var/lib/memory-lab/audit.jsonl").read_text().splitlines():
    event = json.loads(line)
    events[event["request_id"]] = event
for case in expected:
    event = events.get(case["request_id"], {})
    result = "written" if case["status"] == 200 else "denied"
    if (event.get("result") != result or event.get("reason") != case["reason"]
            or event.get("vm_id") != "vm1" or event.get("region") != case["region"]):
        raise SystemExit(f"Missing or mismatched audit event: {case['case']}")
    reason = case["reason"] or "written"
    print(f"OK: {case['case']}: HTTP {case['status']} ({reason}); audit matched")
    print(f"    request_id={case['request_id']} | {event['time']}")
    print(f"    vm_id={event['vm_id']} | region={event['region']} | result={event['result']}")
'@
    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($report -join "`n")))
    $audit.Replace('REPORT_BASE64', $encoded) | kubectl @lab exec -i deployment/audit -- python -
    Assert-ExitCode 'The matching audit events were not found.'

    Get-Content -Raw -Path (Join-Path $PSScriptRoot 'verify-memory.py') |
        kubectl @lab exec -i deployment/memory -- python -
    Assert-ExitCode 'One or more memory regions did not match the expected state.'
}
