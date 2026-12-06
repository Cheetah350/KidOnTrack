# Hosted CI fixture only. Never invoke on an owner's workstation.
param(
    [Parameter(Mandatory=$true)][ValidateSet('probe','add','remove')][string]$Operation,
    [Parameter(Mandatory=$true)][string]$CertificatePath,
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{64}$')][string]$ExpectedSha256
)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or $env:RUNNER_OS -cne 'Windows' -or -not $env:RUNNER_TEMP) {
    throw 'Disposable hosted Windows runner required'
}
$principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Hosted runner administrator required' }
$path = [IO.Path]::GetFullPath($CertificatePath)
$temp = [IO.Path]::GetFullPath($env:RUNNER_TEMP).TrimEnd('\') + '\'
if (-not $path.StartsWith($temp, [StringComparison]::OrdinalIgnoreCase)) { throw 'Certificate outside runner temp' }
$cert = [Security.Cryptography.X509Certificates.X509Certificate2]::new($path)
$sha = [Security.Cryptography.SHA256]::Create()
function Fingerprint($item) {
    return [BitConverter]::ToString($sha.ComputeHash($item.RawData)).Replace('-', '').ToLowerInvariant()
}
$store = [Security.Cryptography.X509Certificates.X509Store]::new('Root', 'LocalMachine')
try {
    if ($cert.HasPrivateKey -or (Fingerprint $cert) -cne $ExpectedSha256) { throw 'Fixture certificate identity mismatch' }
    $flags = [Security.Cryptography.X509Certificates.OpenFlags]::OpenExistingOnly
    if ($Operation -ne 'probe') { $flags = $flags -bor [Security.Cryptography.X509Certificates.OpenFlags]::ReadWrite }
    $store.Open($flags)
    $matches = @($store.Certificates | Where-Object { (Fingerprint $_) -ceq $ExpectedSha256 })
    if ($Operation -eq 'add') {
        if ($matches.Count -ne 0) { throw 'Fixture root already present' }
        $store.Add($cert)
    } elseif ($Operation -eq 'remove') {
        foreach ($match in $matches) { $store.Remove($match) }
    }
    $matches = @($store.Certificates | Where-Object { (Fingerprint $_) -ceq $ExpectedSha256 })
    if ($matches.Count -gt 1) { throw 'Ambiguous fixture root' }
    if ($matches.Count -eq 1) { 'present' } else { 'absent' }
} finally {
    $store.Close()
    $sha.Dispose()
    $cert.Dispose()
}
