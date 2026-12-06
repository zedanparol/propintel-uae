"""Render the initial Alembic migration straight from the SQLAlchemy models.

Used once, when no database was available for `alembic revision --autogenerate`.
It builds the same operation objects autogenerate would (CreateTable, CreateIndex)
and renders them with Alembic's own code renderer. Later migrations use the normal
autogenerate path:  ./scripts/dev.ps1 revision "describe the change"
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from alembic.autogenerate import render_python_code  # noqa: E402
from alembic.operations import ops  # noqa: E402
from alembic.runtime.migration import MigrationContext  # noqa: E402
from sqlalchemy.dialects import postgresql  # noqa: E402

import app.models  # noqa: E402,F401
from app.database.base import Base  # noqa: E402

REVISION = "0001"
OUT = ROOT / "migrations" / "versions" / "20261201_0001_initial_schema.py"


def main() -> None:
    tables = Base.metadata.sorted_tables
    up = ops.UpgradeOps(ops=[])
    for table in tables:
        up.ops.append(ops.CreateTableOp.from_table(table))
        for index in sorted(table.indexes, key=lambda i: i.name or ""):
            up.ops.append(ops.CreateIndexOp.from_index(index))
    down = ops.DowngradeOps(ops=[ops.DropTableOp.from_table(t) for t in reversed(tables)])

    ctx = MigrationContext.configure(dialect=postgresql.dialect())
    imports: set[str] = set()
    up_code = render_python_code(up, migration_context=ctx, imports=imports)
    down_code = render_python_code(down, migration_context=ctx)

    body = f'''"""Initial schema: provenance, reference data, market facts, economics, platform.

Revision ID: {REVISION}
Revises:
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
{chr(10).join(sorted(imports))}

revision: str = "{REVISION}"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Extensions first; IF NOT EXISTS so managed databases that pre-install them are fine.
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
{up_code}


def downgrade() -> None:
{down_code}
'''
    OUT.write_text(body, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(tables)} tables)")


if __name__ == "__main__":
    main()
