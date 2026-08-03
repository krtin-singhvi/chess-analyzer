import sqlite3
import requests
import time
import io
import chess
import chess.pgn, chess.engine
import asyncio
from move_analysis import get_win_percent, classify_move

FILE_NAME = "chess-analyzer.db"
headers = {"User-Agent": "chess-analyzer-project (contact: flitz.gamma@gmail.com)"}

def setup_tables():
    conn = sqlite3.connect(FILE_NAME)
    cursor = conn.cursor()

    cursor.execute("""
                    CREATE TABLE IF NOT EXISTS game_list(
                    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT,
                    url TEXT UNIQUE,
                    pgn TEXT,
                    time_control TEXT,
                    end_time INTEGER,
                    rated BOOLEAN,
                    time_class TEXT,
                    player_color TEXT,
                    player_rating INTEGER,
                    opponent_rating INTEGER,
                    result TEXT,
                    opening_url TEXT)""")

    cursor.execute("""
                    CREATE TABLE IF NOT EXISTS move_list(
                    move_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER,
                    move_number INTEGER,
                    side TEXT,
                    move_san TEXT,
                    move_uci TEXT,
                    fen_before TEXT,
                    fen_after TEXT,
                    clock_seconds REAL,
                    FOREIGN KEY (game_id) REFERENCES game_list(game_id),
                    UNIQUE (game_id, move_number))
                    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_move_game_id ON move_list(game_id)")

    cursor.execute("""
                    CREATE TABLE IF NOT EXISTS eval_cache(
                    fen TEXT PRIMARY KEY,
                    eval_centipawn INTEGER,
                    mate_in INTEGER,
                    depth INTEGER,
                    best_move_uci TEXT)""")

                                                                               
    eval_columns = {row[1] for row in cursor.execute("PRAGMA table_info(eval_cache)")}
    if "best_move_uci" not in eval_columns:
        cursor.execute("ALTER TABLE eval_cache ADD COLUMN best_move_uci TEXT")

    cursor.execute("""
                    CREATE TABLE IF NOT EXISTS move_eval(
                    move_id INTEGER PRIMARY KEY,
                    win_percent_loss REAL,
                    label TEXT,
                    FOREIGN KEY (move_id) REFERENCES move_list(move_id))""")

    cursor.execute("""
                    CREATE TABLE IF NOT EXISTS tactic_eval(
                    move_id INTEGER PRIMARY KEY,
                    fork_available BOOLEAN,
                    fork_found BOOLEAN,
                    fork_piece TEXT,
                    pin_available BOOLEAN,
                    pin_found BOOLEAN,
                    pin_piece TEXT,
                    skewer_available BOOLEAN,
                    skewer_found BOOLEAN,
                    skewer_piece TEXT,
                    mate_available INTEGER,
                    mate_found BOOLEAN,
                    hanging_pieces TEXT,
                    FOREIGN KEY (move_id) REFERENCES move_list(move_id))""")

    conn.commit()
    conn.close()

def fetch_player_games(username: str, start_time=None, progress=None):

    url = f"https://api.chess.com/pub/player/{username}/games/archives"
    response = requests.get(url=url, headers=headers, timeout=30)
    response.raise_for_status()
    archive_urls = response.json().get("archives")
    if not archive_urls:
        raise ValueError(f"No Chess.com game archives found for '{username}'. Check the username and public profile.")
    conn = sqlite3.connect(FILE_NAME)
    cursor = conn.cursor()

    for archive_index, archive_url in enumerate(archive_urls, start=1):
        res = requests.get(url=archive_url, headers=headers, timeout=30)
        res.raise_for_status()
        games = res.json()["games"]

        for game in games:
            if(game["rules"] != "chess"):
                continue
            if start_time is not None and game["end_time"] < start_time:
                continue
            else:
                player_color = "white" if game["white"]["username"].lower() == username.lower() else "black"
                opp_color = "white" if player_color == "black" else "black"
                
                
                cursor.execute("""
                                INSERT OR IGNORE INTO game_list
                                (username, url, pgn, time_control, end_time, rated, time_class,
                                player_color, player_rating, opponent_rating, result, opening_url)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """, (
                                    username,
                                    game["url"],
                                    game["pgn"],
                                    game["time_control"],
                                    game["end_time"],
                                    game["rated"],
                                    game["time_class"],
                                    player_color,
                                    game[player_color]["rating"],
                                    game[opp_color]["rating"],
                                    game[player_color]["result"],
                                    game.get("eco"),
                                ))
        conn.commit()
        if progress:
            progress(archive_index, len(archive_urls), "Downloading game archives")
        time.sleep(0.2)
    conn.close()

def clock_to_seconds(time: str):
    if time is None:
        return None
    hrs, mins, secs = time.split(":")
    return int(hrs)*3600 + int(mins)*60 + float(secs)

def extract_moves(username: str, start_time=None, progress=None):
    conn = sqlite3.connect(FILE_NAME)
    cursor = conn.cursor()

    cursor.execute("SELECT DISTINCT game_id FROM move_list")
    already_done = {row[0] for row in cursor.fetchall()}

    cursor.execute("""SELECT game_id, pgn FROM game_list
                      WHERE username = ? AND (? IS NULL OR end_time >= ?)""",
                   (username, start_time, start_time))
    all_games = cursor.fetchall()

    total = len(all_games)
    for game_index, (game_id, game_pgn) in enumerate(all_games, start=1):
        if game_id in already_done:
            continue
        else:
            pgn = io.StringIO(game_pgn)
            game = chess.pgn.read_game(pgn)
            board = game.board()

            node = game
            move_number = 0
            move_rows = []

            while node.variations:
                next_node = node.variations[0]
                move = next_node.move

                move_san = board.san(move)
                move_uci = move.uci()
                fen_before = board.fen()
                board.push(move)
                fen_after = board.fen()

                clock_str = None

                if "%clk" in next_node.comment:
                    clock_str = next_node.comment.split("%clk")[1].split("]")[0].strip()

                move_rows.append((
                    game_id,
                    move_number,
                    "white" if move_number % 2 == 0 else "black",
                    move_san,
                    move_uci,
                    fen_before,
                    fen_after,
                    clock_to_seconds(clock_str),
                ))

                node = next_node
                move_number += 1
            cursor.executemany("""
                        INSERT INTO move_list
                        (game_id, move_number, side, move_san, move_uci, fen_before, fen_after, clock_seconds)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """, move_rows)
            conn.commit()
        if progress and (game_index % 25 == 0 or game_index == total):
            progress(game_index, total, "Extracting moves from PGNs")
    conn.close()

def terminal_eval(board):


    if board.is_checkmate():
                                     
        return (None, -1 if board.turn == chess.WHITE else 1)
    if board.is_stalemate() or board.is_insufficient_material() or\
       board.can_claim_draw() or board.is_seventyfive_moves() or board.is_fivefold_repetition():
        return (0, None)
    return None

async def build_eval_cache(depth=14, username=None, start_time=None, progress=None):

    conn = sqlite3.connect(FILE_NAME)
    cursor = conn.cursor()
                                                                         
                                                                          
                                                                 
    if username:
        cursor.execute("""
            WITH positions AS (
                SELECT m.fen_before AS fen
                FROM move_list m JOIN game_list g ON m.game_id = g.game_id
                WHERE g.username = ? AND (? IS NULL OR g.end_time >= ?)
                UNION
                SELECT m.fen_after AS fen
                FROM move_list m JOIN game_list g ON m.game_id = g.game_id
                WHERE g.username = ? AND (? IS NULL OR g.end_time >= ?)
            )
            SELECT p.fen FROM positions p
            LEFT JOIN eval_cache c ON p.fen = c.fen
            WHERE c.fen IS NULL OR c.best_move_uci IS NULL
        """, (username, start_time, start_time, username, start_time, start_time))
    else:
        cursor.execute("""
            WITH positions AS (
                SELECT fen_before AS fen FROM move_list
                UNION SELECT fen_after AS fen FROM move_list
            )
            SELECT p.fen FROM positions p
            LEFT JOIN eval_cache c ON p.fen = c.fen
            WHERE c.fen IS NULL OR c.best_move_uci IS NULL
        """)
    fen_list = [row[0] for row in cursor.fetchall()]
    total = len(fen_list)

    transport, engine = await chess.engine.popen_uci("/usr/games/stockfish")

    for i, fen in enumerate(fen_list):

        board = chess.Board(fen=fen)

                                                                            
                                                                               
        terminal = terminal_eval(board)
        if terminal is not None:
            eval_cp, mate_in = terminal
            best_move_uci = ""                                                
        else:
            info = await engine.analyse(board, chess.engine.Limit(depth=depth))
            score = info["score"].white()
            principal_variation = info.get("pv", [])
            best_move_uci = principal_variation[0].uci() if principal_variation else ""
            eval_cp = None
            mate_in = None
            if score.is_mate():
                mate_in = score.mate()
            else:
                eval_cp = score.score()

        cursor.execute("""
            INSERT INTO eval_cache (fen, eval_centipawn, mate_in, depth, best_move_uci)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(fen) DO UPDATE SET
                eval_centipawn=excluded.eval_centipawn,
                mate_in=excluded.mate_in,
                depth=excluded.depth,
                best_move_uci=excluded.best_move_uci
        """, (fen, eval_cp, mate_in, depth, best_move_uci))

        if i % 1000 == 0:

            conn.commit()
        if progress and (i % 100 == 0 or i + 1 == total):
            progress(i + 1, total, "Stockfish is evaluating positions")

    conn.commit()                                                      
    await engine.quit()
    conn.close()

def build_move_eval(username=None, start_time=None, progress=None):
    conn = sqlite3.connect(FILE_NAME)
    cursor = conn.cursor()

    cursor.execute("SELECT move_id FROM move_eval")
    already_done = {row[0] for row in cursor.fetchall()}

    if username:
        cursor.execute("""SELECT m.move_id, m.side, m.fen_before, m.fen_after
                          FROM move_list m JOIN game_list g ON m.game_id = g.game_id
                          WHERE g.username = ? AND (? IS NULL OR g.end_time >= ?)""",
                       (username, start_time, start_time))
    else:
        cursor.execute("SELECT m.move_id, m.side, m.fen_before, m.fen_after FROM move_list m")
    all_moves = cursor.fetchall()

    rows_to_label = [row for row in all_moves if row[0] not in already_done]
    total = len(rows_to_label)
    rows_to_insert = []

    for i, row in enumerate(rows_to_label):
        move_id, side, fen_before, fen_after = row

        cursor.execute("SELECT eval_centipawn, mate_in FROM eval_cache WHERE fen = ?", (fen_before,))
        before_row = cursor.fetchone()
        cursor.execute("SELECT eval_centipawn, mate_in FROM eval_cache WHERE fen = ?", (fen_after,))
        after_row = cursor.fetchone()

        if before_row is None or after_row is None:
            continue

        eval_before, mate_in_before = before_row
        eval_after, mate_in_after = after_row

        if side == "black":
            if eval_before is not None: eval_before = -eval_before
            if eval_after is not None: eval_after = -eval_after
            if mate_in_before is not None: mate_in_before = -mate_in_before
            if mate_in_after is not None: mate_in_after = -mate_in_after

        win_percent_before = get_win_percent(eval_before, mate_in_before)
        win_percent_after = get_win_percent(eval_after, mate_in_after)

        label = classify_move(win_percent_before, win_percent_after)
        win_percent_loss = win_percent_before - win_percent_after

        rows_to_insert.append((move_id, win_percent_loss, label))

        if len(rows_to_insert) >= 5000:
            cursor.executemany("""INSERT OR IGNORE INTO move_eval (move_id, win_percent_loss, label)
                                   VALUES (?, ?, ?)""", rows_to_insert)
            conn.commit()
            rows_to_insert = []

        if progress and (i % 500 == 0 or i + 1 == total):
            progress(i + 1, total, "Labelling move quality")

                                                                      
    if rows_to_insert:
        cursor.executemany("""INSERT OR IGNORE INTO move_eval (move_id, win_percent_loss, label)
                               VALUES (?, ?, ?)""", rows_to_insert)
    conn.commit()
    conn.close()

if __name__ == "__main__":

    setup_tables()
    test_username = "TheAlmightyThree"  
    build_move_eval()
