# Instant Football Model — Android + Python

Offline football scoreline and market-probability calculator using the original
Poisson + Dixon–Coles model. The Android interface is built with Kivy; the
prediction engine remains Python and uses only the standard library.

> **Important:** model probabilities are estimates, not guarantees. The
> bundled historical set is small (17 matches with full-time results), so it
> is not enough to establish robust predictive performance or a betting edge.

## Android app

The app accepts manual match inputs and runs entirely on-device after
installation. It does not need an account, network access, an API key, or a
remote server. It displays xG, most likely score, 1X2, double chance, selected
goal markets, qualifying Goal Bounds flags, long-price shortlist, and optional
1X2 expected value.

### Build an APK on GitHub (recommended)

1. Create a new **private or public** GitHub repository.
2. Upload/push the contents of this project to the repository root.
3. Open **Actions** and enable GitHub Actions if prompted.
4. Select **Build Android APK** → **Run workflow**.
5. When the workflow finishes, open its run and download the
   `instant-football-model-debug-apk` artifact.
6. Extract the ZIP on your phone and install the APK. Android may ask you to
   allow installation from that browser/file manager. Only install APKs you
   built yourself or otherwise trust.

A build also runs automatically when you push a version tag such as `v1.0.0`.
The workflow runs the test suite before building the APK. It produces a debug
APK for personal testing, not a Play Store release. A Play Store release needs
release signing and a separate Android App Bundle/release configuration.

### Build locally (Linux)

Install Java 17, the Android SDK/NDK dependencies required by Buildozer, then:

```bash
python -m pip install buildozer cython==0.29.36
python -m unittest discover -s tests -v
buildozer android debug
```

The APK is written under `bin/`. The first build downloads Android build
toolchains and can take a while. Buildozer is not natively supported on
Windows; use WSL2/Ubuntu or GitHub Actions.

## Run the prediction engine on a computer

Python 3.8+; no third-party packages are needed for the model or tests.

```bash
python model.py input_template.json
python model.py input_template.csv
python model.py input_template.json --json
python backtest.py matches.json
python -m unittest discover -s tests -v
```

## Manual input requirements

Required values:

- Home team's average goals scored per home match.
- Away team's average goals scored per away match.
- Five recent results for each team, with venue and score, e.g.
  `H 2:1;A 0:1;H 1:0;A 1:1;H 2:0`. Scores are always written home:away
  for that historical fixture; `H`/`A` indicates the venue of the team being
  entered.
- Each team's season points per game (PPG).

Optional decimal odds: enter all three 1X2 prices to show EV (`model probability
× bookmaker odds`). Odds do not alter the model's probabilities.

The model also supports CSV/JSON input. See `schema.md` and the templates.

## Model mathematics retained

The prediction equations and market mapping from the supplied package are
retained: shrinkage toward the league goal baseline, weighted season/recent PPG
difference, exponential strength factor, xG cap, independent Poisson score
grid with Dixon–Coles low-score adjustment (`rho = 0.10`), and the 0.67 first-
half goal share. No new predictive feature or market formula was introduced.

The model's ordinary prediction baseline remains `LEAGUE_AVG = 1.016`, as in
the supplied engine. The `--league-avg` option can calculate a new baseline
from a data file after adding matches.

## Validation correction

The original backtest tuned `PTS_B` and `XG_CAP` on each training fold but kept
a global `LEAGUE_AVG` calculated from the complete dataset. That allowed the
held-out match's recent-score data to influence its own prediction. The revised
`backtest.py` calculates the league baseline from the training matches inside
each fold, uses that same fold-only baseline during parameter tuning and
held-out prediction, and applies the same fold-only baseline to Goal Bounds.

The new backtest's numbers will therefore differ from the earlier reported
numbers. The full-sample bookmaker comparison is explicitly labelled
**descriptive/in-sample**, not out-of-sample evidence. A 17-match sample is
small; expand the dataset and use chronological or season-separated validation
before relying on performance claims.

## Project layout

```text
model.py                 Prediction engine (original mathematics)
backtest.py              Leakage-safe leave-one-out validation
main.py                  Offline Kivy Android interface
matches.json             Supplied historical sample
input_template.json      JSON example
input_template.csv       CSV example
schema.md                Input field definitions
requirements.txt         Python model dependency note
buildozer.spec           Android build configuration
tests/test_model.py      Automated regression and validation tests
.github/workflows/       GitHub Actions APK build
```

## Privacy and network behaviour

The app has no network permission configured and performs calculations
locally. The GitHub workflow downloads build dependencies during compilation;
that does not add network functionality to the installed app.
