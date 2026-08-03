# ♟️ Chess.com Player Analyzer ♟️

A personal chess analytics tool that, pulls your full game history, evaluating every position with Stockfish,
and provides insights such as- which pieces you leave hanging, whether you find or miss forks and forced mates, how your results shift
with opponent strength, what kind of games you tend to play (calm vs. chaotic), and when you play your best (and
worst) chess.

Built for my own chess.com history (2000+ Elo, blitz/rapid), but works for any chess.com username.

## Features

**Data pipeline** (`db.py`, `move_analysis.py`)
- Pulls a user's complete chess.com game history via the public PubAPI.
- Parses every game's PGN into individual moves.
- Evaluates every unique position with Stockfish (depth 14), cached so repeated positions across games are only
  evaluated once.
- Classifies every move as blunder / mistake / inaccuracy / good, using a win%-based threshold.

**Tactic detection** (`tactics.py`)
- Fork / pin / skewer detection.
- Forced mate detection (M1, M2, M3...).
- Hanging pieces: pieces left attacked and completely undefended right after the player's move, by piece type

**Insights** (`insights.py`):
1. Overview: win/loss/draw counts and percentages.
2. Results by opponent rating gap (100-Elo buckets).
3. Mistake rate by result, controlled for opponent type.
4. Game shape (Smooth / Sharp / Balanced / Tactical / Wild) and results by shape.
5. Best and worst 5 openings by win rate (minimum games threshold to avoid small-sample noise).
6. Results and mistake rate by time of day and day of week
7. Tilt detection- How you play in a losing streak.
8. Error rate by game phase (opening/middlegame/endgame).

**UI** (`streamlit_app.py`) - single-page dashboard with a tab per insight above.

## How to run it

```bash
pip install -r requirements.txt
```

You'll also need Stockfish installed and on your system (e.g. `apt install stockfish` on Ubuntu/Debian; the code
expects it at `/usr/games/stockfish` - adjust the path in `db.py`'s `build_eval_cache` if yours differs).

The Stockfish evaluation step is the slow part - expect it to take a few a hours on a full history, especially the
first run. It shows progress as it goes.

Once the pipeline has run at least once:

```bash
streamlit run streamlit_app.py
```

and enter the username in the sidebar.

## Live deployment


## Tech stack

Python, chess.com PubAPI, `python-chess` (PGN parsing, board logic, tactic detection), Stockfish
(position evaluation), SQLite (storage), `pandas`, `streamlit` (UI).

## Project structure

```
db.py              - schema setup, chess.com fetching, PGN/move parsing, Stockfish eval cache, move labeling
move_analysis.py   - centipawn -> win% conversion, move classification thresholds
tactics.py         - fork/pin/skewer/mate/hanging-piece detection
insights.py        - all analysis/query functions
streamlit_app.py   - dashboard UI
run_pipeline.py    - script to run the full pipeline for a username
```
