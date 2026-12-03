"""Tests for GET /players/{player_id}/profile."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.db import get_connection
from app.main import app
from app.mlb.stats_api import MlbPersonDetails
from app.services.player_profile import (
    clear_mlb_person_cache,
    load_mlb_person_details,
)
from tests.analytics.test_player_performance_trends import (
    _create_engine,
    _insert_game,
    _insert_game_team,
    _insert_game_type,
    _insert_player,
    _insert_player_game_batting,
    _insert_season,
    _insert_team,
    _isolated_connection,
)
from tests.api.test_player_season_batting import _insert_player_season_batting
from tests.api.test_player_season_ca_ops import _insert_player_season_ca_ops


_JUDGE_DETAILS = MlbPersonDetails(
    mlb_player_id=592450,
    full_name="Aaron Judge",
    primary_number="99",
    birth_date="1992-04-26",
    birth_city="Linden",
    birth_state_province="CA",
    birth_country="USA",
    height="6' 7\"",
    weight=282,
    current_age=34,
    mlb_debut_date="2016-08-13",
    bats="Right",
    throws="Right",
    primary_position="Outfielder",
    primary_position_abbreviation="RF",
)


@pytest.fixture(autouse=True)
def _stub_mlb_person_details(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.services.player_profile.load_mlb_person_details",
        lambda _mlb_player_id: None,
    )


@contextmanager
def _client_for_connection(connection: Connection) -> Iterator[TestClient]:
    def override_get_connection() -> Iterator[Connection]:
        yield connection

    app.dependency_overrides[get_connection] = override_get_connection
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def _insert_outcome_type(connection: Connection, code: str, name: str) -> int:
    return connection.execute(
        text(
            """
            INSERT INTO curated.outcome_type (code, name)
            VALUES (:code, :name)
            RETURNING id
            """
        ),
        {"code": code, "name": name},
    ).scalar_one()


def _insert_plate_appearance(
    connection: Connection,
    *,
    game_id: int,
    at_bat_number: int,
    batter_id: int,
    pitcher_id: int,
    batter_team_id: int,
    pitcher_team_id: int,
    outcome_type_id: int,
    p_throws: str,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO curated.plate_appearance (
                game_id,
                at_bat_number,
                batter_id,
                pitcher_id,
                batter_team_id,
                pitcher_team_id,
                inning,
                inning_topbot,
                outcome_type_id,
                stand,
                p_throws
            )
            VALUES (
                :game_id,
                :at_bat_number,
                :batter_id,
                :pitcher_id,
                :batter_team_id,
                :pitcher_team_id,
                1,
                'Top',
                :outcome_type_id,
                'R',
                :p_throws
            )
            """
        ),
        {
            "game_id": game_id,
            "at_bat_number": at_bat_number,
            "batter_id": batter_id,
            "pitcher_id": pitcher_id,
            "batter_team_id": batter_team_id,
            "pitcher_team_id": pitcher_team_id,
            "outcome_type_id": outcome_type_id,
            "p_throws": p_throws,
        },
    )


def _add_game_with_split(
    connection: Connection,
    *,
    mlb_game_pk: int,
    season_id: int,
    game_type_id: int,
    official_game_date: date,
    player_id: int,
    team_id: int,
    home_away: str,
    plate_appearances: int,
    at_bats: int,
    hits: int,
    singles: int,
) -> int:
    game_id = _insert_game(
        connection,
        mlb_game_pk=mlb_game_pk,
        season_id=season_id,
        game_type_id=game_type_id,
        official_game_date=official_game_date,
    )
    _insert_game_team(
        connection,
        game_id=game_id,
        team_id=team_id,
        home_away=home_away,
    )
    _insert_player_game_batting(
        connection,
        player_id=player_id,
        game_id=game_id,
        team_id=team_id,
        plate_appearances=plate_appearances,
        at_bats=at_bats,
        hits=hits,
        singles=singles,
    )
    return game_id


def test_profile_returns_stored_analytics_when_mlb_bio_is_unavailable() -> None:
    engine = _create_engine()

    try:
        with _isolated_connection(engine) as connection:
            player_id = _insert_player(connection, 888120101, "Ada Profile")
            team_id = _insert_team(connection, "ZPR", "Zeta Profile")
            game_type_id = _insert_game_type(connection, "ZPR", "Zeta Profile")
            season_id = _insert_season(connection, 2941)
            game_id = _add_game_with_split(
                connection,
                mlb_game_pk=920001001,
                season_id=season_id,
                game_type_id=game_type_id,
                official_game_date=date(2941, 4, 8),
                player_id=player_id,
                team_id=team_id,
                home_away="HOME",
                plate_appearances=4,
                at_bats=4,
                hits=2,
                singles=2,
            )
            _insert_player_season_batting(
                connection,
                player_id=player_id,
                season_id=season_id,
                games=1,
                plate_appearances=4,
                at_bats=4,
                hits=2,
                singles=2,
                batting_average=0.5,
                on_base_percentage=0.5,
                slugging_percentage=0.5,
                ops=1.0,
                strikeout_rate=0.0,
                walk_rate=0.0,
            )
            _insert_player_season_ca_ops(
                connection,
                player_id=player_id,
                season_id=season_id,
                plate_appearances=4,
                observed_ops=1.0,
                league_ops=0.7,
                expected_opponent_ops=0.65,
                ca_ops=1.05,
            )

            with _client_for_connection(connection) as client:
                response = client.get(
                    f"/players/{player_id}/profile",
                    params={"season_id": season_id},
                )

            assert response.status_code == 200
            payload = response.json()
            assert payload["player_id"] == player_id
            assert payload["mlb_player_id"] == 888120101
            assert payload["full_name"] == "Ada Profile"
            assert payload["headshot_url"] == (
                "https://img.mlbstatic.com/mlb-photos/image/upload/"
                "d_people:generic:headshot:67:current.png/"
                "w_213,q_auto:best/v1/people/888120101/headshot/67/current"
            )
            assert payload["season_id"] == season_id
            assert payload["season_year"] == 2941
            assert payload["team_id"] == team_id
            assert payload["team_name"] == "Zeta Profile"
            assert payload["biography"]["available"] is False
            assert payload["biography"]["summary"] is None
            assert payload["season_batting"]["ops"] == pytest.approx(1.0)
            assert payload["ca_ops"]["ca_ops"] == pytest.approx(1.05)
            assert payload["home_away_splits"][0]["label"] == "Home"
            assert payload["home_away_splits"][0]["ops"] == pytest.approx(1.0)
            assert payload["vs_pitcher_hand_splits"] == []
            assert payload["games"][0]["game_id"] == game_id
    finally:
        engine.dispose()


def test_profile_includes_mlb_biography_when_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _create_engine()
    monkeypatch.setattr(
        "app.services.player_profile.load_mlb_person_details",
        lambda _mlb_player_id: _JUDGE_DETAILS,
    )

    try:
        with _isolated_connection(engine) as connection:
            player_id = _insert_player(connection, 592450, "Aaron Judge")
            season_id = _insert_season(connection, 2942)

            with _client_for_connection(connection) as client:
                response = client.get(
                    f"/players/{player_id}/profile",
                    params={"season_id": season_id},
                )

            assert response.status_code == 200
            payload = response.json()
            biography = payload["biography"]
            assert biography["available"] is True
            assert biography["primary_number"] == "99"
            assert biography["birth_date"] == "1992-04-26"
            assert biography["birth_place"] == "Linden, CA, USA"
            assert biography["height"] == "6' 7\""
            assert biography["weight"] == 282
            assert biography["current_age"] == 34
            assert biography["mlb_debut_date"] == "2016-08-13"
            assert biography["bats"] == "Right"
            assert biography["throws"] == "Right"
            assert biography["primary_position"] == "Outfielder"
            assert biography["primary_position_abbreviation"] == "RF"
            assert biography["summary"] == (
                "Aaron Judge is an outfielder who bats right and throws "
                "right. Aaron Judge was born 1992-04-26 in Linden, CA, USA. "
                "Listed at 6' 7\", 282 pounds; MLB debut 2016-08-13."
            )
            assert payload["season_batting"]["ops"] is None
            assert payload["ca_ops"]["ca_ops"] is None
            assert payload["games"] == []
    finally:
        engine.dispose()


def test_unknown_player_returns_404() -> None:
    engine = _create_engine()

    try:
        with _isolated_connection(engine) as connection:
            with _client_for_connection(connection) as client:
                response = client.get(
                    "/players/9000000001/profile",
                    params={"season_id": 1},
                )

            assert response.status_code == 404
            assert response.json() == {"detail": "Player not found"}
    finally:
        engine.dispose()


def test_home_away_and_vs_hand_splits_use_stored_outcomes() -> None:
    engine = _create_engine()

    try:
        with _isolated_connection(engine) as connection:
            player_id = _insert_player(connection, 888120201, "Ada Splits")
            pitcher_id = _insert_player(connection, 888120202, "Pat Pitcher")
            team_id = _insert_team(connection, "ZPS", "Zeta Splits")
            pitcher_team_id = _insert_team(connection, "ZPT", "Zeta Throwers")
            game_type_id = _insert_game_type(connection, "ZPS", "Zeta Splits")
            season_id = _insert_season(connection, 2943)
            home_game_id = _add_game_with_split(
                connection,
                mlb_game_pk=920002001,
                season_id=season_id,
                game_type_id=game_type_id,
                official_game_date=date(2943, 4, 8),
                player_id=player_id,
                team_id=team_id,
                home_away="HOME",
                plate_appearances=4,
                at_bats=4,
                hits=4,
                singles=4,
            )
            away_game_id = _add_game_with_split(
                connection,
                mlb_game_pk=920002002,
                season_id=season_id,
                game_type_id=game_type_id,
                official_game_date=date(2943, 4, 9),
                player_id=player_id,
                team_id=team_id,
                home_away="AWAY",
                plate_appearances=4,
                at_bats=4,
                hits=0,
                singles=0,
            )
            single_id = _insert_outcome_type(connection, "single", "Single")
            strikeout_id = _insert_outcome_type(
                connection,
                "strikeout",
                "Strikeout",
            )
            _insert_plate_appearance(
                connection,
                game_id=home_game_id,
                at_bat_number=1,
                batter_id=player_id,
                pitcher_id=pitcher_id,
                batter_team_id=team_id,
                pitcher_team_id=pitcher_team_id,
                outcome_type_id=single_id,
                p_throws="L",
            )
            _insert_plate_appearance(
                connection,
                game_id=away_game_id,
                at_bat_number=1,
                batter_id=player_id,
                pitcher_id=pitcher_id,
                batter_team_id=team_id,
                pitcher_team_id=pitcher_team_id,
                outcome_type_id=strikeout_id,
                p_throws="R",
            )

            with _client_for_connection(connection) as client:
                response = client.get(
                    f"/players/{player_id}/profile",
                    params={"season_id": season_id},
                )

            assert response.status_code == 200
            payload = response.json()
            home, away = payload["home_away_splits"]
            assert home["label"] == "Home"
            assert home["games"] == 1
            assert home["hits"] == 4
            assert home["ops"] == pytest.approx(2.0)
            assert away["label"] == "Away"
            assert away["games"] == 1
            assert away["hits"] == 0
            assert away["ops"] == pytest.approx(0.0)
            vs_left, vs_right = payload["vs_pitcher_hand_splits"]
            assert vs_left["label"] == "vs LHP"
            assert vs_left["plate_appearances"] == 1
            assert vs_left["hits"] == 1
            assert vs_left["ops"] == pytest.approx(2.0)
            assert vs_right["label"] == "vs RHP"
            assert vs_right["plate_appearances"] == 1
            assert vs_right["strikeouts"] == 1
            assert vs_right["ops"] == pytest.approx(0.0)
    finally:
        engine.dispose()


def test_null_rate_values_remain_null() -> None:
    engine = _create_engine()

    try:
        with _isolated_connection(engine) as connection:
            player_id = _insert_player(connection, 888120301, "Ada Null Rates")
            team_id = _insert_team(connection, "ZPN", "Zeta Null")
            game_type_id = _insert_game_type(connection, "ZPN", "Zeta Null")
            season_id = _insert_season(connection, 2944)
            _add_game_with_split(
                connection,
                mlb_game_pk=920003001,
                season_id=season_id,
                game_type_id=game_type_id,
                official_game_date=date(2944, 4, 8),
                player_id=player_id,
                team_id=team_id,
                home_away="HOME",
                plate_appearances=1,
                at_bats=0,
                hits=0,
                singles=0,
            )
            _insert_player_season_batting(
                connection,
                player_id=player_id,
                season_id=season_id,
                games=1,
                plate_appearances=1,
                at_bats=0,
                hits=0,
                singles=0,
                sacrifice_bunts=1,
            )

            with _client_for_connection(connection) as client:
                response = client.get(
                    f"/players/{player_id}/profile",
                    params={"season_id": season_id},
                )

            assert response.status_code == 200
            payload = response.json()
            assert payload["season_batting"]["batting_average"] is None
            assert payload["season_batting"]["ops"] is None
            assert payload["home_away_splits"][0]["batting_average"] is None
            assert payload["home_away_splits"][0]["ops"] is None
    finally:
        engine.dispose()


def test_profile_does_not_manage_transactions() -> None:
    engine = _create_engine()

    try:
        with _isolated_connection(engine) as connection:
            player_id = _insert_player(connection, 888120401, "Ada Readonly")
            season_id = _insert_season(connection, 2945)
            connection.commit = MagicMock()
            connection.rollback = MagicMock()
            connection.begin = MagicMock()

            with _client_for_connection(connection) as client:
                response = client.get(
                    f"/players/{player_id}/profile",
                    params={"season_id": season_id},
                )

            assert response.status_code == 200
            connection.commit.assert_not_called()
            connection.rollback.assert_not_called()
            connection.begin.assert_not_called()
    finally:
        engine.dispose()


def test_invalid_player_id_and_season_id_return_422() -> None:
    engine = _create_engine()

    try:
        with _isolated_connection(engine) as connection:
            with _client_for_connection(connection) as client:
                invalid_player = client.get(
                    "/players/0/profile",
                    params={"season_id": 1},
                )
                invalid_season = client.get(
                    "/players/1/profile",
                    params={"season_id": 0},
                )
                missing_season = client.get("/players/1/profile")

            assert invalid_player.status_code == 422
            assert invalid_season.status_code == 422
            assert missing_season.status_code == 422
    finally:
        engine.dispose()


def test_mlb_loader_caches_failures_without_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"count": 0}

    def boom(_mlb_player_id: int) -> MlbPersonDetails:
        calls["count"] += 1
        raise TimeoutError

    monkeypatch.setattr(
        "app.services.player_profile.fetch_mlb_person_details",
        boom,
    )
    clear_mlb_person_cache()
    try:
        assert load_mlb_person_details(592450) is None
        assert load_mlb_person_details(592450) is None
        assert calls["count"] == 1
    finally:
        clear_mlb_person_cache()
