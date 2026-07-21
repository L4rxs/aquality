$skillsDir = "c:\Users\victo\Videos\gemelo-hidraulico\.agents\skills"
$cursorRulesDir = "c:\Users\victo\Videos\gemelo-hidraulico\.cursor\rules"

if (-not (Test-Path $cursorRulesDir)) {
    New-Item -ItemType Directory -Force -Path $cursorRulesDir | Out-Null
}

$skillDirs = Get-ChildItem -Path $skillsDir -Directory

foreach ($dir in $skillDirs) {
    $skillFile = Join-Path $dir.FullName "SKILL.md"
    if (Test-Path $skillFile) {
        $skillName = $dir.Name
        $targetFile = Join-Path $cursorRulesDir "$skillName.mdc"
        
        $content = Get-Content $skillFile -Raw
        
        # Cursor reads .mdc with 'description' and 'globs' in YAML frontmatter.
        # Try to extract the description if it exists in the original file.
        $description = $skillName
        if ($content -match "(?s)---\s*.*?description:\s*(.*?)\s*---") {
            $description = $matches[1] -replace '"', '' -replace "'", ''
        }
        
        # Construir el nuevo contenido MDC
        $mdcContent = @"
---
description: $description
globs: *
---
$content
"@
        
        Set-Content -Path $targetFile -Value $mdcContent -Encoding UTF8
        Write-Host "Skill $skillName exportada a Cursor ($targetFile)"
    }
}
Write-Host "Todas las skills han sido exportadas a Cursor."
