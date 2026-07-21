$sourceFile = "c:\Users\victo\Videos\gemelo-hidraulico\.agents\mcp_servers_template.json"

# ============================================================
# 1. Antigravity (Gemini) - uses mcpServers JSON format
# ============================================================
$antigravityPaths = @(
    "C:\Users\victo\.gemini\config\mcp_config.json"
)

foreach ($path in $antigravityPaths) {
    $dir = Split-Path -Path $path -Parent
    if (-not (Test-Path -Path $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    Copy-Item -Path $sourceFile -Destination $path -Force
    Write-Host "[Antigravity] MCP copiado a: $path"
}

# ============================================================
# 2. Cursor - uses .cursor/mcp.json (global) + project-level
# ============================================================
$cursorPaths = @(
    "C:\Users\victo\.cursor\mcp.json",
    "c:\Users\victo\Videos\gemelo-hidraulico\.cursor\mcp.json"
)

foreach ($path in $cursorPaths) {
    $dir = Split-Path -Path $path -Parent
    if (-not (Test-Path -Path $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    Copy-Item -Path $sourceFile -Destination $path -Force
    Write-Host "[Cursor] MCP copiado a: $path"
}

# ============================================================
# 3. VSCode - uses .vscode/mcp.json (project) + global
# ============================================================
$vscodePaths = @(
    "c:\Users\victo\Videos\gemelo-hidraulico\.vscode\mcp.json",
    "$env:APPDATA\Code\User\mcp.json"
)

foreach ($path in $vscodePaths) {
    $dir = Split-Path -Path $path -Parent
    if (-not (Test-Path -Path $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    Copy-Item -Path $sourceFile -Destination $path -Force
    Write-Host "[VSCode] MCP copiado a: $path"
}

# ============================================================
# 4. Claude Desktop
# ============================================================
$claudePath = "$env:APPDATA\Claude\claude_desktop_config.json"
$dir = Split-Path -Path $claudePath -Parent
if (-not (Test-Path -Path $dir)) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
}
Copy-Item -Path $sourceFile -Destination $claudePath -Force
Write-Host "[Claude Desktop] MCP copiado a: $claudePath"

# ============================================================
# 5. Cline / Roo Code extensions (VSCode + Cursor)
# ============================================================
$extensionPaths = @(
    "$env:APPDATA\Code\User\globalStorage\saoudrizwan.claude-dev\settings\cline_mcp_settings.json",
    "$env:APPDATA\Code\User\globalStorage\rooveterinaryinc.roo-cline\settings\cline_mcp_settings.json",
    "$env:APPDATA\Cursor\User\globalStorage\saoudrizwan.claude-dev\settings\cline_mcp_settings.json",
    "$env:APPDATA\Cursor\User\globalStorage\rooveterinaryinc.roo-cline\settings\cline_mcp_settings.json"
)

foreach ($path in $extensionPaths) {
    $dir = Split-Path -Path $path -Parent
    if (-not (Test-Path -Path $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    Copy-Item -Path $sourceFile -Destination $path -Force
    Write-Host "[Cline/Roo] MCP copiado a: $path"
}

Write-Host ""
Write-Host "=========================================="
Write-Host "Todas las configuraciones MCP sincronizadas correctamente."
Write-Host "=========================================="
Write-Host ""
Write-Host "NOTA: Codex usa TOML y OpenCode usa su propio formato."
Write-Host "Esos se configuraron por separado en:"
Write-Host "  - C:\Users\victo\.codex\config.toml"
Write-Host "  - c:\Users\victo\Videos\gemelo-hidraulico\opencode.json"
