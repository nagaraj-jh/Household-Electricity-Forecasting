-- PostgreSQL Schema for Household Electricity Consumption & Demand Forecasting

CREATE TABLE IF NOT EXISTS hourly_consumption (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP UNIQUE NOT NULL,
    global_active_power DOUBLE PRECISION NOT NULL,
    global_reactive_power DOUBLE PRECISION,
    voltage DOUBLE PRECISION,
    global_intensity DOUBLE PRECISION,
    sub_metering_1 DOUBLE PRECISION,
    sub_metering_2 DOUBLE PRECISION,
    sub_metering_3 DOUBLE PRECISION,
    other_consumption DOUBLE PRECISION,
    reading_count INTEGER NOT NULL DEFAULT 60,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_hourly_consumption_timestamp
    ON hourly_consumption (timestamp);

CREATE TABLE IF NOT EXISTS model_metrics (
    id SERIAL PRIMARY KEY,
    model_name VARCHAR(64) UNIQUE NOT NULL,
    mae DOUBLE PRECISION NOT NULL,
    rmse DOUBLE PRECISION NOT NULL,
    train_rows INTEGER NOT NULL,
    test_rows INTEGER NOT NULL,
    train_start TIMESTAMP,
    train_end TIMESTAMP,
    test_start TIMESTAMP,
    test_end TIMESTAMP,
    is_best BOOLEAN NOT NULL DEFAULT FALSE,
    trained_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS predictions (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP NOT NULL,
    model_name VARCHAR(64) NOT NULL,
    actual_power DOUBLE PRECISION,
    predicted_power DOUBLE PRECISION NOT NULL,
    split VARCHAR(20) NOT NULL DEFAULT 'test',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_predictions_ts_model_split UNIQUE (timestamp, model_name, split)
);

CREATE INDEX IF NOT EXISTS idx_predictions_model_split_ts
    ON predictions (model_name, split, timestamp);

CREATE TABLE IF NOT EXISTS dataset_metadata (
    id SERIAL PRIMARY KEY,
    source_file VARCHAR(255) NOT NULL,
    raw_rows INTEGER NOT NULL,
    missing_or_invalid_rows INTEGER NOT NULL,
    hourly_rows INTEGER NOT NULL,
    start_timestamp TIMESTAMP NOT NULL,
    end_timestamp TIMESTAMP NOT NULL,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
