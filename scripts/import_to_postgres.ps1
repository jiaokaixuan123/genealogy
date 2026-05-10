param(
    [string]$HostName = "localhost",
    [string]$Port = "5432",
    [string]$Database = "family_tree",
    [string]$Username = "postgres",
    [string]$DataDir = "./exports",
    [switch]$Reset
)

$ErrorActionPreference = "Stop"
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

$resolvedDataDir = (Resolve-Path $DataDir).Path.Replace('\\', '/')

Invoke-Psql "\copy auth_user(id,password,last_login,is_superuser,username,first_name,last_name,email,is_staff,is_active,date_joined) from '$resolvedDataDir/auth_users.csv' with (format csv, header true, encoding 'utf8')"
Invoke-Psql "\copy genealogy_genealogy(id,title,surname,compiled_at,creator_id,created_at) from '$resolvedDataDir/genealogies.csv' with (format csv, header true, encoding 'utf8')"
Invoke-Psql "\copy genealogy_genealogycollaborator(id,genealogy_id,user_id,invited_by_id,role,created_at) from '$resolvedDataDir/genealogy_collaborators.csv' with (format csv, header true, encoding 'utf8')"
Invoke-Psql "\copy genealogy_member(id,genealogy_id,name,gender,birth_year,death_year,bio,generation,father_id,mother_id,created_by_id,created_at) from '$resolvedDataDir/members.csv' with (format csv, header true, encoding 'utf8')"
Invoke-Psql "\copy genealogy_marriage(id,genealogy_id,spouse1_id,spouse2_id,marriage_year,divorced_year) from '$resolvedDataDir/marriages.csv' with (format csv, header true, encoding 'utf8')"

Write-Host "Import finished." -ForegroundColor Green
