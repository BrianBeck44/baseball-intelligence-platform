"""Compose a player profile from stored analytics and optional MLB bio."""

from __future__ import annotations

import time
from collections.abc import Callable

from sqlalchemy.engine import Connection

from app.analytics.player_profile_data import (
    PlayerProfileSplitCounts,
    get_curated_player,
    get_home_away_batting_splits,
    get_primary_season_team,
    get_vs_pitcher_hand_splits,
)
from app.api.schemas import (
    PlayerProfileBiography,
    PlayerProfileBattingSplit,
    PlayerProfileResponse,
)
from app.mlb.stats_api import (
    MlbPersonDetails,
    MlbStatsApiError,
    fetch_mlb_person_details,
    mlb_headshot_url,
)
from app.services.player_games import (
    PlayerNotFoundError,
    get_player_game_history,
)
from app.services.player_season_batting import get_player_season_batting_response
from app.services.player_season_ca_ops import get_player_season_ca_ops_response

_MLB_PERSON_CACHE_TTL_SECONDS = 6 * 60 * 60
_PROFILE_GAME_LIMIT = 200
_HOME_AWAY_LABELS = {"HOME": "Home", "AWAY": "Away"}
_PITCHER_HAND_LABELS = {"L": "vs LHP", "R": "vs RHP"}

_mlb_person_cache: dict[int, tuple[float, MlbPersonDetails | None]] = {}

MlbPersonLoader = Callable[[int], MlbPersonDetails | None]


def clear_mlb_person_cache() -> None:
    """Drop cached MLB person lookups. Used by tests."""
    _mlb_person_cache.clear()


def load_mlb_person_details(mlb_player_id: int) -> MlbPersonDetails | None:
    """Return cached MLB biographical details, or None if unavailable.

    Failures and timeouts are cached so a down Stats API is not retried
    on every profile request.
    """
    now = time.monotonic()
    cached = _mlb_person_cache.get(mlb_player_id)
    if cached is not None and cached[0] > now:
        return cached[1]

    try:
        details = fetch_mlb_person_details(mlb_player_id)
    except (OSError, MlbStatsApiError, ValueError):
        details = None

    _mlb_person_cache[mlb_player_id] = (
        now + _MLB_PERSON_CACHE_TTL_SECONDS,
        details,
    )
    return details


def get_player_profile_response(
    connection: Connection,
    *,
    player_id: int,
    season_id: int,
    mlb_person_loader: MlbPersonLoader | None = None,
) -> PlayerProfileResponse:
    """Return one player's profile for a season, or raise if unknown.

    Season batting, CA-OPS, and game history come from existing
    services. MLB biography is optional and never fails the profile.
    The caller owns the transaction.
    """
    player = get_curated_player(connection, player_id)
    if player is None:
        raise PlayerNotFoundError(f"Player {player_id} was not found.")

    loader = mlb_person_loader or load_mlb_person_details
    mlb_details = loader(player.mlb_player_id)
    season_batting = get_player_season_batting_response(
        connection,
        player_id=player_id,
        season_id=season_id,
    )
    ca_ops = get_player_season_ca_ops_response(
        connection,
        player_id=player_id,
        season_id=season_id,
    )
    history = get_player_game_history(
        connection,
        player_id=player_id,
        season_id=season_id,
        limit=_PROFILE_GAME_LIMIT,
    )
    team = get_primary_season_team(
        connection,
        player_id=player_id,
        season_id=season_id,
    )
    home_away = get_home_away_batting_splits(
        connection,
        player_id=player_id,
        season_id=season_id,
    )
    vs_hand = get_vs_pitcher_hand_splits(
        connection,
        player_id=player_id,
        season_id=season_id,
    )

    return PlayerProfileResponse(
        player_id=player.player_id,
        mlb_player_id=player.mlb_player_id,
        full_name=player.full_name,
        headshot_url=mlb_headshot_url(player.mlb_player_id),
        season_id=season_id,
        season_year=season_batting.season_year,
        team_id=None if team is None else team.team_id,
        team_name=None if team is None else team.team_name,
        biography=_biography(player.full_name, mlb_details),
        season_batting=season_batting,
        ca_ops=ca_ops,
        home_away_splits=_labeled_splits(home_away, _HOME_AWAY_LABELS),
        vs_pitcher_hand_splits=_labeled_splits(vs_hand, _PITCHER_HAND_LABELS),
        games=history.games,
    )


def _biography(
    full_name: str,
    details: MlbPersonDetails | None,
) -> PlayerProfileBiography:
    if details is None:
        return PlayerProfileBiography(
            available=False,
            primary_number=None,
            birth_date=None,
            birth_place=None,
            height=None,
            weight=None,
            current_age=None,
            mlb_debut_date=None,
            bats=None,
            throws=None,
            primary_position=None,
            primary_position_abbreviation=None,
            summary=None,
        )

    birth_place = _birth_place(details)
    return PlayerProfileBiography(
        available=True,
        primary_number=details.primary_number,
        birth_date=details.birth_date,
        birth_place=birth_place,
        height=details.height,
        weight=details.weight,
        current_age=details.current_age,
        mlb_debut_date=details.mlb_debut_date,
        bats=details.bats,
        throws=details.throws,
        primary_position=details.primary_position,
        primary_position_abbreviation=details.primary_position_abbreviation,
        summary=_biography_summary(full_name, details, birth_place),
    )


def _birth_place(details: MlbPersonDetails) -> str | None:
    parts = [
        part
        for part in (
            details.birth_city,
            details.birth_state_province,
            details.birth_country,
        )
        if part
    ]
    if not parts:
        return None
    return ", ".join(parts)


def _biography_summary(
    full_name: str,
    details: MlbPersonDetails,
    birth_place: str | None,
) -> str | None:
    sentences: list[str] = []
    position = details.primary_position
    if position and details.bats and details.throws:
        sentences.append(
            f"{full_name} is {_indefinite_article(position)} "
            f"{position.lower()} who bats {details.bats.lower()} and "
            f"throws {details.throws.lower()}."
        )
    elif position:
        sentences.append(
            f"{full_name} is {_indefinite_article(position)} "
            f"{position.lower()}."
        )
    elif details.bats and details.throws:
        sentences.append(
            f"{full_name} bats {details.bats.lower()} and throws "
            f"{details.throws.lower()}."
        )

    if details.birth_date and birth_place:
        sentences.append(
            f"{full_name} was born {details.birth_date} in {birth_place}."
        )
    elif details.birth_date:
        sentences.append(f"{full_name} was born {details.birth_date}.")
    elif birth_place:
        sentences.append(f"{full_name} was born in {birth_place}.")

    listed: list[str] = []
    if details.height:
        listed.append(details.height)
    if details.weight is not None:
        listed.append(f"{details.weight} pounds")
    if listed and details.mlb_debut_date:
        sentences.append(
            f"Listed at {', '.join(listed)}; MLB debut "
            f"{details.mlb_debut_date}."
        )
    elif listed:
        sentences.append(f"Listed at {', '.join(listed)}.")
    elif details.mlb_debut_date:
        sentences.append(f"MLB debut {details.mlb_debut_date}.")

    if not sentences:
        return None
    return " ".join(sentences[:3])


def _indefinite_article(noun: str) -> str:
    if noun and noun[0].lower() in "aeiou":
        return "an"
    return "a"


def _labeled_splits(
    splits: list[PlayerProfileSplitCounts],
    labels: dict[str, str],
) -> list[PlayerProfileBattingSplit]:
    labeled: list[PlayerProfileBattingSplit] = []
    for split in splits:
        label = labels.get(split.split)
        if label is None:
            continue
        labeled.append(
            PlayerProfileBattingSplit(
                label=label,
                games=split.games,
                plate_appearances=split.plate_appearances,
                at_bats=split.at_bats,
                hits=split.hits,
                singles=split.singles,
                doubles=split.doubles,
                triples=split.triples,
                home_runs=split.home_runs,
                walks=split.walks,
                hit_by_pitch=split.hit_by_pitch,
                strikeouts=split.strikeouts,
                sacrifice_flies=split.sacrifice_flies,
                sacrifice_bunts=split.sacrifice_bunts,
                batting_average=split.batting_average,
                on_base_percentage=split.on_base_percentage,
                slugging_percentage=split.slugging_percentage,
                ops=split.ops,
            )
        )
    return labeled
