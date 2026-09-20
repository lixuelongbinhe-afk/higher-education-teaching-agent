[CmdletBinding()]
param(
    [switch]$Clean,
    [switch]$SkipTests,
    [switch]$SkipInstaller,
    [string]$PythonCommand = "",
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"

$ScriptDir = (Resolve-Path $PSScriptRoot).Path
$RepoRoot = (Resolve-Path (Join-Path $ScriptDir "..\..")).Path
$BuildVenv = Join-Path $RepoRoot ".packaging-venv"
$BuildPython = Join-Path $BuildVenv "Scripts\python.exe"
$BuildRoot = Join-Path $RepoRoot "build\windows"
$DistRoot = Join-Path $RepoRoot "dist"
$DistApp = Join-Path $DistRoot "HigherEducationTeachingAgent"
$ReleaseRoot = Join-Path $RepoRoot "release"
$SpecFile = Join-Path $ScriptDir "teaching_agent.spec"
$InstallerFile = Join-Path $ScriptDir "installer.iss"

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $false)][string[]]$Arguments = @()
    )

    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code $LASTEXITCODE`: $FilePath $($Arguments -join ' ')"
    }
}

if ([string]::IsNullOrWhiteSpace($Version)) {
    $ProjectText = Get-Content (Join-Path $RepoRoot "pyproject.toml") -Raw
    if ($ProjectText -match '(?m)^version\s*=\s*"([^"]+)"') {
        $Version = $Matches[1]
    } else {
        throw "Could not determine the application version from pyproject.toml."
    }
}
if ($Version -notmatch '^\d+\.\d+\.\d+$') {
    throw "Version must contain three numeric components, for example 0.1.0."
}
$PortableRoot = Join-Path $ReleaseRoot "HigherEducationTeachingAgent-$Version-portable"

if ($Clean) {
    foreach ($PathToRemove in @($BuildVenv, $BuildRoot, $DistRoot, $ReleaseRoot)) {
        if (Test-Path $PathToRemove) {
            Remove-Item -Recurse -Force $PathToRemove
        }
    }
}

$PythonLauncher = $null
$PythonPrefix = @()
if (-not [string]::IsNullOrWhiteSpace($PythonCommand)) {
    $PythonCommandInfo = Get-Command $PythonCommand -ErrorAction Stop
    $PythonLauncher = $PythonCommandInfo.Source
} elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
    $PythonLauncher = "py.exe"
    $PythonPrefix = @("-3.12")
} elseif (Get-Command python.exe -ErrorAction SilentlyContinue) {
    $PythonLauncher = "python.exe"
} else {
    throw "Python 3.12 is required. Install the 64-bit Python 3.12 Windows build first."
}

# Windows PowerShell 5.1 can strip embedded double quotes when forwarding a
# string argument to a native executable. Keep this probe quote-free so the
# format character reaches Python intact on every supported Windows version.
$PythonProbe = 'import struct,sys; assert sys.version_info[:2] == (3,12), sys.version; assert struct.calcsize(chr(80)) == 8; print(sys.version)'
Invoke-Checked $PythonLauncher ($PythonPrefix + @("-c", $PythonProbe))

if (-not (Test-Path $BuildPython)) {
    Invoke-Checked $PythonLauncher ($PythonPrefix + @("-m", "venv", $BuildVenv))
}
Invoke-Checked $BuildPython @("-c", $PythonProbe)

Push-Location $RepoRoot
try {
    Invoke-Checked $BuildPython @("-m", "pip", "install", "--upgrade", "pip")
    Invoke-Checked $BuildPython @("-m", "pip", "install", "-e", ".[backend,dev]", "pyinstaller>=6.10,<7")
} finally {
    Pop-Location
}

if (-not $SkipTests) {
    $PreviousQtPlatform = $env:QT_QPA_PLATFORM
    $env:QT_QPA_PLATFORM = "offscreen"
    try {
        Push-Location $RepoRoot
        try {
            Invoke-Checked $BuildPython @("-m", "pytest", "-q")
        } finally {
            Pop-Location
        }
    } finally {
        $env:QT_QPA_PLATFORM = $PreviousQtPlatform
    }
}

foreach ($PathToRemove in @($DistApp, $PortableRoot)) {
    if (Test-Path $PathToRemove) {
        Remove-Item -Recurse -Force $PathToRemove
    }
}
New-Item -ItemType Directory -Force -Path $BuildRoot, $DistRoot, $ReleaseRoot | Out-Null

Invoke-Checked $BuildPython @(
    "-m", "PyInstaller", "--noconfirm", "--clean",
    "--distpath", $DistRoot,
    "--workpath", $BuildRoot,
    $SpecFile
)

$Executable = Join-Path $DistApp "HigherEducationTeachingAgent.exe"
if (-not (Test-Path $Executable)) {
    throw "PyInstaller completed but the application executable was not found: $Executable"
}

Invoke-Checked $Executable @("--check-resources")

New-Item -ItemType Directory -Force -Path $PortableRoot | Out-Null
Copy-Item (Join-Path $DistApp "*") $PortableRoot -Recurse -Force

if (-not $SkipInstaller) {
    $IsccPath = $null
    $IsccCommand = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($null -ne $IsccCommand) {
        $IsccPath = $IsccCommand.Source
    }
    if ($null -eq $IsccPath) {
        $InnoCandidates = @()
        if (-not [string]::IsNullOrWhiteSpace(${env:ProgramFiles(x86)})) {
            $InnoCandidates += Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"
        }
        if (-not [string]::IsNullOrWhiteSpace($env:ProgramFiles)) {
            $InnoCandidates += Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"
        }
        $IsccPath = $InnoCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    if ([string]::IsNullOrWhiteSpace($IsccPath)) {
        throw "Inno Setup 6 was not found. Install it or pass -SkipInstaller to build only the portable folder."
    }

    Push-Location $ScriptDir
    try {
        Invoke-Checked $IsccPath @("/DAppVersion=$Version", $InstallerFile)
    } finally {
        Pop-Location
    }
    $SetupPath = Join-Path $ReleaseRoot "HigherEducationTeachingAgent-Setup-$Version.exe"
    if (-not (Test-Path $SetupPath)) {
        throw "Inno Setup completed but the installer was not found: $SetupPath"
    }
    Write-Host "Installer: $SetupPath"
}

Write-Host "Portable package: $PortableRoot"
