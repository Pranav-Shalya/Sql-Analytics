"""Database Build Script for Urban Retail Co. Inventory Analytics.

Reads raw inventory CSV, executes schema.sql and insert_clean.sql,
populates star-schema tables in SQLite, and builds performance indexes.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sqlite3
from typing import BinaryIO, Union
import pandas as pd


def get_default_paths() -> tuple[Path, Path, Path, Path]:
    """Resolve default paths relative to the project root directory."""
    project_root = Path(__file__).resolve().parent.parent
    db_path = project_root / "inventory.db"
    csv_path = project_root / "data" / "inventory_forecasting.csv"
    schema_sql_path = project_root / "sql" / "schema.sql"
    insert_sql_path = project_root / "sql" / "insert_clean.sql"
    return project_root, db_path, csv_path, schema_sql_path, insert_sql_path


def build_database(
    csv_source: Union[str, Path, BinaryIO, pd.DataFrame],
    db_path: Union[str, Path] | None = None,
    schema_sql_path: Union[str, Path] | None = None,
    insert_sql_path: Union[str, Path] | None = None,
) -> dict[str, int]:
    """Create and populate the SQLite inventory database from a CSV source.

    Args:
        csv_source: File path, file buffer/uploader, or pre-loaded DataFrame.
        db_path: Destination path for SQLite database file.
        schema_sql_path: Path to schema.sql file.
        insert_sql_path: Path to insert_clean.sql file.

    Returns:
        dict mapping table names to their row counts.
    """
    _, default_db, _, default_schema, default_insert = get_default_paths()
    target_db = Path(db_path) if db_path else default_db
    schema_file = Path(schema_sql_path) if schema_sql_path else default_schema
    insert_file = Path(insert_sql_path) if insert_sql_path else default_insert

    # Ensure parent directories exist
    target_db.parent.mkdir(parents=True, exist_ok=True)

    # 1. Read input dataset into pandas DataFrame
    if isinstance(csv_source, pd.DataFrame):
        df_raw = csv_source
    else:
        df_raw = pd.read_csv(csv_source)

    conn = sqlite3.connect(str(target_db))
    cursor = conn.cursor()

    try:
        # 2. Execute schema.sql to create star schema & staging table
        with open(schema_file, "r", encoding="utf-8") as sf:
            schema_script = sf.read()
        cursor.executescript(schema_script)
        conn.commit()

        # 3. Populate stg_inventory_raw from DataFrame
        cursor.execute("DELETE FROM stg_inventory_raw;")
        conn.commit()
        df_raw.to_sql("stg_inventory_raw", conn, if_exists="append", index=False)

        # 4. Execute insert_clean.sql to clean staging and populate dimensions/facts
        with open(insert_file, "r", encoding="utf-8") as inf:
            insert_script = inf.read()
        cursor.executescript(insert_script)
        conn.commit()

        # 5. Create performance indexes on fact table
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_fact_store_product ON fact_inventory(store_id, product_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_fact_date ON fact_inventory(date_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_fact_promo ON fact_inventory(promo_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_fact_weather ON fact_inventory(weather_id);"
        )
        conn.commit()

        # 6. Verify table counts
        tables = [
            "dim_date",
            "dim_store",
            "dim_product",
            "dim_weather",
            "dim_promo",
            "fact_inventory",
            "stg_inventory_raw",
        ]
        counts: dict[str, int] = {}
        for tbl in tables:
            cursor.execute(f"SELECT COUNT(*) FROM {tbl};")
            counts[tbl] = cursor.fetchone()[0]

        return counts
    finally:
        conn.close()


def main() -> None:
    """CLI entrypoint for building SQLite database."""
    parser = argparse.ArgumentParser(
        description="Build SQLite database for Urban Retail Co."
    )
    parser.add_argument(
        "--csv",
        type=str,
        help="Path to raw inventory_forecasting.csv",
        default=None,
    )
    parser.add_argument(
        "--db",
        type=str,
        help="Path to output inventory.db",
        default=None,
    )
    args = parser.parse_args()

    _, default_db, default_csv, _, _ = get_default_paths()
    csv_file = Path(args.csv) if args.csv else default_csv
    db_file = Path(args.db) if args.db else default_db

    if not csv_file.exists():
        print(f"Error: CSV file not found at '{csv_file}'.")
        print("Please provide the path using --csv <path_to_csv>.")
        return

    print(f"Building database at: {db_file}")
    print(f"Using CSV source: {csv_file}")
    counts = build_database(csv_source=csv_file, db_path=db_file)
    print("\nDatabase build complete! Table row counts:")
    for table, count in counts.items():
        print(f"  - {table}: {count:,} rows")


if __name__ == "__main__":
    main()
