[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$NsisCompiler,
    [Parameter(Mandatory)][string]$Python,
    [string]$BuildRoot = (Join-Path $PSScriptRoot '.build'),
    [string]$Wheelhouse
)

$ErrorActionPreference = 'Stop'
$NsisCompiler = (Resolve-Path -LiteralPath $NsisCompiler).Path
$Python = (Resolve-Path -LiteralPath $Python).Path
$BuildRoot = [IO.Path]::GetFullPath($BuildRoot)
$nsisVersion = & $NsisCompiler /VERSION
if ($LASTEXITCODE -ne 0 -or ($nsisVersion -join '').Trim() -ne 'v3.13') {
    throw 'Use the pinned NSIS 3.13 compiler.'
}

function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program exited with code $LASTEXITCODE" }
}

Invoke-Checked $Python @('-I','-c',"import platform, sys; assert sys.version_info[:3] == (3, 12, 10) and platform.machine() == 'AMD64'")
if (Test-Path -LiteralPath $BuildRoot) {
    throw "Use a fresh build directory: $BuildRoot"
}
if ($Wheelhouse) { $Wheelhouse = (Resolve-Path -LiteralPath $Wheelhouse).Path }
New-Item -ItemType Directory -Path $BuildRoot | Out-Null
$previousPyiCache = $env:PYINSTALLER_CONFIG_DIR
$env:PYINSTALLER_CONFIG_DIR = Join-Path $BuildRoot 'cache'
Push-Location -LiteralPath $PSScriptRoot
try {
    $venv = Join-Path $BuildRoot 'venv'
    Invoke-Checked $Python @('-I','-m','venv',$venv)
    $builder = Join-Path $venv 'Scripts\python.exe'
    $pipArgs = @('-I','-m','pip','--isolated','--disable-pip-version-check','install',
                '--require-hashes','--only-binary=:all:','-r','requirements-windows-x64.lock')
    if ($Wheelhouse) {
        $pipArgs += @('--no-index','--find-links',$Wheelhouse)
    } else {
        $pipArgs += @('--index-url','https://pypi.org/simple')
    }
    Invoke-Checked $builder $pipArgs
    Invoke-Checked $builder @('-I','-m','pip','check')
    Invoke-Checked $builder @('-B','-m','unittest','discover','-s','tests','-q')
    $dist = Join-Path $BuildRoot 'dist'
    $pyiWork = Join-Path $BuildRoot 'pyinstaller'
    $icon = Join-Path $PSScriptRoot 'room_audio.ico'
    $entry = Join-Path $PSScriptRoot 'room_audio.py'
    Invoke-Checked $builder @('-I','-m','PyInstaller',
        '--noconfirm','--clean','--onedir','--windowed','--noupx','--debug','noarchive',
        '--name','RoomAudio','--icon',$icon,'--specpath',$BuildRoot,
        '--distpath',$dist,'--workpath',$pyiWork,'--add-data',"$icon;.",
        '--collect-all','zeroconf',$entry)
    $stage = Join-Path $dist 'RoomAudio'
    $removeList = Join-Path $BuildRoot 'uninstall-files.nsh'
    $nsisLicense = Join-Path (Split-Path -Parent $NsisCompiler) 'COPYING'
    Invoke-Checked $builder @('-I','tools/stage_windows.py',$stage,$removeList,$nsisLicense)
    $out = Join-Path $BuildRoot 'release'
    New-Item -ItemType Directory -Path $out | Out-Null
    $package = Join-Path $out 'xiaomi-room-audio-1.0.0-rc.2-wasapi-x64-setup.exe'
    Invoke-Checked $NsisCompiler @('/INPUTCHARSET','UTF8',
        "/DSTAGE_DIR=$stage","/DOUTPUT_EXE=$package","/DREMOVE_LIST=$removeList",'installer\room-audio.nsi')
    Get-FileHash -Algorithm SHA256 -LiteralPath $package
} finally {
    Pop-Location
    $env:PYINSTALLER_CONFIG_DIR = $previousPyiCache
}
