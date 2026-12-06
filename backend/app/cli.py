"""Command-line entry point: `python -m app.cli <command>` (or `propintel <command>`).

In Docker:  ./scripts/dev.ps1 cli <command>   |   make cli c="<command>"
Commands are added here as each pipeline and model stage is built."""

from __future__ import annotations

import argparse
import json
import os
import sys

from app.core.config import get_settings
from app.pipelines.sources import SOURCES

# Listed here, not imported from the pipelines, so every command starts without loading pandas.
DATASETS = (
    "areas",
    "building_parts",
    "buildings",
    "dubai_cpi",
    "projects",
    "rents",
    "sale_index",
    "sales",
    "valuations",
    "worldbank",
)


def cmd_status(_: argparse.Namespace) -> int:
    from app.database.session import database_status

    s = get_settings()
    report = {
        "environment": s.app_env,
        **database_status(),
        "llm_provider": "openai" if s.openai_enabled else "offline",
        "data_dir": str(s.data_dir),
        "model_dir": str(s.model_dir),
    }
    print(json.dumps(report, indent=2))
    return 0 if report.get("database") == "ok" else 1


def cmd_create_admin(_: argparse.Namespace) -> int:
    """Create or promote the first administrator from BOOTSTRAP_ADMIN_* variables.
    The password is read from the environment only, never from the command line,
    so it does not end up in shell history."""
    from sqlalchemy import select

    from app.core.security import hash_password, password_problems
    from app.database.session import session_scope
    from app.models import User

    email = (os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or "").strip().lower()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or ""
    if not email or not password:
        print("Set BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD in .env first.", file=sys.stderr)
        return 2
    problems = password_problems(password, get_settings().password_min_length)
    if problems:
        print("Password rejected: " + " ".join(problems), file=sys.stderr)
        return 2
    with session_scope() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            db.add(User(email=email, password_hash=hash_password(password), role="admin", display_name="Administrator"))
            print("Administrator created.")
        else:
            user.role = "admin"
            user.password_hash = hash_password(password)
            print("Existing user promoted to administrator and password updated.")
    return 0


def _print_manifest(m: dict) -> None:
    from pathlib import Path

    report = json.loads(Path(m["outputs"]["manifest"]).read_text(encoding="utf-8"))["report"]
    print(f"status: {m['status']}  version: {m['version_label']}")
    print(f"period: {m.get('reporting_period_start')} to {m.get('reporting_period_end')}")
    print("rows: " + ", ".join(f"{k}={v:,}" for k, v in report["counts"].items()))
    if report["rejected"]:
        print("rejected: " + ", ".join(f"{k}={v:,}" for k, v in report["rejected"].items()))
    for issue in report["issues"]:
        print(f"  [{issue['severity']}] {issue['code']} x{issue['count']:,}: {issue['message'][:140]}")
    print(f"report: {m['outputs']['report']}")


def _progress(_: int, rows: int) -> None:
    print(f"  read {rows:,} rows", file=sys.stderr, flush=True)


def cmd_ingest(args: argparse.Namespace) -> int:
    """Validate and clean a downloaded or uploaded file, or the numbered parts of one (raw copies kept unchanged)."""
    from datetime import UTC, datetime
    from pathlib import Path

    from app.pipelines.run import ingest_files

    retrieved = datetime.fromisoformat(args.retrieved_at).replace(tzinfo=UTC) if args.retrieved_at else None
    m = ingest_files(
        args.dataset,
        [Path(f) for f in args.files],
        source_key=args.source,
        retrieval_method=args.method,
        source_url=args.url,
        retrieved_at=retrieved,
        notes=args.notes,
        progress=_progress,
    )
    _print_manifest(m)
    return 0 if m["status"] == "succeeded" else 1


def cmd_fetch(args: argparse.Namespace) -> int:
    """Download from a source with documented scriptable access, then ingest it."""
    from pathlib import Path

    from app.pipelines.run import ingest_file

    if args.source != "worldbank":
        print(
            "Only 'worldbank' can be fetched automatically. DLD portal files are downloaded by hand (the portal "
            "uses reCAPTCHA) and imported with the ingest command.",
            file=sys.stderr,
        )
        return 2
    from app.pipelines.connectors import worldbank

    raw = worldbank.fetch(country=args.country)
    data_dir = get_settings().data_dir
    m = ingest_file("worldbank", Path(data_dir) / raw.stored_path, source_key="world_bank", retrieval_method="download")
    _print_manifest(m)
    return 0 if m["status"] == "succeeded" else 1


def cmd_ingest_inbox(_: argparse.Namespace) -> int:
    """Import every recognised file in data/inbox/."""
    from app.pipelines.inbox import ingest_inbox

    results = ingest_inbox(progress=_progress)
    if not results:
        print("The inbox is empty. Put downloaded CSV (plain or .gz) or Excel files in data/inbox/ first.")
        return 0
    for r in results:
        print(f"{r.status:>9}  {r.file}  ({r.dataset or 'unrecognised'}): {r.message}")
        if r.report:
            print(f"           report: {r.report}")
    return 0 if all(r.status == "succeeded" for r in results) else 1


def cmd_train_valuation(_: argparse.Namespace) -> int:
    """Train and evaluate the valuation model on the imported DLD market sales."""
    from app.ml.train import main as train_main

    return train_main()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="propintel", description="PropIntel UAE backend commands")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Show database, PostGIS and configuration status").set_defaults(func=cmd_status)
    sub.add_parser("create-admin", help="Create the first administrator from BOOTSTRAP_ADMIN_* variables").set_defaults(
        func=cmd_create_admin
    )
    ing = sub.add_parser("ingest", help="Validate and clean a source file (or its numbered parts) into data/processed")
    ing.add_argument("dataset", choices=DATASETS)
    ing.add_argument("files", nargs="+", help="One file, or every numbered part of one file, in order")
    ing.add_argument("--source", required=True, choices=sorted(SOURCES), help="Where the file came from")
    ing.add_argument("--method", default="manual", choices=["manual", "upload", "download"])
    ing.add_argument("--url", default=None, help="Where the file was downloaded from")
    ing.add_argument("--retrieved-at", default=None, help="Retrieval date (YYYY-MM-DD) if not today")
    ing.add_argument("--notes", default=None)
    ing.set_defaults(func=cmd_ingest)
    sub.add_parser("train-valuation", help="Train and evaluate the valuation model on imported DLD sales").set_defaults(
        func=cmd_train_valuation
    )
    sub.add_parser("ingest-inbox", help="Import every recognised file in data/inbox/").set_defaults(
        func=cmd_ingest_inbox
    )
    fet = sub.add_parser("fetch", help="Download from a source with a documented API, then ingest")
    fet.add_argument("source", choices=["worldbank"])
    fet.add_argument("--country", default="ARE")
    fet.set_defaults(func=cmd_fetch)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Arabic column names must print on any Windows console
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
