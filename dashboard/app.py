"""
app.py -- Streamlit dashboard for the FinGPT Emotion system.

Four-tab layout: Overview (gauge + distribution + time-series),
Sector Analysis (ranking + negative keywords), Anomalies & Events,
and News Feed. Uses a glassmorphism dark theme.

Run:  streamlit run dashboard/app.py
Demo: streamlit run dashboard/app.py -- --demo

Author: Puzhi YU
Date:   February 2026
"""

import os
import sys
import random
import numpy as np
from datetime import datetime, timedelta

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()

from dashboard.styles import (
    COLORS,
    inject_css,
    render_header,
    styled_metric,
    glass_card,
    glass_card_end,
    get_chart_layout,
    render_anomaly_item,
    render_event_item,
    render_empty_state,
    sector_bar,
)


# ===================================================================
# Demo data generators
# ===================================================================
def _demo_ratios():
    pos, neu, neg = 342, 218, 147
    total = pos + neu + neg
    si = (pos - neg) / total
    return {
        "sentiment_index": round(si, 4),
        "positive": pos, "neutral": neu, "negative": neg,
        "positive_pct": round(pos / total * 100, 1),
        "neutral_pct": round(neu / total * 100, 1),
        "negative_pct": round(neg / total * 100, 1),
    }


def _demo_timeseries(hours):
    np.random.seed(42)
    n = max(12, hours * 2)
    now = datetime.now()
    times = [now - timedelta(minutes=30 * (n - i)) for i in range(n)]
    pos_base = np.random.poisson(18, n)
    neg_base = np.random.poisson(8, n)
    scores = np.cumsum(np.random.randn(n) * 0.04) + 0.25
    scores = np.clip(scores, -0.8, 0.8)
    return [
        {"window_start": t.isoformat(), "positive": int(p), "negative": int(ng), "score": round(float(s), 4)}
        for t, p, ng, s in zip(times, pos_base, neg_base, scores)
    ]


def _demo_sectors():
    sectors = [
        ("新能源", 0.72), ("半导体", 0.58), ("人工智能", 0.45), ("医药生物", 0.31),
        ("消费电子", 0.18), ("银行", 0.05), ("房地产", -0.12), ("教育", -0.28),
        ("白酒", -0.35), ("煤炭", -0.48),
    ]
    return [{"sector": s, "score": round(v, 2)} for s, v in sectors]


def _demo_keywords():
    kws = [
        ("暴跌", "房地产", 28), ("亏损", "教育", 22), ("裁员", "消费电子", 19),
        ("退市", "煤炭", 16), ("违规", "银行", 14), ("下调", "房地产", 12),
        ("诉讼", "医药生物", 10), ("停产", "煤炭", 9), ("处罚", "银行", 8),
        ("负债", "房地产", 7), ("减持", "白酒", 6), ("预亏", "教育", 5),
    ]
    return [{"keyword": k, "sector": s, "count": c} for k, s, c in kws]


def _demo_anomalies():
    return [
        {"sector": "新能源", "direction": "surge_positive", "historical_score": 0.15, "recent_score": 0.72, "deviation": 2.85},
        {"sector": "房地产", "direction": "surge_negative", "historical_score": -0.08, "recent_score": -0.52, "deviation": -2.31},
        {"sector": "人工智能", "direction": "surge_positive", "historical_score": 0.22, "recent_score": 0.61, "deviation": 1.96},
        {"sector": "煤炭", "direction": "surge_negative", "historical_score": -0.15, "recent_score": -0.48, "deviation": -1.72},
    ]


def _demo_events():
    return [
        {"dominant_sentiment": "positive", "topic": "DeepSeek R2 开源模型发布，国产AI再突破", "source_count": 5, "sources": ["新浪财经", "东方财富", "同花顺", "财联社", "证券时报"]},
        {"dominant_sentiment": "negative", "topic": "多地房企资金链紧张，行业风险持续暴露", "source_count": 4, "sources": ["财联社", "21世纪经济", "每日经济", "界面新闻"]},
        {"dominant_sentiment": "positive", "topic": "宁德时代固态电池量产计划提前，新能源板块大涨", "source_count": 3, "sources": ["新浪财经", "东方财富", "证券日报"]},
        {"dominant_sentiment": "neutral", "topic": "央行维持MLF利率不变，市场反应平淡", "source_count": 3, "sources": ["财联社", "中国证券报", "上海证券报"]},
    ]


def _demo_news():
    rows = []
    sources = ["新浪财经", "东方财富", "财联社", "同花顺", "证券时报", "21世纪经济"]
    sentiments = ["positive", "negative", "neutral"]
    titles = [
        "DeepSeek R2发布推动AI板块集体走高", "新能源车出口数据超预期增长35%",
        "多家房企发布盈利预警公告", "央行公开市场净投放1200亿", "半导体国产替代加速推进",
        "教培行业迎来新一轮政策调整", "锂电池原材料价格企稳回升", "银行理财收益率持续走低",
        "消费电子需求复苏信号增强", "医药集采第九批目录公布",
        "白酒行业去库存进展缓慢", "煤炭价格跌破600元关口", "光伏组件出口量创新高",
        "芯片设计企业获大基金增持", "A股融资余额突破1.8万亿",
    ]
    now = datetime.now()
    for i, title in enumerate(titles):
        rows.append({
            "source": sources[i % len(sources)],
            "title": title,
            "priority": random.choice(["high", "medium", "low"]),
            "urgency_score": round(random.uniform(0.3, 0.95), 2),
            "sentiment": sentiments[i % 3],
            "confidence": round(random.uniform(0.65, 0.98), 2),
            "published_at": (now - timedelta(minutes=i * 18)).strftime("%Y-%m-%d %H:%M:%S"),
        })
    return rows


def _demo_alerts():
    now = datetime.now()
    return [
        {"alert_type": "anomaly", "alert_level": "high", "title": "新能源板块情绪异常飙升 (+2.85σ)", "pushed": True, "created_at": (now - timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M")},
        {"alert_type": "anomaly", "alert_level": "high", "title": "房地产板块情绪急剧下降 (-2.31σ)", "pushed": True, "created_at": (now - timedelta(minutes=32)).strftime("%Y-%m-%d %H:%M")},
        {"alert_type": "event", "alert_level": "medium", "title": "DeepSeek R2 发布引发5源共振", "pushed": True, "created_at": (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")},
        {"alert_type": "threshold", "alert_level": "low", "title": "整体情绪指数突破 +0.25 阈值", "pushed": False, "created_at": (now - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")},
    ]


def _demo_realtime_sectors():
    return {
        "新能源": {"score": 0.78, "positive": 45, "negative": 8},
        "半导体": {"score": 0.68, "positive": 32, "negative": 12},
        "人工智能": {"score": 0.65, "positive": 38, "negative": 15},
        "医药生物": {"score": 0.58, "positive": 22, "negative": 14},
        "消费电子": {"score": 0.53, "positive": 18, "negative": 15},
        "银行": {"score": 0.50, "positive": 12, "negative": 12},
        "白酒": {"score": 0.42, "positive": 10, "negative": 16},
        "房地产": {"score": 0.32, "positive": 8, "negative": 22},
        "教育": {"score": 0.35, "positive": 7, "negative": 15},
        "煤炭": {"score": 0.28, "positive": 5, "negative": 18},
    }


# ===================================================================
# Database clients (cached)
# ===================================================================
@st.cache_resource
def get_clients():
    from storage.pg_client import PGClient
    from storage.redis_client import RedisClient
    from analytics.indicators import SentimentIndicators

    pg = PGClient(
        host=os.getenv("PG_HOST", "127.0.0.1"),
        port=int(os.getenv("PG_PORT", 5432)),
        user=os.getenv("PG_USER", "fingpt"),
        password=os.getenv("PG_PASSWORD", "fingpt_password"),
        database=os.getenv("PG_DATABASE", "fingpt_emotion"),
    )
    redis_client = RedisClient(
        host=os.getenv("REDIS_HOST", "127.0.0.1"),
        port=int(os.getenv("REDIS_PORT", 6379)),
        password=os.getenv("REDIS_PASSWORD", ""),
    )
    indicators = SentimentIndicators(pg, redis_client)
    return pg, redis_client, indicators


# ===================================================================
# Main
# ===================================================================
def main():
    st.set_page_config(page_title="FinGPT Emotion", page_icon="📊", layout="wide")

    inject_css()
    render_header()

    # --- Determine mode ---
    demo_mode = "--demo" in sys.argv
    pg = redis_client = indicators = None

    if not demo_mode:
        try:
            pg, redis_client, indicators = get_clients()
        except Exception:
            demo_mode = True  # fallback to demo

    # ===================================================================
    # Sidebar
    # ===================================================================
    with st.sidebar:
        if demo_mode:
            st.markdown(
                '<div style="background:rgba(124,58,237,0.2);border:1px solid rgba(124,58,237,0.4);'
                'border-radius:10px;padding:10px 14px;margin-bottom:12px;text-align:center;'
                f'color:{COLORS["accent_light"]};font-size:0.82rem;font-weight:600;">'
                'DEMO MODE</div>',
                unsafe_allow_html=True,
            )

        glass_card("SETTINGS")
        hours = st.radio(
            "Time Window",
            options=[6, 12, 24, 48, 72],
            index=2,
            format_func=lambda h: f"{h}h",
            horizontal=True,
        )
        auto_refresh = st.checkbox("Auto refresh (60s)", value=False)
        if auto_refresh:
            st.empty()
            import time
            time.sleep(60)
            st.rerun()
        glass_card_end()

        # Quick Stats
        glass_card("QUICK STATS")
        if demo_mode:
            styled_metric("Total News", 707)
        else:
            try:
                total_news = pg.fetchone(
                    "SELECT COUNT(*) as cnt FROM news WHERE published_at >= NOW() - INTERVAL '%s hours'",
                    (hours,),
                )
                styled_metric("Total News", total_news["cnt"] if total_news else 0)
            except Exception:
                styled_metric("Total News", "N/A")
        glass_card_end()

        # Real-time Sector Sentiment
        st.markdown(
            '<div class="glass-card-title" style="margin-top:16px;">REAL-TIME SECTORS</div>',
            unsafe_allow_html=True,
        )
        if demo_mode:
            for name, data in _demo_realtime_sectors().items():
                sector_bar(name, data["score"], positive=data["positive"], negative=data["negative"])
        else:
            try:
                all_sectors = redis_client.get_all_sector_sentiments()
                if all_sectors:
                    sorted_sectors = sorted(
                        all_sectors.items(), key=lambda x: x[1].get("score", 0.5), reverse=True,
                    )
                    for name, data in sorted_sectors[:15]:
                        sector_bar(name, data.get("score", 0.5), positive=data.get("positive", 0), negative=data.get("negative", 0))
                else:
                    st.caption("No real-time sector data yet.")
            except Exception:
                pass

    # ===================================================================
    # Main Content - Tabs
    # ===================================================================
    tab1, tab2, tab3, tab4 = st.tabs(
        ["📈 Overview", "🏭 Sector Analysis", "⚡ Anomalies & Events", "📰 News Feed"]
    )

    # ---------------------------------------------------------------
    # Tab 1 : Overview
    # ---------------------------------------------------------------
    with tab1:
        try:
            ratios = _demo_ratios() if demo_mode else indicators.get_sentiment_ratios(hours=hours)

            c1, c2, c3, c4 = st.columns(4)
            with c1:
                si = ratios["sentiment_index"]
                delta_label = "bullish" if si > 0.1 else "bearish" if si < -0.1 else "neutral"
                delta_cls = "positive" if si > 0.1 else "negative" if si < -0.1 else "normal"
                styled_metric("Sentiment Index", f"{si:+.3f}", delta=delta_label, delta_color=delta_cls)
            with c2:
                styled_metric("Positive", f"{ratios['positive']}", delta=f"{ratios['positive_pct']}%", delta_color="positive")
            with c3:
                styled_metric("Neutral", f"{ratios['neutral']}", delta=f"{ratios['neutral_pct']}%", delta_color="normal")
            with c4:
                styled_metric("Negative", f"{ratios['negative']}", delta=f"{ratios['negative_pct']}%", delta_color="negative")

            st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)

            g_col, d_col = st.columns(2)

            with g_col:
                glass_card("SENTIMENT GAUGE")
                fig_gauge = go.Figure(
                    go.Indicator(
                        mode="gauge+number",
                        value=ratios["sentiment_index"],
                        number=dict(font=dict(size=36, color=COLORS["text_primary"]), valueformat="+.3f"),
                        gauge=dict(
                            axis=dict(range=[-1, 1], tickcolor=COLORS["text_secondary"], tickfont=dict(color=COLORS["text_secondary"])),
                            bar=dict(color=COLORS["accent"]),
                            bgcolor="rgba(255,255,255,0.03)",
                            borderwidth=0,
                            steps=[
                                dict(range=[-1, -0.3], color="rgba(255,82,82,0.18)"),
                                dict(range=[-0.3, 0.3], color="rgba(120,144,156,0.12)"),
                                dict(range=[0.3, 1], color="rgba(0,230,118,0.18)"),
                            ],
                            threshold=dict(line=dict(color=COLORS["accent_light"], width=3), thickness=0.8, value=ratios["sentiment_index"]),
                        ),
                    )
                )
                fig_gauge.update_layout(**get_chart_layout(height=280, margin=dict(l=30, r=30, t=20, b=10)))
                st.plotly_chart(fig_gauge, use_container_width=True)
                glass_card_end()

            with d_col:
                glass_card("SENTIMENT DISTRIBUTION")
                labels = ["Positive", "Neutral", "Negative"]
                values = [ratios["positive"], ratios["neutral"], ratios["negative"]]
                colors_pie = [COLORS["positive"], COLORS["neutral"], COLORS["negative"]]
                fig_pie = go.Figure(
                    go.Pie(
                        labels=labels, values=values, hole=0.5,
                        marker=dict(colors=colors_pie, line=dict(color="#0f0f1a", width=2)),
                        textinfo="percent+value",
                        textfont=dict(size=13, color=COLORS["text_primary"]),
                        hoverinfo="label+percent+value",
                    )
                )
                fig_pie.update_layout(**get_chart_layout(
                    height=280, margin=dict(l=10, r=10, t=20, b=10), showlegend=True,
                    legend=dict(orientation="h", yanchor="bottom", y=-0.15, xanchor="center", x=0.5,
                                bgcolor="rgba(0,0,0,0)", font=dict(size=11, color=COLORS["text_secondary"])),
                ))
                st.plotly_chart(fig_pie, use_container_width=True)
                glass_card_end()
        except Exception as e:
            st.warning(f"Could not load sentiment ratios: {e}")

        # Time Series
        glass_card("SENTIMENT OVER TIME")
        try:
            ts_data = _demo_timeseries(hours) if demo_mode else indicators.get_sentiment_timeseries(hours=hours, interval_minutes=30)
            if ts_data:
                df_ts = pd.DataFrame(ts_data)
                df_ts["window_start"] = pd.to_datetime(df_ts["window_start"])
                fig_ts = go.Figure()
                fig_ts.add_trace(go.Scatter(
                    x=df_ts["window_start"], y=df_ts["positive"], name="Positive",
                    fill="tozeroy", fillcolor="rgba(0,230,118,0.12)",
                    line=dict(color=COLORS["positive"], width=2),
                    hovertemplate="%{y}<extra>Positive</extra>",
                ))
                fig_ts.add_trace(go.Scatter(
                    x=df_ts["window_start"], y=df_ts["negative"], name="Negative",
                    fill="tozeroy", fillcolor="rgba(255,82,82,0.12)",
                    line=dict(color=COLORS["negative"], width=2),
                    hovertemplate="%{y}<extra>Negative</extra>",
                ))
                fig_ts.add_trace(go.Scatter(
                    x=df_ts["window_start"], y=df_ts["score"], name="Score", yaxis="y2",
                    line=dict(color=COLORS["accent_light"], width=2.5, dash="dash"),
                    hovertemplate="%{y:.3f}<extra>Score</extra>",
                ))
                fig_ts.update_layout(**get_chart_layout(
                    height=360, hovermode="x unified",
                    yaxis=dict(title="Count", gridcolor="rgba(255,255,255,0.06)", zerolinecolor="rgba(255,255,255,0.06)"),
                    yaxis2=dict(title="Score", overlaying="y", side="right", range=[-1, 1], gridcolor="rgba(255,255,255,0.04)"),
                ))
                st.plotly_chart(fig_ts, use_container_width=True)
            else:
                render_empty_state("📉", "No time-series data available yet.")
        except Exception as e:
            st.warning(f"Could not load time series: {e}")
        glass_card_end()

    # ---------------------------------------------------------------
    # Tab 2 : Sector Analysis
    # ---------------------------------------------------------------
    with tab2:
        left_col, right_col = st.columns(2)

        with left_col:
            glass_card("SECTOR RANKING")
            try:
                ranking = _demo_sectors() if demo_mode else indicators.get_sector_ranking(hours=hours)
                if ranking:
                    df_rank = pd.DataFrame(ranking)
                    bar_colors = [
                        f"rgba(0,230,118,{min(1, 0.3 + abs(s) * 0.7):.2f})" if s > 0
                        else f"rgba(255,82,82,{min(1, 0.3 + abs(s) * 0.7):.2f})" if s < 0
                        else "rgba(120,144,156,0.4)"
                        for s in df_rank["score"]
                    ]
                    fig_bar = go.Figure(go.Bar(
                        x=df_rank["score"], y=df_rank["sector"], orientation="h",
                        marker_color=bar_colors,
                        text=df_rank["score"].apply(lambda x: f"{x:+.2f}"),
                        textposition="outside",
                        textfont=dict(color=COLORS["text_secondary"], size=11),
                    ))
                    fig_bar.update_layout(**get_chart_layout(
                        height=max(400, len(ranking) * 35),
                        yaxis=dict(autorange="reversed", gridcolor="rgba(255,255,255,0.04)"),
                        xaxis=dict(title="Sentiment Score", range=[-1, 1], gridcolor="rgba(255,255,255,0.06)"),
                    ))
                    st.plotly_chart(fig_bar, use_container_width=True)
                else:
                    render_empty_state("🏭", "No sector data available yet.")
            except Exception as e:
                st.warning(f"Could not load sector ranking: {e}")
            glass_card_end()

        with right_col:
            glass_card("NEGATIVE KEYWORDS")
            try:
                neg_kw = _demo_keywords() if demo_mode else indicators.get_negative_keywords(hours=hours, top_n=15)
                if neg_kw:
                    df_kw = pd.DataFrame(neg_kw)
                    fig_kw = go.Figure(go.Bar(
                        x=df_kw["count"], y=df_kw["keyword"], orientation="h",
                        marker=dict(color=df_kw["count"], colorscale=[[0, "rgba(124,58,237,0.3)"], [1, "rgba(167,139,250,0.9)"]]),
                        text=df_kw["count"], textposition="outside",
                        textfont=dict(color=COLORS["text_secondary"], size=11),
                    ))
                    fig_kw.update_layout(**get_chart_layout(
                        height=max(400, len(neg_kw) * 30),
                        yaxis=dict(autorange="reversed", gridcolor="rgba(255,255,255,0.04)"),
                        xaxis=dict(title="Count", gridcolor="rgba(255,255,255,0.06)"),
                    ))
                    st.plotly_chart(fig_kw, use_container_width=True)
                else:
                    render_empty_state("🔑", "No negative keyword data yet.")
            except Exception as e:
                st.warning(f"Could not load keywords: {e}")
            glass_card_end()

    # ---------------------------------------------------------------
    # Tab 3 : Anomalies & Events
    # ---------------------------------------------------------------
    with tab3:
        a_col, b_col = st.columns(2)

        with a_col:
            glass_card("ANOMALY DETECTION")
            try:
                anomalies = _demo_anomalies() if demo_mode else indicators.detect_anomalies(window_minutes=60)
                if anomalies:
                    for a in anomalies[:10]:
                        render_anomaly_item(a)
                else:
                    render_empty_state("✅", "No anomalies detected.")
            except Exception as e:
                st.warning(f"Could not load anomalies: {e}")
            glass_card_end()

        with b_col:
            glass_card("MULTI-SOURCE EVENTS")
            try:
                events = _demo_events() if demo_mode else indicators.get_multi_source_events(window_minutes=60, min_sources=2)
                if events:
                    for ev in events[:10]:
                        render_event_item(ev)
                else:
                    render_empty_state("📡", "No multi-source events detected.")
            except Exception as e:
                st.warning(f"Could not load events: {e}")
            glass_card_end()

    # ---------------------------------------------------------------
    # Tab 4 : News Feed
    # ---------------------------------------------------------------
    with tab4:
        glass_card("RECENT NEWS")
        try:
            if demo_mode:
                news_rows = _demo_news()
            else:
                news_sql = """
                SELECT n.source, n.title, n.priority, n.urgency_score,
                       sr.label AS sentiment, sr.score AS confidence,
                       n.published_at
                FROM news n
                LEFT JOIN sentiment_results sr ON n.news_id = sr.news_id
                WHERE n.published_at >= NOW() - INTERVAL '%s hours'
                ORDER BY n.published_at DESC
                LIMIT 100
                """
                news_rows = pg.fetchall(news_sql, (hours,))
            if news_rows:
                df_news = pd.DataFrame(news_rows)
                df_news["published_at"] = pd.to_datetime(df_news["published_at"])
                st.dataframe(df_news, use_container_width=True, height=420)
            else:
                render_empty_state("📰", "No news data available.")
        except Exception as e:
            st.warning(f"Could not load news: {e}")
        glass_card_end()

        glass_card("RECENT ALERTS")
        try:
            if demo_mode:
                alert_rows = _demo_alerts()
            else:
                alert_sql = """
                SELECT alert_type, alert_level, title, pushed, created_at
                FROM alerts
                ORDER BY created_at DESC
                LIMIT 20
                """
                alert_rows = pg.fetchall(alert_sql)
            if alert_rows:
                df_alerts = pd.DataFrame(alert_rows)
                st.dataframe(df_alerts, use_container_width=True, height=300)
            else:
                render_empty_state("🔔", "No alerts triggered yet.")
        except Exception as e:
            st.warning(f"Could not load alerts: {e}")
        glass_card_end()


if __name__ == "__main__":
    main()
