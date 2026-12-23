$destino = Join-Path $PSScriptRoot '..\.env'
if (Test-Path $destino) { Write-Host '.env já existe; nada foi alterado.'; exit 0 }
function New-Segredo {
    $b = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
    ($b | ForEach-Object { $_.ToString('x2') }) -join ''
}
$linhas = Get-Content (Join-Path $PSScriptRoot '..\.env.example') -Encoding UTF8 | ForEach-Object {
    if ($_ -match '^(POSTGRES_PASSWORD|SECRET_KEY|ADMIN_TOKEN)=$') { "$($Matches[1])=$(New-Segredo)" } else { $_ }
}
[IO.File]::WriteAllLines($destino, [string[]]$linhas)
Write-Host '.env criado.'
