import area from "@turf/area";
import bbox from "@turf/bbox";
import circle from "@turf/circle";
import { point } from "@turf/helpers";
import type { Feature, Polygon } from "geojson";
import { MAP_CONFIG } from "@/config/map";
import type { GeoPoint } from "@/types/domain";

export function clampRadiusKm(value: number): number {
  if (!Number.isFinite(value)) return MAP_CONFIG.defaultRadiusKm;
  return Math.min(MAP_CONFIG.maxRadiusKm, Math.max(MAP_CONFIG.minRadiusKm, Math.round(value)));
}

export function isValidGeoPoint(candidate: GeoPoint): boolean {
  return (
    Number.isFinite(candidate.lat) &&
    Number.isFinite(candidate.lng) &&
    candidate.lat >= -90 &&
    candidate.lat <= 90 &&
    candidate.lng >= -180 &&
    candidate.lng <= 180
  );
}

/**
 * Generates a geographically accurate geodesic circle polygon using Turf.js.
 * Because this is stored in WGS84 lon/lat GeoJSON coordinates, MapLibre renders
 * true ground distance regardless of zoom level or latitude distortion.
 */
export function buildGeodesicCircle(
  center: GeoPoint,
  radiusKm: number,
  steps: number = MAP_CONFIG.circleSteps
): Feature<Polygon> {
  const safeRadius = clampRadiusKm(radiusKm);
  const centerPoint = point([center.lng, center.lat]);
  return circle(centerPoint, safeRadius, {
    steps,
    units: "kilometers",
  });
}

export function getCircleAreaKm2(circleFeature: Feature<Polygon>): number {
  return area(circleFeature) / 1_000_000;
}

export function getCircleBounds(
  circleFeature: Feature<Polygon>
): [[number, number], [number, number]] {
  const [minLng, minLat, maxLng, maxLat] = bbox(circleFeature);
  return [
    [minLng, minLat],
    [maxLng, maxLat],
  ];
}

export function formatCoordinate(value: number, decimals = 4): string {
  return value.toFixed(decimals);
}

export function formatAreaKm2(value: number): string {
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: value >= 100 ? 0 : 1,
  }).format(value);
}
