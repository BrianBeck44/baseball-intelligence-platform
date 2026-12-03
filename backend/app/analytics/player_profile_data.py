"""Read player-profile identity, team, and batting splits from analytics."""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.engine import Connection, RowMapping

from app.analytics.player_game_batting_data import batting_increments_for


@dataclass(frozen=True)
class CuratedPlayerRecord:
    player_id: int
    mlb_player_id: int
    full_name: str


@dataclass(frozen=True)
class PlayerSeasonTeam:
    team_id: int
    team_name: str


@dataclass(frozen=True)
class PlayerProfileSplitCounts:
    split: str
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


@dataclass
class _SplitTotals:
    games: set[int] = field(default_factory=set)
    plate_appearances: int = 0
    at_bats: int = 0
    hits: int = 0
    singles: int = 0
    doubles: int = 0
    triples: int = 0
    home_runs: int = 0
    walks: int = 0
    hit_by_pitch: int = 0
    strikeouts: int = 0
    sacrifice_flies: int = 0
    sacrifice_bunts: int = 0


def get_curated_player(
    connection: Connection,
    player_id: int,
) -> CuratedPlayerRecord | None:
    """Return curated player identity including MLB person ID."""
    row = (
        connection.execute(
            text(
                """
                SELECT player_id, mlb_player_id, full_name
                FROM curated.player
                WHERE player_id = :player_id
                """
            ),
            {"player_id": player_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    return CuratedPlayerRecord(
        player_id=int(row["player_id"]),
        mlb_player_id=int(row["mlb_player_id"]),
        full_name=str(row["full_name"]),
    )


def get_primary_season_team(
    connection: Connection,
    *,
    player_id: int,
    season_id: int,
) -> PlayerSeasonTeam | None:
    """Return the team with the most batting games for one player-season."""
    row = (
        connection.execute(
            text(
                """
                SELECT
                    team.team_id,
                    team.name AS team_name
                FROM analytics.player_game_batting AS batting
                INNER JOIN curated.game AS game
                  ON game.game_id = batting.game_id
                INNER JOIN curated.team AS team
                  ON team.team_id = batting.team_id
                WHERE batting.player_id = :player_id
                  AND game.season_id = :season_id
                GROUP BY team.team_id, team.name
                ORDER BY COUNT(*) DESC, team.name, team.team_id
                LIMIT 1
                """
            ),
            {"player_id": player_id, "season_id": season_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    return PlayerSeasonTeam(
        team_id=int(row["team_id"]),
        team_name=str(row["team_name"]),
    )


def get_home_away_batting_splits(
    connection: Connection,
    *,
    player_id: int,
    season_id: int,
) -> list[PlayerProfileSplitCounts]:
    """Return home and away batting totals from stored game batting.

    Rates use the same formulas as season batting. Empty splits are omitted.
    The caller owns the transaction.
    """
    rows = (
        connection.execute(
            text(
                """
                SELECT
                    game_team.home_away AS split,
                    COUNT(*) AS games,
                    COALESCE(SUM(batting.plate_appearances), 0)
                      AS plate_appearances,
                    COALESCE(SUM(batting.at_bats), 0) AS at_bats,
                    COALESCE(SUM(batting.hits), 0) AS hits,
                    COALESCE(SUM(batting.singles), 0) AS singles,
                    COALESCE(SUM(batting.doubles), 0) AS doubles,
                    COALESCE(SUM(batting.triples), 0) AS triples,
                    COALESCE(SUM(batting.home_runs), 0) AS home_runs,
                    COALESCE(SUM(batting.walks), 0) AS walks,
                    COALESCE(SUM(batting.hit_by_pitch), 0) AS hit_by_pitch,
                    COALESCE(SUM(batting.strikeouts), 0) AS strikeouts,
                    COALESCE(SUM(batting.sacrifice_flies), 0)
                      AS sacrifice_flies,
                    COALESCE(SUM(batting.sacrifice_bunts), 0)
                      AS sacrifice_bunts
                FROM analytics.player_game_batting AS batting
                INNER JOIN curated.game AS game
                  ON game.game_id = batting.game_id
                INNER JOIN curated.game_team AS game_team
                  ON game_team.game_id = batting.game_id
                 AND game_team.team_id = batting.team_id
                WHERE batting.player_id = :player_id
                  AND game.season_id = :season_id
                  AND game_team.home_away IN ('HOME', 'AWAY')
                GROUP BY game_team.home_away
                ORDER BY CASE game_team.home_away
                    WHEN 'HOME' THEN 0
                    ELSE 1
                END
                """
            ),
            {"player_id": player_id, "season_id": season_id},
        )
        .mappings()
        .all()
    )
    return [_split_from_row(row) for row in rows]


def get_vs_pitcher_hand_splits(
    connection: Connection,
    *,
    player_id: int,
    season_id: int,
) -> list[PlayerProfileSplitCounts]:
    """Return vs-LHP and vs-RHP batting totals from plate appearances.

    Counting statistics reuse ``batting_increments_for``. Unmapped
    outcomes are skipped. Empty splits are omitted. The caller owns the
    transaction.
    """
    rows = connection.execute(
        text(
            """
            SELECT
                plate_appearance.p_throws AS split,
                plate_appearance.game_id,
                outcome_type.code AS outcome_code
            FROM curated.plate_appearance AS plate_appearance
            INNER JOIN curated.game AS game
              ON game.game_id = plate_appearance.game_id
            LEFT JOIN curated.outcome_type AS outcome_type
              ON outcome_type.id = plate_appearance.outcome_type_id
            WHERE plate_appearance.batter_id = :player_id
              AND game.season_id = :season_id
              AND plate_appearance.p_throws IN ('L', 'R')
            ORDER BY plate_appearance.p_throws, plate_appearance.game_id
            """
        ),
        {"player_id": player_id, "season_id": season_id},
    ).mappings()

    totals: dict[str, _SplitTotals] = {}
    for row in rows:
        split = str(row["split"])
        try:
            increments = batting_increments_for(row["outcome_code"])
        except ValueError:
            continue
        current = totals.get(split)
        if current is None:
            current = _SplitTotals()
            totals[split] = current
        current.games.add(int(row["game_id"]))
        current.plate_appearances += 1
        current.at_bats += increments.at_bats
        current.hits += increments.hits
        current.singles += increments.singles
        current.doubles += increments.doubles
        current.triples += increments.triples
        current.home_runs += increments.home_runs
        current.walks += increments.walks
        current.hit_by_pitch += increments.hit_by_pitch
        current.strikeouts += increments.strikeouts
        current.sacrifice_flies += increments.sacrifice_flies
        current.sacrifice_bunts += increments.sacrifice_bunts

    ordered: list[PlayerProfileSplitCounts] = []
    for split in ("L", "R"):
        counts = totals.get(split)
        if counts is None:
            continue
        ordered.append(_split_from_totals(split, counts))
    return ordered


def _split_from_row(row: RowMapping) -> PlayerProfileSplitCounts:
    at_bats = int(row["at_bats"])
    hits = int(row["hits"])
    walks = int(row["walks"])
    hit_by_pitch = int(row["hit_by_pitch"])
    sacrifice_flies = int(row["sacrifice_flies"])
    singles = int(row["singles"])
    doubles = int(row["doubles"])
    triples = int(row["triples"])
    home_runs = int(row["home_runs"])
    plate_appearances = int(row["plate_appearances"])
    batting_average = _rate(hits, at_bats)
    on_base_percentage = _rate(
        hits + walks + hit_by_pitch,
        at_bats + walks + hit_by_pitch + sacrifice_flies,
    )
    slugging_percentage = _rate(
        _total_bases(singles, doubles, triples, home_runs),
        at_bats,
    )
    return PlayerProfileSplitCounts(
        split=str(row["split"]),
        games=int(row["games"]),
        plate_appearances=plate_appearances,
        at_bats=at_bats,
        hits=hits,
        singles=singles,
        doubles=doubles,
        triples=triples,
        home_runs=home_runs,
        walks=walks,
        hit_by_pitch=hit_by_pitch,
        strikeouts=int(row["strikeouts"]),
        sacrifice_flies=sacrifice_flies,
        sacrifice_bunts=int(row["sacrifice_bunts"]),
        batting_average=batting_average,
        on_base_percentage=on_base_percentage,
        slugging_percentage=slugging_percentage,
        ops=_ops(on_base_percentage, slugging_percentage),
    )


def _split_from_totals(
    split: str,
    counts: _SplitTotals,
) -> PlayerProfileSplitCounts:
    batting_average = _rate(counts.hits, counts.at_bats)
    on_base_percentage = _rate(
        counts.hits + counts.walks + counts.hit_by_pitch,
        counts.at_bats
        + counts.walks
        + counts.hit_by_pitch
        + counts.sacrifice_flies,
    )
    slugging_percentage = _rate(
        _total_bases(
            counts.singles,
            counts.doubles,
            counts.triples,
            counts.home_runs,
        ),
        counts.at_bats,
    )
    return PlayerProfileSplitCounts(
        split=split,
        games=len(counts.games),
        plate_appearances=counts.plate_appearances,
        at_bats=counts.at_bats,
        hits=counts.hits,
        singles=counts.singles,
        doubles=counts.doubles,
        triples=counts.triples,
        home_runs=counts.home_runs,
        walks=counts.walks,
        hit_by_pitch=counts.hit_by_pitch,
        strikeouts=counts.strikeouts,
        sacrifice_flies=counts.sacrifice_flies,
        sacrifice_bunts=counts.sacrifice_bunts,
        batting_average=batting_average,
        on_base_percentage=on_base_percentage,
        slugging_percentage=slugging_percentage,
        ops=_ops(on_base_percentage, slugging_percentage),
    )


def _total_bases(
    singles: int,
    doubles: int,
    triples: int,
    home_runs: int,
) -> int:
    return singles + (2 * doubles) + (3 * triples) + (4 * home_runs)


def _ops(
    on_base_percentage: float | None,
    slugging_percentage: float | None,
) -> float | None:
    if on_base_percentage is None or slugging_percentage is None:
        return None
    return on_base_percentage + slugging_percentage


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator
