import sys
import asyncio

from db import setup_tables, fetch_player_games, extract_moves, build_eval_cache, build_move_eval
from tactics import build_tactic_eval


def main(username):
    setup_tables()
    fetch_player_games(username)
    extract_moves(username)
    asyncio.run(build_eval_cache(depth=14, username=username))
    build_move_eval(username=username)
    build_tactic_eval(username, rebuild=True)


if __name__ == "__main__" and len(sys.argv) == 2:
    main(sys.argv[1])
