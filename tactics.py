
import sqlite3
import chess
from db import FILE_NAME

PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}
PIECE_VALUES = {
    chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
    chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100,
}


def is_hanging(board, square, color):


    piece = board.piece_at(square)
    if piece is None or piece.color != color:
        return False
    if not board.attackers(not color, square):
        return False
    return len(board.attackers(color, square)) == 0


def get_hanging_pieces(board, color):

    hanging = []
    for square, piece in board.piece_map().items():
        if piece.color == color and is_hanging(board, square, color):
            hanging.append(PIECE_NAMES[piece.piece_type])
    return hanging


def newly_hanging_pieces(board_before, board_after, color):





    hanging = []
    for square, piece in board_after.piece_map().items():
        if piece.color != color or not is_hanging(board_after, square, color):
            continue
        prior_piece = board_before.piece_at(square)
        was_hanging = prior_piece == piece and is_hanging(board_before, square, color)
        if not was_hanging:
            hanging.append(PIECE_NAMES[piece.piece_type])
    return hanging


def newly_hanging_squares(board_before, board_after, color):

    squares = []
    for square, piece in board_after.piece_map().items():
        if piece.color != color or not is_hanging(board_after, square, color):
            continue
        prior_piece = board_before.piece_at(square)
        was_hanging = prior_piece == piece and is_hanging(board_before, square, color)
        if not was_hanging:
            squares.append(square)
    return squares


def delivery_piece_is_safe(board_after, move, mover_color):



    square = move.to_square
    enemy_attackers = len(board_after.attackers(not mover_color, square))
    friendly_defenders = len(board_after.attackers(mover_color, square))
    return enemy_attackers == 0 or friendly_defenders >= enemy_attackers


def creates_fork(board_after, move, mover_color):


    to_square = move.to_square
    piece = board_after.piece_at(to_square)
    if piece is None or not delivery_piece_is_safe(board_after, move, mover_color):
        return False
    targets = []
    for sq in board_after.attacks(to_square):
        target = board_after.piece_at(sq)
        if target and target.color != mover_color and target.piece_type != chess.PAWN:
            targets.append(target)
    return (len(targets) >= 2 and any(
        target.piece_type == chess.KING or
        PIECE_VALUES[target.piece_type] > PIECE_VALUES[piece.piece_type]
        for target in targets
    ))


def creates_pin_or_skewer(board_after, move, mover_color):


    piece = board_after.piece_at(move.to_square)
    if (piece is None or piece.piece_type not in (chess.BISHOP, chess.ROOK, chess.QUEEN)
            or not delivery_piece_is_safe(board_after, move, mover_color)):
        return None

    directions = []
    if piece.piece_type in (chess.ROOK, chess.QUEEN):
        directions += [(1, 0), (-1, 0), (0, 1), (0, -1)]
    if piece.piece_type in (chess.BISHOP, chess.QUEEN):
        directions += [(1, 1), (1, -1), (-1, 1), (-1, -1)]

    from_file, from_rank = chess.square_file(move.to_square), chess.square_rank(move.to_square)

    for df, dr in directions:
        seen_piece = None
        f, r = from_file + df, from_rank + dr
        while 0 <= f <= 7 and 0 <= r <= 7:
            sq = chess.square(f, r)
            occupant = board_after.piece_at(sq)
            if occupant is not None:
                if occupant.color == mover_color:
                    break                             
                if seen_piece is None:
                    seen_piece = occupant
                else:
                                                                                 
                                                                            
                                                                             
                                                      
                    if (occupant.piece_type == chess.KING and
                            seen_piece.piece_type != chess.PAWN):
                        return ("pin", PIECE_NAMES[piece.piece_type])
                                                                           
                                                                            
                                                                          
                    elif (seen_piece.piece_type == chess.KING or
                          (occupant.piece_type != chess.PAWN and
                           PIECE_VALUES[seen_piece.piece_type] > PIECE_VALUES[occupant.piece_type])):
                        return ("skewer", PIECE_NAMES[piece.piece_type])
                    break
            f, r = f + df, r + dr

    return None


def analyze_position(board_before, played_move, mover_color, best_move_uci, opponent_best_move_uci, move_label):

    fork_available = pin_available = skewer_available = False
    fork_piece = pin_piece = skewer_piece = None

                                                                           
    if best_move_uci:
        best_move = chess.Move.from_uci(best_move_uci)
        if best_move in board_before.legal_moves:
            after_best_move = board_before.copy(stack=False)
            after_best_move.push(best_move)
            best_piece = after_best_move.piece_at(best_move.to_square)
            piece_name = PIECE_NAMES[best_piece.piece_type] if best_piece else None
            fork_available = creates_fork(after_best_move, best_move, mover_color)
            pin_skewer = creates_pin_or_skewer(after_best_move, best_move, mover_color)
            if pin_skewer:
                pin_available = pin_skewer[0] == "pin"
                skewer_available = pin_skewer[0] == "skewer"
            if fork_available:
                fork_piece = piece_name
            if pin_available:
                pin_piece = piece_name
            if skewer_available:
                skewer_piece = piece_name

    after_played_move = board_before.copy(stack=False)
    after_played_move.push(played_move)
    played_best_move = played_move.uci() == best_move_uci
    fork_found = fork_available and played_best_move
    pin_found = pin_available and played_best_move
    skewer_found = skewer_available and played_best_move

                                                                              
    hanging_squares = newly_hanging_squares(board_before, after_played_move, mover_color)
    hanging = []
    if move_label in ("blunder", "mistake") and opponent_best_move_uci:
        reply = chess.Move.from_uci(opponent_best_move_uci)
        if reply in after_played_move.legal_moves and reply.to_square in hanging_squares:
            captured_piece = after_played_move.piece_at(reply.to_square)
            if captured_piece and captured_piece.color == mover_color:
                hanging.append(PIECE_NAMES[captured_piece.piece_type])

    return {
        "fork_available": fork_available, "fork_found": fork_found, "fork_piece": fork_piece,
        "pin_available": pin_available, "pin_found": pin_found, "pin_piece": pin_piece,
        "skewer_available": skewer_available, "skewer_found": skewer_found, "skewer_piece": skewer_piece,
        "hanging_pieces": ",".join(hanging) if hanging else None,
    }


def get_mate_info(cursor, fen_before, fen_after, previous_fen_after, side):

    cursor.execute("SELECT mate_in FROM eval_cache WHERE fen = ?", (fen_before,))
    row = cursor.fetchone()
    mate_before = row[0] if row else None
    cursor.execute("SELECT mate_in FROM eval_cache WHERE fen = ?", (fen_after,))
    row = cursor.fetchone()
    mate_after = row[0] if row else None
    previous_mate_after = None
    if previous_fen_after:
        cursor.execute("SELECT mate_in FROM eval_cache WHERE fen = ?", (previous_fen_after,))
        row = cursor.fetchone()
        previous_mate_after = row[0] if row else None

    if side == "black":
        if mate_before is not None: mate_before = -mate_before
        if mate_after is not None: mate_after = -mate_after
        if previous_mate_after is not None: previous_mate_after = -previous_mate_after

    if mate_before is None or mate_before <= 0 or (previous_mate_after is not None and previous_mate_after > 0):
        return None, None                                                   

    mate_found = mate_after is not None and mate_after > 0
    return mate_before, mate_found


def build_tactic_eval(username, start_time=None, rebuild=False, progress=None):



    conn = sqlite3.connect(FILE_NAME)
    cursor = conn.cursor()

    if rebuild:
        cursor.execute("""
            DELETE FROM tactic_eval WHERE move_id IN (
                SELECT m.move_id FROM move_list m
                JOIN game_list g ON m.game_id = g.game_id
                WHERE g.username = ? AND m.side = g.player_color
                  AND (? IS NULL OR g.end_time >= ?)
            )
        """, (username, start_time, start_time))
        conn.commit()

    cursor.execute("SELECT move_id FROM tactic_eval")
    already_done = {row[0] for row in cursor.fetchall()}

    cursor.execute("""
        SELECT m.move_id, m.side, m.move_uci, m.fen_before, m.fen_after, previous_move.fen_after, move_eval.label,
               before_cache.best_move_uci, after_cache.best_move_uci
        FROM move_list m
        JOIN game_list g ON m.game_id = g.game_id
        JOIN move_eval ON m.move_id = move_eval.move_id
        LEFT JOIN move_list previous_move
            ON previous_move.game_id = m.game_id AND previous_move.move_number = m.move_number - 2
        LEFT JOIN eval_cache before_cache ON m.fen_before = before_cache.fen
        LEFT JOIN eval_cache after_cache ON m.fen_after = after_cache.fen
        WHERE g.username = ? AND m.side = g.player_color
          AND (? IS NULL OR g.end_time >= ?)
    """, (username, start_time, start_time))
    all_moves = cursor.fetchall()

    rows_to_process = [row for row in all_moves if row[0] not in already_done]
    total = len(rows_to_process)
    rows_to_insert = []

    for i, (move_id, side, move_uci, fen_before, fen_after, previous_fen_after, move_label, best_move_uci, opponent_best_move_uci) in enumerate(rows_to_process):
        board = chess.Board(fen=fen_before)
        move = chess.Move.from_uci(move_uci)
        mover_color = chess.WHITE if side == "white" else chess.BLACK

        tactic_info = analyze_position(board, move, mover_color, best_move_uci, opponent_best_move_uci, move_label)
        mate_available, mate_found = get_mate_info(cursor, fen_before, fen_after, previous_fen_after, side)

        rows_to_insert.append((
            move_id,
            tactic_info["fork_available"], tactic_info["fork_found"], tactic_info["fork_piece"],
            tactic_info["pin_available"], tactic_info["pin_found"], tactic_info["pin_piece"],
            tactic_info["skewer_available"], tactic_info["skewer_found"], tactic_info["skewer_piece"],
            mate_available, mate_found,
            tactic_info["hanging_pieces"],
        ))

        if len(rows_to_insert) >= 2000:
            cursor.executemany("""
                INSERT OR IGNORE INTO tactic_eval
                (move_id, fork_available, fork_found, fork_piece,
                 pin_available, pin_found, pin_piece,
                 skewer_available, skewer_found, skewer_piece,
                 mate_available, mate_found, hanging_pieces)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, rows_to_insert)
            conn.commit()
            rows_to_insert = []

        if progress and (i % 500 == 0 or i + 1 == total):
            progress(i + 1, total, "Checking engine-best tactical moves")

    if rows_to_insert:
        cursor.executemany("""
            INSERT OR IGNORE INTO tactic_eval
            (move_id, fork_available, fork_found, fork_piece,
             pin_available, pin_found, pin_piece,
             skewer_available, skewer_found, skewer_piece,
             mate_available, mate_found, hanging_pieces)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, rows_to_insert)
    conn.commit()
    conn.close()


if __name__ == "__main__":
    build_tactic_eval("TheAlmightyThree")
