param(
    [Parameter(Mandatory = $true)]
    [string]$SecretsPath,
    [Parameter(Mandatory = $true)]
    [string]$Command,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$CommandArgs
)

$ErrorActionPreference = "Stop"
$protected = Get-Content -Raw -LiteralPath $SecretsPath | ConvertFrom-Json
$encodedUser = [System.Uri]::EscapeDataString([string]$protected.app_user)
$encodedPassword = [System.Uri]::EscapeDataString([string]$protected.app_password)

$env:DATABASE_URL = "postgresql+psycopg://${encodedUser}:${encodedPassword}@$($protected.host):$($protected.port)/$($protected.database)"
$encodedTestDatabase = [System.Uri]::EscapeDataString([string]$protected.test_database)
$env:BOSLA_PG_URL = "postgresql+psycopg://${encodedUser}:${encodedPassword}@$($protected.host):$($protected.port)/${encodedTestDatabase}"
$env:SECRET_KEY = [string]$protected.secret_key
$env:FIRST_ADMIN_EMAIL = [string]$protected.admin_email
$env:FIRST_ADMIN_PASSWORD = [string]$protected.admin_password
$env:PHASE1_EXPECTED_DATABASE = [string]$protected.database

& ".\.venv\Scripts\python.exe" "-m" "scripts.phase1_guard"
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

& $Command @CommandArgs
exit $LASTEXITCODE
