# Gera o hazebrowser.wsb com os caminhos deste PC e abre o Windows Sandbox, que roda os testes sozinho.
# Pre-requisito (uma vez, como administrador, e reiniciar):
#   Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All
# Uso: powershell -ExecutionPolicy Bypass -File MOTOR_CDP\testes\sandbox\abrir_sandbox.ps1 [-Script diagnostico_rede.cmd]
param([string]$Script = "rodar_dentro.cmd")
$ErrorActionPreference = "Stop"
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$motor = (Resolve-Path "$aqui\..\..").Path
$python = (& python -c "import sys;print(sys.base_prefix)").Trim()
$chrome = "C:\Program Files\Google\Chrome\Application"
if (-not (Test-Path "$chrome\chrome.exe")) { throw "Chrome nao encontrado em $chrome" }
if (-not (Test-Path "$env:windir\System32\WindowsSandbox.exe")) { throw "Windows Sandbox nao esta ativado (precisa de administrador)" }
$saida = Join-Path $motor "testes\resultados\sandbox_$(Get-Date -Format yyyyMMdd_HHmm)"
New-Item -ItemType Directory -Force $saida | Out-Null

$wsb = @"
<Configuration>
  <vGPU>Enable</vGPU>
  <Networking>Enable</Networking>
  <ClipboardRedirection>Disable</ClipboardRedirection>
  <MemoryInMB>8192</MemoryInMB>
  <AudioInput>Enable</AudioInput>
  <VideoInput>Enable</VideoInput>
  <MappedFolders>
    <MappedFolder><HostFolder>$python</HostFolder><SandboxFolder>C:\python</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$chrome</HostFolder><SandboxFolder>C:\chrome_host</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$motor</HostFolder><SandboxFolder>C:\motor</SandboxFolder><ReadOnly>true</ReadOnly></MappedFolder>
    <MappedFolder><HostFolder>$saida</HostFolder><SandboxFolder>C:\saida</SandboxFolder><ReadOnly>false</ReadOnly></MappedFolder>
  </MappedFolders>
  <LogonCommand><Command>C:\motor\testes\sandbox\$Script</Command></LogonCommand>
</Configuration>
"@
$arq = Join-Path $aqui "hazebrowser.wsb"
Set-Content -Path $arq -Value $wsb -Encoding utf8
Write-Host "Resultados vao aparecer em: $saida"
Start-Process $arq
