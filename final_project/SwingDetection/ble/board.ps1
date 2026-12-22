param(
  [Parameter(Mandatory=$true)][ValidateSet('Flash','Restore')][string]$Action,
  [Parameter(Mandatory=$true)][ValidateSet('right','left')][string]$Hand,
  [Parameter(Mandatory=$true)][string]$Serial
)
$ErrorActionPreference='Stop'
$prog=Get-ChildItem C:/ST -Filter STM32_Programmer_CLI.exe -Recurse | Select-Object -First 1 -ExpandProperty FullName
if(-not $prog){throw 'STM32CubeProgrammer CLI not found under C:/ST'}
$folder=Join-Path $PSScriptRoot "build/$Hand"
$backup=Join-Path $folder 'before-ble.bin'
$metadata=Join-Path $folder 'before-ble.json'
$elf=Join-Path $folder 'SwingBLE.elf'
if($Action -eq 'Flash'){
  if(-not(Test-Path -LiteralPath $elf)){throw 'Build this hand first'}
  if(-not(Test-Path -LiteralPath $backup)){
    & $prog -c port=SWD "sn=$Serial" -u 0x08000000 0x100000 $backup
    if($LASTEXITCODE -ne 0){throw 'Backup failed; firmware not downloaded'}
    if((Get-Item -LiteralPath $backup).Length -ne 1048576){throw 'Incomplete Flash backup'}
    @{serial=$Serial;sha256=(Get-FileHash -LiteralPath $backup -Algorithm SHA256).Hash;utc=[DateTime]::UtcNow.ToString('o')} |
      ConvertTo-Json | Set-Content -LiteralPath $metadata -Encoding utf8
  }
} elseif(-not(Test-Path -LiteralPath $backup)) {throw 'No backup available for restoration'}
if(-not(Test-Path -LiteralPath $metadata)){throw 'Backup metadata missing; check original backup manually'}
$saved=Get-Content -LiteralPath $metadata -Raw | ConvertFrom-Json
if($saved.serial -ne $Serial){throw 'Serial differs from the board whose Flash was backed up'}
if((Get-FileHash -LiteralPath $backup -Algorithm SHA256).Hash -ne $saved.sha256){throw 'Backup hash mismatch'}
if($Action -eq 'Restore'){
  & $prog -c port=SWD "sn=$Serial" -d $backup 0x08000000 -v -rst
} else {
  & $prog -c port=SWD "sn=$Serial" -d $elf -v -rst
}
if($LASTEXITCODE -ne 0){throw "$Action failed"}
Write-Output "$Action verified for $Hand ($Serial)"
