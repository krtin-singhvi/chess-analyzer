import math

MATE_WIN_PERCENT_WIN = 100.0
MATE_WIN_PERCENT_LOSS = 0.0

def cp_to_win_percent(cp):
    cp = max(min(cp, 1000), -1000)
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)

def get_win_percent(eval_centipawn, mate_in):
    if mate_in is not None and not math.isnan(mate_in):
        return MATE_WIN_PERCENT_WIN if mate_in > 0 else MATE_WIN_PERCENT_LOSS
    return cp_to_win_percent(eval_centipawn)

def classify_move(win_before, win_after):
    win_percent_loss = win_before - win_after
    was_winning = win_before > 60
    still_winning = win_after > 60

    if was_winning and not still_winning and win_percent_loss >= 20:
        return "blunder"
    elif win_percent_loss >= 20:
        return "mistake"
    elif win_percent_loss >= 10:
        return "inaccuracy"
    else:
        return "good"
