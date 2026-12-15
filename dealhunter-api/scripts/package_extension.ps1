param(
    [string]$OutputDir = "artifacts",
    [string]$ZipName = "dealhunter-extension.zip"
)

$ErrorActionPreference = "Stop"
$extensionDir = Join-Path $PSScriptRoot "..\extension"
$rootDir = Resolve-Path (Join-Path $PSScriptRoot "..")
$outputDirResolved = Join-Path $rootDir $OutputDir

New-Item -ItemType Directory -Force -Path $outputDirResolved | Out-Null
$zipPath = Join-Path $outputDirResolved $ZipName
if (Test-Path $zipPath) {
    Remove-Item -LiteralPath $zipPath -Force
}

$allowedFiles = @(
    "manifest.json",
    "background.js",
    "content.js",
    "content.css",
    "popup.html",
    "popup.js",
    "popup.css",
    "PRIVACY.md"
)

$staging = Join-Path $env:TEMP ("dealhunter-extension-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $staging | Out-Null

try {
    foreach ($file in $allowedFiles) {
        Copy-Item (Join-Path $extensionDir $file) (Join-Path $staging $file) -Force
    }
    Compress-Archive -Path (Join-Path $staging "*") -DestinationPath $zipPath
}
finally {
    Remove-Item -LiteralPath $staging -Recurse -Force
}

Write-Output $zipPath
