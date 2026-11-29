param(
    [string]$PublisherName = "Tural",
    [string]$ExePath = ""
)

$ErrorActionPreference = "Stop"

if (-not $ExePath) {
    $found = Get-ChildItem -Path (Join-Path $PSScriptRoot "..\build\windows") -Filter "*.exe" -Recurse -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($found) {
        $ExePath = $found.FullName
    }
}

if (-not $ExePath -or -not (Test-Path $ExePath)) {
    Write-Host "[ERR] Executable .exe not found. Run build first." -ForegroundColor Red
    exit 1
}

$cert = Get-ChildItem -Path "Cert:\CurrentUser\My" -CodeSigningCert |
    Where-Object { $_.Subject -eq "CN=$PublisherName" -and $_.NotAfter -gt (Get-Date) } |
    Sort-Object NotAfter -Descending |
    Select-Object -First 1

if (-not $cert) {
    $cert = New-SelfSignedCertificate `
        -Type CodeSigningCert `
        -Subject "CN=$PublisherName" `
        -FriendlyName "World Code Signing ($PublisherName)" `
        -CertStoreLocation "Cert:\CurrentUser\My" `
        -NotAfter (Get-Date).AddYears(5)

    foreach ($storeName in @("Root", "TrustedPublisher")) {
        $store = New-Object System.Security.Cryptography.X509Certificates.X509Store($storeName, "CurrentUser")
        $store.Open("ReadWrite")
        $store.Add($cert)
        $store.Close()
    }
}

Set-AuthenticodeSignature -FilePath $ExePath -Certificate $cert -HashAlgorithm SHA256 | Out-Null
Write-Host "[OK] Signed $ExePath by Publisher: $PublisherName" -ForegroundColor Green
