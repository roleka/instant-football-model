"""Instant Football goals model (Poisson + Dixon-Coles), stdlib only.

Usage
  python model.py input.json            # JSON: one match object or a list of them
  python model.py input.csv             # CSV: one row per match (see schema.md)
  python model.py input.json --json     # machine-readable output
  python model.py matches.json --league-avg   # recompute LEAGUE_AVG from a data file

Required per match: home_avg_scored_home, away_avg_scored_away, home/away last-5
(either the five results as "H 2:1" / "A 0:1", or last5_conceded + last5_ppg),
home_season_ppg, away_season_ppg. Odds are optional and only used for EV.
"""
import csv, json, math, sys
from itertools import product

# ---------------- fitted factors (17 matches, leave-one-out validated) ----------------
LEAGUE_AVG = 1.016   # goals per team per game, average of every last-5 line in matches.json
SHRINK     = 0.50    # k: weight on a team's own figure vs LEAGUE_AVG
PTS_B      = 0.60    # b: strength factor exponent
PTS_W      = 0.50    # d = PTS_W*season ppg diff + (1-PTS_W)*last-5 ppg diff
XG_CAP     = 1.60    # ceiling on any team's xG
RHO        = 0.10    # Dixon-Coles low-score correction
HALF1      = 0.67    # share of goals scored in the 1st half
MAXG       = 10
FLAG_P     = 0.90    # Goal Bounds flag threshold
BIG_ODDS   = 4.00    # big-odds shortlist: model fair odds >= this
BACKTESTED_BANDS = {("Goal Bounds Match", b) for b in ("0-1", "0-2", "1-3", "0-3")} | \
    {(f"Goal Bounds {t}", b) for t in ("Home", "Away", "1st half") for b in ("0-1", "0-2")}

# ---------------- input helpers ----------------
def parse_last5(lines):
    """['H 2:1','A 0:1',...] -> (conceded per game, points per game).
    Score is always home:away of that game; H/A is this team's venue."""
    ga = pts = 0
    for ln in lines:
        venue, sc = ln.split()
        x, y = map(int, sc.split(":"))
        f, a = (x, y) if venue.upper().startswith("H") else (y, x)
        ga += a; pts += 3 if f > a else (1 if f == a else 0)
    return ga / len(lines), pts / len(lines)

def team_form(m, side):
    if m.get(f"{side}_last5"):
        return parse_last5(m[f"{side}_last5"])
    return float(m[f"{side}_last5_conceded"]) / 5, float(m[f"{side}_last5_ppg"])

# ---------------- input validation ----------------
def validate_match(m):
    """Raise ValueError with a useful message when required inputs are invalid."""
    required = ("home_avg_scored_home", "away_avg_scored_away", "home_season_ppg", "away_season_ppg")
    for key in required:
        if key not in m:
            raise ValueError(f"Missing required field: {key}")
        try:
            value = float(m[key])
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be numeric")
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{key} must be a finite, non-negative number")
    for side in ("home", "away"):
        if m.get(f"{side}_last5"):
            lines = m[f"{side}_last5"]
            if len(lines) != 5:
                raise ValueError(f"{side}_last5 must contain exactly five results")
            try:
                parse_last5(lines)
            except Exception as exc:
                raise ValueError(f"Invalid {side}_last5 entry; use H 2:1 or A 0:1") from exc
        else:
            for suffix in ("last5_conceded", "last5_ppg"):
                key = f"{side}_{suffix}"
                if key not in m:
                    raise ValueError(f"Provide {side}_last5 (five scores) or both {side}_last5_conceded and {side}_last5_ppg")
                try:
                    value = float(m[key])
                except (TypeError, ValueError):
                    raise ValueError(f"{key} must be numeric")
                if not math.isfinite(value) or value < 0:
                    raise ValueError(f"{key} must be a finite, non-negative number")
            if float(m[f"{side}_last5_ppg"]) > 3:
                raise ValueError(f"{side}_last5_ppg cannot exceed 3")

# ---------------- core model ----------------
def xg(m, league_avg=None):
    L = LEAGUE_AVG if league_avg is None else float(league_avg); s = lambda v: SHRINK * v + (1 - SHRINK) * L
    h_ga, h_ppg = team_form(m, "home"); a_ga, a_ppg = team_form(m, "away")
    d = PTS_W * (float(m["home_season_ppg"]) - float(m["away_season_ppg"])) + (1 - PTS_W) * (h_ppg - a_ppg)
    z = math.exp(PTS_B * d)
    lh = s(float(m["home_avg_scored_home"])) * s(a_ga) / L * z
    la = s(float(m["away_avg_scored_away"])) * s(h_ga) / L / z
    return min(lh, XG_CAP), min(la, XG_CAP)

def pois(l, k): return math.exp(-l) * l ** k / math.factorial(k)

def score_grid(lh, la, rho=RHO):
    G = {}
    for i, j in product(range(MAXG + 1), repeat=2):
        p = pois(lh, i) * pois(la, j)
        if (i, j) == (0, 0): p *= 1 - lh * la * rho
        elif (i, j) == (0, 1): p *= 1 + lh * rho
        elif (i, j) == (1, 0): p *= 1 + la * rho
        elif (i, j) == (1, 1): p *= 1 - rho
        G[(i, j)] = p
    s = sum(G.values()); return {k: v / s for k, v in G.items()}

def markets(lh, la):
    """Every market derivable from the score grid: {(market, selection): prob}."""
    G = score_grid(lh, la); out = {}
    def add(k, p): out[k] = out.get(k, 0.0) + p
    for (i, j), p in G.items():
        r = "Home" if i > j else ("Draw" if i == j else "Away"); t = i + j
        add(("1X2", r), p)
        for dc, ok in (("Home or Draw", r != "Away"), ("Home or Away", r != "Draw"), ("Draw or Away", r != "Home")):
            if ok: add(("Double Chance", dc), p)
        for Lx in (0.5, 1.5, 2.5, 3.5, 4.5, 5.5):
            add((f"O/U {Lx}", "Over" if t > Lx else "Under"), p)
        for Lx in (0.5, 1.5, 2.5, 3.5):
            add((f"Home Team O/U {Lx}", "Over" if i > Lx else "Under"), p)
            add((f"Away Team O/U {Lx}", "Over" if j > Lx else "Under"), p)
        add(("GG/NG", "Yes" if i and j else "No"), p)
        add(("Teams to Score", "None" if not t else ("Both teams" if i and j else ("Only Home" if i else "Only Away"))), p)
        add(("Correct Score", f"{i}:{j}" if i <= 4 and j <= 4 else "Other"), p)
        add(("Exact Goals", str(t) if t < 6 else "6+"), p)
        add(("Odd/Even", "Odd" if t % 2 else "Even"), p)
        add(("Home Team Goals", str(i) if i < 3 else "3+"), p)
        add(("Away Team Goals", str(j) if j < 3 else "3+"), p)
        for hc, (dh, da) in {"Handicap 0:1": (0, 1), "Handicap 0:2": (0, 2), "Handicap 1:0": (1, 0), "Handicap 2:0": (2, 0)}.items():
            x, y = i + dh, j + da; add((hc, "Home" if x > y else ("Draw" if x == y else "Away")), p)
        for Lx in (1.5, 2.5, 3.5, 4.5):
            add((f"1X2 & Total {Lx}", r + (" & Over" if t > Lx else " & Under")), p)
        add(("1X2 & GG/NG", r + (" & Yes" if i and j else " & No")), p)
        if t: add(("First Goal", "Home"), p * i / t); add(("First Goal", "Away"), p * j / t)
        else: add(("First Goal", "None"), p)
    # 1st half (Poisson on HALF1 share of xG) and HT/FT-style half markets
    H = score_grid(lh * HALF1, la * HALF1, rho=0.0)
    for (i, j), p in H.items():
        r = "Home" if i > j else ("Draw" if i == j else "Away")
        add(("1st Half 1X2", r), p)
        for Lx in (0.5, 1.5, 2.5):
            add((f"1st Half O/U {Lx}", "Over" if i + j > Lx else "Under"), p)
    return out

def goal_bounds(lh, la):
    G = score_grid(lh, la)
    full = [sum(v for (i, j), v in G.items() if i + j == k) for k in range(MAXG + 1)]
    home = [sum(v for (i, j), v in G.items() if i == k) for k in range(MAXG + 1)]
    away = [sum(v for (i, j), v in G.items() if j == k) for k in range(MAXG + 1)]
    h1 = [pois((lh + la) * HALF1, k) for k in range(MAXG + 1)]
    dists = {"Match": full, "Home": home, "Away": away, "1st half": h1}
    out = {}
    for nm, d in dists.items():
        for lo, hi in ((0, 1), (0, 2), (1, 2), (1, 3), (0, 3), (2, 3)):
            out[(f"Goal Bounds {nm}", f"{lo}-{hi}")] = sum(d[lo:hi + 1])
    return out

def predict(m, league_avg=None):
    validate_match(m)
    lh, la = xg(m, league_avg=league_avg)
    P = markets(lh, la); P.update(goal_bounds(lh, la))
    odds = dict(m.get("odds_other") or {})
    if m.get("odds_1x2"):
        for sel, o in zip(("Home", "Draw", "Away"), m["odds_1x2"]): odds[f"1X2|{sel}"] = o
    for line, pair in (m.get("odds_ou") or {}).items():
        for sel, o in zip(("Over", "Under"), pair):
            if o: odds[f"O/U {line}|{sel}"] = o
    rows = []
    for (mk, sel), p in P.items():
        o = odds.get(f"{mk}|{sel}")
        rows.append(dict(market=mk, selection=sel, prob=p, fair_odds=(1 / p if p > 0 else None),
                         app_odds=o, ev=(p * o if o else None)))
    G = score_grid(lh, la); top = max(G, key=G.get)
    flags = [r for r in rows if r["market"].startswith("Goal Bounds") and r["prob"] >= FLAG_P
             and (r["market"], r["selection"]) in BACKTESTED_BANDS]
    big = sorted([r for r in rows if r["fair_odds"] and r["fair_odds"] >= BIG_ODDS
                  and not r["market"].startswith(("Goal Bounds", "1st Half"))], key=lambda r: -r["prob"])[:8]
    return dict(match=m.get("match", "?"), xg=[round(lh, 3), round(la, 3)], top_score=f"{top[0]}:{top[1]}",
                markets=rows, goal_bounds_flags=flags, big_odds=big)

# ---------------- I/O ----------------
def load(path):
    if path.endswith(".csv"):
        out = []
        with open(path, newline="", encoding="utf-8") as handle:
            for r in csv.DictReader(handle):
                m = {k: v for k, v in r.items() if v not in ("", None)}
                for side in ("home", "away"):
                    if m.get(f"{side}_last5"):
                        m[f"{side}_last5"] = [value.strip() for value in m[f"{side}_last5"].split(";")]
                if all(k in m for k in ("odds_home", "odds_draw", "odds_away")):
                    m["odds_1x2"] = [float(m["odds_home"]), float(m["odds_draw"]), float(m["odds_away"])]
                out.append(m)
        return out
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    return data if isinstance(data, list) else [data]

def show(res):
    f = lambda r: f"{100*r['prob']:5.1f}%  fair {r['fair_odds']:.2f}" + (f"  app {r['app_odds']}  EV {r['ev']:.2f}" if r["app_odds"] else "")
    get = {(r["market"], r["selection"]): r for r in res["markets"]}
    print(f"\n=== {res['match']}   xG {res['xg'][0]:.2f} - {res['xg'][1]:.2f}   most likely score {res['top_score']}")
    for mk, sels in (("1X2", ("Home", "Draw", "Away")), ("Double Chance", ("Home or Draw", "Home or Away", "Draw or Away")),
                     ("O/U 2.5", ("Over", "Under")), ("O/U 3.5", ("Over", "Under")), ("GG/NG", ("Yes", "No"))):
        print(f"  {mk:14s} " + " | ".join(f"{s}: {f(get[(mk, s)])}" for s in sels))
    print("  Goal Bounds >= %d%%:" % (100 * FLAG_P))
    for r in sorted(res["goal_bounds_flags"], key=lambda r: -r["prob"]):
        print(f"    {r['market'][12:]:9s} {r['selection']}  {f(r)}")
    print("  Big-odds shortlist:")
    for r in res["big_odds"]:
        print(f"    {r['market']:18s} {r['selection']:14s} {f(r)}")

def league_avg_from(path):
    g = n = 0
    for m in load(path):
        for side in ("home_last5", "away_last5"):
            for ln in m.get(side, []):
                x, y = map(int, ln.split()[1].split(":")); g += x + y; n += 2
    if not n:
        raise ValueError("No last-five score data available to calculate league average")
    return g / n

if __name__ == "__main__":
    if len(sys.argv) < 2: print(__doc__); sys.exit(1)
    if "--league-avg" in sys.argv: print(round(league_avg_from(sys.argv[1]), 4)); sys.exit()
    results = [predict(m) for m in load(sys.argv[1])]
    if "--json" in sys.argv: print(json.dumps(results, indent=1))
    else:
        for r in results: show(r)
