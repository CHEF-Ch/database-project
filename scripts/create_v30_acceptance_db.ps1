param (
    [Parameter(Mandatory)]
    [ValidatePattern('^MilkTeaShop_week11_v30[A-Za-z0-9_]{1,60}$')]
    [string]$Database,
    [string]$Server = '.\SQLEXPRESS',
    [switch]$SkipDataset
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $root

try {
    # v1.0 种子 → v2.2 → 演示账号 → v2.3…v2.7 → v3.0
    & (Join-Path $PSScriptRoot 'create_week11_acceptance_db.ps1') `
        -Database $Database -Server $Server -StopBeforeAudit
    if ($LASTEXITCODE -ne 0) { throw "创建 v2.2 基线失败：$Database" }

    # seed_app_users.py 和后续 Web 应用读取环境变量，必须与 sqlcmd 指向同一实例。
    $env:DB_SERVER = $Server
    $env:DB_NAME = $Database
    $env:DB_AUTH = 'trusted'
    $env:USER_STORE = 'db'
    python scripts/seed_app_users.py
    if ($LASTEXITCODE -ne 0) { throw '演示账号装载失败' }

    foreach ($script in @(
        'sql/migration_v2_3_audit.sql',
        'sql/migration_v2_4_transactions.sql',
        'sql/migration_v2_5_integrity.sql',
        'sql/coupon_grants.sql',
        'sql/migration_v2_6_order_permissions.sql',
        'sql/migration_v2_7_extensions.sql',
        'sql/migration_v3_0_prediction.sql'
    )) {
        Write-Host "apply $script"
        sqlcmd -S $Server -E -C -b -f 65001 -d $Database -i $script
        if ($LASTEXITCODE -ne 0) { throw "失败：$script" }
    }

    if (-not $SkipDataset) {
        python -X utf8 scripts/import_prediction_dataset.py --server $Server --database $Database
        if ($LASTEXITCODE -ne 0) { throw '第 15 周销量数据集导入失败' }
    }

    $version = sqlcmd -S $Server -E -C -b -h -1 -W -d $Database -Q `
        "SET NOCOUNT ON; SELECT CONVERT(nvarchar(20), value) FROM sys.extended_properties WHERE class=0 AND name=N'milktea_schema_version';"
    if ($LASTEXITCODE -ne 0) { throw '版本查询失败' }
    Write-Host "DONE  $Database  schema_version=$($version.Trim())"
}
finally {
    Pop-Location
}
