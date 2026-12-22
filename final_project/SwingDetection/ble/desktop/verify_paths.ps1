param([string]$Installer,[string]$TestRoot,[string]$Source,[string]$Alias)
$ErrorActionPreference='Stop'
# Load only the real path-check functions, without invoking installation.
$parseErrors=$null;$tokens=$null
$ast=[Management.Automation.Language.Parser]::ParseFile($Installer,[ref]$tokens,[ref]$parseErrors)
if($parseErrors.Count){throw 'Installer syntax error'}
foreach($name in @('AssertPathItem','CheckedPath')){
  $function=$ast.Find({param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name},$true)
  if(-not $function){throw "Missing function $name"}
  . ([ScriptBlock]::Create($function.Extent.Text))
}
# Synthetic cloud metadata is intentional: this machine need not run OneDrive.
AssertPathItem ([PSCustomObject]@{Attributes=[IO.FileAttributes]::ReparsePoint;LinkType=$null})
AssertPathItem ([PSCustomObject]@{Attributes=[IO.FileAttributes]::Normal;LinkType=$null})
foreach($kind in @('SymbolicLink','Junction')){
  $blocked=$false
  try {AssertPathItem ([PSCustomObject]@{Attributes=[IO.FileAttributes]::ReparsePoint;LinkType=$kind})}catch{$blocked=$true}
  if(-not $blocked){throw 'Path redirection was not rejected'}
}
$outside=Join-Path $TestRoot 'outside content'
[IO.Directory]::CreateDirectory($outside) | Out-Null
[IO.File]::WriteAllText((Join-Path $outside 'sentinel.txt'),'keep')
$insideRoot=Join-Path $TestRoot 'link containment fixture'
[IO.Directory]::CreateDirectory($insideRoot) | Out-Null
$junction=Join-Path $insideRoot 'redirected'
New-Item -ItemType Junction -Path $junction -Target $outside | Out-Null
$blocked=$false
try {CheckedPath $insideRoot 'redirected/sentinel.txt' | Out-Null}catch{$blocked=$true}
if(-not $blocked){throw 'Actual nested junction was not rejected'}
$blocked=$false
try {CheckedPath $insideRoot '../outside content/sentinel.txt' | Out-Null}catch{$blocked=$true}
if(-not $blocked){throw 'Manifest traversal was not rejected'}
# An actual junction above the selected source root reproduces the old scan's
# false rejection. Its target stays inside this workspace-only test folder.
New-Item -ItemType Junction -Path $Alias -Target $Source | Out-Null
$selectedRoot=Join-Path $Alias (Get-ChildItem -LiteralPath $Source -Directory | Select-Object -First 1 -ExpandProperty Name)
CheckedPath $selectedRoot 'package.json' | Out-Null
Write-Output 'Cloud metadata allowed; nested redirects/traversal blocked; linked ancestor allowed.'
