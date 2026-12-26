import type { CreateSearchPayload } from "@/services/api/interfaces";
import type {
  AdministrativeLevel,
  BusinessMode,
  GeoPoint,
  TargetingScopeType,
} from "@/types/domain";

export interface SearchFormInput {
  keyword: string;
  category?: string;
  businessType: BusinessMode;
  targetingMode: TargetingScopeType;
  language: "en" | "hi";
  center: GeoPoint;
  radiusKm: number;
  adminLevel: AdministrativeLevel;
  adminLocationName?: string;
  adminLocationId?: string | null;
}

export interface SearchValidationResult {
  ok: true;
  payload: CreateSearchPayload;
}

export interface SearchValidationFailure {
  ok: false;
  fieldErrors: {
    keyword?: string;
    radiusKm?: string;
    adminLocationName?: string;
    coordinates?: string;
  };
}

/**
 * Builds and validates a backend-compliant POST /api/v1/search payload.
 *
 * Guarantees:
 * - Radius mode sends latitude, longitude, and integer radius_km (1-100).
 * - Administrative mode NEVER sends radius_km or fabricated coordinates.
 */
export function buildCreateSearchPayload(
  input: SearchFormInput
): SearchValidationResult | SearchValidationFailure {
  const fieldErrors: SearchValidationFailure["fieldErrors"] = {};
  const cleanedKeyword = input.keyword.trim().replace(/\s+/g, " ");

  if (cleanedKeyword.length < 2) {
    fieldErrors.keyword = "Keyword must be at least 2 characters.";
  } else if (cleanedKeyword.length > 200) {
    fieldErrors.keyword = "Keyword must be 200 characters or fewer.";
  }

  const cleanedCategory = input.category?.trim().replace(/\s+/g, " ") || null;

  if (input.targetingMode === "radius") {
    const roundedRadius = Math.round(input.radiusKm);
    if (!Number.isFinite(roundedRadius) || roundedRadius < 1 || roundedRadius > 100) {
      fieldErrors.radiusKm = "Radius must be between 1 and 100 km.";
    }

    if (
      !Number.isFinite(input.center.lat) ||
      !Number.isFinite(input.center.lng) ||
      input.center.lat < -90 ||
      input.center.lat > 90 ||
      input.center.lng < -180 ||
      input.center.lng > 180
    ) {
      fieldErrors.coordinates = "Valid latitude (-90 to 90) and longitude (-180 to 180) are required.";
    }

    if (Object.keys(fieldErrors).length > 0) {
      return { ok: false, fieldErrors };
    }

    return {
      ok: true,
      payload: {
        keyword: cleanedKeyword,
        category: cleanedCategory,
        business_type: input.businessType,
        targeting_mode: "radius",
        latitude: Number(input.center.lat.toFixed(6)),
        longitude: Number(input.center.lng.toFixed(6)),
        radius_km: roundedRadius,
        language: input.language,
      },
    };
  }

  // Administrative targeting: never include radius_km or fallback map coordinates.
  const locationId = input.adminLocationId?.trim() || null;
  const rawAdminName = input.adminLocationName?.trim().replace(/\s+/g, " ") || "";
  const effectiveAdminName =
    rawAdminName || (input.adminLevel === "country" ? "India" : "");

  if (!locationId && effectiveAdminName.length < 2) {
    fieldErrors.adminLocationName =
      "Enter a district or state name (at least 2 characters).";
  }

  if (Object.keys(fieldErrors).length > 0) {
    return { ok: false, fieldErrors };
  }

  const payload: CreateSearchPayload = {
    keyword: cleanedKeyword,
    category: cleanedCategory,
    business_type: input.businessType,
    targeting_mode: "administrative",
    language: input.language,
    ...(locationId
      ? { location_id: locationId }
      : {
          location_name: effectiveAdminName,
          location_type: input.adminLevel,
        }),
  };

  return { ok: true, payload };
}
