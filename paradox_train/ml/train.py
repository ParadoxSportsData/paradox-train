"""Training pipeline: fetch → filter → split → fit → export artifacts."""

from __future__ import annotations

import json
import logging
import pickle
from pathlib import Path

import nfl_data_py as nfl
import numpy as np
from sklearn.metrics import log_loss, roc_auc_score
from xgboost import XGBClassifier

from paradox_train.ml.features import FEATURE_NAMES, extract_features, features_to_array

logger = logging.getLogger(__name__)

RANDOM_SEED = 42
TRAIN_SPLIT = 0.80

_XGBOOST_PARAMS = {
    "n_estimators": 500,
    "max_depth": 5,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "eval_metric": "logloss",
    "random_state": RANDOM_SEED,
}


def _load_seasons(seasons: list[int]) -> "pd.DataFrame":
    """Fetch play-by-play from nfl_data_py for each season.

    Adds home_team_won column derived from game outcome. nflfastR provides
    a 'result' column: positive = home team margin of victory. Ties (result=0)
    are excluded since a binary classifier cannot be trained on them.
    """
    import pandas as pd

    logger.info("Fetching %d seasons from nfl_data_py: %s", len(seasons), seasons)
    frames = []
    for season in seasons:
        logger.info("  Loading season %d ...", season)
        df = nfl.import_pbp_data([season])
        frames.append(df)
    combined = pd.concat(frames, ignore_index=True)
    logger.info("Fetched %d total plays across %d seasons.", len(combined), len(seasons))

    # Derive game outcome from 'result' column (final home margin).
    # result > 0 → home win; result < 0 → away win; result == 0 → tie (excluded).
    if "result" not in combined.columns:
        raise ValueError("nfl_data_py DataFrame missing 'result' column — cannot derive game outcome")

    combined = combined[combined["result"] != 0].copy()
    combined["home_team_won"] = (combined["result"] > 0).astype(int)
    logger.info("After excluding ties: %d plays.", len(combined))
    return combined


def _game_based_split(df: "pd.DataFrame") -> tuple["pd.DataFrame", "pd.DataFrame"]:
    """80/20 train/test split by game_id to prevent intra-game data leakage."""
    rng = np.random.default_rng(RANDOM_SEED)
    game_ids = df["game_id"].unique()
    rng.shuffle(game_ids)
    cutoff = int(len(game_ids) * TRAIN_SPLIT)
    train_ids = set(game_ids[:cutoff])
    train = df[df["game_id"].isin(train_ids)]
    test = df[~df["game_id"].isin(train_ids)]
    return train, test


def run_training(
    seasons: list[int],
    output_dir: Path,
) -> dict:
    """Full pipeline: fetch → extract → split → train → evaluate → export.

    Returns the metadata dict that was written to training_metadata.json.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    raw = _load_seasons(seasons)
    features_df = extract_features(raw)
    logger.info("After filtering: %d scrimmage plays.", len(features_df))

    train_df, test_df = _game_based_split(features_df)
    logger.info(
        "Split: %d train plays (%d games), %d test plays (%d games).",
        len(train_df), train_df["game_id"].nunique(),
        len(test_df), test_df["game_id"].nunique(),
    )

    X_train, y_train = features_to_array(train_df)
    X_test, y_test = features_to_array(test_df)

    model = XGBClassifier(**_XGBOOST_PARAMS)
    model.fit(X_train, y_train)

    proba_test = model.predict_proba(X_test)[:, 1]
    auc = roc_auc_score(y_test, proba_test)
    loss = log_loss(y_test, proba_test)
    logger.info("Eval — AUC: %.4f  LogLoss: %.4f", auc, loss)

    model_path = output_dir / "model.pkl"
    with model_path.open("wb") as fh:
        pickle.dump(model, fh)
    logger.info("Model saved: %s", model_path)

    metadata = {
        "seasons": seasons,
        "season_count": len(seasons),
        "total_plays": len(features_df),
        "train_plays": len(train_df),
        "test_plays": len(test_df),
        "train_games": int(train_df["game_id"].nunique()),
        "test_games": int(test_df["game_id"].nunique()),
        "feature_names": FEATURE_NAMES,
        "model_params": _XGBOOST_PARAMS,
        "eval": {"roc_auc": round(auc, 6), "log_loss": round(loss, 6)},
        "label": "home_team_won (1 = home wins; model.predict_proba()[0][1] = P(home wins))",
        "random_seed": RANDOM_SEED,
        "train_split": TRAIN_SPLIT,
    }
    meta_path = output_dir / "training_metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2))
    logger.info("Metadata saved: %s", meta_path)

    return metadata
