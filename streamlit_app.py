import sqlite3
import asyncio
from datetime import datetime, timezone

import altair as alt
import pandas as pd
import streamlit as st

from db import FILE_NAME, setup_tables, fetch_player_games, extract_moves, build_eval_cache, build_move_eval
import insights as ins
from tactics import build_tactic_eval


st.set_page_config(page_title="Chess Profile", page_icon="♞", layout="wide")

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Manrope:wght@400;500;600;700&display=swap');
    .stApp { background: #101715; color: #e9eee8; font-family: 'Manrope', sans-serif; }
    [data-testid="stHeader"] { background: rgba(16, 23, 21, .85); }
    [data-testid="stSidebar"] { background: #16201d; border-right: 1px solid #2b3b35; }
    h1, h2, h3 { font-family: 'Fraunces', Georgia, serif !important; color: #f4f0e5 !important; letter-spacing: -.03em; }
    h1 { font-size: 3rem !important; margin-bottom: 0 !important; }
    h2 { margin-top: .7rem !important; }
    .eyebrow { color: #a8c6a5; font: 500 .72rem 'DM Mono', monospace; letter-spacing: .12em; text-transform: uppercase; }
    .hero-copy { color: #adbbb3; font-size: 1.02rem; margin: .35rem 0 1.5rem; }
    .stMetric { background: linear-gradient(135deg, #1b2924, #17211e); border: 1px solid #31443a; border-radius: 14px; padding: 1rem 1.1rem; }
    [data-testid="stMetricLabel"] { color: #aab9af; font-size: .76rem; text-transform: uppercase; letter-spacing: .07em; }
    [data-testid="stMetricValue"] { color: #f2c96d; font-family: 'Fraunces', serif; }
    [data-testid="stMetricDelta"] { color: #a8c6a5 !important; }
    .stTabs [data-baseweb="tab-list"] { gap: .35rem; border-bottom: 1px solid #304038; }
    .stTabs [data-baseweb="tab"] { color: #aab9af; border-radius: 8px 8px 0 0; padding: .7rem 1rem; }
    .stTabs [aria-selected="true"] { color: #f4f0e5; background: #1b2924; }
    [data-testid="stDataFrame"] { border: 1px solid #31443a; border-radius: 10px; overflow: hidden; }
    .section-note { color: #aab9af; max-width: 900px; line-height: 1.55; }
    .stAlert { border-radius: 10px; }
</style>
""", unsafe_allow_html=True)


TIME_RANGES = {
    "Past 1 month": 1,
    "Past 3 months": 3,
    "Past 6 months": 6,
    "Past 1 year": 12,
    "All time": None,
}


def start_time_for_range(range_label):

    months = TIME_RANGES[range_label]
    if months is None:
        return None
    cutoff = pd.Timestamp.now(tz="UTC") - pd.DateOffset(months=months)
    return int(cutoff.timestamp())


def username_has_data(username, start_time=None):
    with sqlite3.connect(FILE_NAME) as conn:
        return conn.execute("""SELECT COUNT(*) FROM game_list
                               WHERE username = ? AND (? IS NULL OR end_time >= ?)""",
                            (username, start_time, start_time)).fetchone()[0] > 0


def games_in_selected_range(username, start_time):

    with sqlite3.connect(FILE_NAME) as conn:
        count, latest = conn.execute("""
            SELECT COUNT(*), MAX(end_time) FROM game_list
            WHERE username = ? AND (? IS NULL OR end_time >= ?)
        """, (username, start_time, start_time)).fetchone()
        latest_overall = conn.execute("SELECT MAX(end_time) FROM game_list WHERE username = ?", (username,)).fetchone()[0]
    return count, latest, latest_overall


def engine_best_moves_ready(username, start_time=None):

    with sqlite3.connect(FILE_NAME) as conn:
        missing = conn.execute("""
            SELECT COUNT(*)
            FROM move_list m
            JOIN game_list g ON m.game_id = g.game_id
            LEFT JOIN eval_cache before_cache ON m.fen_before = before_cache.fen
            LEFT JOIN eval_cache after_cache ON m.fen_after = after_cache.fen
            WHERE g.username = ? AND m.side = g.player_color
              AND (? IS NULL OR g.end_time >= ?)
              AND (before_cache.best_move_uci IS NULL OR after_cache.best_move_uci IS NULL)
        """, (username, start_time, start_time)).fetchone()[0]
    return missing == 0


def pretty_table(df, index_name=None, percent_columns=()):

    shown = df.copy()
    if index_name:
        shown.index.name = index_name
        shown = shown.reset_index()
    numeric = shown.select_dtypes(include="number").columns
    shown[numeric] = shown[numeric].round(1)
    for column in percent_columns:
        if column in shown:
            shown[column] = shown[column].map(lambda value: f"{value:.1f}%" if pd.notna(value) else "—")
    return shown


def chart_scale(metrics):
    colors = {
        "win": "#54b980", "loss": "#e36464", "draw": "#9ca7b5",
        "found": "#54b980", "missed": "#e36464", "blunder": "#e36464",
        "mistake": "#eabf62", "inaccuracy": "#e5a85d", "good": "#54b980",
        "win mistake rate": "#54b980", "loss mistake rate": "#e36464",
        "games": "#eabf62", "times_left_hanging": "#e36464",
    }
    return alt.Scale(domain=metrics, range=[colors.get(metric, "#7fb4a1") for metric in metrics])


def grouped_bar(df, category, value_columns, title=None):

    if df.empty:
        return
    chart_df = df.reset_index(names=category) if df.index.name or not isinstance(df.index, pd.RangeIndex) else df.copy()
    available = [column for column in value_columns if column in chart_df]
    if not available:
        return
    long = chart_df.melt(id_vars=[category], value_vars=available, var_name="Metric", value_name="Value")
    chart = alt.Chart(long).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        x=alt.X(f"{category}:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
        xOffset="Metric:N",
        y=alt.Y("Value:Q", title=title, axis=alt.Axis(format=".0f")),
        color=alt.Color("Metric:N", scale=chart_scale(available), legend=alt.Legend(orient="top")),
        tooltip=[category, "Metric", alt.Tooltip("Value:Q", format=".1f")],
    ).properties(height=285).configure_view(strokeOpacity=0).configure_axis(
        gridColor="#2b3b35", domain=False, labelColor="#b8c6bd", titleColor="#b8c6bd"
    )
    st.altair_chart(chart, width="stretch")


def donut_chart(df, category, value_column, title):

    if df.empty:
        return
    chart_df = df.reset_index(names=category) if df.index.name or not isinstance(df.index, pd.RangeIndex) else df.copy()
    chart = alt.Chart(chart_df).mark_arc(innerRadius=62, cornerRadius=4).encode(
        theta=alt.Theta(f"{value_column}:Q"),
        color=alt.Color(f"{category}:N", scale=chart_scale(chart_df[category].tolist()), legend=alt.Legend(orient="bottom")),
        tooltip=[category, alt.Tooltip(f"{value_column}:Q", format=",.0f")],
    ).properties(height=285, title=title).configure_view(strokeOpacity=0)
    st.altair_chart(chart, width="stretch")


def result_line_chart(df, category):

    if df.empty:
        return
    chart_df = df.reset_index(names=category)
    long = chart_df.melt(id_vars=[category], value_vars=[col for col in ["win", "loss", "draw"] if col in chart_df],
                         var_name="Result", value_name="Rate")
    chart = alt.Chart(long).mark_line(point=True, strokeWidth=3).encode(
        x=alt.X(f"{category}:O", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Rate:Q", title="Result rate (%)", scale=alt.Scale(zero=False)),
        color=alt.Color("Result:N", scale=chart_scale(long["Result"].unique().tolist())),
        tooltip=[category, "Result", alt.Tooltip("Rate:Q", format=".1f")],
    ).properties(height=330).configure_view(strokeOpacity=0).configure_axis(
        gridColor="#2b3b35", domain=False, labelColor="#b8c6bd", titleColor="#b8c6bd"
    )
    st.altair_chart(chart, width="stretch")


def run_player_analysis(username, start_time):

    stages = 5
    progress_bar = st.progress(0, text="Preparing your analysis…")
    with st.status(f"Analyzing {username}", expanded=True) as status:
        def update(stage, current, total, label):
            fraction = (stage + (current / total if total else 1)) / stages
            progress_bar.progress(min(fraction, 1.0), text=f"{label}: {current:,}/{total:,}")

        status.write("Setting up the local database")
        setup_tables()
        progress_bar.progress(1 / stages, text="Database ready")

        progress_bar.progress(0.21, text="Checking Chess.com archives…")
        status.write("Checking Chess.com archives for games in the selected range")
        fetch_player_games(username, start_time=start_time,
                           progress=lambda current, total, label: update(1, current, total, "Checking Chess.com archives"))

        selected_games, _, latest_game = games_in_selected_range(username, start_time)
        if selected_games == 0:
            latest_text = (pd.to_datetime(latest_game, unit="s", utc=True).strftime("%b %-d, %Y")
                           if latest_game else "no stored games")
            status.update(label="No games in the selected range", state="error", expanded=True)
            progress_bar.empty()
            return False, f"No games were found for **{range_label_for_start(start_time)}**. Latest available game: {latest_text}."

        status.write("Reading PGNs into individual moves")
        extract_moves(username, start_time=start_time,
                      progress=lambda current, total, label: update(2, current, total, label))

        status.write("Stockfish is evaluating positions and recording its best move")
        asyncio.run(build_eval_cache(depth=14, username=username, start_time=start_time,
                                     progress=lambda current, total, label: update(3, current, total, label)))

        status.write("Labelling move quality and rebuilding engine-verified tactics")
        build_move_eval(username=username, start_time=start_time,
                        progress=lambda current, total, label: update(4, current, total, label))
        build_tactic_eval(username, start_time=start_time, rebuild=True,
                          progress=lambda current, total, label: update(4, current, total, label))
        progress_bar.progress(1.0, text="Analysis complete")
        status.update(label=f"{username} is ready", state="complete", expanded=False)
    return True, None


def range_label_for_start(start_time):

    if start_time is None:
        return "all time"
    now = pd.Timestamp.now(tz="UTC")
    for label, months in TIME_RANGES.items():
        if months is not None and abs(start_time - int((now - pd.DateOffset(months=months)).timestamp())) < 120:
            return label.lower()
    return "the selected period"


with st.sidebar:
    st.markdown("<div class='eyebrow'>Your database</div>", unsafe_allow_html=True)
    st.header("Player profile")
    username = st.text_input("Chess.com username", value="TheAlmightyThree")
    range_label = st.selectbox("Games to analyze", list(TIME_RANGES), index=4)
    analyze_clicked = st.button("Analyze selected games", type="primary", width="stretch")
    st.caption("First-time analysis downloads and evaluates only the selected time range. Later runs reuse saved work whenever possible.")

if not username:
    st.stop()
start_time = start_time_for_range(range_label)

setup_tables()
if analyze_clicked:
    try:
        completed, message = run_player_analysis(username.strip(), start_time)
        if not completed:
            st.warning(message)
            st.stop()
    except Exception as error:
        st.error(f"Analysis could not finish: {error}")
        st.stop()

if not username_has_data(username.strip(), start_time):
    st.info(f"Choose **Analyze selected games** to build this {range_label.lower()} profile.")
    st.stop()

username = username.strip()
engine_moves_ready = engine_best_moves_ready(username, start_time)

overview = ins.get_overview(username, start_time=start_time)
total_games = int(overview.loc["total", "games"])
st.markdown("<div class='eyebrow'>Personal chess intelligence</div>", unsafe_allow_html=True)
st.title(f"{username}'s chess profile")
st.markdown(f"<p class='hero-copy'>{range_label} · Results, decision quality, tactical opportunities, and the situations that shape your games.</p>", unsafe_allow_html=True)

tabs = st.tabs(["Overview", "Opposition", "Game shape", "Openings", "Tactics", "Hanging pieces", "Time patterns", "Tilt & phases"])

with tabs[0]:
    cols = st.columns(4)
    cols[0].metric("Games analyzed", f"{total_games:,}")
    for i, result in enumerate(["win", "loss", "draw"]):
        row = overview.loc[result] if result in overview.index else pd.Series({"games": 0, "pct": 0})
        cols[i + 1].metric(result.capitalize(), f"{int(row['games']):,}", f"{row['pct']:.1f}% of games")
    st.subheader("Result mix")
    result_chart = overview.drop(index="total", errors="ignore")[["games"]]
    donut_chart(result_chart, "Result", "games", "Results")

with tabs[1]:
    st.subheader("Results by opponent rating")
    st.markdown("<p class='section-note'>Opponents are shown at their actual rating, grouped into simple 100-Elo bands—not by rating difference.</p>", unsafe_allow_html=True)
    results_vs_opp = ins.get_results_vs_opposition(username, start_time=start_time)
    grouped_bar(results_vs_opp, "Opponent rating", ["win", "loss", "draw"], "Result rate (%)")
    st.dataframe(pretty_table(results_vs_opp, "Opponent rating", ["win", "loss", "draw"]), width="stretch", hide_index=True)

    st.subheader("Mistake rate, controlled for opposition")
    st.markdown("<p class='section-note'>Within each strength band, this compares the share of your moves labelled <em>mistake</em> in wins versus losses. That isolates the pattern from simply facing stronger opponents.</p>", unsafe_allow_html=True)
    controlled = ins.get_error_rate_by_result_controlled(username, start_time=start_time)
    grouped_bar(controlled, "Matchup", ["win mistake rate", "loss mistake rate"], "Mistake rate (%)")
    st.dataframe(pretty_table(controlled, "Matchup", ["win mistake rate", "loss mistake rate", "loss − win"]), width="stretch", hide_index=True)

with tabs[2]:
    st.subheader("Game shape")
    st.markdown("<p class='section-note'>Each game is classified from two signals across both players’ moves: <strong>volatility</strong> (average evaluation swing) and <strong>error density</strong> (blunders + mistakes). Your own game history is split into low / middle / high thirds for each signal. Smooth = low volatility; Sharp = volatile but clean; Tactical = error-heavy; Wild = both volatile and error-heavy.</p>", unsafe_allow_html=True)
    shape_results = ins.get_results_by_game_shape(username, start_time=start_time)
    grouped_bar(shape_results, "Shape", ["win", "loss", "draw"], "Result rate (%)")
    st.dataframe(pretty_table(shape_results, "Shape", ["win", "loss", "draw"]), width="stretch", hide_index=True)

with tabs[3]:
    left, right = st.columns(2)
    with left:
        st.subheader("Highest win rate")
        top = ins.get_best_openings_performance(username, start_time=start_time)
        st.dataframe(pretty_table(top, "Opening", ["win", "loss", "draw", "blunder", "mistake", "inaccuracy", "good"]), width="stretch", hide_index=True)
    with right:
        st.subheader("Lowest win rate")
        worst = ins.get_worst_openings_performance(username, start_time=start_time)
        st.dataframe(pretty_table(worst, "Opening", ["win", "loss", "draw"]), width="stretch", hide_index=True)

with tabs[4]:
    st.markdown("<p class='section-note'>Forks, pins, and skewers are counted only when Stockfish’s top move at depth 14 creates the pattern. A tactic is found only when you played that exact engine move. This is intentionally strict: it avoids calling a visually available but non-best pattern a missed tactic.</p>", unsafe_allow_html=True)
    if not engine_moves_ready:
        st.warning("This profile predates engine-best-move caching. Choose **Analyze / refresh games** to build the stricter tactical metrics.")
    else:
        for tactic, label in [("fork", "Forks"), ("pin", "Pins"), ("skewer", "Skewers")]:
            st.subheader(label)
            df = ins.get_tactic_by_piece(username, tactic, start_time=start_time)
            if df.empty:
                st.info(f"No {tactic} opportunities detected yet.")
            else:
                grouped_bar(df, "Piece", ["found", "missed"], "Opportunities")
                st.dataframe(pretty_table(df, "Piece", ["found_pct"]), width="stretch", hide_index=True)
        st.subheader("Forced mates")
        mate_df = ins.get_mate_found_vs_missed(username, start_time=start_time)
        if mate_df.empty:
            st.info("No forced-mate opportunities detected yet.")
        else:
            grouped_bar(mate_df, "Mate", ["found", "missed"], "Opportunities")
            st.dataframe(pretty_table(mate_df, "Mate"), width="stretch", hide_index=True)

with tabs[5]:
    st.subheader("Pieces newly left hanging")
    st.markdown("<p class='section-note'>A piece is counted only when your move is a Stockfish-labelled blunder or mistake, leaves it newly attacked and undefended, <em>and</em> Stockfish’s best reply immediately captures that exact piece. This removes ordinary exchanges and recaptures.</p>", unsafe_allow_html=True)
    if not engine_moves_ready:
        st.warning("Choose **Analyze / refresh games** to replace legacy hanging-piece counts with engine-verified ones.")
    else:
        hanging = ins.get_hanging_pieces_by_type(username, start_time=start_time)
        if hanging.empty:
            st.info("No engine-confirmed hanging pieces were detected.")
        else:
            grouped_bar(hanging.to_frame(), "Piece", ["times_left_hanging"], "Times")
            st.dataframe(pretty_table(hanging.to_frame(), "Piece"), width="stretch", hide_index=True)

with tabs[6]:
    st.subheader("When you play")
    by_hour, by_day = ins.get_time_of_day_performance(username, start_time=start_time)
    st.markdown("#### Hour of day")
    st.caption("Local time (Asia/Kolkata); hours with fewer than 20 games are omitted.")
    result_line_chart(by_hour, "Hour")
    st.dataframe(pretty_table(by_hour, "Hour", ["win", "loss", "draw", "mistake_rate"]), width="stretch", hide_index=True)
    st.markdown("#### Day of week")
    grouped_bar(by_day, "Day", ["win", "loss", "draw"], "Result rate (%)")
    st.dataframe(pretty_table(by_day, "Day", ["win", "loss", "draw", "mistake_rate"]), width="stretch", hide_index=True)

with tabs[7]:
    st.subheader("Loss streak effect")
    st.markdown("<p class='section-note'>A session is consecutive games with no gap longer than 60 minutes. This view shows performance entering the next game after 0, 1, 2, or 3+ consecutive losses.</p>", unsafe_allow_html=True)
    _, perf_by_streak = ins.get_tilt_analysis(username, start_time=start_time)
    grouped_bar(perf_by_streak, "Entering loss streak", ["win", "loss", "draw"], "Result rate (%)")
    st.dataframe(pretty_table(perf_by_streak, "Entering loss streak", ["win", "loss", "draw"]), width="stretch", hide_index=True)

    st.subheader("Decision quality by game phase")
    st.caption("Endgames are material-based: no queens or low combined non-pawn material—not a crude move-number cutoff.")
    phase = ins.get_error_rate_by_phase(username, start_time=start_time)
    grouped_bar(phase, "Phase", ["blunder", "mistake", "inaccuracy"], "Error rate (%)")
    st.dataframe(pretty_table(phase, "Phase", ["blunder", "mistake", "inaccuracy", "good"]), width="stretch", hide_index=True)
