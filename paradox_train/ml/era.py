"""OT era classification for NFL seasons.

Three regimes affect win probability in overtime:
  SUDDEN_DEATH   — pre-2012: first score wins regardless of type
  MODIFIED_SHORT — 2012-2021: first possession TD wins outright; otherwise both possess
  CURRENT        — 2022+: both teams guaranteed a possession regardless of first-drive outcome
"""

from enum import Enum


class OTEra(str, Enum):
    SUDDEN_DEATH = "SUDDEN_DEATH"
    MODIFIED_SHORT = "MODIFIED_SHORT"
    CURRENT = "CURRENT"


def determine_ot_era(season: int, week: int) -> OTEra:
    """Return the OT era in effect for a given NFL season and week.

    Playoffs adopted modified rules in 2022 (week >= 19). Regular season
    adopted them in 2022 as well, making 2022 a clean cutover for all games.
    """
    if season >= 2022:
        return OTEra.CURRENT
    if season >= 2012:
        return OTEra.MODIFIED_SHORT
    return OTEra.SUDDEN_DEATH
