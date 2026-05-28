"""CLI entry point: python -m paradox_train --seasons 2010 2025 --output ./artifacts"""

import argparse
import logging
import sys
from pathlib import Path

from paradox_train.ml.train import run_training

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("paradox_train")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m paradox_train",
        description="Train an NFL win-probability XGBoost model from nflfastR play-by-play data.",
    )
    parser.add_argument(
        "--seasons",
        nargs=2,
        type=int,
        metavar=("START", "END"),
        required=True,
        help="Inclusive range of NFL seasons to train on (e.g. 2010 2025).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("./artifacts"),
        help="Directory to write model.pkl and training_metadata.json (default: ./artifacts).",
    )
    parser.add_argument(
        "--skip-seasons",
        nargs="*",
        type=int,
        default=[2020],
        metavar="SEASON",
        help="Seasons to exclude (default: 2020 — COVID-shortened season with data quality issues).",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    start, end = args.seasons
    skip = set(args.skip_seasons or [])

    if start > end:
        logger.error("START season (%d) must be <= END season (%d).", start, end)
        return 1

    seasons = [s for s in range(start, end + 1) if s not in skip]
    if not seasons:
        logger.error("No seasons to train on after applying --skip-seasons.")
        return 1

    logger.info("paradox-train starting. Seasons: %s  Output: %s", seasons, args.output)

    metadata = run_training(seasons=seasons, output_dir=args.output)

    logger.info(
        "Training complete. AUC=%.4f  LogLoss=%.4f  Plays=%d  Seasons=%d",
        metadata["eval"]["roc_auc"],
        metadata["eval"]["log_loss"],
        metadata["total_plays"],
        metadata["season_count"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
