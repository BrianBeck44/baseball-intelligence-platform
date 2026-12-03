import { getApiBaseUrl } from "./config";
import { ApiError, fetchJson } from "./http";
import type { PlayerProfile } from "../types/playerProfile";

export class PlayerProfileApiError extends ApiError {
  constructor(status: number, detail: string) {
    super(status, detail);
    this.name = "PlayerProfileApiError";
  }
}

export async function fetchPlayerProfile(
  playerId: number,
  seasonId: number,
  signal?: AbortSignal,
): Promise<PlayerProfile> {
  const url = new URL(`${getApiBaseUrl()}/players/${playerId}/profile`);
  url.searchParams.set("season_id", String(seasonId));

  try {
    return await fetchJson<PlayerProfile>(url, signal);
  } catch (error) {
    if (error instanceof ApiError) {
      throw new PlayerProfileApiError(error.status, error.detail);
    }
    throw error;
  }
}
