"""Database Connection, Caching, and Query Execution for Streamlit App.

Handles SQLite connection pooling, automatic bootstrap from CSV or UI upload,
parameterized dynamic filter generation, and cached DataFrame queries.
"""

from __future__ import annotations

import math
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any, BinaryIO, Union
import pandas as pd
import streamlit as st

# Ensure project root is in sys.path so scripts can be imported
CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from scripts.build_db import build_database
except ImportError:
    from build_db import build_database


def get_project_root() -> Path:
    """Return the resolved project root directory."""
    return PROJECT_ROOT


def get_db_path() -> Path:
    """Return the absolute path to the SQLite database file."""
    return get_project_root() / "inventory.db"


def get_default_csv_path() -> Path:
    """Return the path to the default raw CSV dataset."""
    return get_project_root() / "data" / "inventory_forecasting.csv"


def is_db_ready() -> bool:
    """Check if the SQLite database exists and contains fact records."""
    db_file = get_db_path()
    if not db_file.exists() or db_file.stat().st_size == 0:
        return False
    try:
        conn = sqlite3.connect(str(db_file))
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM fact_inventory;")
        count = cursor.fetchone()[0]
        conn.close()
        return count > 0
    except Exception:
        return False


def bootstrap_db(
    csv_source: Union[str, Path, BinaryIO, pd.DataFrame] | None = None,
) -> tuple[bool, str]:
    """Bootstrap the SQLite database if missing using CSV source or default path.

    Returns:
        tuple of (success_boolean, status_message)
    """
    db_file = get_db_path()
    default_csv = get_default_csv_path()

    source = csv_source if csv_source is not None else default_csv

    if isinstance(source, (str, Path)):
        source_path = Path(source)
        if not source_path.exists():
            return (
                False,
                f"CSV source not found at '{source_path}'. Please upload the dataset.",
            )

    try:
        counts = build_database(csv_source=source, db_path=db_file)
        # Clear Streamlit cache after DB recreation
        st.cache_data.clear()
        st.cache_resource.clear()
        fact_count = counts.get("fact_inventory", 0)
        return True, f"Database built successfully! Loaded {fact_count:,} fact records."
    except Exception as exc:
        return False, f"Failed to build database: {exc}"


@st.cache_resource(show_spinner=False)
def get_connection() -> sqlite3.Connection:
    """Create and cache a thread-safe connection to SQLite database."""
    db_file = get_db_path()
    conn = sqlite3.connect(str(db_file), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def build_filter_clause(
    start_date: str | None = None,
    end_date: str | None = None,
    stores: list[str] | None = None,
    regions: list[str] | None = None,
    categories: list[str] | None = None,
    products: list[str] | None = None,
    lead_time: int = 5,
    service_level: float = 0.95,
) -> tuple[str, dict[str, Any]]:
    """Build a parameterized WHERE clause and parameter dictionary.

    Args:
        start_date: Inclusive start date (YYYY-MM-DD).
        end_date: Inclusive end date (YYYY-MM-DD).
        stores: List of selected store IDs.
        regions: List of selected regions.
        categories: List of selected category names.
        products: List of selected product IDs.
        lead_time: Supplier lead time in days.
        service_level: Desired cycle service level (e.g., 0.95).

    Returns:
        tuple of (where_clause_sql, params_dict)
    """
    conditions: list[str] = []
    params: dict[str, Any] = {}

    if start_date:
        conditions.append("d.date >= :start_date")
        params["start_date"] = str(start_date)

    if end_date:
        conditions.append("d.date <= :end_date")
        params["end_date"] = str(end_date)

    if stores:
        placeholders = [f":store_{i}" for i in range(len(stores))]
        conditions.append(f"s.store_id IN ({', '.join(placeholders)})")
        for i, store in enumerate(stores):
            params[f"store_{i}"] = store

    if regions:
        placeholders = [f":region_{i}" for i in range(len(regions))]
        conditions.append(f"s.region IN ({', '.join(placeholders)})")
        for i, reg in enumerate(regions):
            params[f"region_{i}"] = reg

    if categories:
        placeholders = [f":cat_{i}" for i in range(len(categories))]
        conditions.append(f"p.category IN ({', '.join(placeholders)})")
        for i, cat in enumerate(categories):
            params[f"cat_{i}"] = cat

    if products:
        placeholders = [f":prod_{i}" for i in range(len(products))]
        conditions.append(f"p.product_id IN ({', '.join(placeholders)})")
        for i, prod in enumerate(products):
            params[f"prod_{i}"] = prod

    # Safety stock statistical Z-score mapping
    z_table = {
        0.80: 0.84,
        0.85: 1.04,
        0.90: 1.28,
        0.95: 1.645,
        0.98: 2.05,
        0.99: 2.33,
        0.999: 3.09,
    }
    z_score = z_table.get(service_level, 1.645)
    params["lead_time"] = float(lead_time)
    params["z_score"] = float(z_score)
    params["sqrt_lead_time"] = float(math.sqrt(lead_time))

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    return where_sql, params


@st.cache_data(show_spinner=False, ttl=600)
def run_query(query: str, params: dict[str, Any] | None = None) -> pd.DataFrame:
    """Execute a parameterized SQL query and return results as a Pandas DataFrame.

    Args:
        query: SQL string with named parameters (e.g. :param_name).
        params: Dictionary of parameter values.

    Returns:
        pd.DataFrame of query results.
    """
    conn = get_connection()
    parameter_dict = params or {}
    try:
        df = pd.read_sql_query(query, conn, params=parameter_dict)
        return df
    except Exception as e:
        st.error(f"SQL Execution Error: {e}")
        return pd.DataFrame()


@st.cache_data(show_spinner=False, ttl=3600)
def get_filter_metadata() -> dict[str, Any]:
    """Fetch distinct filter options directly from dimension tables."""
    from app.queries import (
        SQL_FILTER_METADATA,
        SQL_DISTINCT_STORES,
        SQL_DISTINCT_REGIONS,
        SQL_DISTINCT_CATEGORIES,
        SQL_DISTINCT_PRODUCTS,
    )

    meta_df = run_query(SQL_FILTER_METADATA)
    stores_df = run_query(SQL_DISTINCT_STORES)
    regions_df = run_query(SQL_DISTINCT_REGIONS)
    cats_df = run_query(SQL_DISTINCT_CATEGORIES)
    prods_df = run_query(SQL_DISTINCT_PRODUCTS)

    min_date = meta_df["min_date"].iloc[0] if not meta_df.empty else "2022-01-01"
    max_date = meta_df["max_date"].iloc[0] if not meta_df.empty else "2023-12-31"

    return {
        "min_date": min_date,
        "max_date": max_date,
        "stores": stores_df["store_id"].tolist() if not stores_df.empty else [],
        "regions": regions_df["region"].tolist() if not regions_df.empty else [],
        "categories": cats_df["category"].tolist() if not cats_df.empty else [],
        "products": prods_df["product_id"].tolist() if not prods_df.empty else [],
    }
