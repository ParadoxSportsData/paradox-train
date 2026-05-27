# paradox-train

NFL win-probability model training service. Fetches play-by-play data from nflfastR via `nfl_data_py`, engineers features, trains an XGBoost classifier, and exports a `model.pkl` artifact consumed by `paradox-predict`.

## Architecture

```
nfl_data_py.import_pbp_data(seasons)
        ↓ pandas DataFrame (~550k plays, 16 seasons)
paradox_train/ml/era.py        determine_ot_era(season, week) → OTEra
paradox_train/ml/features.py   extract_features() → features_to_array()
        ↓ numpy feature matrix (11 features, scrimmage plays only)
paradox_train/ml/train.py      XGBClassifier, game-based 80/20 split
        ↓
artifacts/model.pkl + training_metadata.json
```

## Features (11)

| Feature | Description |
|---|---|
| `score_differential` | posteam_score − defteam_score (signed) |
| `seconds_remaining` | game_seconds_remaining |
| `yardline_100` | yards to opponent endzone (1–99) |
| `down` | 1–4 |
| `ydstogo` | yards to first down |
| `is_home_possession` | 1 if posteam == home_team |
| `is_sudden_death_active` | 1 if OT and pre-2012 sudden-death era |
| `is_modified_ot_active` | 1 if OT and 2012–2021 modified era |
| `is_sudden_death_era` | 1 if season is pre-2012 (regardless of OT) |
| `is_modified_era` | 1 if season is 2012–2021 |
| `is_current_era` | 1 if season is 2022+ |

Non-scrimmage plays (kickoffs, timeouts, game markers) are filtered out before training.

## OT Era Classification

Three NFL overtime rule regimes require separate era indicators to prevent the model conflating plays from different rule environments:

- **Sudden Death** (pre-2012): first score wins regardless of type
- **Modified** (2012–2021): first-possession TD wins outright; otherwise both possess
- **Current** (2022+): both teams guaranteed a possession

## Label

`home_team_won = 1` (binary classification).  
`model.predict_proba(X)[0][1]` = P(home team wins).  
`paradox-predict` inverts when away team has possession: `1.0 - home_WP`.

## Install

Requires Python 3.12 (nfl_data_py pins pandas < 2.0, incompatible with 3.13+).

```bash
cd paradox-train
python3.12 -m venv venv
source venv/bin/activate
pip install -e .
```

## Run

```bash
# Train on 2010–2025 seasons (skips 2017 by default)
python -m paradox_train --seasons 2010 2025 --output ./artifacts

# Custom skip list
python -m paradox_train --seasons 2010 2025 --output ./artifacts --skip-seasons 2017
```

Output files:
- `artifacts/model.pkl` — trained XGBClassifier
- `artifacts/training_metadata.json` — seasons, play counts, AUC, LogLoss, feature list

## Deploy Model to paradox-predict

```bash
cp artifacts/model.pkl ../paradox-predict/ml/model.pkl
# Restart paradox-predict — model loads at startup via FastAPI lifespan
```

## Test

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

The `test_regression_down18_q2_below_40_percent` test is the key regression guard: a team down 18 at halftime must show WP well below 40%, not 94% (the single-season overfitting artifact fixed by multi-season training).

## Model Split Strategy

Games are split 80/20 by `game_id` rather than by play. This prevents data leakage where plays from the same game appear in both training and test sets — a common mistake that produces optimistic AUC scores but poor generalization.
