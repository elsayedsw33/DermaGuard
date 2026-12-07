$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$failures = [System.Collections.Generic.List[string]]::new()
$ran = [System.Collections.Generic.List[string]]::new()

function Invoke-Check {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][scriptblock]$Command
    )

    Write-Host "`n== $Name ==" -ForegroundColor Cyan
    & $Command
    if ($LASTEXITCODE -ne 0) {
        $failures.Add($Name)
    }
    else {
        $ran.Add($Name)
    }
}

$backendPath = Join-Path $repoRoot 'backend'
$frontendPath = Join-Path $repoRoot 'frontend'
$requiredPaths = @(
    'AGENTS.md',
    'PRD.md',
    'TASKS.md',
    'README.md',
    'CONTRIBUTING.md',
    '.gitignore',
    '.pre-commit-config.yaml',
    'backend',
    'frontend',
    'docs'
)
$missingPaths = @($requiredPaths | Where-Object { -not (Test-Path (Join-Path $repoRoot $_)) })
if ($missingPaths.Count -gt 0) {
    $failures.Add("Repository layout (missing $($missingPaths -join ', '))")
}
else {
    $ran.Add('Repository layout')
}

if ((Test-Path (Join-Path $backendPath 'pyproject.toml')) -or (Test-Path (Join-Path $backendPath 'requirements-dev.txt'))) {
    Push-Location $backendPath
    try {
        $backendScripts = Join-Path $backendPath '.venv\Scripts'
        $ruffCommand = Join-Path $backendScripts 'ruff.exe'
        if (-not (Test-Path $ruffCommand)) {
            $ruffCommand = (Get-Command ruff -ErrorAction SilentlyContinue).Source
        }
        if ($ruffCommand) {
            Invoke-Check 'Backend lint (ruff)' { & $ruffCommand check --no-cache . }
        }
        else {
            Write-Warning 'Skipping backend lint: ruff is not installed.'
        }

        $mypyCommand = Join-Path $backendScripts 'mypy.exe'
        if (-not (Test-Path $mypyCommand)) {
            $mypyCommand = (Get-Command mypy -ErrorAction SilentlyContinue).Source
        }
        if ($mypyCommand) {
            Invoke-Check 'Backend type check (mypy)' { & $mypyCommand app }
        }
        else {
            Write-Warning 'Skipping backend type check: mypy is not installed.'
        }

        $pytestCommand = Join-Path $backendScripts 'pytest.exe'
        if (-not (Test-Path $pytestCommand)) {
            $pytestCommand = (Get-Command pytest -ErrorAction SilentlyContinue).Source
        }
        if ($pytestCommand) {
            Invoke-Check 'Backend tests (pytest)' { & $pytestCommand }
        }
        else {
            Write-Warning 'Skipping backend tests: pytest is not installed.'
        }
    }
    finally {
        Pop-Location
    }
}
else {
    Write-Host 'Backend checks not configured yet; skipping.' -ForegroundColor DarkGray
}

$frontendManifest = Join-Path $frontendPath 'package.json'
if (Test-Path $frontendManifest) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        $failures.Add('Frontend checks (npm unavailable)')
    }
    else {
        Push-Location $frontendPath
        try {
            $package = Get-Content $frontendManifest -Raw | ConvertFrom-Json
            foreach ($scriptName in @('lint', 'format:check', 'typecheck', 'test', 'build')) {
                if ($package.scripts.PSObject.Properties.Name -contains $scriptName) {
                    Invoke-Check "Frontend $scriptName" { npm run $scriptName }
                }
            }
        }
        finally {
            Pop-Location
        }
    }
}
else {
    Write-Host 'Frontend checks not configured yet; skipping.' -ForegroundColor DarkGray
}

if (Test-Path (Join-Path $repoRoot 'docker-compose.yml')) {
    $dockerCommand = (Get-Command docker -ErrorAction SilentlyContinue).Source
    if (-not $dockerCommand) {
        $dockerCandidates = @(
            'C:\Program Files\Docker\Docker\resources\bin\docker.exe',
            (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\resources\bin\docker.exe')
        )
        $dockerCommand = $dockerCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
    if ($dockerCommand) {
        Invoke-Check 'Docker Compose configuration' { & $dockerCommand compose config --quiet }
    }
    else {
        Write-Warning 'Skipping Docker Compose validation: Docker is not installed.'
    }
}

Write-Host "`nCompleted checks: $($ran.Count)"
if ($failures.Count -gt 0) {
    Write-Error "Failed checks: $($failures -join ', ')"
    exit 1
}

Write-Host 'All configured checks passed.' -ForegroundColor Green

