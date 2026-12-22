param([string]$Destination='', [switch]$NoShortcuts, [string]$ShortcutDirectory='')
$ErrorActionPreference='Stop'
function FileDigest([string]$path){
  $stream=[IO.File]::OpenRead($path)
  $algorithm=[Security.Cryptography.SHA256]::Create()
  try {return ([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-','')}
  finally {$algorithm.Dispose();$stream.Dispose()}
}
if(-not [Environment]::Is64BitOperatingSystem){throw 'Windows x64 is required'}
$source=[IO.Path]::GetFullPath($PSScriptRoot)
$package=Get-Content -LiteralPath (Join-Path $source 'package.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$manifest=Get-Content -LiteralPath (Join-Path $source 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$automaticDestination=-not $Destination
$mutex=[Threading.Mutex]::new($false,('Local\TaikoDemoInstaller-'+$package.package_id))
$locked=$false
try {
try {$locked=$mutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$locked=$true}
if(-not $locked){throw 'Another installation of this version is running. Wait for that window to finish.'}
function AssertPathItem($item){
  # OneDrive cloud files can carry ReparsePoint without redirecting the path.
  # PowerShell identifies actual path redirections as SymbolicLink/Junction.
  if(($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
     ([string]$item.LinkType -in @('SymbolicLink','Junction'))){
    throw 'Symbolic links and junctions inside the package or installation are not allowed'
  }
}
function CheckedPath([string]$root,[string]$relative){
  $path=[IO.Path]::GetFullPath((Join-Path $root $relative))
  if(-not $path.StartsWith($root+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)){throw 'Manifest path escapes package root'}
  $current=$path
  while($current){
    if(Test-Path -LiteralPath $current){
      AssertPathItem (Get-Item -LiteralPath $current -Force)
    }
    # The selected root is the boundary; do not reject user-profile/OneDrive
    # links above it, which cannot be reached through manifest traversal.
    if($current -eq $root){break}
    $parent=Split-Path -Path $current -Parent
    if($parent -eq $current){break}; $current=$parent
  }
  return $path
}
function FindDefaultTarget([string]$base,[string]$packageId){
  for($attempt=0;$attempt -lt 100;$attempt++){
    $candidate=if($attempt -eq 0){$base}else{$base+'-retry-'+($attempt+1)}
    if(-not(Test-Path -LiteralPath $candidate)){return $candidate}
    $marker=Join-Path $candidate 'installed.json'
    if(Test-Path -LiteralPath $marker){
      try {
        $saved=Get-Content -LiteralPath $marker -Raw -Encoding UTF8 | ConvertFrom-Json
        if($saved.package_id -eq $packageId){return $candidate}
      }catch{}
    }
    Write-Host "Keeping existing incomplete or unrecognized folder: $candidate"
  }
  throw 'No unused installation folder available; choose a new -Destination explicitly'
}
# Validate all immutable source files before creating the installation folder.
Write-Host 'Checking package files. Please keep this window open until installation finishes.'
$total=@($manifest.PSObject.Properties).Count
$completed=0
foreach($entry in $manifest.PSObject.Properties){
  $path=CheckedPath $source $entry.Name
  if((FileDigest $path) -ne $entry.Value){throw "Package checksum mismatch: $($entry.Name)"}
  $completed++
  if($completed % 100 -eq 0 -or $completed -eq $total){Write-Host "Checked $completed / $total files"}
}
if($automaticDestination){
  $base=[IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA ("TaikoDemo/"+$package.package_id)))
  $target=FindDefaultTarget $base $package.package_id
} else {$target=[IO.Path]::GetFullPath($Destination)}
if($target -eq $source -or $target.StartsWith($source+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)){throw 'Choose an installation folder outside the extracted source'}
Write-Host "Installation folder: $target"
if(Test-Path -LiteralPath $target){
  $marker=Join-Path $target 'installed.json'
  if(-not(Test-Path -LiteralPath $marker)){throw 'Destination exists without an installation marker; choose another folder'}
  $saved=Get-Content -LiteralPath $marker -Raw -Encoding UTF8 | ConvertFrom-Json
  if($saved.package_id -ne $package.package_id){throw 'Different package already exists; choose another folder'}
  foreach($entry in $manifest.PSObject.Properties){
    $path=CheckedPath $target $entry.Name
    if((FileDigest $path) -ne $entry.Value){throw 'Existing installation differs; choose another folder (no files overwritten)'}
  }
  Write-Output 'Existing identical installation retained, including calibration and logs.'
} else {
  [IO.Directory]::CreateDirectory($target) | Out-Null
  $completed=0
  foreach($entry in $manifest.PSObject.Properties){
    $from=CheckedPath $source $entry.Name
    $to=CheckedPath $target $entry.Name
    [IO.Directory]::CreateDirectory((Split-Path -Path $to -Parent)) | Out-Null
    Copy-Item -LiteralPath $from -Destination $to
    if((FileDigest $to) -ne $entry.Value){throw 'Installed file verification failed'}
    $completed++
    if($completed % 100 -eq 0 -or $completed -eq $total){Write-Host "Installed $completed / $total files"}
  }
  Copy-Item -LiteralPath (Join-Path $source 'manifest.json') -Destination (Join-Path $target 'manifest.json')
  @{package_id=$package.package_id;utc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json |
    Set-Content -LiteralPath (Join-Path $target 'installed.json') -Encoding UTF8
}
if(-not $NoShortcuts){
  $shell=New-Object -ComObject WScript.Shell
  $desktop=if($ShortcutDirectory){[IO.Path]::GetFullPath($ShortcutDirectory)}else{[Environment]::GetFolderPath('Desktop')}
  [IO.Directory]::CreateDirectory($desktop) | Out-Null
  foreach($item in @(@('Taiko Demo BLE','launch.py',''),@('Taiko Demo WiFi','launch.py',' --wifi'))){
    $linkPath=Join-Path $desktop ($item[0]+' '+$package.package_id+'.lnk')
    if(Test-Path -LiteralPath $linkPath){Write-Output "Shortcut exists, retained: $linkPath";continue}
    $link=$shell.CreateShortcut($linkPath)
    $link.TargetPath=Join-Path $target 'runtime\python.exe'
    $link.Arguments='-X utf8 -B "'+(Join-Path $target $item[1])+'"'+$item[2]
    $link.WorkingDirectory=$target
    $link.Save()
  }
}
Write-Output "Installed and verified: $target"
Write-Output 'Launch start_game.cmd (BLE). On a new PC use C and V to calibrate.'
} finally {
  if($locked){$mutex.ReleaseMutex()}
  $mutex.Dispose()
}
