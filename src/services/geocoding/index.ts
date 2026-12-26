import { publicEnv } from "@/config/env";
import { ApiGeocodingProvider } from "./http-provider";
import { NominatimGeocodingProvider } from "./nominatim-provider";
import type { GeocodingProvider } from "./types";

export function createGeocodingProvider(): GeocodingProvider {
  if (publicEnv.geocodingProvider === "api") {
    return new ApiGeocodingProvider();
  }
  return new NominatimGeocodingProvider(publicEnv.geocodingBaseUrl);
}

export const geocodingProvider: GeocodingProvider = createGeocodingProvider();
export type { GeocodingProvider, GeocodingResult, GeocodingSearchOptions } from "./types";
