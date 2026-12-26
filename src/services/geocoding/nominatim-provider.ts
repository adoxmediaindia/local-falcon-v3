import type {
  GeocodingProvider,
  GeocodingResult,
  GeocodingSearchOptions,
} from "./types";

interface NominatimResponseItem {
  place_id: number;
  display_name: string;
  lat: string;
  lon: string;
  type?: string;
  address?: {
    city?: string;
    town?: string;
    village?: string;
    state?: string;
    country?: string;
  };
}

/**
 * OpenStreetMap Nominatim geocoding provider.
 * Sends no fabricated results: returns strictly what Nominatim responds with,
 * or throws an error so the UI can surface an honest failure state.
 */
export class NominatimGeocodingProvider implements GeocodingProvider {
  readonly id = "nominatim";
  readonly attribution = "© OpenStreetMap contributors";
  private readonly baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
  }

  async search(
    query: string,
    options: GeocodingSearchOptions = {}
  ): Promise<GeocodingResult[]> {
    const trimmed = query.trim();
    if (trimmed.length < 2) return [];

    const url = new URL(`${this.baseUrl}/search`);
    url.searchParams.set("q", trimmed);
    url.searchParams.set("format", "jsonv2");
    url.searchParams.set("addressdetails", "1");
    url.searchParams.set("limit", String(options.limit ?? 6));
    if (options.language) {
      url.searchParams.set("accept-language", options.language);
    }

    const response = await fetch(url.toString(), {
      method: "GET",
      signal: options.signal,
      headers: {
        Accept: "application/json",
      },
    });

    if (!response.ok) {
      throw new Error(`Geocoding provider returned HTTP ${response.status}`);
    }

    const data = (await response.json()) as NominatimResponseItem[];
    if (!Array.isArray(data)) {
      throw new Error("Geocoding provider returned an unexpected response format.");
    }

    return data
      .map((item): GeocodingResult | null => {
        const lat = Number(item.lat);
        const lng = Number(item.lon);
        if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;

        const parts = [
          item.address?.city ?? item.address?.town ?? item.address?.village,
          item.address?.state,
          item.address?.country,
        ].filter(Boolean);

        return {
          id: `nominatim-${item.place_id}`,
          label: item.display_name,
          secondaryLabel: parts.length > 0 ? parts.join(", ") : null,
          point: { lat, lng },
          provider: this.id,
          type: item.type ?? null,
        };
      })
      .filter((item): item is GeocodingResult => item !== null);
  }
}
