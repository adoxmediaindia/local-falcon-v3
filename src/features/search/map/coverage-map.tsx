"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AttributionControl,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  ScaleControl,
  setWorkerUrl,
  type GeoJSONSource,
} from "maplibre-gl";
import { AlertTriangle, Loader2, Maximize2, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { publicEnv } from "@/config/env";
import { MAP_CONFIG } from "@/config/map";
import { useLanguage } from "@/hooks/use-language";
import {
  buildGeodesicCircle,
  formatAreaKm2,
  formatCoordinate,
  getCircleAreaKm2,
  getCircleBounds,
} from "@/lib/geo";
import type { GeoPoint, TargetingScopeType } from "@/types/domain";

const CIRCLE_SOURCE_ID = "lf-coverage-circle-source";
const CIRCLE_FILL_LAYER_ID = "lf-coverage-circle-fill";
const CIRCLE_STROKE_LAYER_ID = "lf-coverage-circle-stroke";

interface CoverageMapProps {
  center: GeoPoint;
  radiusKm: number;
  targetingScope: TargetingScopeType;
  locationLabel: string;
  onCenterChange: (point: GeoPoint) => void;
  onResetCenter: () => void;
  flyToSignal: number;
  fitSignal: number;
}

export function CoverageMap({
  center,
  radiusKm,
  targetingScope,
  locationLabel,
  onCenterChange,
  onResetCenter,
  flyToSignal,
  fitSignal,
}: CoverageMapProps) {
  const { t } = useLanguage();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markerRef = useRef<Marker | null>(null);
  const onCenterChangeRef = useRef(onCenterChange);
  const latestCenterRef = useRef(center);
  const latestRadiusRef = useRef(radiusKm);
  const latestScopeRef = useRef(targetingScope);

  const [retryToken, setRetryToken] = useState(0);
  const [isMapLoading, setIsMapLoading] = useState(true);
  const [mapError, setMapError] = useState<string | null>(null);
  const [styleReady, setStyleReady] = useState(false);

  useEffect(() => {
    onCenterChangeRef.current = onCenterChange;
    latestCenterRef.current = center;
    latestRadiusRef.current = radiusKm;
    latestScopeRef.current = targetingScope;
  }, [center, onCenterChange, radiusKm, targetingScope]);

  const circleFeature = useMemo(
    () => buildGeodesicCircle(center, radiusKm),
    [center, radiusKm]
  );

  const areaKm2 = useMemo(() => getCircleAreaKm2(circleFeature), [circleFeature]);

  // Initialize MapLibre instance
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let map: MapLibreMap;
    try {
      // Next.js Turbopack cannot resolve MapLibre v6's relative ES worker URL automatically.
      // Serve the copied self-contained worker from /public/maplibre/maplibre-gl-worker.js.
      setWorkerUrl("/maplibre/maplibre-gl-worker.js");

      map = new MapLibreMap({
        container,
        style: publicEnv.mapStyleUrl,
        center: [latestCenterRef.current.lng, latestCenterRef.current.lat],
        zoom: MAP_CONFIG.defaultZoom,
        minZoom: MAP_CONFIG.minZoom,
        maxZoom: MAP_CONFIG.maxZoom,
        attributionControl: false,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : t.search.mapErrorDesc;
      queueMicrotask(() => {
        setIsMapLoading(false);
        setMapError(msg);
      });
      return;
    }

    mapRef.current = map;

    map.addControl(
      new AttributionControl({
        compact: false,
        customAttribution: publicEnv.mapAttribution,
      }),
      "bottom-right"
    );
    map.addControl(
      new NavigationControl({ showCompass: true, visualizePitch: false }),
      "top-right"
    );
    map.addControl(new ScaleControl({ unit: "metric" }), "bottom-left");

    // Draggable custom marker element
    const markerEl = document.createElement("button");
    markerEl.type = "button";
    markerEl.className = "lf-map-marker";
    markerEl.setAttribute("aria-label", "Draggable target location marker");
    markerEl.title = t.search.mapDragHint;

    const marker = new Marker({
      element: markerEl,
      draggable: true,
      anchor: "center",
    })
      .setLngLat([latestCenterRef.current.lng, latestCenterRef.current.lat])
      .addTo(map);

    markerRef.current = marker;

    const syncCircleSource = (point: GeoPoint, km: number, scope: TargetingScopeType) => {
      const source = map.getSource(CIRCLE_SOURCE_ID) as GeoJSONSource | undefined;
      if (!source) return;
      if (scope === "radius") {
        source.setData(buildGeodesicCircle(point, km));
      } else {
        source.setData({ type: "FeatureCollection", features: [] });
      }
    };

    const ensureCircleLayers = () => {
      if (!map.getSource(CIRCLE_SOURCE_ID)) {
        const initialData =
          latestScopeRef.current === "radius"
            ? buildGeodesicCircle(latestCenterRef.current, latestRadiusRef.current)
            : { type: "FeatureCollection" as const, features: [] };

        map.addSource(CIRCLE_SOURCE_ID, {
          type: "geojson",
          data: initialData,
        });
      }

      if (!map.getLayer(CIRCLE_FILL_LAYER_ID)) {
        map.addLayer({
          id: CIRCLE_FILL_LAYER_ID,
          type: "fill",
          source: CIRCLE_SOURCE_ID,
          paint: {
            "fill-color": MAP_CONFIG.circleFillColor,
            "fill-opacity": MAP_CONFIG.circleFillOpacity,
          },
        });
      }

      if (!map.getLayer(CIRCLE_STROKE_LAYER_ID)) {
        map.addLayer({
          id: CIRCLE_STROKE_LAYER_ID,
          type: "line",
          source: CIRCLE_SOURCE_ID,
          paint: {
            "line-color": MAP_CONFIG.circleStrokeColor,
            "line-width": MAP_CONFIG.circleStrokeWidth,
            "line-opacity": 0.9,
          },
        });
      }
    };

    map.on("load", () => {
      ensureCircleLayers();
      setStyleReady(true);
      setIsMapLoading(false);
      setMapError(null);

      if (latestScopeRef.current === "radius") {
        const initialCircle = buildGeodesicCircle(
          latestCenterRef.current,
          latestRadiusRef.current
        );
        map.fitBounds(getCircleBounds(initialCircle), {
          padding: 56,
          duration: 0,
          maxZoom: 14,
        });
      }
    });

    map.on("error", (event) => {
      // Surface fatal style load errors honestly; ignore isolated non-fatal glyph/sprite warnings after load.
      const errorMessage =
        event.error instanceof Error ? event.error.message : "Map provider error.";
      if (!map.isStyleLoaded()) {
        setIsMapLoading(false);
        setMapError(errorMessage);
      }
    });

    marker.on("drag", () => {
      const lngLat = marker.getLngLat();
      const nextPoint: GeoPoint = {
        lat: Number(lngLat.lat.toFixed(6)),
        lng: Number(lngLat.lng.toFixed(6)),
      };
      syncCircleSource(nextPoint, latestRadiusRef.current, latestScopeRef.current);
      onCenterChangeRef.current(nextPoint);
    });

    marker.on("dragend", () => {
      const lngLat = marker.getLngLat();
      const nextPoint: GeoPoint = {
        lat: Number(lngLat.lat.toFixed(6)),
        lng: Number(lngLat.lng.toFixed(6)),
      };
      syncCircleSource(nextPoint, latestRadiusRef.current, latestScopeRef.current);
      onCenterChangeRef.current(nextPoint);
    });

    // ResizeObserver keeps the canvas crisp when sidebar collapses or viewport changes.
    const observer = new ResizeObserver(() => {
      map.resize();
    });
    observer.observe(container);

    return () => {
      observer.disconnect();
      marker.remove();
      markerRef.current = null;
      map.remove();
      mapRef.current = null;
      setStyleReady(false);
    };
  }, [retryToken, t.search.mapDragHint, t.search.mapErrorDesc]);

  // Synchronize marker position & Turf geodesic circle with React state
  useEffect(() => {
    const marker = markerRef.current;
    if (marker) {
      const current = marker.getLngLat();
      if (
        Math.abs(current.lat - center.lat) > 1e-7 ||
        Math.abs(current.lng - center.lng) > 1e-7
      ) {
        marker.setLngLat([center.lng, center.lat]);
      }
      const el = marker.getElement();
      el.style.display = targetingScope === "radius" ? "block" : "none";
    }

    const map = mapRef.current;
    if (!map || !styleReady) return;

    const source = map.getSource(CIRCLE_SOURCE_ID) as GeoJSONSource | undefined;
    if (!source) return;

    if (targetingScope === "radius") {
      source.setData(circleFeature);
    } else {
      source.setData({ type: "FeatureCollection", features: [] });
    }
  }, [center, circleFeature, styleReady, targetingScope]);

  // Fly/fit viewport when user selects a geocoded location or resets center
  useEffect(() => {
    if (flyToSignal === 0) return;
    const map = mapRef.current;
    if (!map) return;

    if (targetingScope === "radius") {
      map.fitBounds(getCircleBounds(circleFeature), {
        padding: 56,
        duration: 500,
        maxZoom: 14,
      });
    } else {
      map.flyTo({
        center: [center.lng, center.lat],
        zoom: 9,
        duration: 500,
      });
    }
    // Intentionally trigger only when flyToSignal increments
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [flyToSignal]);

  // Fit viewport explicitly to current Turf circle bounds
  useEffect(() => {
    if (fitSignal === 0) return;
    const map = mapRef.current;
    if (!map || targetingScope !== "radius") return;

    map.fitBounds(getCircleBounds(circleFeature), {
      padding: 56,
      duration: 400,
      maxZoom: 15,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fitSignal]);

  const handleFitClick = () => {
    const map = mapRef.current;
    if (!map || targetingScope !== "radius") return;
    map.fitBounds(getCircleBounds(circleFeature), {
      padding: 56,
      duration: 400,
      maxZoom: 15,
    });
  };

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-border bg-card shadow-[0_1px_2px_rgba(11,26,51,0.04)]">
      {/* Map toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-foreground">{t.search.mapTitle}</h2>
          <p className="truncate text-xs text-muted-foreground">
            {targetingScope === "radius" ? t.search.mapDragHint : t.search.mapAdminHint}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {targetingScope === "radius" ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleFitClick}
              disabled={!styleReady}
            >
              <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">{t.search.fitCoverage}</span>
            </Button>
          ) : null}
          <Button type="button" variant="outline" size="sm" onClick={onResetCenter}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden sm:inline">{t.search.resetLocation}</span>
          </Button>
        </div>
      </div>

      {/* Canvas wrapper */}
      <div className="relative min-h-[420px] flex-1 bg-slate-100 lg:min-h-[580px]">
        <div
          ref={containerRef}
          className="h-full min-h-[420px] w-full lg:min-h-[580px]"
          aria-label={t.search.mapTitle}
        />

        {/* Loading overlay */}
        {isMapLoading && !mapError ? (
          <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center bg-slate-100/80 backdrop-blur-[1px]">
            <div className="flex items-center gap-2.5 rounded-lg border border-border bg-card px-4 py-2.5 text-xs font-medium text-foreground shadow-sm">
              <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
              <span>{t.search.mapLoading}</span>
            </div>
          </div>
        ) : null}

        {/* Provider / Style Error Overlay */}
        {mapError ? (
          <div
            role="alert"
            className="absolute inset-0 z-20 flex items-center justify-center bg-slate-50/95 p-6"
          >
            <div className="max-w-md rounded-xl border border-red-200 bg-card p-5 text-center shadow-sm">
              <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-red-50 text-red-700">
                <AlertTriangle className="h-5 w-5" aria-hidden="true" />
              </div>
              <h3 className="text-sm font-semibold text-foreground">
                {t.search.mapErrorTitle}
              </h3>
              <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                {t.search.mapErrorDesc}
              </p>
              <p className="mt-2 break-all rounded-md bg-muted px-2.5 py-1.5 font-mono text-[11px] text-slate-700">
                {mapError}
              </p>
              <div className="mt-4">
                <Button
                  type="button"
                  size="sm"
                  onClick={() => {
                    setIsMapLoading(true);
                    setMapError(null);
                    setStyleReady(false);
                    setRetryToken((prev) => prev + 1);
                  }}
                >
                  {t.common.retry}
                </Button>
              </div>
            </div>
          </div>
        ) : null}

        {/* Live geospatial telemetry bar */}
        <div className="pointer-events-none absolute top-3 left-3 z-10 flex max-w-[calc(100%-5rem)] flex-wrap items-center gap-2">
          <div className="rounded-lg border border-border/90 bg-card/95 px-3 py-1.5 text-[11px] shadow-sm backdrop-blur">
            <span className="font-semibold text-primary">
              {targetingScope === "radius" ? `${radiusKm} ${t.common.km}` : t.search.scopeAdministrative}
            </span>
            {targetingScope === "radius" ? (
              <span className="ml-2 text-muted-foreground">
                ≈ {formatAreaKm2(areaKm2)} {t.common.kmSq}
              </span>
            ) : null}
          </div>
          {targetingScope === "radius" ? (
            <div className="hidden rounded-lg border border-border/90 bg-card/95 px-3 py-1.5 font-mono text-[11px] text-muted-foreground shadow-sm backdrop-blur sm:block">
              {formatCoordinate(center.lat)}, {formatCoordinate(center.lng)}
            </div>
          ) : null}
        </div>
      </div>

      {/* Map footer metadata */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-muted/30 px-4 py-2 text-[11px] text-muted-foreground">
        <span className="truncate font-medium text-foreground">{locationLabel}</span>
        {targetingScope === "radius" ? (
          <span className="font-mono">
            {t.search.latitude}: {formatCoordinate(center.lat)} · {t.search.longitude}:{" "}
            {formatCoordinate(center.lng)}
          </span>
        ) : (
          <span className="text-[11px] text-muted-foreground">
            {t.search.scopeAdministrative}
          </span>
        )}
      </div>
    </div>
  );
}
