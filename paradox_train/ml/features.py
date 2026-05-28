"""Feature extraction for win probability training.

11-feature set:
  score_differential      — posteam_score - defteam_score (signed)
  seconds_remaining       — game_seconds_remaining
  yardline_100            — yards to opponent endzone (1-99)
  down                    — 1-4 (0 for non-scrimmage plays, filtered out)
  ydstogo                 — yards to first down
  is_home_possession      — 1 if posteam == home_team else 0
  is_sudden_death_active  — 1 if in OT (qtr >= 5) AND era == SUDDEN_DEATH
  is_modified_ot_active   — 1 if in OT (qtr >= 5) AND era == MODIFIED_SHORT
  is_sudden_death_era     — 1 if season era == SUDDEN_DEATH (pre-2012), regardless of OT
  is_modified_era         — 1 if season era == MODIFIED_SHORT (2012-2021)
  is_current_era          — 1 if season era == CURRENT (2022+)
"""

from __future__ import annotations

from typing import TypedDict

import numpy as np
import pandas as pd

from paradox_train.ml.era import OTEra, determine_ot_era


_REQUIRED_COLS = {
    "game_id", "season", "week", "home_team", "posteam", "defteam",
    "qtr", "game_seconds_remaining", "yardline_100", "down", "ydstogo",
    "posteam_score", "defteam_score", "home_team_won",
}

FEATURE_NAMES = [
    "score_differential",
    "seconds_remaining",
    "yardline_100",
    "down",
    "ydstogo",
    "is_home_possession",
    "is_sudden_death_active",
    "is_modified_ot_active",
    "is_sudden_death_era",
    "is_modified_era",
    "is_current_era",
]


class TrainingMetadata(TypedDict):
    """Captures what went into a training run for reproducibility and versioning."""
    feature_names: list[str]
    n_features: int
    era_scheme: str          # e.g. "3-era: SUDDEN_DEATH/MODIFIED_SHORT/CURRENT"
    model_type: str
    training_seasons: list[int]


def extract_features(df: pd.DataFrame) -> pd.DataFrame:
    """Filter and engineer features from a raw nflfastR play-by-play DataFrame.

    Drops rows that cannot produce a valid feature vector:
      - missing required fields
      - down not in 1-4 (non-scrimmage plays: kickoffs, timeouts, etc.)
      - no posteam (end-of-game markers)

    Returns a DataFrame with FEATURE_NAMES columns plus 'game_id' and
    'home_team_won' columns for downstream splitting and labeling.
    """
    missing = _REQUIRED_COLS - set(df.columns)
    if missing:
        raise ValueError(f"extract_features: missing columns: {missing}")

    df = df.copy()

    # Drop non-scrimmage plays
    df = df[df["down"].isin([1, 2, 3, 4])]
    df = df[df["posteam"].notna() & (df["posteam"] != "")]
    df = df.dropna(subset=["yardline_100", "ydstogo", "game_seconds_remaining",
                            "posteam_score", "defteam_score"])

    df["score_differential"] = df["posteam_score"] - df["defteam_score"]
    df["seconds_remaining"] = df["game_seconds_remaining"]
    df["is_home_possession"] = (df["posteam"] == df["home_team"]).astype(int)

    # OT era flags — vectorized with np.select() (faster than df.apply on large frames)
    seasons = df["season"].astype(int)
    is_sudden_death = seasons < 2012
    is_modified = (seasons >= 2012) & (seasons < 2022)
    is_current = seasons >= 2022

    eras = np.select(
        [is_sudden_death, is_modified, is_current],
        [OTEra.SUDDEN_DEATH, OTEra.MODIFIED_SHORT, OTEra.CURRENT],
        default=OTEra.SUDDEN_DEATH,
    )

    in_ot = df["qtr"] >= 5
    df["is_sudden_death_active"] = ((eras == OTEra.SUDDEN_DEATH) & in_ot).astype(int)
    df["is_modified_ot_active"] = ((eras == OTEra.MODIFIED_SHORT) & in_ot).astype(int)
    df["is_sudden_death_era"] = (eras == OTEra.SUDDEN_DEATH).astype(int)
    df["is_modified_era"] = (eras == OTEra.MODIFIED_SHORT).astype(int)
    df["is_current_era"] = (eras == OTEra.CURRENT).astype(int)

    return df[["game_id", "home_team_won"] + FEATURE_NAMES].reset_index(drop=True)


def features_to_array(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Return (X, y) numpy arrays from an extract_features() result."""
    X = df[FEATURE_NAMES].to_numpy(dtype=np.float32)
    y = df["home_team_won"].to_numpy(dtype=np.int8)
    return X, y
