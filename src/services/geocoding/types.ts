import type { GeoPoint } from "@/types/domain";

export interface GeocodingResult {
  id: string;
  label: string;
  secondaryLabel: string | null;
  point: GeoPoint;
  provider: string;
  type: string | null;
}

export interface GeocodingSearchOptions {
  limit?: number;
  language?: "en" | "hi";
  signal?: AbortSignal;
}

export interface GeocodingProvider {
  readonly id: string;
  readonly attribution: string;
  search(query: string, options?: GeocodingSearchOptions): Promise<GeocodingResult[]>;
}
