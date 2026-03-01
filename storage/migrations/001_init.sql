-- FinGPT Emotion - Database Initialization
-- Run once to create all tables and indexes

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. News raw data
CREATE TABLE IF NOT EXISTS news (
    news_id         UUID PRIMARY KEY,
    source          VARCHAR(50) NOT NULL,
    title           TEXT NOT NULL,
    content         TEXT,
    clean_text      TEXT,
    url             TEXT,
    priority        VARCHAR(5),
    urgency_score   SMALLINT,
    published_at    TIMESTAMPTZ NOT NULL,
    collected_at    TIMESTAMPTZ DEFAULT NOW(),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- 2. Entity extraction results
CREATE TABLE IF NOT EXISTS news_entities (
    id              SERIAL PRIMARY KEY,
    news_id         UUID REFERENCES news(news_id),
    entity_type     VARCHAR(20),
    entity_value    TEXT,
    stock_code      VARCHAR(20)
);

-- 3. Sentiment results (FinBERT2)
CREATE TABLE IF NOT EXISTS sentiment_results (
    id              SERIAL PRIMARY KEY,
    news_id         UUID REFERENCES news(news_id),
    label           VARCHAR(10) NOT NULL,
    score           REAL NOT NULL,
    model_version   VARCHAR(50),
    inference_ms    INTEGER,
    analyzed_at     TIMESTAMPTZ DEFAULT NOW()
);

-- 4. Deep analysis (ChatGLM2-6B, P0 only)
CREATE TABLE IF NOT EXISTS deep_analysis (
    id              SERIAL PRIMARY KEY,
    news_id         UUID REFERENCES news(news_id),
    fine_grained    VARCHAR(10),
    intensity       REAL,
    affected_sectors TEXT[],
    direction       VARCHAR(10),
    time_horizon    VARCHAR(10),
    key_phrases     TEXT[],
    model_version   VARCHAR(50),
    inference_ms    INTEGER,
    analyzed_at     TIMESTAMPTZ DEFAULT NOW()
);

-- 5. Sector sentiment time series
CREATE TABLE IF NOT EXISTS sector_sentiment_ts (
    id              SERIAL PRIMARY KEY,
    sector_name     VARCHAR(50) NOT NULL,
    window_start    TIMESTAMPTZ NOT NULL,
    window_minutes  INTEGER NOT NULL,
    positive_count  INTEGER DEFAULT 0,
    neutral_count   INTEGER DEFAULT 0,
    negative_count  INTEGER DEFAULT 0,
    sentiment_score REAL,
    total_news      INTEGER DEFAULT 0,
    UNIQUE (sector_name, window_start, window_minutes)
);

-- 6. Alert records
CREATE TABLE IF NOT EXISTS alerts (
    id              SERIAL PRIMARY KEY,
    alert_type      VARCHAR(50),
    alert_level     VARCHAR(10),
    title           TEXT,
    detail          TEXT,
    related_sectors TEXT[],
    related_stocks  TEXT[],
    pushed          BOOLEAN DEFAULT FALSE,
    push_channel    VARCHAR(20),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- 7. Keyword statistics
CREATE TABLE IF NOT EXISTS keyword_stats (
    id              SERIAL PRIMARY KEY,
    keyword         TEXT NOT NULL,
    sentiment_label VARCHAR(10),
    count           INTEGER DEFAULT 1,
    stat_date       DATE NOT NULL,
    sector_name     VARCHAR(50)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_news_published ON news(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_news_source ON news(source);
CREATE INDEX IF NOT EXISTS idx_news_collected ON news(collected_at DESC);
CREATE INDEX IF NOT EXISTS idx_entities_news ON news_entities(news_id);
CREATE INDEX IF NOT EXISTS idx_entities_type ON news_entities(entity_type);
CREATE INDEX IF NOT EXISTS idx_sentiment_label ON sentiment_results(label);
CREATE INDEX IF NOT EXISTS idx_sentiment_analyzed ON sentiment_results(analyzed_at DESC);
CREATE INDEX IF NOT EXISTS idx_sentiment_news ON sentiment_results(news_id);
CREATE INDEX IF NOT EXISTS idx_deep_news ON deep_analysis(news_id);
CREATE INDEX IF NOT EXISTS idx_sector_ts ON sector_sentiment_ts(sector_name, window_start DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_level ON alerts(alert_level);
CREATE INDEX IF NOT EXISTS idx_keyword_date ON keyword_stats(stat_date, keyword);
