# Buduje Clawd.exe z launcher.cs (kompilator C# wbudowany w Windows, nic nie trzeba instalować).
$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $csc /nologo /target:winexe /out:"$PSScriptRoot\Clawd.exe" /r:System.Windows.Forms.dll "$PSScriptRoot\launcher.cs"
if ($LASTEXITCODE) { throw "csc zwrócił $LASTEXITCODE" }
"OK: $PSScriptRoot\Clawd.exe"
