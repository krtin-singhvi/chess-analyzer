# Chess.com Player Analyzer

A personal chess analytics tool that goes beyond chess.com's own [Insights page](https://www.chess.com/insights/) -
pulling your full game history, evaluating every position with Stockfish, and surfacing patterns chess.com doesn't
show you: which pieces you leave hanging, whether you find or miss forks and forced mates, how your results shift
with opponent strength, what kind of games you tend to play (calm vs. chaotic), and when you play your best (and
worst) chess.

Built for my own chess.com history (2000+ Elo, blitz/rapid), but works for any chess.com username.

## What makes this different from chess.com Insights

Chess.com's Insights (even on Diamond) gives you aggregate accuracy and win rate. This tool is built on top of a
**local database of every move you've ever played**, each one evaluated by Stockfish at depth 14 and classified
(blunder/mistake/inaccuracy/good). That lets it answer more specific questions:

- Not just "what's your win rate" but "what's your win rate broken down by how much stronger your opponent was"
- Not just "how accurate are you" but "which pieces do you actually leave hanging"
- Not just aggregate stats but "did you find the fork that was on the board, or miss it"
- A first attempt at classifying the *character* of a game (Smooth/Sharp/Balanced/Tactical/Wild) from how the
  evaluation swung move to move - not something chess.com surfaces at all

## Features

**Data pipeline** (`db.py`, `move_analysis.py`)
- Pulls a user's complete chess.com game history via the public PubAPI
- Parses every game's PGN into individual moves (with clock times) via `python-chess`
- Evaluates every unique position with Stockfish (depth 14), cached so repeated positions across games are only
  evaluated once
- Classifies every move as blunder / mistake / inaccuracy / good, using a win%-based threshold (a fixed
  Lichess-style sigmoid curve converts centipawns to win probability before comparing, so a swing from +800 to
  +750 centipawns - already winning either way - doesn't get flagged the same as a swing from +50 to 0)

**Tactic detection** (`tactics.py`)
- Fork / pin / skewer detection: was one available on the board, and did the player's actual move find it?
- Forced mate detection (M1, M2, M3...): using Stockfish's own mate-distance evaluations, did the player continue
  the mating sequence or let it slip?
- Hanging pieces: pieces left attacked and completely undefended right after the player's move, by piece type

**Insights** (`insights.py`) - all backed by SQL queries or pandas aggregation over the tables above:
1. Overview: win/loss/draw counts and percentages
2. Results by opponent rating gap (100-Elo buckets)
3. Mistake rate by result, controlled for opponent strength (checks the win/loss mistake gap isn't just a
   byproduct of facing tougher opponents in losses)
4. Game shape (Smooth / Sharp / Balanced / Tactical / Wild) and results by shape
5. Best and worst 5 openings by win rate (minimum games threshold to avoid small-sample noise)
6. Fork / pin / skewer found vs. missed, by piece
7. Forced mates found vs. missed, by mate number
8. Pieces left hanging, by piece type
9. Moves per piece (which pieces you move most)
10. Results and mistake rate by time of day and day of week
11. Tilt/session detection: performance by position within a play session, and by current losing streak
12. Error rate by game phase (opening/middlegame/endgame), where endgame is detected from material actually on
    the board rather than just move number

**UI** (`streamlit_app.py`) - single-page dashboard with a tab per insight above.

## What's intentionally not included

A few things were scoped out as not reliably computable from this data, or too large to build soundly in the
time available - listed here rather than silently skipped:

- **Accuracy scores** - a single "accuracy %" number is easy to compute but not a reliable measure of play quality
  (it's dominated by the huge volume of routine, low-stakes moves). Every insight here uses move *labels*
  (blunder/mistake/etc.) or win% swings directly instead.
- **Exhaustive missed-tactic search** - fork/pin/skewer "was one available" only checks knight and sliding-piece
  candidate moves, not literally every legal move at every position. A full search would be far more thorough but
  too slow to run on a full game history in the time available. Missed-tactic counts here are a floor, not exact.
- Opening-recommendation / style-clustering ML, deeper tactic types (discovered attacks, deflections, etc.), and
  opponent geography are natural next steps but out of scope for this submission.

## How to run it

```bash
pip install -r requirements.txt
```

You'll also need Stockfish installed and on your system (e.g. `apt install stockfish` on Ubuntu/Debian; the code
expects it at `/usr/games/stockfish` - adjust the path in `db.py`'s `build_eval_cache` if yours differs).

Build the database for a username (safe to interrupt and rerun - every step only does new work):

```bash
python run_pipeline.py <chess.com-username>
```

The Stockfish evaluation step is the slow part - expect it to take a while on a full history, especially the
first run. It prints progress as it goes.

Once the pipeline has run at least once:

```bash
streamlit run streamlit_app.py
```

and enter the username in the sidebar.

## Live deployment

_[Add your Streamlit Community Cloud link here once deployed.]_

## Tech stack

Python, `requests` (chess.com PubAPI), `python-chess` (PGN parsing, board logic, tactic detection), Stockfish
(position evaluation), SQLite (storage), pandas (aggregation), Streamlit (UI).

## Project structure

```
db.py              - schema setup, chess.com fetching, PGN/move parsing, Stockfish eval cache, move labeling
move_analysis.py   - centipawn -> win% conversion, move classification thresholds
tactics.py         - fork/pin/skewer/mate/hanging-piece detection
insights.py        - all analysis/query functions
streamlit_app.py   - dashboard UI
run_pipeline.py    - one-shot script to run the full pipeline for a username
```
