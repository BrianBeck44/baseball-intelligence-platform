"""Pydantic response models for the FastAPI application."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict


class PlayerGameRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    game_id: int
    team_id: int
    game_date: date
    season_game_number: int
    plate_appearances: int
    rolling_14_ops: float | None
    season_ops: float | None
    ops_difference: float | None


class PlayerGameHistoryResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    player_id: int
    player_name: str
    season_id: int
    games: list[PlayerGameRecord]


class SeasonRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    season_id: int
    season_year: int


class SeasonListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    seasons: list[SeasonRecord]


class TeamRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    team_id: int
    name: str


class TeamListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    teams: list[TeamRecord]


class PlayerOption(BaseModel):
    model_config = ConfigDict(frozen=True)

    player_id: int
    full_name: str


class PlayerListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    players: list[PlayerOption]


class PlayerSeasonBattingResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    player_id: int
    full_name: str
    season_id: int
    season_year: int | None
    games: int | None
    plate_appearances: int | None
    at_bats: int | None
    hits: int | None
    singles: int | None
    doubles: int | None
    triples: int | None
    home_runs: int | None
    walks: int | None
    hit_by_pitch: int | None
    strikeouts: int | None
    sacrifice_flies: int | None
    sacrifice_bunts: int | None
    batting_average: float | None
    on_base_percentage: float | None
    slugging_percentage: float | None
    ops: float | None
    strikeout_rate: float | None
    walk_rate: float | None


class PlayerSeasonCaOpsResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    player_id: int
    full_name: str
    season_id: int
    season_year: int | None
    plate_appearances: int | None
    observed_ops: float | None
    league_ops: float | None
    expected_opponent_ops: float | None
    ca_ops: float | None


class SeasonCaOpsAnalyticsResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    season_id: int
    season_year: int | None
    players: list[PlayerSeasonCaOpsResponse]


class PlayerProfileBiography(BaseModel):
    model_config = ConfigDict(frozen=True)

    available: bool
    primary_number: str | None
    birth_date: str | None
    birth_place: str | None
    height: str | None
    weight: int | None
    current_age: int | None
    mlb_debut_date: str | None
    bats: str | None
    throws: str | None
    primary_position: str | None
    primary_position_abbreviation: str | None
    summary: str | None


class PlayerProfileBattingSplit(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: str
    games: int
    plate_appearances: int
    at_bats: int
    hits: int
    singles: int
    doubles: int
    triples: int
    home_runs: int
    walks: int
    hit_by_pitch: int
    strikeouts: int
    sacrifice_flies: int
    sacrifice_bunts: int
    batting_average: float | None
    on_base_percentage: float | None
    slugging_percentage: float | None
    ops: float | None


class PlayerProfileResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    player_id: int
    mlb_player_id: int
    full_name: str
    headshot_url: str | None
    season_id: int
    season_year: int | None
    team_id: int | None
    team_name: str | None
    biography: PlayerProfileBiography
    season_batting: PlayerSeasonBattingResponse
    ca_ops: PlayerSeasonCaOpsResponse
    home_away_splits: list[PlayerProfileBattingSplit]
    vs_pitcher_hand_splits: list[PlayerProfileBattingSplit]
    games: list[PlayerGameRecord]
