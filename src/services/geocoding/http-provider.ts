import { apiRequest } from "@/lib/api-client";
import type {
  GeocodingProvider,
  GeocodingResult,
  GeocodingSearchOptions,
} from "./types";

/**
 * Backend-proxied geocoding provider intended for future FastAPI integration.
 * Uses apiRequest(), which throws ApiNotConfiguredError until
 * NEXT_PUBLIC_API_BASE_URL is configured.
 */
export class ApiGeocodingProvider implements GeocodingProvider {
  readonly id = "api";
  readonly attribution = "Configured backend geocoding service";

  async search(
    query: string,
    options: GeocodingSearchOptions = {}
  ): Promise<GeocodingResult[]> {
    const trimmed = query.trim();
    if (trimmed.length < 2) return [];

    const params = new URLSearchParams({
      q: trimmed,
      limit: String(options.limit ?? 6),
    });
    if (options.language) {
      params.set("lang", options.language);
    }

    return apiRequest<GeocodingResult[]>(`/v1/geocoding/search?${params.toString()}`, {
      method: "GET",
      signal: options.signal,
    });
  }
}
