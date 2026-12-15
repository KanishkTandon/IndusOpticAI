# Train YOLOX models on the packet dataset (run from the package root).
#   powershell -File training\yolox\train.ps1 nano tiny s
# Logs and checkpoints: training\runs\yolox\packet_yolox_<model>\
param([string[]]$Models = @("nano", "tiny", "s"), [int]$Batch = 8)
$ErrorActionPreference = "Continue"
$root = Resolve-Path "$PSScriptRoot\..\.."
$py = if ($env:PACKET_PY) { $env:PACKET_PY } else { "python" }
$env:PYTHONPATH = "$root\training\third_party\YOLOX"
foreach ($m in $Models) {
    Write-Output "=== training yolox-$m $(Get-Date -Format HH:mm:ss)"
    & $py "$root\training\yolox\train_yolox.py" `
        -f "$root\training\yolox\exps\packet_yolox_$m.py" -d 1 -b $Batch --fp16 `
        -c "$root\training\third_party\yolox_weights\yolox_$m.pth" 2>&1 |
        Select-String -Pattern "epoch: \d+/\d+, iter: 1\d/|Average Precision  \(AP\) @\[ IoU=0.50:0.95 \| area=   all|Traceback|Error|best|Training of experiment is done" |
        ForEach-Object { $_.Line }
    Write-Output "=== done yolox-$m $(Get-Date -Format HH:mm:ss) exit $LASTEXITCODE"
}
