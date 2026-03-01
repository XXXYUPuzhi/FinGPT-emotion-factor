"""
styles.py -- Glassmorphism CSS and reusable UI components for the dashboard.

Provides inject_css() for the global dark theme, plus helper functions
for glass cards, styled metrics, anomaly/event cards, empty states,
and sidebar sector progress bars.

Author: Puzhi YU
Date:   February 2026
"""

from datetime import datetime
import streamlit as st

# ---------------------------------------------------------------------------
# Color System
# ---------------------------------------------------------------------------
COLORS = {
    "bg_gradient": "linear-gradient(135deg, #0f0f1a 0%, #1a1033 50%, #0d1b2a 100%)",
    "glass_bg": "rgba(255, 255, 255, 0.05)",
    "glass_border": "rgba(255, 255, 255, 0.1)",
    "glass_shadow": "0 8px 32px rgba(0, 0, 0, 0.3)",
    "positive": "#00e676",
    "negative": "#ff5252",
    "neutral": "#78909c",
    "accent": "#7c3aed",
    "accent_light": "#a78bfa",
    "text_primary": "#e2e8f0",
    "text_secondary": "#94a3b8",
}


# ---------------------------------------------------------------------------
# inject_css  -  call once at app start
# ---------------------------------------------------------------------------
def inject_css():
    st.markdown(
        """
        <style>
        /* ---- Google Fonts ---- */
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=Noto+Sans+SC:wght@300;400;500;700&display=swap');

        /* ---- Global ---- */
        .stApp {
            background: """
        + COLORS["bg_gradient"]
        + """ !important;
            font-family: 'Inter', 'Noto Sans SC', sans-serif !important;
        }
        html, body, [class*="css"] {
            font-family: 'Inter', 'Noto Sans SC', sans-serif !important;
        }

        /* ---- Glass Card ---- */
        .glass-card {
            background: """
        + COLORS["glass_bg"]
        + """;
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            border: 1px solid """
        + COLORS["glass_border"]
        + """;
            border-radius: 16px;
            padding: 24px;
            margin-bottom: 16px;
            box-shadow: """
        + COLORS["glass_shadow"]
        + """;
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }
        .glass-card:hover {
            transform: translateY(-2px);
            box-shadow: 0 12px 40px rgba(0, 0, 0, 0.4);
        }
        .glass-card-title {
            font-size: 0.85rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: """
        + COLORS["accent_light"]
        + """;
            margin-bottom: 12px;
        }

        /* ---- Glass Metric ---- */
        .glass-metric {
            background: """
        + COLORS["glass_bg"]
        + """;
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            border: 1px solid """
        + COLORS["glass_border"]
        + """;
            border-radius: 14px;
            padding: 20px 24px;
            text-align: center;
            box-shadow: """
        + COLORS["glass_shadow"]
        + """;
            transition: transform 0.2s ease;
        }
        .glass-metric:hover {
            transform: translateY(-2px);
        }
        .glass-metric .metric-label {
            font-size: 0.78rem;
            font-weight: 500;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: """
        + COLORS["text_secondary"]
        + """;
            margin-bottom: 6px;
        }
        .glass-metric .metric-value {
            font-size: 1.8rem;
            font-weight: 700;
            color: """
        + COLORS["text_primary"]
        + """;
            line-height: 1.1;
        }
        .glass-metric .metric-delta {
            font-size: 0.82rem;
            font-weight: 500;
            margin-top: 6px;
        }
        .delta-positive { color: """
        + COLORS["positive"]
        + """; }
        .delta-negative { color: """
        + COLORS["negative"]
        + """; }
        .delta-neutral  { color: """
        + COLORS["neutral"]
        + """; }

        /* ---- Anomaly / Event cards ---- */
        .anomaly-card, .event-card {
            background: rgba(255,255,255,0.03);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 12px;
            padding: 14px 18px;
            margin-bottom: 10px;
            transition: background 0.15s;
        }
        .anomaly-card:hover, .event-card:hover {
            background: rgba(255,255,255,0.06);
        }
        .anomaly-card .badge, .event-card .badge {
            display: inline-block;
            padding: 2px 10px;
            border-radius: 20px;
            font-size: 0.72rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }
        .badge-up   { background: rgba(0,230,118,0.15); color: #00e676; }
        .badge-down { background: rgba(255,82,82,0.15);  color: #ff5252; }
        .badge-pos  { background: rgba(0,230,118,0.15);  color: #00e676; }
        .badge-neg  { background: rgba(255,82,82,0.15);  color: #ff5252; }
        .badge-neu  { background: rgba(120,144,156,0.15); color: #78909c; }

        /* ---- Sidebar overrides ---- */
        section[data-testid="stSidebar"] {
            background: rgba(15, 15, 26, 0.85) !important;
            backdrop-filter: blur(20px) !important;
            -webkit-backdrop-filter: blur(20px) !important;
            border-right: 1px solid rgba(255,255,255,0.06);
        }
        section[data-testid="stSidebar"] .stRadio > label {
            color: """
        + COLORS["text_secondary"]
        + """ !important;
        }

        /* ---- Header hide ---- */
        header[data-testid="stHeader"] {
            background: transparent !important;
        }

        /* ---- Tabs ---- */
        .stTabs [data-baseweb="tab-list"] {
            gap: 8px;
            background: transparent;
        }
        .stTabs [data-baseweb="tab"] {
            background: rgba(255,255,255,0.04);
            border-radius: 10px 10px 0 0;
            border: 1px solid rgba(255,255,255,0.06);
            border-bottom: none;
            padding: 10px 20px;
            color: """
        + COLORS["text_secondary"]
        + """;
            font-weight: 500;
        }
        .stTabs [aria-selected="true"] {
            background: rgba(124,58,237,0.15) !important;
            color: """
        + COLORS["accent_light"]
        + """ !important;
            border-color: rgba(124,58,237,0.3) !important;
        }

        /* ---- Dataframe ---- */
        .stDataFrame {
            border-radius: 12px;
            overflow: hidden;
        }
        .stDataFrame [data-testid="stDataFrameResizable"] {
            background: rgba(255,255,255,0.02);
        }

        /* ---- Scrollbar ---- */
        ::-webkit-scrollbar {
            width: 6px;
            height: 6px;
        }
        ::-webkit-scrollbar-track {
            background: transparent;
        }
        ::-webkit-scrollbar-thumb {
            background: rgba(255,255,255,0.12);
            border-radius: 3px;
        }
        ::-webkit-scrollbar-thumb:hover {
            background: rgba(255,255,255,0.2);
        }

        /* ---- Shimmer animation ---- */
        @keyframes shimmer {
            0%   { background-position: -200% 0; }
            100% { background-position: 200% 0; }
        }
        .shimmer-text {
            background: linear-gradient(90deg,
                """
        + COLORS["accent"]
        + """,
                """
        + COLORS["accent_light"]
        + """,
                #60a5fa,
                """
        + COLORS["accent_light"]
        + """,
                """
        + COLORS["accent"]
        + """);
            background-size: 200% auto;
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            animation: shimmer 4s linear infinite;
        }

        /* ---- Empty state ---- */
        .empty-state {
            text-align: center;
            padding: 40px 20px;
            color: """
        + COLORS["text_secondary"]
        + """;
        }
        .empty-state .icon { font-size: 2.4rem; margin-bottom: 8px; }
        .empty-state .msg  { font-size: 0.95rem; }

        /* ---- Progress bar (sidebar sectors) ---- */
        .sector-bar-wrap {
            margin-bottom: 8px;
        }
        .sector-bar-label {
            display: flex;
            justify-content: space-between;
            font-size: 0.78rem;
            color: """
        + COLORS["text_secondary"]
        + """;
            margin-bottom: 3px;
        }
        .sector-bar-track {
            height: 6px;
            border-radius: 3px;
            background: rgba(255,255,255,0.06);
            overflow: hidden;
        }
        .sector-bar-fill {
            height: 100%;
            border-radius: 3px;
            transition: width 0.4s ease;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# glass_card  -  wrap content in a glass container
# ---------------------------------------------------------------------------
def glass_card(title=None):
    """Return opening HTML for a glass card. Call glass_card_end() to close."""
    title_html = ""
    if title:
        title_html = f'<div class="glass-card-title">{title}</div>'
    st.markdown(f'<div class="glass-card">{title_html}', unsafe_allow_html=True)


def glass_card_end():
    st.markdown("</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# styled_metric
# ---------------------------------------------------------------------------
def styled_metric(label, value, delta=None, delta_color="normal"):
    delta_html = ""
    if delta is not None:
        cls = {
            "normal": "delta-neutral",
            "positive": "delta-positive",
            "negative": "delta-negative",
            "inverse": "delta-negative",
        }.get(delta_color, "delta-neutral")
        delta_html = f'<div class="metric-delta {cls}">{delta}</div>'

    st.markdown(
        f"""
        <div class="glass-metric">
            <div class="metric-label">{label}</div>
            <div class="metric-value">{value}</div>
            {delta_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# get_chart_layout  -  unified Plotly dark layout
# ---------------------------------------------------------------------------
def get_chart_layout(**overrides):
    layout = dict(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Noto Sans SC, sans-serif", color="#e2e8f0", size=12),
        xaxis=dict(
            gridcolor="rgba(255,255,255,0.06)",
            zerolinecolor="rgba(255,255,255,0.06)",
        ),
        yaxis=dict(
            gridcolor="rgba(255,255,255,0.06)",
            zerolinecolor="rgba(255,255,255,0.06)",
        ),
        hoverlabel=dict(
            bgcolor="rgba(26,26,46,0.95)",
            font_size=13,
            font_family="Inter, Noto Sans SC, sans-serif",
            bordercolor="rgba(255,255,255,0.1)",
        ),
        margin=dict(l=40, r=20, t=40, b=40),
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            bordercolor="rgba(255,255,255,0.06)",
            font=dict(size=11),
        ),
    )
    layout.update(overrides)
    return layout


# ---------------------------------------------------------------------------
# render_header
# ---------------------------------------------------------------------------
def render_header():
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    st.markdown(
        f"""
        <div style="padding: 10px 0 20px 0;">
            <h1 style="margin:0; font-size:2rem; font-weight:700;">
                <span class="shimmer-text">FinGPT Emotion</span>
            </h1>
            <p style="margin:4px 0 0 0; font-size:0.9rem; color:{COLORS['text_secondary']};">
                Financial Sentiment Intelligence Dashboard &nbsp;|&nbsp;
                <span style="color:{COLORS['accent_light']};">{now_str}</span>
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# render_anomaly_item
# ---------------------------------------------------------------------------
def render_anomaly_item(anomaly):
    direction = "UP" if anomaly["direction"] == "surge_positive" else "DOWN"
    badge_cls = "badge-up" if direction == "UP" else "badge-down"
    st.markdown(
        f"""
        <div class="anomaly-card">
            <span class="badge {badge_cls}">{direction}</span>
            &nbsp;<strong>{anomaly['sector']}</strong>
            <div style="margin-top:6px; font-size:0.85rem; color:{COLORS['text_secondary']};">
                {anomaly['historical_score']:+.2f} &rarr; {anomaly['recent_score']:+.2f}
                &nbsp;&middot;&nbsp; deviation: {anomaly['deviation']:+.2f}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# render_event_item
# ---------------------------------------------------------------------------
def render_event_item(event):
    sentiment = event.get("dominant_sentiment", "neutral")
    badge_cls = {"positive": "badge-pos", "negative": "badge-neg"}.get(
        sentiment, "badge-neu"
    )
    sources = ", ".join(event.get("sources", []))
    topic = event.get("topic", "")[:80]
    st.markdown(
        f"""
        <div class="event-card">
            <span class="badge {badge_cls}">{sentiment.upper()}</span>
            &nbsp;<strong>{topic}</strong>
            <div style="margin-top:6px; font-size:0.82rem; color:{COLORS['text_secondary']};">
                {event.get('source_count', 0)} sources: {sources}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# render_empty_state
# ---------------------------------------------------------------------------
def render_empty_state(icon, message):
    st.markdown(
        f"""
        <div class="empty-state">
            <div class="icon">{icon}</div>
            <div class="msg">{message}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# sector_bar  -  gradient progress bar for sidebar
# ---------------------------------------------------------------------------
def sector_bar(name, score, positive=0, negative=0):
    pct = max(0, min(100, int(score * 100)))
    if score > 0.55:
        color = f"linear-gradient(90deg, {COLORS['positive']}88, {COLORS['positive']})"
    elif score < 0.45:
        color = f"linear-gradient(90deg, {COLORS['negative']}88, {COLORS['negative']})"
    else:
        color = f"linear-gradient(90deg, {COLORS['neutral']}88, {COLORS['neutral']})"
    st.markdown(
        f"""
        <div class="sector-bar-wrap">
            <div class="sector-bar-label">
                <span>{name}</span>
                <span>{score:.2f} (+{positive}/-{negative})</span>
            </div>
            <div class="sector-bar-track">
                <div class="sector-bar-fill" style="width:{pct}%; background:{color};"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
