<#
.SYNOPSIS
    One entry point for managing the PropIntel UAE Docker stack on Windows.

.DESCRIPTION
    Wraps docker compose with the project's files and profiles, so every container,
    image, network and volume stays grouped under the "propintel" project in
    Docker Desktop. Run without arguments (or with "help") for the command list.

.EXAMPLE
    ./scripts/dev.ps1 up
    ./scripts/dev.ps1 logs api
    ./scripts/dev.ps1 cli status
    ./scripts/dev.ps1 up -Prod
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Command = 'help',

    [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
    [string[]]$Arguments = @(),

    # Use production images (no bind mounts, no hot reload).
    [switch]$Prod,

    # Skip the confirmation prompt on destructive commands (reset, restore).
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$AllProfiles = @('--profile', 'app', '--profile', 'jobs', '--profile', 'tools')

function Get-ComposeFiles {
    if ($Prod) { return @('-f', 'docker-compose.yml') }
    return @('-f', 'docker-compose.yml', '-f', 'docker-compose.dev.yml')
}

function Invoke-Compose {
    param([string[]]$ComposeArgs)
    $all = @('compose') + (Get-ComposeFiles) + $ComposeArgs
    Write-Host ('> docker ' + ($all -join ' ')) -ForegroundColor DarkGray
    & docker @all
    if ($LASTEXITCODE -ne 0) { throw "docker compose exited with code $LASTEXITCODE" }
}

function Assert-DockerRunning {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
    $running = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = $previous
    if (-not $running) {
        throw 'Docker Engine is not running. Start Docker Desktop, wait for "Engine running", then try again.'
    }
}

function Initialize-EnvFile {
    if (-not (Test-Path '.env')) {
        Copy-Item '.env.example' '.env'
        Write-Host 'Created .env from .env.example. Review the values before you share anything.' -ForegroundColor Yellow
    }
}

function Get-EnvValue {
    param([string]$Name, [string]$Default)
    if (Test-Path '.env') {
        $line = Get-Content '.env' | Where-Object { $_ -match "^\s*$Name\s*=" } | Select-Object -First 1
        if ($line) {
            $value = ($line -split '=', 2)[1].Trim().Trim('"')
            if ($value) { return $value }
        }
    }
    return $Default
}

function Confirm-Destructive {
    param([string]$Message)
    if ($Force) { return $true }
    $answer = Read-Host "$Message Type DELETE to continue"
    return ($answer -eq 'DELETE')
}

$HelpText = @'
PropIntel UAE - Docker management (scripts/dev.ps1)

  Stack
    up               Start the database and the application (dev mode, hot reload).
                     Add -Prod to run the production images instead.
    db               Start only the database.
    down             Stop every project container. Data is kept.
    restart [svc]    Restart one service (db, api) or the whole stack.
    ps               List the project's containers with their health.
    logs [svc]       Follow logs for all services or one service.
    build            Build the project's images.

  Database
    migrate              Apply Alembic migrations.
    revision "<message>" Generate a new migration from model changes.
    psql                 Open psql inside the database container.
    backup               Write a compressed dump to ./backups.
    restore <file>       Restore a dump from ./backups (asks first).
    reset                Delete the database volume and start empty (asks first).

  Jobs and tools
    cli <args>       Run a backend command, for example:  cli status
    shell [svc]      Open a shell in a running container (default: api).
    tools            Start Adminer at http://localhost:8081 (server: db).
    clean            Remove stopped project containers and dangling project images.
'@

$user = Get-EnvValue -Name 'POSTGRES_USER' -Default 'propintel'
$db = Get-EnvValue -Name 'POSTGRES_DB' -Default 'propintel'

switch ($Command.ToLowerInvariant()) {
    'help' { Write-Host $HelpText }

    'up' {
        Assert-DockerRunning; Initialize-EnvFile
        Invoke-Compose @('--profile', 'app', 'up', '-d', '--build')
        Invoke-Compose @('--profile', 'app', 'ps')
        Write-Host 'API docs: http://localhost:8000/api/docs' -ForegroundColor Green
    }
    'db' {
        Assert-DockerRunning; Initialize-EnvFile
        Invoke-Compose @('up', '-d', 'db')
        Invoke-Compose @('ps', 'db')
    }
    'down' { Assert-DockerRunning; Invoke-Compose ($AllProfiles + @('down')) }
    'restart' { Assert-DockerRunning; Invoke-Compose ($AllProfiles + @('restart') + $Arguments) }
    'ps' { Assert-DockerRunning; Invoke-Compose ($AllProfiles + @('ps', '-a')) }
    'logs' { Assert-DockerRunning; Invoke-Compose ($AllProfiles + @('logs', '-f', '--tail', '200') + $Arguments) }
    'build' { Assert-DockerRunning; Invoke-Compose @('--profile', 'app', '--profile', 'jobs', 'build') }

    'migrate' { Assert-DockerRunning; Initialize-EnvFile; Invoke-Compose @('run', '--rm', 'migrate') }
    'revision' {
        if ($Arguments.Count -eq 0) { throw 'Usage: ./scripts/dev.ps1 revision "describe the change"' }
        Assert-DockerRunning
        Invoke-Compose @('run', '--rm', 'migrate', 'alembic', 'revision', '--autogenerate', '-m', ($Arguments -join ' '))
    }
    'psql' { Assert-DockerRunning; Invoke-Compose @('exec', 'db', 'psql', '-U', $user, '-d', $db) }
    'backup' {
        Assert-DockerRunning
        New-Item -ItemType Directory -Force -Path 'backups' | Out-Null
        $name = 'propintel-{0}.dump' -f (Get-Date -Format 'yyyyMMdd-HHmmss')
        # pg_dump writes inside the container to the mounted ./backups folder, so the
        # binary dump never passes through the PowerShell pipeline.
        Invoke-Compose @('exec', '-T', 'db', 'pg_dump', '-U', $user, '-d', $db, '-Fc', '-f', "/backups/$name")
        Write-Host "Backup written to backups/$name" -ForegroundColor Green
    }
    'restore' {
        if ($Arguments.Count -eq 0) { throw 'Usage: ./scripts/dev.ps1 restore <file in ./backups>' }
        $file = Split-Path -Leaf $Arguments[0]
        if (-not (Test-Path (Join-Path 'backups' $file))) { throw "backups/$file not found." }
        if (-not (Confirm-Destructive "This replaces the current database contents with backups/$file.")) { Write-Host 'Cancelled.'; return }
        Assert-DockerRunning
        Invoke-Compose @('exec', '-T', 'db', 'pg_restore', '--clean', '--if-exists', '--no-owner', '-U', $user, '-d', $db, "/backups/$file")
    }
    'reset' {
        if (-not (Confirm-Destructive 'This deletes the propintel-pgdata volume and every imported record.')) { Write-Host 'Cancelled.'; return }
        Assert-DockerRunning
        Invoke-Compose ($AllProfiles + @('down', '-v'))
        Write-Host 'Database volume removed. Run "./scripts/dev.ps1 up" to start fresh.' -ForegroundColor Yellow
    }

    'cli' { Assert-DockerRunning; Initialize-EnvFile; Invoke-Compose (@('run', '--rm', 'cli') + $Arguments) }
    'shell' {
        Assert-DockerRunning
        $service = 'api'
        if ($Arguments.Count -gt 0) { $service = $Arguments[0] }
        Invoke-Compose @('exec', $service, 'sh')
    }
    'tools' {
        Assert-DockerRunning
        Invoke-Compose @('--profile', 'tools', 'up', '-d', 'adminer')
        Write-Host 'Adminer: http://localhost:8081 (server: db)' -ForegroundColor Green
    }
    'clean' {
        Assert-DockerRunning
        Invoke-Compose ($AllProfiles + @('rm', '-f'))
        & docker image prune -f --filter 'label=com.propintel.project=propintel'
    }

    default {
        Write-Host "Unknown command '$Command'." -ForegroundColor Red
        Write-Host $HelpText
        exit 1
    }
}
