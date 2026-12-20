#!/usr/bin/env python
"""Import products from a CSV file into the SkinWise catalog.

CSV columns required: brand,name,category,price,currency,ingredients,source_url

Rows missing ``source_url`` or ``ingredients`` are rejected (and reported).
Rows whose brand is ``EXAMPLE`` or whose name starts with ``EXAMPLE`` are
skipped so the template file never seeds fake products.

Example:
    python scripts/import_products.py --csv data/products.csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.core.config import Settings
from backend.app.core.database import make_engine, make_session_factory
from backend.app.models import Base
from backend.app.services.product_service import (
    import_products,
    parse_products_csv,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import SkinWise products from CSV")
    parser.add_argument(
        "--csv",
        type=Path,
        default=REPO_ROOT / "data" / "products_template.csv",
        help="Path to the CSV file (default: data/products_template.csv)",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Override DATABASE_URL for this run",
    )
    parser.add_argument(
        "--create-tables",
        action="store_true",
        help="Create tables directly if they do not exist (for local dev; use Alembic in production)",
    )
    args = parser.parse_args(argv)

    if not args.csv.is_file():
        print(f"CSV file not found: {args.csv}", file=sys.stderr)
        return 2

    try:
        parsed = parse_products_csv(args.csv)
    except (OSError, ValueError) as exc:
        print(f"Invalid CSV: {exc}", file=sys.stderr)
        return 2

    settings = Settings(database_url=args.database_url) if args.database_url else Settings()
    engine = make_engine(settings.database_url)
    try:
        if args.create_tables:
            Base.metadata.create_all(engine)
        session_factory = make_session_factory(engine)
        with session_factory() as db:
            inserted, updated = import_products(db, parsed.rows)
    except Exception as exc:  # noqa: BLE001 - report safe error and exit non-zero
        print(f"Import failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    print(
        f"Imported {inserted} new product(s), updated {updated} product(s), "
        f"skipped {parsed.skipped_examples} EXAMPLE row(s), "
        f"rejected {len(parsed.rejected)} row(s)."
    )
    for rejection in parsed.rejected:
        print(f"  Rejected line {rejection.line_number}: {rejection.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
