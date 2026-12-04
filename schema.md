# Input schema (one object per match, JSON list or CSV row)

## Required: stats only (what OCR must extract)

| Field | Type | From the app screen |
|---|---|---|
| `match` | text | "HOME vs AWAY" (label only) |
| `home_avg_scored_home` | number | Home team: average goals scored **at home** |
| `away_avg_scored_away` | number | Away team: average goals scored **away** |
| `home_last5` | list of 5 strings | Home team's last 5: `"H 2:1"` / `"A 0:1"` (venue of this team, score always home:away of that game) |
| `away_last5` | list of 5 strings | Same for the away team |
| `home_season_ppg` | number | Home team season average points per game |
| `away_season_ppg` | number | Away team season average points per game |

If the last-5 scores can't be read, give totals instead of `*_last5`:
`home_last5_conceded` (goals conceded in last 5, total), `home_last5_ppg` (points per game in last 5), and the same with `away_`.

## Optional: market data (only for EV / comparison, never changes probabilities)

| Field | Type | Meaning |
|---|---|---|
| `odds_1x2` | [home, draw, away] | App decimal odds |
| `odds_ou` | `{"2.5": [over, under], ...}` | Over/Under odds by line |
| `odds_other` | `{"Market\|Selection": odds}` | Any other market, e.g. `"GG/NG\|Yes": 1.85` |

## Optional: results (only for backtest.py)

| Field | Type |
|---|---|
| `result` | `"2-1"` full-time home-away |
| `ht_goals` | integer, total goals at half-time |

## Stored but unused by the model (tested, failed LOO)
`round`, `app_win_pct`, `league_pos`, `form_pct`, `h2h_wdl`, `note`.

## CSV
Same field names as columns. `home_last5` / `away_last5` are `;`-separated (`H 2:1;A 0:1;...`).
1X2 odds go in `odds_home`, `odds_draw`, `odds_away`. See `input_template.csv`.
