# Exercise both unsigned installers in the current disposable CI user profile.
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'Requires a GitHub-hosted Windows runner'
}
$programs = Join-Path $env:LOCALAPPDATA 'Programs/KidOnTrack'
$profiles = Join-Path $env:LOCALAPPDATA 'KidOnTrack'
if ((Test-Path $programs) -or (Test-Path $profiles)) { throw 'Expected a fresh profile' }

function InstallProcess($exe, $arguments) {
    $process = Start-Process -FilePath $exe -ArgumentList $arguments -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Installer failed with exit code $($process.ExitCode)" }
}

$package = Join-Path $env:RUNNER_TEMP 'innosetup-6.7.3.exe'
$tools = Join-Path $env:RUNNER_TEMP 'kot-iscc'
Invoke-WebRequest 'https://github.com/jrsoftware/issrc/releases/download/is-6_7_3/innosetup-6.7.3.exe' -OutFile $package
if ((Get-FileHash $package).Hash -ne '9c73c3bae7ed48d44112a0f48e66742c00090bdb5bef71d9d3c056c66e97b732') {
    throw 'Unexpected Inno Setup compiler package'
}
$silent = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-'
InstallProcess $package "$silent /CURRENTUSER /DIR=`"$tools`""
python -m windows.installer_build --compiler (Join-Path $tools 'ISCC.exe')
if ($LASTEXITCODE -ne 0) { throw 'Publish validation or compilation failed' }

foreach ($role in 'Server','Client') {
    $profile = New-Item -ItemType Directory -Path (Join-Path $profiles $role) -Force
    Set-Content -LiteralPath (Join-Path $profile 'synthetic-retention.txt') -Value $role -NoNewline
    $installer = "out/installers/KidOnTrack-$role-0.9RC1-x64-unsigned.exe"
    InstallProcess $installer $silent
    $source = (Resolve-Path "out/$role").Path
    foreach ($file in Get-ChildItem $source -File -Recurse -Force) {
        $relative = [IO.Path]::GetRelativePath($source, $file.FullName)
        $installed = Join-Path $programs $role $relative
        if ((Get-FileHash -LiteralPath $installed).Hash -ne (Get-FileHash -LiteralPath $file.FullName).Hash) {
            throw "Installed $role payload mismatch"
        }
    }
}
foreach ($role in 'Client','Server') {
    InstallProcess (Join-Path $programs $role 'unins000.exe') $silent
    if (Test-Path (Join-Path $programs $role "KidOnTrack.$role.exe")) { throw 'Uninstall left the executable' }
    foreach ($owner in 'Client','Server') {
        if ((Get-Content -Raw -LiteralPath (Join-Path $profiles $owner 'synthetic-retention.txt')) -cne $owner) {
            throw 'Uninstall changed profile data'
        }
    }
    if ($role -eq 'Client' -and !(Test-Path (Join-Path $programs 'Server/KidOnTrack.Server.exe'))) {
        throw 'Client removal affected server installation'
    }
}

# The unified launcher must use these same payloads. Silent installs never
# infer consent to both roles or start the tray/client in a headless session.
$launcher = 'out/installers/KidOnTrack-Setup-0.9RC1-x64-unsigned.exe'
if (!(Test-Path -LiteralPath $launcher -PathType Leaf)) { throw 'Missing unified installer' }
function Assert-RefusedSetup([string] $options) {
    $result = Start-Process -FilePath $launcher -ArgumentList "$silent /LANG=en $options" -Wait -PassThru
    if ($result.ExitCode -eq 0) { throw 'Unexpected installation success' }
}
Assert-RefusedSetup ''
Assert-RefusedSetup '/KOTROLE=unknown'
foreach ($selection in 'client','server','both') {
    $language = if ($selection -eq 'server') { 'en' } else { 'fr' }
    InstallProcess $launcher "$silent /LANG=$language /KOTROLE=$selection"
    if ($selection -eq 'client') {
        # Existing second role must be detected before installing the first.
        Assert-RefusedSetup '/KOTROLE=both'
    }
    foreach ($role in 'Server','Client') {
        $path = Join-Path $programs $role
        if ($selection -ne 'both' -and $selection -ne $role) {
            if (Test-Path -LiteralPath $path) { throw "Unselected $role installed" }
            continue
        }
        foreach ($name in "KidOnTrack.$role.exe", 'unins000.exe', 'LICENSE', 'THIRD-PARTY-NOTICES.md') {
            if (!(Test-Path -LiteralPath (Join-Path $path $name) -PathType Leaf)) { throw "Missing $role program file" }
        }
        $app = "KidOnTrack.$role.exe"
        if ((Get-FileHash -LiteralPath (Join-Path $path $app)).Hash -ne
            (Get-FileHash -LiteralPath (Join-Path "out/$role" $app)).Hash) { throw "Wrong $role executable" }
        if (Get-Process -Name "KidOnTrack.$role" -ErrorAction SilentlyContinue) { throw 'Unexpected launch' }
    }
    foreach ($role in 'Client','Server') {
        if ($selection -eq 'both' -or $selection -eq $role) {
            InstallProcess (Join-Path $programs $role 'unins000.exe') $silent
        }
        if (Test-Path (Join-Path $programs $role "KidOnTrack.$role.exe")) { throw 'Uninstall left the executable' }
        if ((Get-Content -Raw -LiteralPath (Join-Path $profiles $role 'synthetic-retention.txt')) -cne $role) {
            throw 'Combined setup changed profile data'
        }
    }
}
