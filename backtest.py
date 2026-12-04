"""Leakage-safe leave-one-out validation for matches.json.

For each held-out match, the league-goal baseline and fitted parameters are
calculated from the training folds only. The held-out match is never used to
calculate its own league baseline or tune PTS_B / XG_CAP.
"""
import math
import sys
import model as M


def outcome(res):
    h, a = map(int, res.split("-"))
    return 0 if h > a else (1 if h == a else 2)


def p1x2(m, league_avg):
    G = M.score_grid(*M.xg(m, league_avg=league_avg))
    P = [0.0, 0.0, 0.0]
    for (i, j), v in G.items():
        P[0 if i > j else (1 if i == j else 2)] += v
    return P


def league_avg_from_matches(matches):
    goals = appearances = 0
    for match in matches:
        for side in ("home_last5", "away_last5"):
            for line in match.get(side, []):
                _, score = line.split()
                h, a = map(int, score.split(":"))
                goals += h + a
                appearances += 2
    if not appearances:
        raise ValueError("Cannot calculate league average: training fold has no last-five score data")
    return goals / appearances


def scoreline_nll(matches, league_avg):
    total = 0.0
    for match in matches:
        h, a = map(int, match["result"].split("-"))
        grid = M.score_grid(*M.xg(match, league_avg=league_avg))
        probability = grid.get((h, a), 1e-15)
        total -= math.log(max(probability, 1e-15))
    return total / len(matches)


def with_params(b, cap, league_avg, fn, *args):
    old_b, old_cap = M.PTS_B, M.XG_CAP
    M.PTS_B, M.XG_CAP = b, cap
    try:
        return fn(*args, league_avg)
    finally:
        M.PTS_B, M.XG_CAP = old_b, old_cap


def main(path):
    matches = [m for m in M.load(path) if m.get("result")]
    n = len(matches)
    if n < 2:
        raise SystemExit("Need at least two matches with results for leave-one-out validation")
    print(f"Matches with results: {n}")
    grid = [(b, c) for b in (0.3, 0.45, 0.6, 0.75) for c in (1.6, 2.0, 99)]
    score_loss = one_x_two_loss = 0.0
    chosen = []
    for i, held_out in enumerate(matches):
        training = matches[:i] + matches[i + 1:]
        fold_league_avg = league_avg_from_matches(training)
        best_b, best_cap = min(
            grid,
            key=lambda params: with_params(params[0], params[1], fold_league_avg,
                                           scoreline_nll, training)
        )
        chosen.append((best_b, best_cap))
        score_loss += with_params(best_b, best_cap, fold_league_avg,
                                  scoreline_nll, [held_out])
        actual = outcome(held_out["result"])
        probabilities = with_params(best_b, best_cap, fold_league_avg, p1x2, held_out)
        one_x_two_loss -= math.log(max(probabilities[actual], 1e-15))
    print(f"Leakage-safe LOO: scoreline log loss {score_loss / n:.3f}, "
          f"1X2 log loss {one_x_two_loss / n:.3f}")
    print(f"  params chosen per fold (b, cap): {sorted(set(chosen))}")

    # Descriptive in-sample comparison only; not a held-out validation result.
    final_league_avg = league_avg_from_matches(matches)
    with_odds = [m for m in matches if m.get("odds_1x2")]
    if with_odds:
        model_loss = market_loss = 0.0
        model_hits = market_hits = 0
        for match in with_odds:
            actual = outcome(match["result"])
            probabilities = p1x2(match, final_league_avg)
            inverse = [1 / float(odd) for odd in match["odds_1x2"]]
            total = sum(inverse)
            fair = [v / total for v in inverse]
            model_loss -= math.log(max(probabilities[actual], 1e-15))
            market_loss -= math.log(max(fair[actual], 1e-15))
            model_hits += max(range(3), key=lambda k: probabilities[k]) == actual
            market_hits += min(range(3), key=lambda k: match["odds_1x2"][k]) == actual
        count = len(with_odds)
        print(f"Descriptive full-sample 1X2 ({count} matches; not out-of-sample): "
              f"model log loss {model_loss/count:.3f} (top pick {model_hits}/{count}), "
              f"bookmaker {market_loss/count:.3f} (favourite {market_hits}/{count})")

    bands = [("Match", 0, 1), ("Match", 0, 2), ("Match", 1, 3), ("Match", 0, 3),
             ("Home", 0, 1), ("Home", 0, 2), ("Away", 0, 1), ("Away", 0, 2),
             ("1st half", 0, 1), ("1st half", 0, 2)]
    samples = []
    for i, held_out in enumerate(matches):
        training = matches[:i] + matches[i + 1:]
        fold_avg = league_avg_from_matches(training)
        h, a = map(int, held_out["result"].split("-"))
        actuals = {"Match": h + a, "Home": h, "Away": a,
                   "1st half": held_out.get("ht_goals")}
        bounds = M.goal_bounds(*M.xg(held_out, league_avg=fold_avg))
        for name, lo, hi in bands:
            actual = actuals[name]
            if actual is None:
                continue
            probability = bounds[(f"Goal Bounds {name}", f"{lo}-{hi}")]
            samples.append((probability, lo <= actual <= hi, f"{name} {lo}-{hi}"))
    print("Leakage-safe Goal Bounds by model probability:")
    for threshold in (0.95, 0.90, 0.85, 0.80, 0.70):
        selected = [hit for prob, hit, _ in samples if prob >= threshold]
        if selected:
            print(f"  >= {int(threshold*100)}%: {sum(selected)}/{len(selected)}")
    print("Goal Bounds per band (leakage-safe):")
    per_band = {}
    for _, hit, name in samples:
        per_band.setdefault(name, [0, 0])
        per_band[name][0] += int(hit)
        per_band[name][1] += 1
    for name, (hits, total) in sorted(per_band.items(), key=lambda item: -(item[1][0] / item[1][1])):
        print(f"  {name:12s} {hits}/{total}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "matches.json")
