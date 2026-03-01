# FinGPT Emotion Factor

A real-time financial news sentiment analysis and factor construction system for Chinese equity markets, featuring dual-layer NLP (FinBERT + ChatGLM2), 6 investment-grade indicators, and automated WeChat alerts.

**Author:** Puzhi YU
**Date:** February 2026

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://fingpt-emotion-dashboard-lb3mnbnn2ewccx5eb2rghb.streamlit.app/)

---

## Live Demo

> **Try it now**: [https://fingpt-emotion-dashboard-lb3mnbnn2ewccx5eb2rghb.streamlit.app/](https://fingpt-emotion-dashboard-lb3mnbnn2ewccx5eb2rghb.streamlit.app/)

The dashboard provides real-time visualization of:
- News stream with sentiment labels and urgency scoring
- Market sentiment index curve (-1 = panic, +1 = greed)
- Sector-level sentiment heatmap (31 Shenwan Level-1 industries)
- Keyword cloud and anomaly detection log

<p align="center">
  <a href="https://fingpt-emotion-dashboard-lb3mnbnn2ewccx5eb2rghb.streamlit.app/">
    <img src="https://img.shields.io/badge/Launch_Dashboard-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white" alt="Launch Dashboard" />
  </a>
</p>

---

## System Architecture

```
                    ┌────────────────────────────────────────────┐
                    │   12 Data Sources (WebSocket + REST + RSS)  │
                    │   财联社 · 东财 · 新浪 · Tushare · 新华社 ... │
                    └──────────────────┬─────────────────────────┘
                                       │
                    ┌──────────────────▼─────────────────────────┐
                    │   Data Pipeline                             │
                    │   Clean → NER → Urgency Score → Dedup      │
                    └──────────────────┬─────────────────────────┘
                                       │
              ┌────────────────────────▼────────────────────────┐
              │   Dual-Model Sentiment Analysis                  │
              │                                                  │
              │   ALL news ──► FinBERT2 (~0.01s, CPU)            │
              │                    │                              │
              │               urgency ≥ 8                        │
              │                    │                              │
              │   P0 only  ──► ChatGLM2-6B + LoRA (~0.2s, GPU)  │
              └────────────────────┬────────────────────────────┘
                                   │
         ┌─────────────────────────▼─────────────────────────┐
         │   Analytics Engine (6 Indicators, 30-min windows)  │
         │   Sentiment Index · Sector Ranking · Anomaly Det.  │
         └──────────┬──────────────────────┬─────────────────┘
                    │                      │
         ┌──────────▼──────────┐  ┌────────▼────────────────┐
         │  Streamlit Dashboard │  │  WeChat Push Alerts      │
         │  (glassmorphism UI)  │  │  Server酱 + PushPlus     │
         └─────────────────────┘  └─────────────────────────┘
```

---

## Features

### Sentiment Analysis
- **FinBERT2-base**: 3-class Chinese financial sentiment (positive / neutral / negative), F1=0.92, runs on CPU
- **ChatGLM2-6B + FinGPT LoRA**: Deep impact analysis for high-priority news — affected sectors, direction, time horizon
- **Dual-layer strategy**: FinBERT for all news (speed), ChatGLM for P0 news only (depth)

### Real-Time Analytics
- **Sentiment Index**: Composite score from -1 (panic) to +1 (greed)
- **Sector Heatmap**: 31 Shenwan industries ranked by sentiment
- **Anomaly Detection**: Sector sentiment surge > 2&sigma; triggers alerts
- **Multi-Source Validation**: &ge; 3 sources reporting same event within 30 min

### Infrastructure
- **Async collection** from 12 sources with priority-based scheduling (P0: 3s, P1: 10s, P2: 30s)
- **Redis 7**: message queue (Streams), deduplication (Sets), caching (Hash/ZSet)
- **PostgreSQL 15**: 7 normalized tables for news, entities, sentiment, alerts
- **Docker Compose** for one-command infrastructure setup
- **WeChat push**: Server酱 (5/day) + PushPlus (200/day)

---

## Project Structure

```
FinGPT_emotion/
│
├── main.py                     # Async entry point — starts all services
├── requirements.txt            # Python dependencies
├── docker-compose.yml          # Redis 7 + PostgreSQL 15
├── .env.example                # Environment variables template
│
├── collectors/                 # Layer 1: Data acquisition (12 sources)
│   ├── base.py                 #   Base collector + NewsItem schema
│   ├── akshare_collector.py    #   Eastmoney, CCTV via AKShare
│   ├── tushare_collector.py    #   Tushare Pro news API
│   ├── cls_websocket.py        #   CLS (财联社) WebSocket
│   ├── sina_rss.py             #   Sina Finance RSS
│   ├── jin10_websocket.py      #   Jin10 WebSocket
│   └── generic_spider.py       #   Custom scrapers (证券时报, 中证报, etc.)
│
├── pipeline/                   # Layer 2: NLP processing pipeline
│   ├── cleaner.py              #   Text cleaning & normalization
│   ├── dedup.py                #   Redis-based deduplication (7-day TTL)
│   ├── ner.py                  #   Named Entity Recognition (stocks, sectors, orgs)
│   ├── classifier.py           #   Urgency scoring → P0/P1/P2 priority
│   └── normalizer.py           #   Pipeline orchestrator (clean → NER → score → DB)
│
├── models/                     # Layer 3: Sentiment models
│   ├── finbert_sentiment.py    #   FinBERT2-base wrapper (CPU/GPU)
│   └── deep_analyzer.py        #   ChatGLM2-6B + FinGPT LoRA (GPU)
│
├── storage/                    # Layer 4: Persistence
│   ├── redis_client.py         #   Redis Stream/Set/Hash/ZSet operations
│   └── pg_client.py            #   PostgreSQL schema + CRUD
│
├── analytics/                  # Layer 5: Indicator computation
│   └── indicators.py           #   6 core indicators + anomaly detection
│
├── push/                       # Layer 6: Notifications
│   ├── alert_engine.py         #   Alert rules engine (4 trigger types)
│   └── notifier.py             #   WeChat push (Server酱 + PushPlus)
│
├── scheduler/                  # Task orchestration
│   └── jobs.py                 #   Collection + analytics scheduling
│
├── dashboard/                  # Web UI
│   ├── app.py                  #   Streamlit app (glassmorphism, demo mode)
│   └── styles.py               #   CSS/HTML components
│
└── config/                     # Configuration
    ├── settings.yaml           #   Global settings (sources, models, push rules)
    ├── keywords.json           #   Urgency keyword weights
    └── sectors.json            #   Shenwan Level-1 industry mapping
```

---

## Quick Start

### 1. Infrastructure

```bash
# Start Redis and PostgreSQL
docker-compose up -d
```

### 2. Installation

```bash
git clone https://github.com/XXXYUPuzhi/FinGPT-emotion-factor.git
cd FinGPT-emotion-factor
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Edit .env with your API keys (Tushare token, Server酱 key, etc.)
```

### 3. Run the System

```bash
# Start the full pipeline (collection → NLP → analytics → alerts)
python main.py

# Or launch the dashboard only (demo mode, no DB required)
streamlit run dashboard/app.py -- --demo
```

---

## Configuration

### Environment Variables (`.env`)

```env
# Data Sources
TUSHARE_TOKEN=your_token_here

# Push Notifications
SERVERCHAN_KEY=your_key_here
PUSHPLUS_TOKEN=your_token_here

# Database (or use docker-compose defaults)
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=fingpt
POSTGRES_PASSWORD=fingpt_password
POSTGRES_DB=fingpt_emotion

REDIS_HOST=localhost
REDIS_PORT=6379
```

### Key Config Files

- `config/settings.yaml` — Source toggles, model selection, alert thresholds, scheduler timing
- `config/keywords.json` — Urgency keyword weights for priority scoring
- `config/sectors.json` — Shenwan Level-1 (31 industries) keyword mapping

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Data Collection | AKShare, Tushare, WebSocket, RSS, BeautifulSoup |
| Message Queue | Redis 7 (Streams) |
| Database | PostgreSQL 15 |
| NLP (fast) | FinBERT2-base (HuggingFace Transformers) |
| NLP (deep) | ChatGLM2-6B + FinGPT LoRA (PEFT) |
| Dashboard | Streamlit + Plotly |
| Scheduling | APScheduler |
| Notifications | Server酱, PushPlus (WeChat) |
| Containerization | Docker Compose |

---

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.

---

## Citation

```bibtex
@misc{yu2026fingpt,
  author       = {Yu, Puzhi},
  title        = {FinGPT Emotion Factor: Real-Time Sentiment Analysis for Chinese Equity Markets},
  year         = {2026},
  howpublished = {\url{https://github.com/XXXYUPuzhi/FinGPT-emotion-factor}},
}
```
