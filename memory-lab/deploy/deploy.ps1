param(
    [Parameter(Mandatory)] [string] $K3d,
    [Parameter(Mandatory)] [string] $LabKubeconfig
)

$ErrorActionPreference = 'Stop'
$labName = 'memory-lab'
$project = Split-Path -Parent $PSScriptRoot
$LabKubeconfig = [IO.Path]::GetFullPath($LabKubeconfig)

function Invoke-Checked([scriptblock] $Command) {
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code $($LASTEXITCODE): $Command"
    }
}

Invoke-Checked { docker build --tag memory-lab:1.0 $project }
$clusters = Invoke-Checked { & $K3d cluster list -o json } | ConvertFrom-Json
if ($labName -notin @($clusters | ForEach-Object { $_.name })) {
    Invoke-Checked { & $K3d cluster create --config (Join-Path $PSScriptRoot 'k3d.yaml') }
} else {
    Invoke-Checked { & $K3d cluster start $labName --wait --timeout 180s }
}
Invoke-Checked { & $K3d kubeconfig write $labName --output $LabKubeconfig }
Invoke-Checked { & $K3d image import memory-lab:1.0 --cluster $labName }

$clusterArgs = @('--kubeconfig', $LabKubeconfig)
$labArgs = $clusterArgs + @('--namespace', $labName)
Invoke-Checked {
    kubectl @clusterArgs create namespace $labName --dry-run=client -o yaml |
        kubectl @clusterArgs apply -f -
}
$credentials = Invoke-Checked {
    kubectl @labArgs get secret lab-credentials --ignore-not-found -o name
}
if (-not $credentials) {
    $data = @{}
    $keys = 'vm1-token','vm2-token','adapter-token','memory-token','audit-token','metrics-token','grafana-password'
    foreach ($key in $keys) {
        $bytes = New-Object byte[] 32
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($bytes) }
        finally { $rng.Dispose() }
        $data[$key] = [Convert]::ToBase64String($bytes)
    }
    $secret = @{
        apiVersion = 'v1'
        kind = 'Secret'
        metadata = @{ name = 'lab-credentials' }
        stringData = $data
    }
    Invoke-Checked { $secret | ConvertTo-Json -Depth 4 -Compress | kubectl @labArgs create -f - }
}

foreach ($config in @(
    @{ Name = 'prometheus-config'; Path = 'prometheus.yml' },
    @{ Name = 'grafana-datasource'; Path = 'grafana-datasource.yml' }
)) {
    Invoke-Checked {
        $fileArg = '--from-file=' + (Join-Path $PSScriptRoot $config.Path)
        kubectl @labArgs create configmap $config.Name $fileArg --dry-run=client -o yaml |
            kubectl @labArgs apply -f -
    }
}
Invoke-Checked { kubectl @labArgs apply -f (Join-Path $PSScriptRoot 'network-policy.yaml') }
Invoke-Checked { kubectl @labArgs apply -f (Join-Path $PSScriptRoot 'workloads.yaml') }
foreach ($name in 'memory','audit','guard','adapter','prometheus','grafana') {
    Invoke-Checked { kubectl @labArgs rollout status "deployment/$name" --timeout=300s }
}
Invoke-Checked { kubectl @labArgs get deployments,pods,services }
