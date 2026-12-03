import type { PlayerGameRecord } from "./playerGames";
import type { PlayerSeasonBatting } from "./playerSeasonBatting";
import type { PlayerSeasonCaOps } from "./playerSeasonCaOps";

export interface PlayerProfileBiography {
  available: boolean;
  primary_number: string | null;
  birth_date: string | null;
  birth_place: string | null;
  height: string | null;
  weight: number | null;
  current_age: number | null;
  mlb_debut_date: string | null;
  bats: string | null;
  throws: string | null;
  primary_position: string | null;
  primary_position_abbreviation: string | null;
  summary: string | null;
}

export interface PlayerProfileBattingSplit {
  label: string;
  games: number;
  plate_appearances: number;
  at_bats: number;
  hits: number;
  singles: number;
  doubles: number;
  triples: number;
  home_runs: number;
  walks: number;
  hit_by_pitch: number;
  strikeouts: number;
  sacrifice_flies: number;
  sacrifice_bunts: number;
  batting_average: number | null;
  on_base_percentage: number | null;
  slugging_percentage: number | null;
  ops: number | null;
}

export interface PlayerProfile {
  player_id: number;
  mlb_player_id: number;
  full_name: string;
  headshot_url: string | null;
  season_id: number;
  season_year: number | null;
  team_id: number | null;
  team_name: string | null;
  biography: PlayerProfileBiography;
  season_batting: PlayerSeasonBatting;
  ca_ops: PlayerSeasonCaOps;
  home_away_splits: PlayerProfileBattingSplit[];
  vs_pitcher_hand_splits: PlayerProfileBattingSplit[];
  games: PlayerGameRecord[];
}
