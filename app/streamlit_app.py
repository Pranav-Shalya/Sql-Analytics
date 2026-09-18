"""Streamlit Analytics Dashboard for Urban Retail Co. Inventory Optimization.

Provides an interactive visualization layer replacing Power BI, featuring 8 analytical
views, global parameterized filtering, KPI cards, and Plotly charts.
"""

from __future__ import annotations

import datetime
from pathlib import Path
import sys
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Setup python path
CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db import (
    bootstrap_db,
    build_filter_clause,
    get_default_csv_path,
    get_filter_metadata,
    is_db_ready,
    run_query,
)
from app.queries import (
    SQL_CATEGORY_TURNOVER,
    SQL_EXECUTIVE_KPIS,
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

# ==============================================================================
# STREAMLIT PAGE CONFIGURATION
# ==============================================================================

st.set_page_config(
    page_title="Urban Retail Co. | Inventory Analytics",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Styling
st.markdown(
    """
    <style>
    .main-header {
        font-size: 1.85rem;
        font-weight: 700;
        color: #0F172A;
        margin-bottom: 0.25rem;
    }
    .sub-header {
        font-size: 0.95rem;
        color: #64748B;
        margin-bottom: 1.5rem;
    }
    .kpi-card {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 1.1rem;
        text-align: center;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }
    .kpi-title {
        font-size: 0.85rem;
        font-weight: 600;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 0.4rem;
    }
    .kpi-value {
        font-size: 1.75rem;
        font-weight: 700;
        color: #0F172A;
    }
    .kpi-sub {
        font-size: 0.8rem;
        color: #94A3B8;
        margin-top: 0.25rem;
    }
    .badge-critical {
        background-color: #FEE2E2;
        color: #991B1B;
        padding: 0.25rem 0.5rem;
        border-radius: 6px;
        font-weight: 600;
    }
    .badge-warning {
        background-color: #FEF3C7;
        color: #92400E;
        padding: 0.25rem 0.5rem;
        border-radius: 6px;
        font-weight: 600;
    }
    .badge-success {
        background-color: #DCFCE7;
        color: #166534;
        padding: 0.25rem 0.5rem;
        border-radius: 6px;
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Plotly Default Theme
PLOTLY_TEMPLATE = "plotly_white"
COLOR_PALETTE = ["#2563EB", "#0D9488", "#F59E0B", "#EF4444", "#8B5CF6", "#EC4899"]

# ==============================================================================
# DATABASE BOOTSTRAP CHECK
# ==============================================================================

if not is_db_ready():
    st.markdown("<div class='main-header'>📦 Urban Retail Co. — Database Setup</div>", unsafe_allow_html=True)
    st.info(
        "Welcome! The SQLite database is not yet initialized (database and raw CSV files are gitignored)."
    )

    default_csv = get_default_csv_path()
    if default_csv.exists():
        st.write(f"Found default dataset at `{default_csv}`.")
        if st.button("🚀 Initialize Database from Local CSV", type="primary"):
            with st.spinner("Executing schema.sql, populating Star Schema, and building indexes..."):
                success, msg = bootstrap_db(default_csv)
                if success:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
    else:
        st.write("Please upload `inventory_forecasting.csv` to bootstrap the star schema database:")
        uploaded_file = st.file_uploader("Upload Raw CSV Dataset", type=["csv"])
        if uploaded_file is not None:
            if st.button("🚀 Build SQLite Database", type="primary"):
                with st.spinner("Processing dataset, inserting dimensions & facts, building indexes..."):
                    success, msg = bootstrap_db(uploaded_file)
                    if success:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)
    st.stop()

# ==============================================================================
# SIDEBAR FILTERS (GLOBAL PARAMETERIZED SQL)
# ==============================================================================

metadata = get_filter_metadata()

st.sidebar.markdown("### 🔍 Global Filters")

# 1. Date Range
try:
    min_d = datetime.date.fromisoformat(metadata["min_date"])
    max_d = datetime.date.fromisoformat(metadata["max_date"])
except Exception:
    min_d = datetime.date(2022, 1, 1)
    max_d = datetime.date(2023, 12, 31)

date_selection = st.sidebar.date_input(
    "Date Range",
    value=(min_d, max_d),
    min_value=min_d,
    max_value=max_d,
)

if isinstance(date_selection, (tuple, list)) and len(date_selection) == 2:
    start_date_str = date_selection[0].isoformat()
    end_date_str = date_selection[1].isoformat()
elif isinstance(date_selection, (tuple, list)) and len(date_selection) == 1:
    start_date_str = date_selection[0].isoformat()
    end_date_str = date_selection[0].isoformat()
else:
    start_date_str = min_d.isoformat()
    end_date_str = max_d.isoformat()

# 2. Store Multiselect
all_stores = metadata.get("stores", [])
selected_stores = st.sidebar.multiselect(
    "Stores",
    options=all_stores,
    default=[],
    placeholder="All Stores (5 stores)",
)

# 3. Region Multiselect
all_regions = metadata.get("regions", [])
selected_regions = st.sidebar.multiselect(
    "Regions",
    options=all_regions,
    default=[],
    placeholder="All Regions (4 regions)",
)

# 4. Category Multiselect
all_categories = metadata.get("categories", [])
selected_categories = st.sidebar.multiselect(
    "Product Categories",
    options=all_categories,
    default=[],
    placeholder="All Categories (5 categories)",
)

# 5. Product SKU Multiselect
all_products = metadata.get("products", [])
selected_products = st.sidebar.multiselect(
    "Product SKUs",
    options=all_products,
    default=[],
    placeholder="All SKUs (30 products)",
)

st.sidebar.markdown("---")
st.sidebar.markdown("### ⚙️ Inventory Policy Parameters")

lead_time_input = st.sidebar.number_input(
    "Supplier Lead Time (Days)",
    min_value=1,
    max_value=30,
    value=5,
    step=1,
    help="Expected replenishment delivery turnaround time.",
)

service_level_input = st.sidebar.select_slider(
    "Target Cycle Service Level",
    options=[0.80, 0.85, 0.90, 0.95, 0.98, 0.99, 0.999],
    value=0.95,
    format_func=lambda x: f"{x * 100:.1f}%",
    help="Statistical probability of not stocking out during lead time.",
)

if st.sidebar.button("🔄 Reset All Filters"):
    st.rerun()

# Build SQL WHERE clause and parameter dictionary
where_clause, sql_params = build_filter_clause(
    start_date=start_date_str,
    end_date=end_date_str,
    stores=selected_stores if selected_stores else None,
    regions=selected_regions if selected_regions else None,
    categories=selected_categories if selected_categories else None,
    products=selected_products if selected_products else None,
    lead_time=int(lead_time_input),
    service_level=float(service_level_input),
)

# ==============================================================================
# DASHBOARD HEADER & TABS
# ==============================================================================

st.markdown(
    "<div class='main-header'>📦 Urban Retail Co. — Inventory Analytics & Optimization</div>",
    unsafe_allow_html=True,
)
st.markdown(
    f"<div class='sub-header'>Active Scope: <b>{start_date_str}</b> to <b>{end_date_str}</b> | Lead Time: <b>{lead_time_input} days</b> | Target Service Level: <b>{service_level_input*100:.1f}%</b></div>",
    unsafe_allow_html=True,
)

tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8 = st.tabs(
    [
        "📊 Executive Overview",
        "🏬 Stock Levels",
        "🚨 Low Inventory Alerts",
        "🔄 Reorder Points & Safety Stock",
        "⚡ Turnover & Velocity",
        "🎯 Forecast Accuracy",
        "🌦️ Promotions & Seasonality",
        "💡 Recommendations & Actions",
    ]
)

# ==============================================================================
# TAB 1: EXECUTIVE OVERVIEW
# ==============================================================================

with tab1:
    kpi_query = SQL_EXECUTIVE_KPIS.format(where_clause=where_clause)
    kpi_df = run_query(kpi_query, sql_params)

    if kpi_df.empty or kpi_df["total_units_sold"].iloc[0] == 0:
        st.info("No transactional records found matching the active filter criteria.")
    else:
        row = kpi_df.iloc[0]
        total_sold = int(row["total_units_sold"])
        avg_inv = float(row["avg_inventory_level"])
        stockout_pct = float(row["stockout_rate_pct"])
        days_stock = float(row["avg_days_of_stock"])
        mape_pct = float(row["forecast_mape"])

        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            st.markdown(
                f"""
                <div class='kpi-card'>
                    <div class='kpi-title'>Total Units Sold</div>
                    <div class='kpi-value'>{total_sold:,.0f}</div>
                    <div class='kpi-sub'>Across selected period</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col2:
            st.markdown(
                f"""
                <div class='kpi-card'>
                    <div class='kpi-title'>Avg Inventory Level</div>
                    <div class='kpi-value'>{avg_inv:,.1f}</div>
                    <div class='kpi-sub'>Units on hand per store-SKU</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col3:
            stockout_color = "#DC2626" if stockout_pct > 0 else "#16A34A"
            st.markdown(
                f"""
                <div class='kpi-card'>
                    <div class='kpi-title'>Stockout Rate</div>
                    <div class='kpi-value' style='color:{stockout_color};'>{stockout_pct:.2f}%</div>
                    <div class='kpi-sub'>Days with 0 inventory</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col4:
            st.markdown(
                f"""
                <div class='kpi-card'>
                    <div class='kpi-title'>Days of Stock</div>
                    <div class='kpi-value'>{days_stock:.1f}</div>
                    <div class='kpi-sub'>Supply runway on hand</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col5:
            st.markdown(
                f"""
                <div class='kpi-card'>
                    <div class='kpi-title'>Forecast Error (MAPE)</div>
                    <div class='kpi-value'>{mape_pct:.2f}%</div>
                    <div class='kpi-sub'>Mean Abs. Percentage Error</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown("---")
        st.subheader("📈 Monthly Sales vs. Inventory Level Trend")

        monthly_query = SQL_MONTHLY_TREND.format(where_clause=where_clause)
        monthly_df = run_query(monthly_query, sql_params)

        if not monthly_df.empty:
            fig_trend = go.Figure()
            fig_trend.add_trace(
                go.Bar(
                    x=monthly_df["year_month"],
                    y=monthly_df["total_units_sold"],
                    name="Total Units Sold",
                    marker_color="#2563EB",
                    opacity=0.85,
                    yaxis="y1",
                )
            )
            fig_trend.add_trace(
                go.Scatter(
                    x=monthly_df["year_month"],
                    y=monthly_df["avg_inventory_level"],
                    name="Avg Inventory Level",
                    mode="lines+markers",
                    line=dict(color="#F59E0B", width=3),
                    marker=dict(size=8),
                    yaxis="y2",
                )
            )
            fig_trend.add_trace(
                go.Scatter(
                    x=monthly_df["year_month"],
                    y=monthly_df["avg_demand_forecast"],
                    name="Avg Demand Forecast",
                    mode="lines",
                    line=dict(color="#10B981", width=2, dash="dash"),
                    yaxis="y2",
                )
            )

            fig_trend.update_layout(
                template=PLOTLY_TEMPLATE,
                height=450,
                hovermode="x unified",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                xaxis=dict(title="Month (YYYY-MM)", tickangle=-45),
                yaxis=dict(title="Total Units Sold", side="left"),
                yaxis2=dict(
                    title="Average Daily Units (Stock / Forecast)",
                    side="right",
                    overlaying="y",
                    showgrid=False,
                ),
                margin=dict(l=40, r=40, t=40, b=40),
            )
            st.plotly_chart(fig_trend, width="stretch")

# ==============================================================================
# TAB 2: STOCK LEVELS BY LOCATION
# ==============================================================================

with tab2:
    st.subheader("🏬 Stock Levels Across Stores & Categories")

    col_h, col_b = st.columns([1.1, 1.2])

    with col_h:
        st.markdown("#### Store vs. Category Stock Heatmap")
        heatmap_query = SQL_STOCK_HEATMAP.format(where_clause=where_clause)
        heatmap_df = run_query(heatmap_query, sql_params)

        if not heatmap_df.empty:
            pivot_heatmap = heatmap_df.pivot(
                index="store_id", columns="category", values="avg_inventory_level"
            ).fillna(0)

            fig_heat = px.imshow(
                pivot_heatmap,
                labels=dict(x="Category", y="Store ID", color="Avg Stock"),
                x=pivot_heatmap.columns,
                y=pivot_heatmap.index,
                text_auto=True,
                color_continuous_scale="Blues",
                aspect="auto",
            )
            fig_heat.update_layout(template=PLOTLY_TEMPLATE, height=380, margin=dict(t=20, b=20))
            st.plotly_chart(fig_heat, width="stretch")
        else:
            st.info("No heatmap data available.")

    with col_b:
        st.markdown("#### Store vs. Network Baseline Variance")
        store_net_query = SQL_STORE_VS_NETWORK_STOCK.format(where_clause=where_clause)
        store_net_df = run_query(store_net_query, sql_params)

        if not store_net_df.empty:
            store_list = sorted(store_net_df["store_id"].unique().tolist())
            selected_store_comp = st.selectbox(
                "Select Store to Compare against Network Average",
                options=store_list,
                index=0,
            )

            filtered_comp = store_net_df[store_net_df["store_id"] == selected_store_comp]

            fig_comp = go.Figure()
            fig_comp.add_trace(
                go.Bar(
                    x=filtered_comp["product_id"],
                    y=filtered_comp["avg_store_inventory"],
                    name=f"Store {selected_store_comp} Avg Stock",
                    marker_color="#2563EB",
                )
            )
            fig_comp.add_trace(
                go.Bar(
                    x=filtered_comp["product_id"],
                    y=filtered_comp["avg_network_inventory"],
                    name="Network Average Stock",
                    marker_color="#94A3B8",
                )
            )
            fig_comp.update_layout(
                template=PLOTLY_TEMPLATE,
                height=380,
                barmode="group",
                xaxis=dict(title="Product SKU", tickangle=-45),
                yaxis=dict(title="Average Inventory Units"),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                margin=dict(t=20, b=20),
            )
            st.plotly_chart(fig_comp, width="stretch")
        else:
            st.info("No comparative store stock data available.")

# ==============================================================================
# TAB 3: LOW INVENTORY ALERTS (LATEST DATE RESTRICTION)
# ==============================================================================

with tab3:
    st.subheader("🚨 Real-Time Low Inventory Alerts")
    st.caption(
        "Evaluated on the **latest date snapshot** in the active filter selection. Compares on-hand physical inventory against dynamic reorder thresholds."
    )

    alert_query = SQL_LOW_INVENTORY_LATEST.format(where_clause=where_clause)
    alert_df = run_query(alert_query, sql_params)

    if not alert_df.empty:
        total_items = len(alert_df)
        critical_count = len(alert_df[alert_df["severity_level"] == "Critical (Stockout)"])
        high_alert_count = len(alert_df[alert_df["severity_level"] == "High Alert (<50% ROP)"])
        low_stock_count = len(alert_df[alert_df["severity_level"] == "Low Stock (<Base ROP)"])

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("SKUs Evaluated", total_items)
        c2.metric("Critical Stockouts (0 Stock)", critical_count)
        c3.metric("High Alert (< 50% ROP)", high_alert_count)
        c4.metric("Low Stock (< Base ROP)", low_stock_count)

        st.markdown("---")

        # Severity filter
        severity_filter = st.multiselect(
            "Filter by Severity",
            options=["Critical (Stockout)", "High Alert (<50% ROP)", "Low Stock (<Base ROP)", "Healthy"],
            default=["Critical (Stockout)", "High Alert (<50% ROP)", "Low Stock (<Base ROP)"],
        )

        display_alerts = alert_df[alert_df["severity_level"].isin(severity_filter)]

        def style_severity(val: str) -> str:
            if "Critical" in val:
                return "background-color: #FEE2E2; color: #991B1B; font-weight: bold;"
            elif "High Alert" in val:
                return "background-color: #FEF3C7; color: #92400E; font-weight: bold;"
            elif "Low Stock" in val:
                return "background-color: #FFEDD5; color: #9A3412;"
            return "background-color: #DCFCE7; color: #166534;"

        styled_df = (
            display_alerts.style.map(style_severity, subset=["severity_level"])
            .format(
                {
                    "current_stock": "{:,.0f}",
                    "avg_daily_sales": "{:,.2f}",
                    "base_reorder_point": "{:,.1f}",
                    "dynamic_reorder_point": "{:,.1f}",
                    "days_of_stock_left": "{:,.1f}",
                }
            )
        )

        st.dataframe(styled_df, width="stretch", height=400)

        # Download CSV
        csv_data = display_alerts.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="📥 Download Low Inventory Alerts as CSV",
            data=csv_data,
            file_name=f"low_inventory_alerts_{datetime.date.today()}.csv",
            mime="text/csv",
        )
    else:
        st.info("No low inventory alerts for the selected criteria.")

# ==============================================================================
# TAB 4: REORDER POINTS & SAFETY STOCK
# ==============================================================================

with tab4:
    st.subheader("🔄 Statistical Reorder Point (ROP) & Safety Stock")
    st.markdown(
        r"""
        $$\text{Reorder Point (ROP)} = (\text{Average Daily Demand} \times L) + \underbrace{\left(Z \times \sigma_{\text{daily}} \times \sqrt{L}\right)}_{\text{Safety Stock}}$$
        """
    )

    rop_query = SQL_REORDER_POINT_STATS.format(where_clause=where_clause)
    rop_df = run_query(rop_query, sql_params)

    if not rop_df.empty:
        fig_rop = go.Figure()
        fig_rop.add_trace(
            go.Bar(
                x=rop_df["product_id"],
                y=rop_df["base_reorder_point"],
                name="Base Demand during Lead Time (μ × L)",
                marker_color="#3B82F6",
            )
        )
        fig_rop.add_trace(
            go.Bar(
                x=rop_df["product_id"],
                y=rop_df["safety_stock"],
                name=f"Safety Stock Buffer ({service_level_input*100:.1f}% Service Level)",
                marker_color="#F59E0B",
            )
        )
        fig_rop.update_layout(
            template=PLOTLY_TEMPLATE,
            barmode="stack",
            height=420,
            xaxis=dict(title="Product SKU", tickangle=-45),
            yaxis=dict(title="Units Required at Reorder"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            margin=dict(t=30, b=30),
        )
        st.plotly_chart(fig_rop, width="stretch")

        st.dataframe(
            rop_df.style.format(
                {
                    "avg_daily_sales": "{:,.2f}",
                    "stddev_daily_sales": "{:,.2f}",
                    "base_reorder_point": "{:,.1f}",
                    "safety_stock": "{:,.1f}",
                    "total_reorder_point": "{:,.1f}",
                }
            ),
            width="stretch",
        )
    else:
        st.info("No reorder point data available.")

# ==============================================================================
# TAB 5: TURNOVER & FAST/SLOW VELOCITY
# ==============================================================================

with tab5:
    st.subheader("⚡ Annualized Inventory Turnover & SKU Velocity")
    st.caption(
        "Turnover is annualized across the filtered date range: `(Total Units Sold / Active Days * 365) / Avg Stock`. SKUs are segmented into Fast, Moderate, and Slow using statistical `NTILE(3)` ranking."
    )

    turnover_query = SQL_TURNOVER_FAST_SLOW.format(where_clause=where_clause)
    turnover_df = run_query(turnover_query, sql_params)

    cat_turnover_query = SQL_CATEGORY_TURNOVER.format(where_clause=where_clause)
    cat_turnover_df = run_query(cat_turnover_query, sql_params)

    if not turnover_df.empty and not cat_turnover_df.empty:
        col_t1, col_t2 = st.columns([1, 1])

        with col_t1:
            st.markdown("#### Annualized Turnover by Category")
            fig_cat_t = px.bar(
                cat_turnover_df,
                x="category",
                y="category_turnover_ratio",
                color="category",
                text="category_turnover_ratio",
                labels={"category_turnover_ratio": "Annualized Turns", "category": "Category"},
                color_discrete_sequence=COLOR_PALETTE,
            )
            fig_cat_t.update_layout(
                template=PLOTLY_TEMPLATE,
                height=380,
                showlegend=False,
                margin=dict(t=20, b=20),
            )
            st.plotly_chart(fig_cat_t, width="stretch")

        with col_t2:
            st.markdown("#### Turnover vs. Average Inventory Scatter")
            fig_scatter = px.scatter(
                turnover_df,
                x="avg_inventory_level",
                y="annualized_turnover_ratio",
                color="movement_category",
                size="total_units_sold",
                hover_data=["product_id", "category", "days_of_supply"],
                labels={
                    "avg_inventory_level": "Average Inventory Level (Units)",
                    "annualized_turnover_ratio": "Annualized Turnover Ratio",
                    "movement_category": "Velocity Tier",
                },
                color_discrete_map={
                    "Fast-Moving (Top Tier)": "#10B981",
                    "Moderate-Moving (Mid Tier)": "#3B82F6",
                    "Slow-Moving (Bottom Tier)": "#EF4444",
                },
            )
            fig_scatter.update_layout(
                template=PLOTLY_TEMPLATE,
                height=380,
                margin=dict(t=20, b=20),
            )
            st.plotly_chart(fig_scatter, width="stretch")

        st.markdown("#### SKU Velocity Classification Table")
        st.dataframe(
            turnover_df.style.format(
                {
                    "total_units_sold": "{:,.0f}",
                    "avg_inventory_level": "{:,.1f}",
                    "annualized_sales": "{:,.1f}",
                    "annualized_turnover_ratio": "{:,.2f}x",
                    "days_of_supply": "{:,.1f} days",
                }
            ),
            width="stretch",
        )
    else:
        st.info("No turnover data available.")

# ==============================================================================
# TAB 6: FORECAST ACCURACY
# ==============================================================================

with tab6:
    st.subheader("🎯 Demand Forecast Accuracy (MAPE)")

    mape_sku_query = SQL_FORECAST_ACCURACY_BY_SKU.format(where_clause=where_clause)
    mape_sku_df = run_query(mape_sku_query, sql_params)

    if not mape_sku_df.empty:
        col_m1, col_m2 = st.columns([1.1, 1.2])

        with col_m1:
            st.markdown("#### Forecast Error (MAPE %) per SKU")
            fig_mape = px.bar(
                mape_sku_df,
                x="forecast_mape_pct",
                y="product_id",
                orientation="h",
                color="category",
                labels={"forecast_mape_pct": "MAPE (%)", "product_id": "Product SKU"},
                color_discrete_sequence=COLOR_PALETTE,
            )
            fig_mape.update_layout(
                template=PLOTLY_TEMPLATE,
                height=450,
                yaxis=dict(categoryorder="total ascending"),
                margin=dict(t=20, b=20),
            )
            st.plotly_chart(fig_mape, width="stretch")

        with col_m2:
            st.markdown("#### Forecast vs. Actual Sales Time Series")
            all_skus = mape_sku_df["product_id"].tolist()
            col_s1, col_s2 = st.columns(2)
            with col_s1:
                selected_store_ts = st.selectbox(
                    "Store",
                    options=all_stores if all_stores else ["S001"],
                    index=0,
                )
            with col_s2:
                selected_sku_ts = st.selectbox(
                    "Product SKU",
                    options=all_skus,
                    index=0,
                )

            # Build single SKU time series query
            ts_where, ts_params = build_filter_clause(
                start_date=start_date_str,
                end_date=end_date_str,
                stores=[selected_store_ts],
                products=[selected_sku_ts],
            )
            ts_query = SQL_FORECAST_VS_ACTUAL_TIMESERIES.format(where_clause=ts_where)
            ts_df = run_query(ts_query, ts_params)

            if not ts_df.empty:
                fig_ts = go.Figure()
                fig_ts.add_trace(
                    go.Scatter(
                        x=ts_df["date"],
                        y=ts_df["actual_units_sold"],
                        name="Actual Sales",
                        mode="lines",
                        line=dict(color="#2563EB", width=2),
                    )
                )
                fig_ts.add_trace(
                    go.Scatter(
                        x=ts_df["date"],
                        y=ts_df["forecasted_demand"],
                        name="Demand Forecast",
                        mode="lines",
                        line=dict(color="#EF4444", width=2, dash="dot"),
                    )
                )
                fig_ts.update_layout(
                    template=PLOTLY_TEMPLATE,
                    height=380,
                    xaxis=dict(title="Date"),
                    yaxis=dict(title="Units"),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                    margin=dict(t=20, b=20),
                )
                st.plotly_chart(fig_ts, width="stretch")
            else:
                st.info("No time series data available for the chosen SKU/Store.")
    else:
        st.info("No forecast accuracy records available.")

# ==============================================================================
# TAB 7: PROMOTIONS & SEASONALITY
# ==============================================================================

with tab7:
    st.subheader("🌦️ Promotional & Seasonal Demand Dynamics")

    col_p1, col_p2 = st.columns([1.1, 1.1])

    with col_p1:
        st.markdown("#### Average Sales Lift: Promotions vs Regular by Season")
        promo_query = SQL_PROMO_SEASONAL_IMPACT.format(where_clause=where_clause)
        promo_df = run_query(promo_query, sql_params)

        if not promo_df.empty:
            fig_promo = px.bar(
                promo_df,
                x="seasonality",
                y="avg_units_sold",
                color="promo_status",
                barmode="group",
                facet_col="category",
                labels={
                    "avg_units_sold": "Avg Daily Units Sold",
                    "seasonality": "Season",
                    "promo_status": "Promo State",
                },
                color_discrete_map={
                    "Promo Active": "#F59E0B",
                    "Regular / No Promo": "#3B82F6",
                },
            )
            fig_promo.update_layout(template=PLOTLY_TEMPLATE, height=380, margin=dict(t=30, b=30))
            st.plotly_chart(fig_promo, width="stretch")
        else:
            st.info("No promotional data available.")

    with col_p2:
        st.markdown("#### Monthly Category Seasonality Curves")
        season_query = SQL_MONTHLY_SEASONALITY.format(where_clause=where_clause)
        season_df = run_query(season_query, sql_params)

        if not season_df.empty:
            fig_season = px.line(
                season_df,
                x="month",
                y="avg_daily_sales",
                color="category",
                markers=True,
                labels={"month": "Calendar Month (1-12)", "avg_daily_sales": "Avg Daily Sales"},
                color_discrete_sequence=COLOR_PALETTE,
            )
            fig_season.update_layout(
                template=PLOTLY_TEMPLATE,
                height=380,
                xaxis=dict(tickmode="linear", tick0=1, dtick=1),
                margin=dict(t=30, b=30),
            )
            st.plotly_chart(fig_season, width="stretch")
        else:
            st.info("No seasonal data available.")

# ==============================================================================
# TAB 8: RECOMMENDATIONS & ACTIONS
# ==============================================================================

with tab8:
    st.subheader("💡 Rule-Based Stock Adjustment Recommendations")
    st.caption(
        "Automated decision engine evaluating latest stock balance against safety stock, lead time demand, and inventory velocity."
    )

    recom_query = SQL_STOCK_RECOMMENDATIONS.format(where_clause=where_clause)
    recom_df = run_query(recom_query, sql_params)

    if not recom_df.empty:
        action_counts = recom_df["recommendation_action"].value_counts().to_dict()

        col_a1, col_a2, col_a3, col_a4 = st.columns(4)
        col_a1.metric("🔴 Reorder Now", action_counts.get("Reorder Now", 0))
        col_a2.metric("🟠 Reduce Stock", action_counts.get("Reduce Stock", 0))
        col_a3.metric("🟡 Markdown / Clear", action_counts.get("Markdown / Clear", 0))
        col_a4.metric("🟢 Healthy Inventory", action_counts.get("Healthy", 0))

        st.markdown("---")

        action_filter = st.multiselect(
            "Filter Action Type",
            options=["Reorder Now", "Reduce Stock", "Markdown / Clear", "Healthy"],
            default=["Reorder Now", "Reduce Stock", "Markdown / Clear"],
        )

        filtered_recom = recom_df[recom_df["recommendation_action"].isin(action_filter)]

        def style_action(val: str) -> str:
            if val == "Reorder Now":
                return "background-color: #FEE2E2; color: #991B1B; font-weight: bold;"
            elif val == "Reduce Stock":
                return "background-color: #FEF3C7; color: #92400E; font-weight: bold;"
            elif val == "Markdown / Clear":
                return "background-color: #FFEDD5; color: #9A3412; font-weight: bold;"
            return "background-color: #DCFCE7; color: #166534;"

        styled_recom = (
            filtered_recom.style.map(style_action, subset=["recommendation_action"])
            .format(
                {
                    "current_inventory": "{:,.0f}",
                    "avg_daily_sales": "{:,.2f}",
                    "days_of_stock": "{:,.1f}",
                    "base_reorder_point": "{:,.1f}",
                    "dynamic_reorder_point": "{:,.1f}",
                    "target_stock_level": "{:,.1f}",
                    "suggested_order_qty": "{:,.0f}",
                }
            )
        )

        st.dataframe(styled_recom, width="stretch", height=450)

        csv_recom = filtered_recom.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="📥 Download Procurement Recommendations as CSV",
            data=csv_recom,
            file_name=f"stock_recommendations_{datetime.date.today()}.csv",
            mime="text/csv",
        )
    else:
        st.info("No recommendations found for the selected filter criteria.")
