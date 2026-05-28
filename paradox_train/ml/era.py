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


def determine_ot_era(season: int) -> OTEra:
    """Return the OT era in effect for a given NFL season.

    2022 is a clean cutover for all games — playoffs and regular season both
    adopted the guaranteed-possession rule that year.
    """
    if season >= 2022:
        return OTEra.CURRENT
    if season >= 2012:
        return OTEra.MODIFIED_SHORT
    return OTEra.SUDDEN_DEATH
