# Docker setup

Everything Docker-related follows one set of conventions, so the stack stays easy
to manage from Docker Desktop, the command line or CI.

## Layout

```
propintel-uae/
├── docker-compose.yml          base stack: services, profiles, health checks, volume, network
├── docker-compose.dev.yml      dev overrides: dev image target, bind-mounted source, hot reload
├── .env.example                every variable, documented; copied to .env on first run
├── scripts/dev.ps1             management commands for Windows
├── Makefile                    the same commands for macOS, Linux and CI
├── backups/                    database dumps (git-ignored, mounted at /backups in the db container)
└── infrastructure/docker/
    ├── backend/
    │   ├── Dockerfile               multi-stage: base -> deps -> dev | prod
    │   └── Dockerfile.dockerignore  per-image ignore list (BuildKit reads it automatically)
    ├── frontend/                    added with the Next.js app
    └── db/initdb/                   SQL run once when the database volume is created
```

## Naming conventions

| Thing | Name | Why |
| --- | --- | --- |
| Compose project | `propintel` | Docker Desktop groups all containers under it |
| Containers | `propintel-<service>` (`propintel-db`, `propintel-api`) | Readable in `docker ps` and logs |
| Images | `propintel/<service>:<tag>` (`:dev` or `:local`) | One namespace; dev and prod builds never overwrite each other |
| Network | `propintel-net` | Explicit, not a generated `<folder>_default` |
| Volume | `propintel-pgdata` | The only stateful volume; deleted only by `reset` |
| Labels | `com.propintel.role` = `data`, `app`, `job` or `tool` | Filter: `docker ps --filter label=com.propintel.role=app` |

All published ports bind to `127.0.0.1`, so nothing is exposed to the local
network. Container logs rotate at 10 MB, keeping 3 files.

## Profiles

| Profile | Services | Started by |
| --- | --- | --- |
| (none) | `db` | `dev.ps1 db`, and as a dependency of everything else |
| `app` | `migrate` (runs, then exits), `api`, later `web` | `dev.ps1 up` |
| `jobs` | `cli` (one-off backend commands) | `dev.ps1 cli <command>` |
| `tools` | `adminer` | `dev.ps1 tools` |

`api` starts only after `db` is healthy and `migrate` has finished successfully.

## Everyday commands

Windows (PowerShell, from the repository root):

```powershell
./scripts/dev.ps1 up          # database + API with hot reload
./scripts/dev.ps1 ps          # what is running, with health
./scripts/dev.ps1 logs api    # follow one service
./scripts/dev.ps1 cli status  # run a backend command in a throwaway container
./scripts/dev.ps1 backup      # dump to ./backups
./scripts/dev.ps1 down        # stop everything, keep data
```

macOS, Linux and CI use the same names: `make up`, `make logs s=api`,
`make cli c="status"`.

## Dev versus production images

- `docker-compose.dev.yml` builds the `dev` target, mounts `./backend` into the
  container and runs Uvicorn with `--reload`. Test tools are included.
- `./scripts/dev.ps1 up -Prod` uses only `docker-compose.yml`: the `prod` target
  copies the code into the image and runs as a non-root user with two workers.
  This is the image used for deployment.

## Data on the host

`./data` and `./models` are bind-mounted, so raw datasets, processed files and
model artifacts stay visible on the host, survive container rebuilds and stay out
of images. Both are git-ignored except their READMEs and the small sample files.
