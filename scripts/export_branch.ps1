param(
    [Parameter(Mandatory = $true)][int]$RootMemberId,
    [string]$HostName = "localhost",
    [string]$Port = "5432",
    [string]$Database = "family_tree",
    [string]$Username = "postgres",
    [string]$OutputFile = "./exports/branch_backup.csv"
)

$ErrorActionPreference = "Stop"
$env:PGPASSWORD = $env:DB_PASSWORD

$sql = @"
\copy (
WITH RECURSIVE branch AS (
    SELECT id, 0 AS depth, ARRAY[id] AS path
    FROM genealogy_member
    WHERE id = $RootMemberId

    UNION ALL

    SELECT c.id, b.depth + 1, b.path || c.id
    FROM branch b
    JOIN genealogy_member c
      ON c.father_id = b.id OR c.mother_id = b.id
    WHERE NOT c.id = ANY(b.path)
)
SELECT m.*
FROM genealogy_member m
JOIN branch b ON b.id = m.id
ORDER BY b.depth, m.id
) TO '$OutputFile' WITH (format csv, header true, encoding 'utf8')
"@

psql -h $HostName -p $Port -U $Username -d $Database -c $sql
Write-Host "Branch export finished: $OutputFile" -ForegroundColor Green
