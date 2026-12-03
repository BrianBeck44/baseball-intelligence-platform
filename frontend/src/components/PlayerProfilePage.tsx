import { FormEvent, useEffect, useRef, useState } from "react";

import { fetchPlayers, fetchSeasons, fetchTeams } from "../api/lookups";
import { fetchPlayerProfile, PlayerProfileApiError } from "../api/playerProfile";
import { ApiError, isAbortError } from "../api/http";
import type {
  PlayerOption,
  SeasonOption,
  TeamOption,
} from "../types/lookups";
import type {
  PlayerProfile,
  PlayerProfileBattingSplit,
} from "../types/playerProfile";
import { PerformanceOverTimeChart } from "./PerformanceOverTimeChart";
import { SearchableSelect } from "./SearchableSelect";
import { ThemeToggle } from "./ThemeToggle";

const ALL_TEAMS = "all";

const CA_OPS_NOTE =
  "CA-OPS is a custom retrospective metric that adjusts observed OPS for the quality of pitchers faced. It is not an official MLB statistic.";

function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  return String(value);
}

function formatAverage(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  return value.toFixed(3);
}

function formatOpsDifference(value: number | null): string {
  if (value === null) {
    return "—";
  }
  const formatted = value.toFixed(3);
  return value > 0 ? `+${formatted}` : formatted;
}

function lookupErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    return error.detail;
  }
  return fallback;
}

function initialsFor(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) {
    return "?";
  }
  if (parts.length === 1) {
    return parts[0].slice(0, 2).toUpperCase();
  }
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function PlayerProfilePage() {
  const [seasons, setSeasons] = useState<SeasonOption[]>([]);
  const [teams, setTeams] = useState<TeamOption[]>([]);
  const [players, setPlayers] = useState<PlayerOption[]>([]);

  const [seasonId, setSeasonId] = useState("");
  const [teamSelection, setTeamSelection] = useState("");
  const [playerId, setPlayerId] = useState("");
  const [playerQuery, setPlayerQuery] = useState("");

  const [seasonsLoading, setSeasonsLoading] = useState(true);
  const [teamsLoading, setTeamsLoading] = useState(false);
  const [playersLoading, setPlayersLoading] = useState(false);
  const [optionsError, setOptionsError] = useState<string | null>(null);

  const [profile, setProfile] = useState<PlayerProfile | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const requestController = useRef<AbortController | null>(null);

  const selectedSeason = seasons.find(
    (season) => String(season.season_id) === seasonId,
  );
  const canRequestProfile =
    seasonId !== "" && teamSelection !== "" && playerId !== "";

  useEffect(() => {
    const controller = new AbortController();
    setSeasonsLoading(true);
    setOptionsError(null);

    fetchSeasons(controller.signal)
      .then((result) => {
        setSeasons(result.seasons);
      })
      .catch((requestError) => {
        if (isAbortError(requestError)) {
          return;
        }
        setSeasons([]);
        setOptionsError(
          lookupErrorMessage(requestError, "Unable to load seasons."),
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setSeasonsLoading(false);
        }
      });

    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (seasonId === "") {
      setTeams([]);
      setTeamsLoading(false);
      return;
    }

    const controller = new AbortController();
    setTeamsLoading(true);
    setOptionsError(null);

    fetchTeams(Number(seasonId), controller.signal)
      .then((result) => {
        setTeams(result.teams);
      })
      .catch((requestError) => {
        if (isAbortError(requestError)) {
          return;
        }
        setTeams([]);
        setOptionsError(
          lookupErrorMessage(requestError, "Unable to load teams."),
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setTeamsLoading(false);
        }
      });

    return () => controller.abort();
  }, [seasonId]);

  useEffect(() => {
    if (seasonId === "" || teamSelection === "") {
      setPlayers([]);
      setPlayersLoading(false);
      return;
    }

    const controller = new AbortController();
    setPlayersLoading(true);
    setOptionsError(null);

    const teamId =
      teamSelection === ALL_TEAMS ? undefined : Number(teamSelection);

    fetchPlayers(Number(seasonId), teamId, controller.signal)
      .then((result) => {
        setPlayers(result.players);
      })
      .catch((requestError) => {
        if (isAbortError(requestError)) {
          return;
        }
        setPlayers([]);
        setOptionsError(
          lookupErrorMessage(requestError, "Unable to load players."),
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setPlayersLoading(false);
        }
      });

    return () => controller.abort();
  }, [seasonId, teamSelection]);

  useEffect(() => {
    return () => requestController.current?.abort();
  }, []);

  function clearProfile() {
    requestController.current?.abort();
    requestController.current = null;
    setProfile(null);
    setError(null);
    setIsLoading(false);
  }

  function handleSeasonChange(nextSeasonId: string) {
    setSeasonId(nextSeasonId);
    setTeamSelection("");
    setPlayerId("");
    setPlayerQuery("");
    setTeams([]);
    setPlayers([]);
    setTeamsLoading(nextSeasonId !== "");
    setPlayersLoading(false);
    clearProfile();
  }

  function handleTeamChange(nextTeamSelection: string) {
    setTeamSelection(nextTeamSelection);
    setPlayerId("");
    setPlayerQuery("");
    setPlayers([]);
    setPlayersLoading(nextTeamSelection !== "");
    clearProfile();
  }

  function handlePlayerChange(nextPlayerId: string) {
    setPlayerId(nextPlayerId);
    clearProfile();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);

    if (!canRequestProfile) {
      clearProfile();
      setError("Select a season, team, and player.");
      return;
    }

    requestController.current?.abort();
    const controller = new AbortController();
    requestController.current = controller;
    setIsLoading(true);
    setProfile(null);

    try {
      const result = await fetchPlayerProfile(
        Number(playerId),
        Number(seasonId),
        controller.signal,
      );
      if (!controller.signal.aborted) {
        setProfile(result);
      }
    } catch (requestError) {
      if (isAbortError(requestError)) {
        return;
      }
      setProfile(null);
      if (requestError instanceof PlayerProfileApiError) {
        setError(requestError.detail);
      } else {
        setError("Unable to load player profile.");
      }
    } finally {
      if (!controller.signal.aborted) {
        setIsLoading(false);
      }
    }
  }

  const seasonYearLabel = selectedSeason
    ? String(selectedSeason.season_year)
    : profile?.season_year
      ? String(profile.season_year)
      : profile
        ? String(profile.season_id)
        : "";

  return (
    <main className="page">
      <header className="page-header">
        <div className="page-header-copy">
          <h1>Player Profile</h1>
          <p>
            Choose a season, team, and player to load biographical details,
            season batting, CA-OPS, and game-by-game history from the Baseball
            Intelligence API.
          </p>
        </div>
        <ThemeToggle />
      </header>

      <form className="history-form" onSubmit={handleSubmit}>
        <label htmlFor="seasonId">
          Season
          <select
            id="seasonId"
            name="seasonId"
            value={seasonId}
            onChange={(event) => handleSeasonChange(event.target.value)}
            disabled={seasonsLoading || seasons.length === 0}
            required
          >
            <option value="">
              {seasonsLoading ? "Loading seasons…" : "Select a season"}
            </option>
            {seasons.map((season) => (
              <option key={season.season_id} value={season.season_id}>
                {season.season_year}
              </option>
            ))}
          </select>
        </label>

        <label htmlFor="teamSelection">
          Team
          <select
            id="teamSelection"
            name="teamSelection"
            value={teamSelection}
            onChange={(event) => handleTeamChange(event.target.value)}
            disabled={seasonId === "" || teamsLoading}
            required
          >
            <option value="">
              {teamsLoading ? "Loading teams…" : "Select a team"}
            </option>
            <option value={ALL_TEAMS}>Search All Teams</option>
            {teams.map((team) => (
              <option key={team.team_id} value={team.team_id}>
                {team.name}
              </option>
            ))}
          </select>
        </label>

        <SearchableSelect
          id="playerId"
          label="Player"
          value={playerId}
          options={players.map((player) => ({
            value: String(player.player_id),
            label: player.full_name,
          }))}
          disabled={teamSelection === "" || playersLoading}
          required
          searchValue={playerQuery}
          onSearchChange={setPlayerQuery}
          onChange={handlePlayerChange}
          placeholder={
            playersLoading ? "Loading players…" : "Select a player"
          }
          searchPlaceholder="Search players by name"
          emptyMessage="No players match that search."
        />

        <button type="submit" disabled={isLoading || !canRequestProfile}>
          {isLoading ? "Loading…" : "Load profile"}
        </button>
      </form>

      {seasonsLoading ? <p className="status">Loading seasons…</p> : null}
      {!seasonsLoading && seasons.length === 0 && !optionsError ? (
        <p className="status">No seasons with batting history are available.</p>
      ) : null}
      {seasonId !== "" && !teamsLoading && teams.length === 0 && !optionsError ? (
        <p className="status">No teams have batting history in that season.</p>
      ) : null}
      {teamSelection !== "" &&
      !playersLoading &&
      players.length === 0 &&
      !optionsError ? (
        <p className="status">
          No players have batting history for that selection.
        </p>
      ) : null}
      {optionsError ? <p className="status error">{optionsError}</p> : null}
      {isLoading ? <p className="status">Loading player profile…</p> : null}
      {error ? <p className="status error">{error}</p> : null}

      {profile ? (
        <PlayerProfileResults
          profile={profile}
          seasonYearLabel={seasonYearLabel}
        />
      ) : null}
    </main>
  );
}

function PlayerProfileResults({
  profile,
  seasonYearLabel,
}: {
  profile: PlayerProfile;
  seasonYearLabel: string;
}) {
  const batting = profile.season_batting;
  const hasSeasonLine = batting.games !== null;
  const hasGames = profile.games.length > 0;

  return (
    <section className="results player-profile-results">
      <PlayerProfileHeader profile={profile} seasonYearLabel={seasonYearLabel} />

      <section className="player-profile-section">
        <h3>Season summary</h3>
        {hasSeasonLine ? (
          <dl className="player-profile-summary-stats">
            <div className="player-profile-stat">
              <dt>G</dt>
              <dd>{formatCount(batting.games)}</dd>
            </div>
            <div className="player-profile-stat">
              <dt>PA</dt>
              <dd>{formatCount(batting.plate_appearances)}</dd>
            </div>
            <div className="player-profile-stat">
              <dt>AVG</dt>
              <dd>{formatAverage(batting.batting_average)}</dd>
            </div>
            <div className="player-profile-stat">
              <dt>OBP</dt>
              <dd>{formatAverage(batting.on_base_percentage)}</dd>
            </div>
            <div className="player-profile-stat">
              <dt>SLG</dt>
              <dd>{formatAverage(batting.slugging_percentage)}</dd>
            </div>
            <div className="player-profile-stat">
              <dt>OPS</dt>
              <dd>{formatAverage(batting.ops)}</dd>
            </div>
          </dl>
        ) : (
          <p className="status">
            No season batting line is stored for {profile.full_name} in{" "}
            {seasonYearLabel}.
          </p>
        )}
      </section>

      <section className="player-profile-section ca-ops-section">
        <h3>Competition-adjusted OPS</h3>
        <p className="field-hint ca-ops-note">{CA_OPS_NOTE}</p>
        <div className="comparison-table-wrap">
          <table className="comparison-table">
            <thead>
              <tr>
                <th>Metric</th>
                <th>Value</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">PA</th>
                <td>{formatCount(profile.ca_ops.plate_appearances)}</td>
              </tr>
              <tr>
                <th scope="row">Observed OPS</th>
                <td>{formatAverage(profile.ca_ops.observed_ops)}</td>
              </tr>
              <tr>
                <th scope="row">League OPS baseline</th>
                <td>{formatAverage(profile.ca_ops.league_ops)}</td>
              </tr>
              <tr>
                <th scope="row">Expected opponent OPS</th>
                <td>{formatAverage(profile.ca_ops.expected_opponent_ops)}</td>
              </tr>
              <tr>
                <th scope="row">CA-OPS</th>
                <td>{formatAverage(profile.ca_ops.ca_ops)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="player-profile-section">
        <h3>Advanced breakdowns</h3>
        {profile.home_away_splits.length > 0 ? (
          <SplitTable title="Home / away" splits={profile.home_away_splits} />
        ) : (
          <p className="field-hint">
            Home and away batting splits are not available for this season.
          </p>
        )}
        {profile.vs_pitcher_hand_splits.length > 0 ? (
          <SplitTable
            title="vs pitcher hand"
            splits={profile.vs_pitcher_hand_splits}
          />
        ) : (
          <p className="field-hint">
            Splits versus left- and right-handed pitchers are not available for
            this season.
          </p>
        )}
        <p className="field-hint">
          Pitch-type batting splits are not available from stored batter
          analytics.
        </p>
      </section>

      {hasGames ? (
        <section className="player-profile-section">
          <h3>Performance over time</h3>
          <PerformanceOverTimeChart games={profile.games} />
          <div className="comparison-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Game date</th>
                  <th>Season game</th>
                  <th>Team ID</th>
                  <th>PA</th>
                  <th>Rolling 14 OPS</th>
                  <th>Season OPS</th>
                  <th>OPS diff</th>
                </tr>
              </thead>
              <tbody>
                {profile.games.map((game) => (
                  <tr key={`${game.game_id}-${game.team_id}`}>
                    <td>{game.game_date}</td>
                    <td>{game.season_game_number}</td>
                    <td>{game.team_id}</td>
                    <td>{game.plate_appearances}</td>
                    <td>{formatAverage(game.rolling_14_ops)}</td>
                    <td>{formatAverage(game.season_ops)}</td>
                    <td>{formatOpsDifference(game.ops_difference)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <p className="status">
          No game history for {profile.full_name} in {seasonYearLabel}.
        </p>
      )}
    </section>
  );
}

function PlayerProfileHeader({
  profile,
  seasonYearLabel,
}: {
  profile: PlayerProfile;
  seasonYearLabel: string;
}) {
  const [imageFailed, setImageFailed] = useState(false);
  const biography = profile.biography;
  const showImage = Boolean(profile.headshot_url) && !imageFailed;

  useEffect(() => {
    setImageFailed(false);
  }, [profile.headshot_url, profile.player_id]);

  const metaItems = [
    seasonYearLabel ? `Season ${seasonYearLabel}` : null,
    profile.team_name,
    biography.primary_position_abbreviation ?? biography.primary_position,
    biography.primary_number ? `#${biography.primary_number}` : null,
    biography.bats && biography.throws
      ? `B/T ${biography.bats[0]}/${biography.throws[0]}`
      : null,
    biography.current_age !== null ? `Age ${biography.current_age}` : null,
  ].filter((item): item is string => Boolean(item));

  return (
    <div className="player-profile-header">
      {showImage ? (
        <img
          className="player-profile-headshot"
          src={profile.headshot_url ?? undefined}
          alt={`${profile.full_name} headshot`}
          width={96}
          height={96}
          onError={() => setImageFailed(true)}
        />
      ) : (
        <div
          className="player-profile-headshot player-profile-headshot-fallback"
          aria-hidden="true"
        >
          {initialsFor(profile.full_name)}
        </div>
      )}
      <div className="player-profile-header-copy">
        <h2>
          {profile.full_name}{" "}
          <span className="meta">Season {seasonYearLabel}</span>
        </h2>
        {metaItems.length > 0 ? (
          <p className="player-profile-meta">{metaItems.join(" · ")}</p>
        ) : null}
        {biography.available && biography.summary ? (
          <p className="player-profile-bio">{biography.summary}</p>
        ) : (
          <p className="field-hint">
            Biographical information is currently unavailable.
          </p>
        )}
      </div>
    </div>
  );
}

function SplitTable({
  title,
  splits,
}: {
  title: string;
  splits: PlayerProfileBattingSplit[];
}) {
  return (
    <div className="comparison-table-wrap">
      <h4 className="player-profile-split-title">{title}</h4>
      <table className="comparison-table">
        <thead>
          <tr>
            <th>Split</th>
            <th>G</th>
            <th>PA</th>
            <th>AVG</th>
            <th>OBP</th>
            <th>SLG</th>
            <th>OPS</th>
          </tr>
        </thead>
        <tbody>
          {splits.map((split) => (
            <tr key={split.label}>
              <th scope="row">{split.label}</th>
              <td>{formatCount(split.games)}</td>
              <td>{formatCount(split.plate_appearances)}</td>
              <td>{formatAverage(split.batting_average)}</td>
              <td>{formatAverage(split.on_base_percentage)}</td>
              <td>{formatAverage(split.slugging_percentage)}</td>
              <td>{formatAverage(split.ops)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
