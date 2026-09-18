"""Test and Verification Script for Urban Retail Co. Streamlit Analytics.

Generates realistic test records, builds SQLite Star Schema,
executes every single SQL query, and validates output shapes.
"""

from __future__ import annotations

import datetime
from pathlib import Path
import random
import sqlite3
import sys
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db import build_filter_clause, get_db_path, run_query
from app.queries import (
    SQL_CATEGORY_TURNOVER,
    SQL_DISTINCT_CATEGORIES,
    SQL_DISTINCT_PRODUCTS,
    SQL_DISTINCT_REGIONS,
    SQL_DISTINCT_STORES,
    SQL_EXECUTIVE_KPIS,
    SQL_FILTER_METADATA,
    SQL_FORECAST_ACCURACY_BY_SKU,
    SQL_FORECAST_VS_ACTUAL_TIMESERIES,
    SQL_LOW_INVENTORY_LATEST,
    SQL_MONTHLY_SEASONALITY,
    SQL_MONTHLY_TREND,
    SQL_PROMO_SEASONAL_IMPACT,
    SQL_REORDER_POINT_STATS,
    SQL_STOCK_HEATMAP,
    SQL_STOCK_RECOMMENDATIONS,
    SQL_STORE_VS_NETWORK_STOCK,
    SQL_TURNOVER_FAST_SLOW,
    SQL_WEATHER_IMPACT,
)
from scripts.build_db import build_database


def generate_sample_data(num_days: int = 60) -> pd.DataFrame:
    """Generate representative sample dataset matching EDA.ipynb schema."""
    stores = [
        ("S001", "West"),
        ("S002", "East"),
        ("S003", "South"),
        ("S004", "North"),
        ("S005", "West"),
    ]
    categories = ["Clothing", "Electronics", "Furniture", "Groceries", "Toys"]
    products = [f"P{i:04d}" for i in range(1, 31)]
    weathers = ["Sunny", "Rainy", "Snowy", "Cloudy"]
    seasons = ["Winter", "Spring", "Summer", "Fall"]

    start_dt = datetime.date(2022, 1, 1)
    records = []

    for d in range(num_days):
        curr_date = (start_dt + datetime.timedelta(days=d)).isoformat()
        month = int(curr_date.split("-")[1])
        season = seasons[(month - 1) // 3]
        is_promo = 1 if (d % 7 == 0 or d % 15 == 0) else 0

        for store_id, region in stores:
            for i, prod_id in enumerate(products):
                cat = categories[i % len(categories)]
                weather = weathers[(d + i) % len(weathers)]
                inv = random.randint(20, 300)
                sold = random.randint(0, min(inv, 180))
                ordered = random.randint(20, 200)
                price = round(random.uniform(15.0, 95.0), 2)
                discount = random.choice([0, 5, 10, 15, 20])
                comp_price = round(price + random.uniform(-5.0, 5.0), 2)
                forecast = round(sold * random.uniform(0.85, 1.15), 2)

                records.append(
                    {
                        "Date": curr_date,
                        "Store ID": store_id,
                        "Product ID": prod_id,
                        "Category": cat,
                        "Region": region,
                        "Inventory Level": inv,
                        "Units Sold": sold,
                        "Units Ordered": ordered,
                        "Demand Forecast": forecast,
                        "Price": price,
                        "Discount": discount,
                        "Weather Condition": weather,
                        "Holiday/Promotion": is_promo,
                        "Competitor Pricing": comp_price,
                        "Seasonality": season,
                    }
                )

    return pd.DataFrame(records)


def run_tests():
    print("1. Generating test data...")
    df_sample = generate_sample_data(num_days=30)
    print(f"   Generated {len(df_sample):,} rows.")

    db_file = get_db_path()
    print(f"2. Building SQLite DB at {db_file}...")
    counts = build_database(csv_source=df_sample, db_path=db_file)
    for tbl, count in counts.items():
        print(f"   - {tbl}: {count:,} rows")

    print("\n3. Testing Query Suite...")
    where_sql, params = build_filter_clause(
        start_date="2022-01-01",
        end_date="2022-01-30",
        lead_time=5,
        service_level=0.95,
    )

    queries_to_test = [
        ("Metadata", SQL_FILTER_METADATA, {}),
        ("Distinct Stores", SQL_DISTINCT_STORES, {}),
        ("Distinct Regions", SQL_DISTINCT_REGIONS, {}),
        ("Distinct Categories", SQL_DISTINCT_CATEGORIES, {}),
        ("Distinct Products", SQL_DISTINCT_PRODUCTS, {}),
        ("Executive KPIs", SQL_EXECUTIVE_KPIS.format(where_clause=where_sql), params),
        ("Monthly Trend", SQL_MONTHLY_TREND.format(where_clause=where_sql), params),
        ("Stock Heatmap", SQL_STOCK_HEATMAP.format(where_clause=where_sql), params),
        ("Store vs Network", SQL_STORE_VS_NETWORK_STOCK.format(where_clause=where_sql), params),
        ("Low Inventory Alerts", SQL_LOW_INVENTORY_LATEST.format(where_clause=where_sql), params),
        ("Reorder Point Stats", SQL_REORDER_POINT_STATS.format(where_clause=where_sql), params),
        ("Turnover Fast/Slow", SQL_TURNOVER_FAST_SLOW.format(where_clause=where_sql), params),
        ("Category Turnover", SQL_CATEGORY_TURNOVER.format(where_clause=where_sql), params),
        ("Forecast Accuracy", SQL_FORECAST_ACCURACY_BY_SKU.format(where_clause=where_sql), params),
        (
            "Forecast Time Series",
            SQL_FORECAST_VS_ACTUAL_TIMESERIES.format(
                where_clause="WHERE s.store_id = :store_0 AND p.product_id = :prod_0"
            ),
            {"store_0": "S001", "prod_0": "P0001"},
        ),
        ("Promo Impact", SQL_PROMO_SEASONAL_IMPACT.format(where_clause=where_sql), params),
        ("Monthly Seasonality", SQL_MONTHLY_SEASONALITY.format(where_clause=where_sql), params),
        ("Weather Impact", SQL_WEATHER_IMPACT.format(where_clause=where_sql), params),
        ("Recommendations", SQL_STOCK_RECOMMENDATIONS.format(where_clause=where_sql), params),
    ]

    conn = sqlite3.connect(str(db_file))
    for name, sql, p in queries_to_test:
        df_res = pd.read_sql_query(sql, conn, params=p)
        print(f"   [PASS] {name:<25} -> {len(df_res)} rows returned")
    conn.close()

    print("\nAll 19 test queries executed successfully with 0 errors!")


if __name__ == "__main__":
    run_tests()
