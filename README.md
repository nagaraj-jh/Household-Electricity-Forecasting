# POWERFLOW — Household Electricity Consumption & Demand Forecasting

**Understand Energy. Predict Tomorrow.**

Full-stack data science application combining a cinematic Apple-style scroll experience (**HTML5 / CSS3 / Vanilla JS / Chart.js** + 94-frame WebP animation sequence), a **Python Flask REST API**, **Scikit-learn** next-hour forecasting models, and **PostgreSQL** persistent storage using the UCI Individual Household Electric Power Consumption dataset.

## Architecture

- `frontend/` — Scroll-driven smart-home hero, 94-frame WebP scroll canvas (`assets/frames/`), energy storytelling, and 8 interactive Chart.js visualizations
- `backend/` — Modular Flask REST API (`app.py`, `config.py`, `database.py`, `routes/`, `services/`)
- `database/schema.sql` — PostgreSQL schema (`hourly_consumption`, `model_metrics`, `predictions`, `dataset_metadata`)
- `notebooks/analysis.ipynb` — Exploratory data analysis, Matplotlib/Seaborn plots, and model benchmarking
- `data/` — Place the UCI dataset (`household_power_consumption.txt`, omitted from Git due to GitHub's 100 MB file size limit)

## Setup

1. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Download the UCI dataset**:
   Download the *Individual Household Electric Power Consumption* dataset from the [UCI ML Repository](https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption) and extract `household_power_consumption.txt` into `data/`.

3. **Configure PostgreSQL**:
   Create a PostgreSQL database named `household_electricity`, copy `.env.example` to `.env`, and set your `DATABASE_URL`:
   ```env
   DATABASE_URL=postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/household_electricity
   ```

4. **Verify DB connection & synchronize data/models**:
   ```bash
   python -m flask --app backend/app.py db-check
   python -m flask --app backend/app.py sync-db
   ```

5. **Run the Flask server**:
   ```bash
   python backend/app.py
   ```
   Open `http://127.0.0.1:5000` in your browser.
