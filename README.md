# Inventory Analytics & Optimization: Urban Retail Co.

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.30%2B-FF4B4B.svg)](https://streamlit.io/)
[![SQLite](https://img.shields.io/badge/SQLite-3-003B57.svg)](https://www.sqlite.org/)
[![Plotly](https://img.shields.io/badge/Plotly-5.18%2B-3F4F75.svg)](https://plotly.com/)

An end-to-end SQL-based inventory monitoring, analytics, and replenishment optimization platform for **Urban Retail Co.**, a retail chain managing multi-category physical and online stores.

The platform diagnoses supply chain inefficiencies (stockouts, overstocking, holding costs), dynamically estimates reorder points with safety buffers, annualizes turnover velocity, evaluates demand forecast errors (MAPE), and powers an interactive **Streamlit dashboard** (which serves as the primary visual analytics layer, replacing the legacy Power BI workbook).

---

## 📸 Dashboard Preview

> _Placeholder: Streamlit Dashboard UI_
>
> ![Dashboard Preview](docs/ERD.png)
>
> *Top-level tabs include Executive Overview, Stock Levels Heatmap, Low Inventory Alerts, Reorder Point & Safety Stock, Turnover Velocity, Forecast Accuracy, Promotions & Seasonality, and Action Recommendations.*

---

## 🚀 Quick Start & How to Run

### 1. Prerequisites
- Python 3.9+ (or virtual environment)
- (Optional) SQLite3 CLI

### 2. Installation
Clone the repository and install the dependencies:
```bash
git clone https://github.com/yourusername/inventory_analytics.git
cd inventory_analytics
pip install -r requirements.txt
```

### 3. Launch the Streamlit Dashboard
Run the Streamlit application:
```bash
streamlit run app/streamlit_app.py
```

> **Automatic DB Bootstrap**:
> If `inventory.db` is missing, the app will automatically build it from `data/inventory_forecasting.csv` using `sql/schema.sql` and `sql/insert_clean.sql`.
> If the CSV is also missing (as `.csv` and `.db` are gitignored), a friendly drag-and-drop file uploader will appear in the web interface to bootstrap the database in one click.

### 4. (Optional) Manual Database Build via CLI
You can also build the database directly from the terminal:
```bash
python scripts/build_db.py --csv data/inventory_forecasting.csv --db inventory.db
```

---

## 📂 Project Structure

```text
inventory_analytics/
│
├── app/
│   ├── streamlit_app.py        # Streamlit dashboard entrypoint, tab views & Plotly charts
│   ├── db.py                   # Thread-safe SQLite connection, cache helper & dynamic filter builder
│   └── queries.py              # Centralized, parameterized SQL queries with analytical corrections
│
├── scripts/
│   ├── build_db.py             # Database creation and ETL script from raw CSV to Star Schema
│   └── test_pipeline.py        # Automated test suite executing all 19 queries against SQLite
│
├── sql/
│   ├── schema.sql              # DDL: Relational Star Schema (Fact + 5 Dimension tables + Staging)
│   ├── insert_clean.sql        # ELT: Data cleansing, deduplication, and star table population
│   └── analytics/
│       ├── stock_level_by_location.sql  # Store and network inventory baselines
│       ├── low_inventory.sql            # Low stock detection against reorder point
│       ├── reorder_point.sql            # Base reorder point estimation
│       ├── inventory_turnover.sql       # Inventory turnover ratio
│       ├── fast_slow_analysis.sql       # Product velocity classification
│       ├── forcast_accuracy.sql         # Mean Absolute Percentage Error (MAPE)
│       └── promo_seasonal.sql           # Promotional and seasonal sales velocity
│
├── powerbi/
│   └── inventory.pbix          # Original legacy Power BI dashboard file
│
├── docs/
│   └── ERD.png                 # Star Schema Entity-Relationship Diagram
│
├── notebooks/
│   └── EDA.ipynb               # Jupyter notebook with Pandas, Matplotlib, and Seaborn EDA
│
├── inventory_forecasting.pdf   # 2-page executive summary & optimization strategy report
├── requirements.txt            # Python package dependencies
├── .streamlit/
│   └── config.toml             # Streamlit clean theme configuration
└── README.md                   # Project documentation
```

---

## 🏗️ Relational Star Schema Architecture

The dataset is modeled into a 3NF Star Schema:
- **`fact_inventory`**: Transactional measures (inventory level, units sold, units ordered, demand forecast, price, discount, competitor price).
- **`dim_date`**: Calendar date attributes (`year`, `month`, `day`, `week`, `quarter`).
- **`dim_store`**: Store locations (`store_id`, `region`).
- **`dim_product`**: Product catalog (`product_id`, `category`).
- **`dim_weather`**: Weather conditions (`weather_id`, `weather_condition`).
- **`dim_promo`**: Calendar promotions and seasonality (`promo_id`, `holiday_promotion`, `seasonality`).

---

## 🔍 Key Analytical Enhancements & SQL Corrections

1. **Restricted Low Inventory Alerts**:
   - *Fix*: The original query scanned all historical days. The dashboard filters strictly on the **latest date snapshot** in the selected window.
2. **Annualized Turnover Ratio**:
   - *Fix*: Corrects for the multi-year date window:
     $$\text{Annualized Turnover} = \frac{\left(\frac{\sum \text{Units Sold}}{\text{Active Days}} \times 365\right)}{\text{Average Inventory}}$$
3. **Statistical Safety Stock & Dynamic ROP**:
   - Models lead time demand and demand standard deviation:
     $$\text{ROP} = (\mu_{\text{daily}} \times L) + (Z \times \sigma_{\text{daily}} \times \sqrt{L})$$
4. **Velocity Segmentation**:
   - Uses `NTILE(3)` statistical ranking for dynamic Fast, Moderate, and Slow categorization.
5. **Defensive Division**:
   - Employs `NULLIF(denominator, 0)` and `* 1.0` casting across all queries to prevent division-by-zero crashes.
