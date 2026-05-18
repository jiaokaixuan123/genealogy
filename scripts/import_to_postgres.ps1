param(
    [string]$HostName = "localhost",
    [string]$Port = "5432",
    [string]$Database = "family_tree",
    [string]$Username = "postgres",
    [string]$DataDir = "../exports",
    [switch]$Reset
)

$ErrorActionPreference = "Stop"

# Auto-load .env file if DB_PASSWORD is not already set
if (-not $env:DB_PASSWORD) {
    $envFile = Join-Path (Split-Path $PSScriptRoot) ".env"
    if (Test-Path $envFile) {
        Get-Content $envFile | ForEach-Object {
            $line = $_.Trim()
            if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
                $key, $value = $line -split "=", 2
                [System.Environment]::SetEnvironmentVariable($key.Trim(), $value.Trim(), "Process")
            }
        }
        Write-Host "Loaded .env from $envFile" -ForegroundColor Cyan
    }
}

$env:PGPASSWORD = $env:DB_PASSWORD

if (-not $env:PGPASSWORD) {
    throw "DB_PASSWORD environment variable is empty. Please set it before running this script."
}

$psql = "psql"
if (-not (Get-Command $psql -ErrorAction SilentlyContinue)) {
    $fallback = "D:\\Postgre\\bin\\psql.exe"
    if (Test-Path $fallback) {
        $psql = $fallback
    } else {
        throw "psql not found in PATH and fallback path not found: $fallback"
    }
}

function Invoke-Psql([string]$Sql) {
    & $psql -v ON_ERROR_STOP=1 -h $HostName -p $Port -U $Username -d $Database -c $Sql
    if ($LASTEXITCODE -ne 0) {
        throw "psql command failed: $Sql"
    }
}

if ($Reset) {
    Write-Host "Resetting target tables before import..." -ForegroundColor Yellow
    Invoke-Psql "TRUNCATE TABLE genealogy_marriage, genealogy_member, genealogy_genealogycollaborator, genealogy_genealogy, auth_user RESTART IDENTITY CASCADE;"
}

$resolvedDataDir = (Resolve-Path $DataDir).Path.Replace('\', '/')

Invoke-Psql "\copy auth_user(id,password,last_login,is_superuser,username,first_name,last_name,email,is_staff,is_active,date_joined) from '$resolvedDataDir/auth_users.csv' with (format csv, header true, encoding 'utf8')"
Invoke-Psql "\copy genealogy_genealogy(id,title,surname,compiled_at,creator_id,created_at) from '$resolvedDataDir/genealogies.csv' with (format csv, header true, encoding 'utf8')"
Invoke-Psql "\copy genealogy_genealogycollaborator(id,genealogy_id,user_id,invited_by_id,role,created_at) from '$resolvedDataDir/genealogy_collaborators.csv' with (format csv, header true, encoding 'utf8')"
Invoke-Psql "\copy genealogy_member(id,genealogy_id,name,gender,birth_year,death_year,bio,generation,father_id,mother_id,created_by_id,created_at) from '$resolvedDataDir/members.csv' with (format csv, header true, encoding 'utf8')"
Invoke-Psql "\copy genealogy_marriage(id,genealogy_id,spouse1_id,spouse2_id,marriage_year,divorced_year) from '$resolvedDataDir/marriages.csv' with (format csv, header true, encoding 'utf8')"

Invoke-Psql "SELECT setval(pg_get_serial_sequence('auth_user', 'id'), COALESCE((SELECT MAX(id) FROM auth_user), 1), (SELECT COUNT(*) > 0 FROM auth_user));"
Invoke-Psql "SELECT setval(pg_get_serial_sequence('genealogy_genealogy', 'id'), COALESCE((SELECT MAX(id) FROM genealogy_genealogy), 1), (SELECT COUNT(*) > 0 FROM genealogy_genealogy));"
Invoke-Psql "SELECT setval(pg_get_serial_sequence('genealogy_genealogycollaborator', 'id'), COALESCE((SELECT MAX(id) FROM genealogy_genealogycollaborator), 1), (SELECT COUNT(*) > 0 FROM genealogy_genealogycollaborator));"
Invoke-Psql "SELECT setval(pg_get_serial_sequence('genealogy_member', 'id'), COALESCE((SELECT MAX(id) FROM genealogy_member), 1), (SELECT COUNT(*) > 0 FROM genealogy_member));"
Invoke-Psql "SELECT setval(pg_get_serial_sequence('genealogy_marriage', 'id'), COALESCE((SELECT MAX(id) FROM genealogy_marriage), 1), (SELECT COUNT(*) > 0 FROM genealogy_marriage));"

Write-Host "Import finished." -ForegroundColor Green
