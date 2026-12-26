import type { GeoPoint } from "@/types/domain";

export const MAP_CONFIG = {
  minRadiusKm: 1,
  maxRadiusKm: 100,
  defaultRadiusKm: 10,
  radiusStepKm: 1,
  circleSteps: 96,
  /**
   * Default initial viewport center (Connaught Place, New Delhi) solely for
   * orienting the blank map before the user selects or drags to a location.
   */
  defaultCenter: {
    lat: 28.6315,
    lng: 77.2167,
  } satisfies GeoPoint,
  defaultCenterLabel: "New Delhi, Delhi, India",
  defaultZoom: 10.5,
  minZoom: 3,
  maxZoom: 18,
  circleFillColor: "#1d4ed8",
  circleFillOpacity: 0.14,
  circleStrokeColor: "#0f2547",
  circleStrokeWidth: 2,
  markerColor: "#0f2547",
} as const;
