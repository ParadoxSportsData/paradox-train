"""Integration smoke tests for paradox-train pipeline.

These tests validate the full pipeline using synthetic play data rather than
fetching from nfl_data_py (which requires network access and ~1GB downloads).
The synthetic data exercises:
  - OT era classification (all three eras)
  - Feature extraction (all 11 features produced, non-scrimmage plays dropped)
  - Game-based 80/20 split (no intra-game leakage)
  - Model training and artifact export
  - The 94% bug regression: down-18 at halftime must be < 0.40 (not 0.94+)

PDX-114 additions:
  - Feature count sentinel (test_feature_names_count)
  - extract_features() shape test (test_extract_features_shape)
  - Era boundary tests using single-arg determine_ot_era()
  - Feature slot semantics test (test_feature_slot_semantics)
"""

import json
import pickle
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from paradox_train.ml.era import OTEra, determine_ot_era
from paradox_train.ml.features import FEATURE_NAMES, extract_features, features_to_array
from paradox_train.ml.train import _game_based_split, run_training


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_play(
    game_id: str = "2022_01_BUF_LAR",
    season: int = 2022,
    week: int = 1,
    home_team: str = "LAR",
    posteam: str = "LAR",
    defteam: str = "BUF",
    qtr: int = 2,
    game_seconds_remaining: float = 1800.0,
    yardline_100: float = 50.0,
    down: float = 1.0,
    ydstogo: float = 10.0,
    posteam_score: float = 14.0,
    defteam_score: float = 14.0,
    home_team_won: int = 1,
) -> dict:
    return {
        "game_id": game_id,
        "season": season,
        "week": week,
        "home_team": home_team,
        "posteam": posteam,
        "defteam": defteam,
        "qtr": qtr,
        "game_seconds_remaining": game_seconds_remaining,
        "yardline_100": yardline_100,
        "down": down,
        "ydstogo": ydstogo,
        "posteam_score": posteam_score,
        "defteam_score": defteam_score,
        "home_team_won": home_team_won,
    }


# ---------------------------------------------------------------------------
# PDX-93: OT Era Classification
# ---------------------------------------------------------------------------

def test_era_sudden_death():
    assert determine_ot_era(2011) == OTEra.SUDDEN_DEATH


def test_era_modified():
    assert determine_ot_era(2015) == OTEra.MODIFIED_SHORT


def test_era_current():
    assert determine_ot_era(2022) == OTEra.CURRENT
    assert determine_ot_era(2024) == OTEra.CURRENT


def test_era_boundary_2012():
    assert determine_ot_era(2011) == OTEra.SUDDEN_DEATH
    assert determine_ot_era(2012) == OTEra.MODIFIED_SHORT


def test_era_boundary_2022():
    assert determine_ot_era(2021) == OTEra.MODIFIED_SHORT
    assert determine_ot_era(2022) == OTEra.CURRENT


# ---------------------------------------------------------------------------
# PDX-114: Regression tests — feature pipeline contract
# ---------------------------------------------------------------------------

def test_feature_names_count():
    """Sentinel: fails immediately if FEATURE_NAMES grows or shrinks."""
    assert len(FEATURE_NAMES) == 11, (
        f"Expected 11 features, got {len(FEATURE_NAMES)}: {FEATURE_NAMES}"
    )


def test_extract_features_shape():
    """extract_features() on a single valid play produces a (1, 11) feature array."""
    df = pd.DataFrame([_make_play()])
    result = extract_features(df)
    X, _ = features_to_array(result)
    assert X.shape == (1, 11), f"Expected (1, 11), got {X.shape}"


def test_era_pre_2012():
    assert determine_ot_era(season=2011) == OTEra.SUDDEN_DEATH


def test_era_boundary_2012_single_arg():
    assert determine_ot_era(season=2012) == OTEra.MODIFIED_SHORT


def test_era_boundary_2022_single_arg():
    assert determine_ot_era(season=2022) == OTEra.CURRENT


def test_feature_slot_semantics():
    """Feature vector slots match the declared FEATURE_NAMES order.

    Builds a play with known values and checks each slot directly so that
    any reordering in extract_features() is caught at test time.
    """
    play = _make_play(
        season=2024,
        week=1,
        home_team="LAR",
        posteam="LAR",   # home possession
        defteam="BUF",
        qtr=2,           # regulation — not in OT
        game_seconds_remaining=1800.0,
        yardline_100=50.0,
        down=2.0,
        ydstogo=10.0,
        posteam_score=21.0,
        defteam_score=14.0,
    )
    df = pd.DataFrame([play])
    result = extract_features(df)
    X, _ = features_to_array(result)

    # Slot 0: score_differential = posteam_score - defteam_score = 21 - 14 = 7
    assert X[0][0] == 7.0, f"Slot 0 (score_differential): expected 7.0, got {X[0][0]}"
    # Slot 1: seconds_remaining = game_seconds_remaining = 1800
    assert X[0][1] == 1800.0, f"Slot 1 (seconds_remaining): expected 1800.0, got {X[0][1]}"
    # Slot 2: yardline_100 = 50
    assert X[0][2] == 50.0, f"Slot 2 (yardline_100): expected 50.0, got {X[0][2]}"
    # Slot 3: down = 2
    assert X[0][3] == 2.0, f"Slot 3 (down): expected 2.0, got {X[0][3]}"
    # Slot 4: ydstogo = 10
    assert X[0][4] == 10.0, f"Slot 4 (ydstogo): expected 10.0, got {X[0][4]}"
    # Slot 5: is_home_possession = 1 (posteam == home_team)
    assert X[0][5] == 1.0, f"Slot 5 (is_home_possession): expected 1.0, got {X[0][5]}"
    # Slots 6-7: OT flags — 0 (not in OT, qtr=2)
    assert X[0][6] == 0.0, f"Slot 6 (is_sudden_death_active): expected 0.0, got {X[0][6]}"
    assert X[0][7] == 0.0, f"Slot 7 (is_modified_ot_active): expected 0.0, got {X[0][7]}"
    # Slots 8-9: era era flags — 2024 is CURRENT, so sudden_death_era=0, modified_era=0
    assert X[0][8] == 0.0, f"Slot 8 (is_sudden_death_era): expected 0.0, got {X[0][8]}"
    assert X[0][9] == 0.0, f"Slot 9 (is_modified_era): expected 0.0, got {X[0][9]}"
    # Slot 10: is_current_era = 1 (season 2024)
    assert X[0][10] == 1.0, f"Slot 10 (is_current_era): expected 1.0, got {X[0][10]}"


# ---------------------------------------------------------------------------
# PDX-94: Feature Extraction
# ---------------------------------------------------------------------------

def test_extract_features_produces_all_feature_columns():
    df = pd.DataFrame([_make_play()])
    result = extract_features(df)
    for col in FEATURE_NAMES:
        assert col in result.columns, f"Missing feature column: {col}"


def test_extract_features_drops_non_scrimmage_plays():
    plays = [
        _make_play(down=1.0),
        _make_play(down=float("nan")),  # kickoff / marker
        _make_play(down=0.0),           # non-scrimmage
    ]
    df = pd.DataFrame(plays)
    result = extract_features(df)
    assert len(result) == 1


def test_extract_features_home_possession_flag():
    play = _make_play(home_team="LAR", posteam="LAR")
    df = pd.DataFrame([play])
    result = extract_features(df)
    assert result["is_home_possession"].iloc[0] == 1

    play_away = _make_play(home_team="LAR", posteam="BUF")
    df2 = pd.DataFrame([play_away])
    result2 = extract_features(df2)
    assert result2["is_home_possession"].iloc[0] == 0


def test_extract_features_score_differential():
    play = _make_play(posteam_score=21.0, defteam_score=14.0)
    df = pd.DataFrame([play])
    result = extract_features(df)
    assert result["score_differential"].iloc[0] == 7


def test_extract_features_era_flags_current():
    play = _make_play(season=2024, week=5, qtr=2)
    df = pd.DataFrame([play])
    result = extract_features(df)
    assert result["is_current_era"].iloc[0] == 1
    assert result["is_modified_era"].iloc[0] == 0
    assert result["is_sudden_death_era"].iloc[0] == 0
    assert result["is_sudden_death_active"].iloc[0] == 0
    assert result["is_modified_ot_active"].iloc[0] == 0


def test_extract_features_ot_flags():
    # Modified era OT play
    play = _make_play(season=2018, week=3, qtr=5)
    df = pd.DataFrame([play])
    result = extract_features(df)
    assert result["is_modified_ot_active"].iloc[0] == 1
    assert result["is_sudden_death_active"].iloc[0] == 0


# ---------------------------------------------------------------------------
# PDX-95: Game-Based Split
# ---------------------------------------------------------------------------

def test_game_based_split_no_leakage():
    plays = []
    for i in range(20):
        for _ in range(50):
            plays.append(_make_play(game_id=f"2022_01_GAME{i:02d}"))
    df = pd.DataFrame(plays)
    df["game_id"] = [p["game_id"] for p in plays]

    feat_df = extract_features(df)
    train, test = _game_based_split(feat_df)

    train_games = set(train["game_id"])
    test_games = set(test["game_id"])
    assert train_games.isdisjoint(test_games), "Train/test game overlap detected"


# ---------------------------------------------------------------------------
# PDX-97: Artifact export + 94% bug regression
# ---------------------------------------------------------------------------

def _build_synthetic_seasons() -> pd.DataFrame:
    """Generate synthetic play data for 30 fake games across seasons 2010-2024."""
    rng = np.random.default_rng(42)
    records = []
    game_num = 0

    for season in [2010, 2015, 2022, 2024]:
        for g in range(8):
            home = "LAR"
            away = "BUF"
            home_won = int(rng.integers(0, 2))
            gid = f"{season}_01_FAKE{game_num:03d}"
            game_num += 1

            for _ in range(60):
                qtr = int(rng.integers(1, 5))
                records.append({
                    "game_id": gid,
                    "season": season,
                    "week": 1,
                    "home_team": home,
                    "posteam": home if rng.random() > 0.5 else away,
                    "defteam": away if rng.random() > 0.5 else home,
                    "qtr": qtr,
                    "game_seconds_remaining": float(rng.integers(10, 3590)),
                    "yardline_100": float(rng.integers(1, 99)),
                    "down": float(rng.integers(1, 5)),
                    "ydstogo": float(rng.integers(1, 30)),
                    "posteam_score": float(rng.integers(0, 42)),
                    "defteam_score": float(rng.integers(0, 42)),
                    "home_team_won": home_won,
                })

    return pd.DataFrame(records)


def test_run_training_produces_artifacts():
    synthetic = _build_synthetic_seasons()
    feat_df = extract_features(synthetic)

    with tempfile.TemporaryDirectory() as tmpdir:
        output = Path(tmpdir)

        # Monkey-patch _load_seasons to return synthetic data
        import paradox_train.ml.train as train_module
        orig = train_module._load_seasons
        train_module._load_seasons = lambda seasons: synthetic

        try:
            metadata = run_training(seasons=[2022], output_dir=output)
        finally:
            train_module._load_seasons = orig

        assert (output / "model.pkl").exists(), "model.pkl not produced"
        assert (output / "training_metadata.json").exists(), "training_metadata.json not produced"

        meta = json.loads((output / "training_metadata.json").read_text())
        assert "eval" in meta
        assert "roc_auc" in meta["eval"]
        assert meta["feature_names"] == FEATURE_NAMES


def test_regression_down18_q2_below_40_percent():
    """94% bug regression: a team down 18 at halftime must not show ~94% WP.

    Uses the model.pkl from paradox-predict. The current model was trained on
    paradox-platform's feature set (11 features, specific order).

    Feature order (paradox-platform convention):
      score_differential, seconds_remaining, yardline_100, down, ydstogo,
      is_home_possession, is_sudden_death_era, is_modified_era,
      is_modified_short_era, is_guaranteed_era, is_sudden_death_active

    NOTE: This test will SKIP if paradox-predict has not yet received a
    multi-season model. The full paradox-train retrain is needed to fix the bug.
    """
    import pickle

    model_path = Path("/Users/athatcher/Documents/at-proj/paradox-predict/ml/model.pkl")
    if not model_path.exists():
        pytest.skip("paradox-predict model.pkl not found — skipping regression test")

    with model_path.open("rb") as fh:
        model = pickle.load(fh)

    # Platform feature order — 2024 regular season: OT era = MODIFIED_SHORT
    X = np.array([[
        -18,   # score_differential (home down 18)
        1800,  # seconds_remaining (3600-1800=1800 left at halftime)
        75,    # yardline_100 (own 25-yard line)
        1,     # down
        10,    # ydstogo
        1,     # is_home_possession (home team has ball)
        0,     # is_sudden_death_era (2024 is not sudden-death era)
        0,     # is_modified_era (2024 is not 2012-2016 modified era)
        1,     # is_modified_short_era (2024 regular season = MODIFIED_SHORT)
        0,     # is_guaranteed_era (not playoffs)
        0,     # is_sudden_death_active (not in OT)
    ]], dtype=np.float32)

    wp = float(model.predict_proba(X)[0][1])
    # Trained on 2011 only → shows ~97% (bug). Multi-season training → should be < 0.25.
    # This test will fail until paradox-train produces a proper multi-season model.pkl.
    assert wp < 0.40, (
        f"94% bug regression: home team down 18 at halftime shows WP={wp:.1%} "
        f"(expected < 40%). Run paradox-train to produce a multi-season model.pkl "
        f"and copy to paradox-predict/ml/model.pkl."
    )
