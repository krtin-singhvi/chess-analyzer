import sqlite3
import pandas as pd
from db import FILE_NAME

RESULT_MAP = {
    "win": "win", "checkmated": "loss", "resigned": "loss", "timeout": "loss",
    "abandoned": "loss", "agreed": "draw", "stalemate": "draw", "repetition": "draw",
    "insufficient": "draw", "50move": "draw", "timevsinsufficient": "draw",
}

def compute_accuracy(win_percent_losses):


    clipped = win_percent_losses.clip(lower=0, upper=100)
    return round(100 - clipped.mean(), 2)

def get_accuracy_by_result(username):



    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT g.result, e.win_percent_loss
        FROM move_eval e
        JOIN move_list m ON e.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE m.side = g.player_color AND g.username = ?
    """
    df = pd.read_sql(query, conn, params=(username,))
    conn.close()

    df["result"] = df["result"].map(RESULT_MAP).fillna("other")

    result = df.groupby("result")["win_percent_loss"].agg(
        avg_accuracy=compute_accuracy,
        total_moves="count"
    ).reset_index()



def get_error_rate_by_result(username):


    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT g.result, e.label
        FROM move_eval e
        JOIN move_list m ON e.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE m.side = g.player_color AND g.username = ?
    """
    df = pd.read_sql(query, conn, params=(username,))
    conn.close()
    df["result_simple"] = df["result"].map(RESULT_MAP).fillna("other")

    summary = df.groupby("result_simple")["label"].value_counts(normalize=True).unstack(fill_value=0) * 100



                                                                       
                                                                         
                                                                    
                                                                       
TIMEZONE = "Asia/Kolkata"


def opening_name_from_url(opening_url):

    if not opening_url:
        return "Unknown opening"
    slug = opening_url.rstrip("/").rsplit("/", 1)[-1]
    return slug.replace("-", " ").replace("_", " ").title()


def bucket_rating_diff(diff):

    if diff <= -100:
        return "underdog"
    elif diff >= 100:
        return "favorite"
    else:
        return "even"


def bucket_opponent_rating_100elo(rating):

    import math
    lower = int(math.floor(rating / 100.0)) * 100
    return f"{lower}–{lower + 99}"


                                                                       
                                              
                                                                       
def get_error_rate_by_result_controlled(username, start_time=None):






    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT g.result, g.player_rating, g.opponent_rating, e.label
        FROM move_eval e
        JOIN move_list m ON e.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE m.side = g.player_color AND g.username = ?
          AND (? IS NULL OR g.end_time >= ?)
    """
    df = pd.read_sql(query, conn, params=(username, start_time, start_time))
    conn.close()

    df["result_simple"] = df["result"].map(RESULT_MAP).fillna("other")
    df["rating_diff"] = df["player_rating"] - df["opponent_rating"]
    df["opponent_bucket"] = df["rating_diff"].apply(bucket_rating_diff)

    df = df[df["result_simple"].isin(["win", "loss", "draw"])].copy()
    df["is_mistake"] = df["label"].eq("mistake")
    rates = df.pivot_table(index="opponent_bucket", columns="result_simple",
                           values="is_mistake", aggfunc="mean") * 100
    games = df.groupby("opponent_bucket").size().rename("moves")
    summary = pd.DataFrame(index=["underdog", "even", "favorite"])
    summary["moves"] = games
    summary["win mistake rate"] = rates.get("win")
    summary["loss mistake rate"] = rates.get("loss")
    summary["loss − win"] = summary["loss mistake rate"] - summary["win mistake rate"]
    return summary.dropna(how="all").round(2)


                                                                       
                                                                 
                                                                       
def get_results_vs_opposition(username, start_time=None):


    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT DISTINCT g.game_id, g.player_rating, g.opponent_rating, g.result
        FROM game_list g
        WHERE g.username = ? AND (? IS NULL OR g.end_time >= ?)
    """
    df = pd.read_sql(query, conn, params=(username, start_time, start_time))
    conn.close()

    df["result_simple"] = df["result"].map(RESULT_MAP).fillna("other")
    df = df[df["opponent_rating"] >= 100].copy()
    df["opponent_bucket"] = df["opponent_rating"].apply(bucket_opponent_rating_100elo)
    df["bucket_start"] = (df["opponent_rating"] // 100 * 100).astype(int)

    summary = (
        df.groupby("opponent_bucket")["result_simple"]
        .value_counts(normalize=True)
        .unstack(fill_value=0) * 100
    )
    counts = df.groupby("opponent_bucket").size().rename("games")
    summary = summary.join(counts)
    order = df.groupby("opponent_bucket")["bucket_start"].first().sort_values().index
    return summary.reindex(order).round(2)


                                                                       
                                                        
                                                                       
def get_best_openings_performance(username, top_n=5, min_games=20, start_time=None):


    conn = sqlite3.connect(FILE_NAME)
    games_query = """
        SELECT game_id, opening_url, result
        FROM game_list
        WHERE username = ? AND opening_url IS NOT NULL
          AND (? IS NULL OR end_time >= ?)
    """
    games_df = pd.read_sql(games_query, conn, params=(username, start_time, start_time))

    moves_query = """
        SELECT g.game_id, e.label
        FROM move_eval e
        JOIN move_list m ON e.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE m.side = g.player_color AND g.username = ?
          AND (? IS NULL OR g.end_time >= ?)
    """
    moves_df = pd.read_sql(moves_query, conn, params=(username, start_time, start_time))
    conn.close()

    if games_df.empty:
        return pd.DataFrame(columns=["win", "loss", "draw", "games", "blunder", "mistake", "inaccuracy", "good"])

    games_df["result_simple"] = games_df["result"].map(RESULT_MAP).fillna("other")
    games_df["opening"] = games_df["opening_url"].map(opening_name_from_url)

    win_rate = (
        games_df.groupby("opening")["result_simple"]
        .value_counts(normalize=True)
        .unstack(fill_value=0) * 100
    )
    win_rate["games"] = games_df.groupby("opening").size()

    eligible_openings = win_rate[win_rate["games"] >= min_games]
    if eligible_openings.empty:
        return pd.DataFrame(columns=["win", "loss", "draw", "games", "blunder", "mistake", "inaccuracy", "good"])
    top_openings = eligible_openings.sort_values("win", ascending=False).head(top_n).index
    games_df = games_df[games_df["opening"].isin(top_openings)]
    win_rate = win_rate.loc[top_openings]

    merged = moves_df.merge(games_df[["game_id", "opening"]], on="game_id")
    mistake_rate = (
        merged.groupby("opening")["label"]
        .value_counts(normalize=True)
        .unstack(fill_value=0) * 100
    )

    result = win_rate.join(mistake_rate, lsuffix="_result", rsuffix="_label")
    return result.round(2)


                                                                       
                                          
                                                                       
def get_time_of_day_performance(username, timezone=TIMEZONE, start_time=None):


    conn = sqlite3.connect(FILE_NAME)
    games_query = """
        SELECT game_id, end_time, result
        FROM game_list
        WHERE username = ? AND (? IS NULL OR end_time >= ?)
    """
    games_df = pd.read_sql(games_query, conn, params=(username, start_time, start_time))

    moves_query = """
        SELECT g.game_id, e.label
        FROM move_eval e
        JOIN move_list m ON e.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE m.side = g.player_color AND g.username = ?
          AND (? IS NULL OR g.end_time >= ?)
    """
    moves_df = pd.read_sql(moves_query, conn, params=(username, start_time, start_time))
    conn.close()

    local_time = pd.to_datetime(games_df["end_time"], unit="s", utc=True).dt.tz_convert(timezone)
    games_df["hour"] = local_time.dt.hour
    games_df["day_of_week"] = local_time.dt.day_name()
    games_df["result_simple"] = games_df["result"].map(RESULT_MAP).fillna("other")

    by_hour = (
        games_df.groupby("hour")["result_simple"]
        .value_counts(normalize=True)
        .unstack(fill_value=0) * 100
    )
    by_hour["games"] = games_df.groupby("hour").size()

    by_day = (
        games_df.groupby("day_of_week")["result_simple"]
        .value_counts(normalize=True)
        .unstack(fill_value=0) * 100
    )
    by_day["games"] = games_df.groupby("day_of_week").size()

    moves_df["is_error"] = moves_df["label"].isin(["blunder", "mistake"])
    merged = moves_df.merge(games_df[["game_id", "hour", "day_of_week"]], on="game_id")
    mistake_rate_by_hour = merged.groupby("hour")["is_error"].mean() * 100
    mistake_rate_by_day = merged.groupby("day_of_week")["is_error"].mean() * 100

    by_hour["mistake_rate"] = mistake_rate_by_hour
    by_day["mistake_rate"] = mistake_rate_by_day
                                                       
    by_hour = by_hour[by_hour["games"] >= 20]
    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    by_day = by_day.reindex([day for day in day_order if day in by_day.index])
    return by_hour.round(2), by_day.round(2)


                                                                       
                                                                               
                                                                       
NON_PAWN_VALUES = {"q": 9, "r": 5, "b": 3, "n": 3}
ENDGAME_MATERIAL_THRESHOLD = 20                                          

def get_game_phase(fen, move_number):



    board_field = fen.split(" ")[0]
    material = 0
    queens = 0
    for ch in board_field:
        lc = ch.lower()
        if lc in NON_PAWN_VALUES:
            material += NON_PAWN_VALUES[lc]
            if lc == "q":
                queens += 1

                                                                       
                                                            
    if queens == 0 or material <= ENDGAME_MATERIAL_THRESHOLD:
        return "endgame"
    if move_number < 15:
        return "opening"
    return "middlegame"


def get_accuracy_by_phase(username):


    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT m.fen_before, m.move_number, e.win_percent_loss
        FROM move_eval e
        JOIN move_list m ON e.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE m.side = g.player_color AND g.username = ?
    """
    df = pd.read_sql(query, conn, params=(username,))
    conn.close()

    df["phase"] = df.apply(lambda row: get_game_phase(row["fen_before"], row["move_number"]), axis=1)

    result = df.groupby("phase")["win_percent_loss"].agg(
        avg_accuracy=compute_accuracy,
        total_moves="count"
    )

    return result


def get_error_rate_by_phase(username, start_time=None):


    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT m.fen_before, m.move_number, e.label
        FROM move_eval e
        JOIN move_list m ON e.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE m.side = g.player_color AND g.username = ?
          AND (? IS NULL OR g.end_time >= ?)
    """
    df = pd.read_sql(query, conn, params=(username, start_time, start_time))
    conn.close()

    if df.empty:
        return pd.DataFrame(columns=["blunder", "mistake", "inaccuracy", "good", "total_moves"])

    df["phase"] = df.apply(lambda row: get_game_phase(row["fen_before"], row["move_number"]), axis=1)

    summary = df.groupby("phase")["label"].value_counts(normalize=True).unstack(fill_value=0) * 100
    summary["total_moves"] = df.groupby("phase").size()

    return summary


                                                                       
                                         
                                                                       
def assign_sessions(df, gap_minutes=60):



    df = df.sort_values("end_time").reset_index(drop=True)
    time_diff = df["end_time"].diff()
    new_session = time_diff.isna() | (time_diff > gap_minutes * 60)
    df["session_id"] = new_session.cumsum()
    df["session_game_index"] = df.groupby("session_id").cumcount() + 1
    return df


def compute_entering_loss_streaks(df):



    streaks = []
    current_streak = 0
    last_session = None
    for _, row in df.iterrows():
        if row["session_id"] != last_session:
            current_streak = 0
            last_session = row["session_id"]
        streaks.append(current_streak)
        current_streak = current_streak + 1 if row["result_simple"] == "loss" else 0
    df["entering_loss_streak"] = streaks
    return df


def get_tilt_analysis(username, gap_minutes=60, start_time=None):



    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT game_id, end_time, result
        FROM game_list
        WHERE username = ? AND (? IS NULL OR end_time >= ?)
        ORDER BY end_time
    """
    df = pd.read_sql(query, conn, params=(username, start_time, start_time))
    conn.close()

    df["result_simple"] = df["result"].map(RESULT_MAP).fillna("other")
    df = assign_sessions(df, gap_minutes)
    df = compute_entering_loss_streaks(df)

                                                                           
    df["streak_bucket"] = df["entering_loss_streak"].clip(upper=3).astype(str)
    df.loc[df["entering_loss_streak"] >= 3, "streak_bucket"] = "3+"

    perf_by_session_index = (
        df.groupby("session_game_index")["result_simple"]
        .value_counts(normalize=True)
        .unstack(fill_value=0) * 100
    )
    perf_by_session_index["games"] = df.groupby("session_game_index").size()

    perf_by_streak = (
        df.groupby("streak_bucket")["result_simple"]
        .value_counts(normalize=True)
        .unstack(fill_value=0) * 100
    )
    perf_by_streak["games"] = df.groupby("streak_bucket").size()





    return perf_by_session_index, perf_by_streak


                                                                       
                                                     
                                                                       
def get_overview(username, start_time=None):

    conn = sqlite3.connect(FILE_NAME)
    query = "SELECT result FROM game_list WHERE username = ? AND (? IS NULL OR end_time >= ?)"
    df = pd.read_sql(query, conn, params=(username, start_time, start_time))
    conn.close()

    df["result_simple"] = df["result"].map(RESULT_MAP).fillna("other")
    counts = df["result_simple"].value_counts()
    pct = (counts / len(df) * 100).round(2)
    summary = pd.DataFrame({"games": counts, "pct": pct})
    summary.loc["total"] = [len(df), 100.0]

    return summary


                                                                       
                                                         
 
                                                                      
                                                             
                                                                         
                                                                        
                                                                           
                                   
                                                                     
                                                                     
                                         
                                        
                                        
                                           
                                           
                                           
                                       
                                           
                                                                       
def _shape_label(vol_tier, blunder_tier):
    mapping = {
        ("low", "low"): "Smooth", ("low", "med"): "Smooth",
        ("med", "low"): "Sharp", ("high", "low"): "Sharp",
        ("med", "med"): "Balanced",
        ("med", "high"): "Tactical", ("high", "med"): "Tactical",
        ("high", "high"): "Wild",
    }
    return mapping.get((vol_tier, blunder_tier), "Balanced")


def _tier_series(series, tier_names=("low", "med", "high")):



    try:
        codes, bins = pd.qcut(series, len(tier_names), labels=False, retbins=True, duplicates="drop")
    except ValueError:
                                                                        
        return pd.Series(tier_names[0], index=series.index)

    n_bins = int(codes.max()) + 1 if codes.notna().any() else 1
    if n_bins >= len(tier_names):
        label_map = {i: tier_names[i] for i in range(len(tier_names))}
    elif n_bins == 2:
        label_map = {0: tier_names[0], 1: tier_names[-1]}
    else:
        label_map = {0: tier_names[0]}
    return codes.map(label_map).fillna(tier_names[0])


def get_game_shapes(username, start_time=None):


    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT g.game_id, g.result, e.win_percent_loss, e.label
        FROM move_eval e
        JOIN move_list m ON e.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE g.username = ? AND (? IS NULL OR g.end_time >= ?)
    """
    df = pd.read_sql(query, conn, params=(username, start_time, start_time))
    conn.close()

    df["result_simple"] = df["result"].map(RESULT_MAP).fillna("other")
    df["is_error"] = df["label"].isin(["blunder", "mistake"])
    df["abs_loss"] = df["win_percent_loss"].abs()

    per_game = df.groupby("game_id").agg(
        volatility=("abs_loss", "mean"),
        blunder_density=("is_error", "mean"),
        result_simple=("result_simple", "first"),
    ).reset_index()

    vol_tiers = _tier_series(per_game["volatility"])
    blunder_tiers = _tier_series(per_game["blunder_density"])
    per_game["shape"] = [_shape_label(v, b) for v, b in zip(vol_tiers, blunder_tiers)]
    return per_game


def get_results_by_game_shape(username, start_time=None):

    per_game = get_game_shapes(username, start_time=start_time)
    summary = (
        per_game.groupby("shape")["result_simple"]
        .value_counts(normalize=True)
        .unstack(fill_value=0) * 100
    )
    summary["games"] = per_game.groupby("shape").size()

    return summary


                                                                       
                                                         
                                                                       
def get_worst_openings_performance(username, bottom_n=5, min_games=20, start_time=None):


    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT opening_url, result
        FROM game_list
        WHERE username = ? AND opening_url IS NOT NULL
          AND (? IS NULL OR end_time >= ?)
    """
    df = pd.read_sql(query, conn, params=(username, start_time, start_time))
    conn.close()

    empty_result = pd.DataFrame(columns=["win", "loss", "draw", "games"])
    if df.empty:
        return empty_result

    df["result_simple"] = df["result"].map(RESULT_MAP).fillna("other")
    df["opening"] = df["opening_url"].map(opening_name_from_url)
    counts = df["opening"].value_counts()
    eligible = counts[counts >= min_games].index
    df = df[df["opening"].isin(eligible)]
    if df.empty:
        return empty_result

    win_rate = (
        df.groupby("opening")["result_simple"]
        .value_counts(normalize=True)
        .unstack(fill_value=0) * 100
    )
    win_rate["games"] = df.groupby("opening").size()
    worst = win_rate.sort_values("win", ascending=True).head(bottom_n)
    return worst.round(2)


                                                                       
                                                 
                                                                       
def get_moves_per_piece(username):


    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT m.move_san
        FROM move_list m
        JOIN game_list g ON m.game_id = g.game_id
        WHERE g.username = ? AND m.side = g.player_color
    """
    df = pd.read_sql(query, conn, params=(username,))
    conn.close()

    def piece_from_san(san):
        san = san.lstrip("+#")
        if san.startswith("O-O"):
            return "king"
        first = san[0]
        return {"K": "king", "Q": "queen", "R": "rook", "B": "bishop", "N": "knight"}.get(first, "pawn")

    df["piece"] = df["move_san"].apply(piece_from_san)
    counts = df["piece"].value_counts()
    pct = (counts / len(df) * 100).round(2)
    summary = pd.DataFrame({"moves": counts, "pct": pct})

    return summary


                                                                       
                                                                              
                                                                       
def get_tactic_by_piece(username, tactic, start_time=None):

    conn = sqlite3.connect(FILE_NAME)
    query = f"""
        SELECT t.{tactic}_piece AS piece, t.{tactic}_found AS found
        FROM tactic_eval t
        JOIN move_list m ON t.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE g.username = ? AND t.{tactic}_available = 1
          AND (? IS NULL OR g.end_time >= ?)
    """
    df = pd.read_sql(query, conn, params=(username, start_time, start_time))
    conn.close()

    if df.empty:

        return df

    df["found_label"] = df["found"].map({1: "found", 0: "missed"})
    summary = df.groupby("piece")["found_label"].value_counts().unstack(fill_value=0)
    summary["total"] = summary.sum(axis=1)
    if "found" in summary.columns:
        summary["found_pct"] = (summary["found"] / summary["total"] * 100).round(2)

    return summary


def get_mate_found_vs_missed(username, start_time=None):

    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT t.mate_available AS mate_number, t.mate_found AS found
        FROM tactic_eval t
        JOIN move_list m ON t.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE g.username = ? AND t.mate_available IS NOT NULL
          AND (? IS NULL OR g.end_time >= ?)
    """
    df = pd.read_sql(query, conn, params=(username, start_time, start_time))
    conn.close()

    if df.empty:

        return df

    mate_number = df["mate_number"].astype(int)
    df["mate_label"] = mate_number.map(lambda n: f"M{n}" if n <= 4 else "M5+")
    df["found_label"] = df["found"].map({1: "found", 0: "missed"})
    summary = df.groupby("mate_label")["found_label"].value_counts().unstack(fill_value=0)
    summary["total"] = summary.sum(axis=1)
    return summary.reindex([label for label in ["M1", "M2", "M3", "M4", "M5+"] if label in summary.index])


def get_hanging_pieces_by_type(username, start_time=None):


    conn = sqlite3.connect(FILE_NAME)
    query = """
        SELECT t.hanging_pieces
        FROM tactic_eval t
        JOIN move_list m ON t.move_id = m.move_id
        JOIN game_list g ON m.game_id = g.game_id
        WHERE g.username = ? AND t.hanging_pieces IS NOT NULL
          AND (? IS NULL OR g.end_time >= ?)
    """
    df = pd.read_sql(query, conn, params=(username, start_time, start_time))
    conn.close()

    if df.empty:

        return df

    all_pieces = df["hanging_pieces"].str.split(",").explode()
    summary = all_pieces.value_counts().rename("times_left_hanging")

    return summary

