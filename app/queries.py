"""SQL Queries & Analytics Logic for Urban Retail Co. Streamlit Dashboard.

Contains parameterized queries and analytical calculations adapted from sql/analytics/
with corrected logic for turnover annualization, single-day low-inventory alerts,
stockout rates, days of stock, and NTILE classification.
"""

from __future__ import annotations

# ==============================================================================
# 1. FILTER OPTIONS QUERY
# ==============================================================================

SQL_FILTER_METADATA = """
SELECT 
    MIN(d.date) AS min_date,
    MAX(d.date) AS max_date,
    COUNT(DISTINCT d.date_id) AS total_dates
FROM dim_date d;
"""

SQL_DISTINCT_STORES = """
SELECT DISTINCT store_id, region 
FROM dim_store 
ORDER BY store_id;
"""

SQL_DISTINCT_REGIONS = """
SELECT DISTINCT region 
FROM dim_store 
WHERE region IS NOT NULL 
ORDER BY region;
"""

SQL_DISTINCT_CATEGORIES = """
SELECT DISTINCT category 
FROM dim_product 
WHERE category IS NOT NULL 
ORDER BY category;
"""

SQL_DISTINCT_PRODUCTS = """
SELECT DISTINCT product_id, category 
FROM dim_product 
ORDER BY product_id;
"""

# ==============================================================================
# 2. EXECUTIVE OVERVIEW QUERIES
# ==============================================================================

# KPI Summary:
# Calculates Total Sales, Average Stock, Overall Stockout Rate %, Days of Stock, and Forecast MAPE %.
# Uses NULLIF and 1.0 multiplier for safe floating-point division.
SQL_EXECUTIVE_KPIS = """
SELECT
    COALESCE(SUM(f.units_sold), 0) AS total_units_sold,
    COALESCE(AVG(f.inventory_level), 0.0) AS avg_inventory_level,
    COALESCE(
        SUM(CASE WHEN f.inventory_level = 0 THEN 1.0 ELSE 0.0 END) * 100.0 / NULLIF(COUNT(*), 0),
        0.0
    ) AS stockout_rate_pct,
    COALESCE(
        SUM(CASE WHEN f.inventory_level < (f.units_sold * 1.0) THEN 1.0 ELSE 0.0 END) * 100.0 / NULLIF(COUNT(*), 0),
        0.0
    ) AS low_stock_event_pct,
    COALESCE(
        AVG(f.inventory_level) * 1.0 / NULLIF((SUM(f.units_sold) * 1.0 / NULLIF(COUNT(DISTINCT f.date_id), 0)), 0),
        0.0
    ) AS avg_days_of_stock,
    COALESCE(
        AVG(ABS(f.demand_forecast - f.units_sold) * 1.0 / NULLIF(f.demand_forecast, 0)) * 100.0,
        0.0
    ) AS forecast_mape
FROM fact_inventory f
JOIN dim_date d ON f.date_id = d.date_id
JOIN dim_store s ON f.store_id = s.store_id
JOIN dim_product p ON f.product_id = p.product_id
JOIN dim_weather w ON f.weather_id = w.weather_id
JOIN dim_promo pr ON f.promo_id = pr.promo_id
{where_clause};
"""

# Monthly Sales vs Average Inventory Trend
SQL_MONTHLY_TREND = """
SELECT
    d.year,
    d.month,
    printf('%04d-%02d', d.year, d.month) AS year_month,
    SUM(f.units_sold) AS total_units_sold,
    ROUND(AVG(f.inventory_level), 2) AS avg_inventory_level,
    ROUND(AVG(f.demand_forecast), 2) AS avg_demand_forecast
FROM fact_inventory f
JOIN dim_date d ON f.date_id = d.date_id
JOIN dim_store s ON f.store_id = s.store_id
JOIN dim_product p ON f.product_id = p.product_id
JOIN dim_weather w ON f.weather_id = w.weather_id
JOIN dim_promo pr ON f.promo_id = pr.promo_id
{where_clause}
GROUP BY d.year, d.month, year_month
ORDER BY d.year, d.month;
"""

# ==============================================================================
# 3. STOCK LEVELS QUERIES
# ==============================================================================

# Heatmap of Average Inventory by Store and Category
SQL_STOCK_HEATMAP = """
SELECT
    f.store_id,
    s.region,
    p.category,
    ROUND(AVG(f.inventory_level), 1) AS avg_inventory_level,
    SUM(f.units_sold) AS total_units_sold
FROM fact_inventory f
JOIN dim_date d ON f.date_id = d.date_id
JOIN dim_store s ON f.store_id = s.store_id
JOIN dim_product p ON f.product_id = p.product_id
JOIN dim_weather w ON f.weather_id = w.weather_id
JOIN dim_promo pr ON f.promo_id = pr.promo_id
{where_clause}
GROUP BY f.store_id, s.region, p.category
ORDER BY f.store_id, p.category;
"""

# Store vs Network Average Stock Comparison per Product
SQL_STORE_VS_NETWORK_STOCK = """
WITH store_stock AS (
    SELECT
        f.store_id,
        f.product_id,
        p.category,
        AVG(f.inventory_level) AS avg_store_inventory
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN dim_weather w ON f.weather_id = w.weather_id
    JOIN dim_promo pr ON f.promo_id = pr.promo_id
    {where_clause}
    GROUP BY f.store_id, f.product_id, p.category
),
network_stock AS (
    SELECT
        f.product_id,
        AVG(f.inventory_level) AS avg_network_inventory
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN dim_weather w ON f.weather_id = w.weather_id
    JOIN dim_promo pr ON f.promo_id = pr.promo_id
    {where_clause}
    GROUP BY f.product_id
)
SELECT
    ss.store_id,
    ss.product_id,
    ss.category,
    ROUND(ss.avg_store_inventory, 2) AS avg_store_inventory,
    ROUND(ns.avg_network_inventory, 2) AS avg_network_inventory,
    ROUND(ss.avg_store_inventory - ns.avg_network_inventory, 2) AS variance_from_network
FROM store_stock ss
JOIN network_stock ns ON ss.product_id = ns.product_id
ORDER BY ss.store_id, ss.product_id;
"""

# ==============================================================================
# 4. LOW INVENTORY ALERTS (CORRECTED FOR LATEST DATE)
# ==============================================================================

# Note: The original sql/analytics/low_inventory.sql compared every historical day,
# generating thousands of historical rows. This corrected query targets the LATEST
# single date in the active filter selection to display real-time/latest stockout risks.
SQL_LOW_INVENTORY_LATEST = """
WITH latest_date_cte AS (
    SELECT MAX(d.date) AS max_date
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN dim_weather w ON f.weather_id = w.weather_id
    JOIN dim_promo pr ON f.promo_id = pr.promo_id
    {where_clause}
),
sales_velocity_cte AS (
    SELECT
        f.store_id,
        f.product_id,
        p.category,
        AVG(f.units_sold) AS avg_daily_sales,
        COUNT(DISTINCT f.date_id) AS active_days
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN dim_weather w ON f.weather_id = w.weather_id
    JOIN dim_promo pr ON f.promo_id = pr.promo_id
    {where_clause}
    GROUP BY f.store_id, f.product_id, p.category
),
latest_inventory_cte AS (
    SELECT
        f.store_id,
        s.region,
        f.product_id,
        p.category,
        d.date AS snapshot_date,
        f.inventory_level AS current_stock,
        f.units_sold AS latest_units_sold,
        f.units_ordered AS latest_units_ordered
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN latest_date_cte ld ON d.date = ld.max_date
)
SELECT
    li.snapshot_date,
    li.store_id,
    li.region,
    li.product_id,
    li.category,
    li.current_stock,
    ROUND(sv.avg_daily_sales, 2) AS avg_daily_sales,
    ROUND(sv.avg_daily_sales * :lead_time, 1) AS base_reorder_point,
    ROUND((sv.avg_daily_sales * :lead_time) + (:z_score * (sv.avg_daily_sales * 0.35) * :sqrt_lead_time), 1) AS dynamic_reorder_point,
    ROUND(li.current_stock * 1.0 / NULLIF(sv.avg_daily_sales, 0), 1) AS days_of_stock_left,
    CASE
        WHEN li.current_stock = 0 THEN 'Critical (Stockout)'
        WHEN li.current_stock < (sv.avg_daily_sales * :lead_time * 0.5) THEN 'High Alert (<50% ROP)'
        WHEN li.current_stock < (sv.avg_daily_sales * :lead_time) THEN 'Low Stock (<Base ROP)'
        ELSE 'Healthy'
    END AS severity_level
FROM latest_inventory_cte li
JOIN sales_velocity_cte sv ON li.store_id = sv.store_id AND li.product_id = sv.product_id
ORDER BY 
    CASE 
        WHEN li.current_stock = 0 THEN 1
        WHEN li.current_stock < (sv.avg_daily_sales * :lead_time * 0.5) THEN 2
        WHEN li.current_stock < (sv.avg_daily_sales * :lead_time) THEN 3
        ELSE 4
    END,
    li.current_stock ASC;
"""

# ==============================================================================
# 5. REORDER POINT & SAFETY STOCK ESTIMATION
# ==============================================================================

# Reorder Point with Statistical Safety Stock:
# Computes Mean daily sales and standard deviation of daily sales across dates.
SQL_REORDER_POINT_STATS = """
WITH daily_sales AS (
    SELECT
        f.product_id,
        p.category,
        d.date,
        SUM(f.units_sold) AS sku_daily_sales
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN dim_weather w ON f.weather_id = w.weather_id
    JOIN dim_promo pr ON f.promo_id = pr.promo_id
    {where_clause}
    GROUP BY f.product_id, p.category, d.date
),
sku_stats AS (
    SELECT
        product_id,
        category,
        COUNT(*) AS total_days,
        AVG(sku_daily_sales) AS avg_daily_sales,
        -- Standard deviation calculation: sqrt(avg(x^2) - avg(x)^2)
        SQRT(
            MAX(0.0, AVG(sku_daily_sales * sku_daily_sales) - (AVG(sku_daily_sales) * AVG(sku_daily_sales)))
        ) AS stddev_daily_sales
    FROM daily_sales
    GROUP BY product_id, category
)
SELECT
    product_id,
    category,
    ROUND(avg_daily_sales, 2) AS avg_daily_sales,
    ROUND(stddev_daily_sales, 2) AS stddev_daily_sales,
    ROUND(avg_daily_sales * :lead_time, 1) AS base_reorder_point,
    ROUND(:z_score * stddev_daily_sales * :sqrt_lead_time, 1) AS safety_stock,
    ROUND((avg_daily_sales * :lead_time) + (:z_score * stddev_daily_sales * :sqrt_lead_time), 1) AS total_reorder_point
FROM sku_stats
ORDER BY total_reorder_point DESC;
"""

# ==============================================================================
# 6. TURNOVER & FAST/SLOW VELOCITY CLASSIFICATION (CORRECTED)
# ==============================================================================

# Note: The original sql/analytics/inventory_turnover.sql used raw SUM(units_sold) / AVG(inventory)
# over 2 years, yielding values in the hundreds (300-600) and breaking fixed thresholds.
# This corrected version annualizes sales velocity:
# Annualized Turnover = (SUM(units_sold) / distinct_days * 365) / AVG(inventory_level)
# It uses NTILE(3) window function to segment products into Fast, Moderate, and Slow tiers.
SQL_TURNOVER_FAST_SLOW = """
WITH sku_aggregates AS (
    SELECT
        f.product_id,
        p.category,
        SUM(f.units_sold) AS total_units_sold,
        COUNT(DISTINCT f.date_id) AS distinct_days,
        AVG(f.inventory_level) AS avg_inventory_level,
        -- Annualized sales = (Total Sales / Active Days) * 365
        (SUM(f.units_sold) * 1.0 / NULLIF(COUNT(DISTINCT f.date_id), 0)) * 365.0 AS annualized_sales
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN dim_weather w ON f.weather_id = w.weather_id
    JOIN dim_promo pr ON f.promo_id = pr.promo_id
    {where_clause}
    GROUP BY f.product_id, p.category
),
turnover_calc AS (
    SELECT
        product_id,
        category,
        total_units_sold,
        ROUND(avg_inventory_level, 2) AS avg_inventory_level,
        ROUND(annualized_sales, 2) AS annualized_sales,
        ROUND(annualized_sales / NULLIF(avg_inventory_level, 0), 2) AS annualized_turnover_ratio,
        ROUND(avg_inventory_level / NULLIF((annualized_sales / 365.0), 0), 1) AS days_of_supply
    FROM sku_aggregates
),
ranked_velocity AS (
    SELECT
        *,
        NTILE(3) OVER (ORDER BY annualized_turnover_ratio DESC) AS velocity_tile
    FROM turnover_calc
)
SELECT
    product_id,
    category,
    total_units_sold,
    avg_inventory_level,
    annualized_sales,
    annualized_turnover_ratio,
    days_of_supply,
    CASE
        WHEN velocity_tile = 1 THEN 'Fast-Moving (Top Tier)'
        WHEN velocity_tile = 2 THEN 'Moderate-Moving (Mid Tier)'
        ELSE 'Slow-Moving (Bottom Tier)'
    END AS movement_category
FROM ranked_velocity
ORDER BY annualized_turnover_ratio DESC;
"""

# Category-Level Turnover
SQL_CATEGORY_TURNOVER = """
WITH cat_aggregates AS (
    SELECT
        p.category,
        SUM(f.units_sold) AS total_units_sold,
        COUNT(DISTINCT f.date_id) AS distinct_days,
        AVG(f.inventory_level) AS avg_inventory_level,
        (SUM(f.units_sold) * 1.0 / NULLIF(COUNT(DISTINCT f.date_id), 0)) * 365.0 AS annualized_sales
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN dim_weather w ON f.weather_id = w.weather_id
    JOIN dim_promo pr ON f.promo_id = pr.promo_id
    {where_clause}
    GROUP BY p.category
)
SELECT
    category,
    total_units_sold,
    ROUND(avg_inventory_level, 1) AS avg_inventory_level,
    ROUND(annualized_sales, 1) AS annualized_sales,
    ROUND(annualized_sales / NULLIF(avg_inventory_level, 0), 2) AS category_turnover_ratio,
    ROUND(avg_inventory_level / NULLIF((annualized_sales / 365.0), 0), 1) AS days_of_supply
FROM cat_aggregates
ORDER BY category_turnover_ratio DESC;
"""

# ==============================================================================
# 7. FORECAST ACCURACY QUERIES
# ==============================================================================

# MAPE by Product and Category
SQL_FORECAST_ACCURACY_BY_SKU = """
SELECT
    f.product_id,
    p.category,
    COUNT(*) AS record_count,
    ROUND(AVG(f.demand_forecast), 2) AS avg_forecast,
    ROUND(AVG(f.units_sold), 2) AS avg_actual_sales,
    ROUND(AVG(ABS(f.demand_forecast - f.units_sold)), 2) AS mean_absolute_error_mae,
    ROUND(AVG(ABS(f.demand_forecast - f.units_sold) * 1.0 / NULLIF(f.demand_forecast, 0)) * 100.0, 2) AS forecast_mape_pct,
    ROUND(100.0 - (AVG(ABS(f.demand_forecast - f.units_sold) * 1.0 / NULLIF(f.demand_forecast, 0)) * 100.0), 2) AS forecast_accuracy_pct
FROM fact_inventory f
JOIN dim_date d ON f.date_id = d.date_id
JOIN dim_store s ON f.store_id = s.store_id
JOIN dim_product p ON f.product_id = p.product_id
JOIN dim_weather w ON f.weather_id = w.weather_id
JOIN dim_promo pr ON f.promo_id = pr.promo_id
{where_clause}
GROUP BY f.product_id, p.category
ORDER BY forecast_mape_pct ASC;
"""

# Time-series of Forecast vs Actual for a selected Store and SKU
SQL_FORECAST_VS_ACTUAL_TIMESERIES = """
SELECT
    d.date,
    f.store_id,
    f.product_id,
    p.category,
    f.units_sold AS actual_units_sold,
    f.demand_forecast AS forecasted_demand,
    ROUND(f.demand_forecast - f.units_sold, 2) AS forecast_variance,
    ROUND(ABS(f.demand_forecast - f.units_sold), 2) AS abs_error
FROM fact_inventory f
JOIN dim_date d ON f.date_id = d.date_id
JOIN dim_store s ON f.store_id = s.store_id
JOIN dim_product p ON f.product_id = p.product_id
JOIN dim_weather w ON f.weather_id = w.weather_id
JOIN dim_promo pr ON f.promo_id = pr.promo_id
{where_clause}
ORDER BY d.date ASC;
"""

# ==============================================================================
# 8. PROMOTIONS & SEASONALITY QUERIES
# ==============================================================================

# Promotional Lift by Seasonality and Category
SQL_PROMO_SEASONAL_IMPACT = """
SELECT
    pr.seasonality,
    CASE WHEN pr.holiday_promotion = 1 THEN 'Promo Active' ELSE 'Regular / No Promo' END AS promo_status,
    pr.holiday_promotion,
    p.category,
    COUNT(*) AS observation_count,
    ROUND(AVG(f.units_sold), 2) AS avg_units_sold,
    ROUND(AVG(f.price), 2) AS avg_price,
    ROUND(AVG(f.discount), 1) AS avg_discount_pct,
    ROUND(AVG(f.inventory_level), 2) AS avg_inventory_held
FROM fact_inventory f
JOIN dim_date d ON f.date_id = d.date_id
JOIN dim_store s ON f.store_id = s.store_id
JOIN dim_product p ON f.product_id = p.product_id
JOIN dim_weather w ON f.weather_id = w.weather_id
JOIN dim_promo pr ON f.promo_id = pr.promo_id
{where_clause}
GROUP BY pr.seasonality, pr.holiday_promotion, p.category
ORDER BY pr.seasonality, pr.holiday_promotion DESC, p.category;
"""

# Monthly Seasonality Curves (Month 1-12 across Categories)
SQL_MONTHLY_SEASONALITY = """
SELECT
    d.month,
    p.category,
    ROUND(AVG(f.units_sold), 2) AS avg_daily_sales,
    ROUND(AVG(f.inventory_level), 2) AS avg_daily_inventory
FROM fact_inventory f
JOIN dim_date d ON f.date_id = d.date_id
JOIN dim_store s ON f.store_id = s.store_id
JOIN dim_product p ON f.product_id = p.product_id
JOIN dim_weather w ON f.weather_id = w.weather_id
JOIN dim_promo pr ON f.promo_id = pr.promo_id
{where_clause}
GROUP BY d.month, p.category
ORDER BY d.month, p.category;
"""

# Weather Impact
SQL_WEATHER_IMPACT = """
SELECT
    w.weather_condition,
    p.category,
    ROUND(AVG(f.units_sold), 2) AS avg_units_sold,
    ROUND(AVG(f.inventory_level), 2) AS avg_inventory_level
FROM fact_inventory f
JOIN dim_date d ON f.date_id = d.date_id
JOIN dim_store s ON f.store_id = s.store_id
JOIN dim_product p ON f.product_id = p.product_id
JOIN dim_weather w ON f.weather_id = w.weather_id
JOIN dim_promo pr ON f.promo_id = pr.promo_id
{where_clause}
GROUP BY w.weather_condition, p.category
ORDER BY w.weather_condition, p.category;
"""

# ==============================================================================
# 9. INVENTORY RECOMMENDATIONS & REORDER SCRIPT
# ==============================================================================

# Calculates on-hand stock on the latest date, average daily velocity, target safety buffer,
# stock health status (Reorder Now, Reduce Stock, Markdown / Clear, Healthy),
# and recommended purchase order quantity.
SQL_STOCK_RECOMMENDATIONS = """
WITH latest_date AS (
    SELECT MAX(d.date) AS max_date
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN dim_weather w ON f.weather_id = w.weather_id
    JOIN dim_promo pr ON f.promo_id = pr.promo_id
    {where_clause}
),
sales_metrics AS (
    SELECT
        f.store_id,
        f.product_id,
        p.category,
        COUNT(DISTINCT f.date_id) AS total_days,
        AVG(f.units_sold) AS avg_daily_sales,
        SQRT(MAX(0.0, AVG(f.units_sold * f.units_sold) - (AVG(f.units_sold) * AVG(f.units_sold)))) AS stddev_sales,
        AVG(f.inventory_level) AS hist_avg_inventory
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN dim_weather w ON f.weather_id = w.weather_id
    JOIN dim_promo pr ON f.promo_id = pr.promo_id
    {where_clause}
    GROUP BY f.store_id, f.product_id, p.category
),
latest_status AS (
    SELECT
        f.store_id,
        s.region,
        f.product_id,
        p.category,
        d.date AS as_of_date,
        f.inventory_level AS current_inventory,
        f.price,
        f.demand_forecast AS latest_forecast
    FROM fact_inventory f
    JOIN dim_date d ON f.date_id = d.date_id
    JOIN dim_store s ON f.store_id = s.store_id
    JOIN dim_product p ON f.product_id = p.product_id
    JOIN latest_date ld ON d.date = ld.max_date
)
SELECT
    ls.as_of_date,
    ls.store_id,
    ls.region,
    ls.product_id,
    ls.category,
    ls.current_inventory,
    ROUND(sm.avg_daily_sales, 2) AS avg_daily_sales,
    ROUND(ls.current_inventory * 1.0 / NULLIF(sm.avg_daily_sales, 0), 1) AS days_of_stock,
    ROUND(sm.avg_daily_sales * :lead_time, 1) AS base_reorder_point,
    ROUND((sm.avg_daily_sales * :lead_time) + (:z_score * sm.stddev_sales * :sqrt_lead_time), 1) AS dynamic_reorder_point,
    ROUND((sm.avg_daily_sales * :lead_time * 2.0) + (:z_score * sm.stddev_sales * :sqrt_lead_time), 1) AS target_stock_level,
    CASE
        WHEN ls.current_inventory <= ((sm.avg_daily_sales * :lead_time) + (:z_score * sm.stddev_sales * :sqrt_lead_time)) THEN 'Reorder Now'
        WHEN (ls.current_inventory * 1.0 / NULLIF(sm.avg_daily_sales, 0)) > 45.0 THEN 'Reduce Stock'
        WHEN sm.avg_daily_sales < 20.0 AND (ls.current_inventory * 1.0 / NULLIF(sm.avg_daily_sales, 0)) > 30.0 THEN 'Markdown / Clear'
        ELSE 'Healthy'
    END AS recommendation_action,
    CAST(
        MAX(
            0,
            ROUND(
                ((sm.avg_daily_sales * :lead_time * 2.0) + (:z_score * sm.stddev_sales * :sqrt_lead_time)) - ls.current_inventory
            )
        ) AS INTEGER
    ) AS suggested_order_qty
FROM latest_status ls
JOIN sales_metrics sm ON ls.store_id = sm.store_id AND ls.product_id = sm.product_id
ORDER BY 
    CASE 
        WHEN ls.current_inventory <= ((sm.avg_daily_sales * :lead_time) + (:z_score * sm.stddev_sales * :sqrt_lead_time)) THEN 1
        WHEN (ls.current_inventory * 1.0 / NULLIF(sm.avg_daily_sales, 0)) > 45.0 THEN 2
        WHEN sm.avg_daily_sales < 20.0 AND (ls.current_inventory * 1.0 / NULLIF(sm.avg_daily_sales, 0)) > 30.0 THEN 3
        ELSE 4
    END,
    suggested_order_qty DESC;
"""
