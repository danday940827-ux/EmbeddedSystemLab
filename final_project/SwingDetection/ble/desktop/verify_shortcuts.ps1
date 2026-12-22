param([string]$Destination,[string]$ShortcutDirectory)
$ErrorActionPreference='Stop'
$shell=New-Object -ComObject WScript.Shell
$files=@(Get-ChildItem -LiteralPath $ShortcutDirectory -Filter '*.lnk')
if($files.Count -ne 2){throw 'Expected BLE and Wi-Fi shortcuts'}
foreach($file in $files){
  $link=$shell.CreateShortcut($file.FullName)
  if($link.TargetPath -ne (Join-Path $Destination 'runtime\python.exe')){throw 'Wrong runtime target'}
  if($link.WorkingDirectory -ne $Destination){throw 'Wrong working directory'}
  if($file.Name -like '* BLE *'){
    if($link.Arguments -ne ('-X utf8 -B "'+(Join-Path $Destination 'launch.py')+'"')){throw 'Wrong BLE arguments'}
  } else {
    if($link.Arguments -ne ('-X utf8 -B "'+(Join-Path $Destination 'launch.py')+'" --wifi')){throw 'Wrong Wi-Fi arguments'}
  }
}
Write-Output 'Two installed shortcuts verified without launching hardware connections.'
