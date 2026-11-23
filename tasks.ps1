<#
EventDesk task runner (Windows PowerShell).
  .\tasks.ps1 setup     Install backend (.venv) and web dependencies
  .\tasks.ps1 db        Start local Supabase and reset it with migrations + seed (needs Docker)
  .\tasks.ps1 api       Run the FastAPI backend on :8000
  .\tasks.ps1 web       Run the web app on :5173
  .\tasks.ps1 check     Lint + tests (backend) and build (web)
  .\tasks.ps1 demo      Run the original synthetic closeout demo
  .\tasks.ps1 eval      Run the evaluation (added by WS5)
#>
param([Parameter(Position = 0)][string]$Task = 'help')

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Py = Join-Path $Root '.venv\Scripts\python.exe'

function Invoke-Step([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe $($Arguments -join ' ') failed ($LASTEXITCODE)" }
}

Push-Location $Root
try {
    switch ($Task) {
        'setup' {
            if (-not (Test-Path $Py)) { Invoke-Step 'python' @('-m', 'venv', '.venv') }
            Invoke-Step $Py @('-m', 'pip', 'install', '-r', 'requirements.lock')
            Invoke-Step $Py @('-m', 'pip', 'install', '--no-deps', '-e', '.')
            Push-Location web; try { Invoke-Step 'npm' @('ci') } finally { Pop-Location }
        }
        'db' {
            Invoke-Step 'npx' @('supabase', 'start')
            Invoke-Step 'npx' @('supabase', 'db', 'reset')
        }
        'api' { Invoke-Step $Py @('-m', 'uvicorn', 'eventdesk.api.app:app', '--reload', '--port', '8000') }
        'web' { Push-Location web; try { Invoke-Step 'npm' @('run', 'dev') } finally { Pop-Location } }
        'check' {
            Invoke-Step $Py @('-m', 'ruff', 'check', '.')
            Invoke-Step $Py @('-m', 'pytest', '-q')
            Push-Location web; try { Invoke-Step 'npm' @('run', 'build') } finally { Pop-Location }
        }
        'demo' { Invoke-Step $Py @('-m', 'eventdesk') }
        'eval' { Invoke-Step $Py (@('-m', 'evals.run') + $args) }
        default { Get-Content $PSCommandPath -TotalCount 11 }
    }
}
finally { Pop-Location }
