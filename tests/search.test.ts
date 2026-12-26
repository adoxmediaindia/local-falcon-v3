import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { buildCreateSearchPayload } from "../src/lib/search-validation.ts";

describe("buildCreateSearchPayload", () => {
  it("builds a valid radius payload matching POST /api/v1/search", () => {
    const result = buildCreateSearchPayload({
      keyword: "  Dental   Clinics ",
      category: "  Healthcare ",
      businessType: "b2c",
      targetingMode: "radius",
      language: "en",
      center: { lat: 28.6315123, lng: 77.2167123 },
      radiusKm: 15,
      adminLevel: "district",
      adminLocationName: "",
    });
    assert.equal(result.ok, true);
    if (result.ok) {
      assert.deepEqual(result.payload, {
        keyword: "Dental Clinics",
        category: "Healthcare",
        business_type: "b2c",
        targeting_mode: "radius",
        latitude: 28.631512,
        longitude: 77.216712,
        radius_km: 15,
        language: "en",
      });
    }
  });

  it("omits radius_km and coordinates for administrative targeting", () => {
    const result = buildCreateSearchPayload({
      keyword: "industrial packaging",
      businessType: "b2b",
      targetingMode: "administrative",
      language: "hi",
      center: { lat: 28.6315, lng: 77.2167 },
      radiusKm: 25,
      adminLevel: "district",
      adminLocationName: "  Jaipur  ",
    });
    assert.equal(result.ok, true);
    if (result.ok) {
      assert.equal(result.payload.targeting_mode, "administrative");
      assert.equal(result.payload.location_name, "Jaipur");
      assert.equal(result.payload.location_type, "district");
      assert.equal("radius_km" in result.payload, false);
      assert.equal("latitude" in result.payload, false);
      assert.equal("longitude" in result.payload, false);
    }
  });

  it("defaults country administrative name to India when blank", () => {
    const result = buildCreateSearchPayload({
      keyword: "solar EPC",
      businessType: "auto",
      targetingMode: "administrative",
      language: "en",
      center: { lat: 28.63, lng: 77.21 },
      radiusKm: 10,
      adminLevel: "country",
      adminLocationName: "",
    });
    assert.equal(result.ok, true);
    if (result.ok) {
      assert.equal(result.payload.location_name, "India");
      assert.equal(result.payload.location_type, "country");
    }
  });

  it("rejects short keyword, out-of-range radius, and missing district name", () => {
    const badKeyword = buildCreateSearchPayload({
      keyword: "a",
      businessType: "auto",
      targetingMode: "radius",
      language: "en",
      center: { lat: 28.63, lng: 77.21 },
      radiusKm: 10,
      adminLevel: "district",
    });
    assert.equal(badKeyword.ok, false);
    if (!badKeyword.ok) assert.ok(badKeyword.fieldErrors.keyword);

    const badRadius = buildCreateSearchPayload({
      keyword: "cafes",
      businessType: "b2c",
      targetingMode: "radius",
      language: "en",
      center: { lat: 28.63, lng: 77.21 },
      radiusKm: 120,
      adminLevel: "district",
    });
    assert.equal(badRadius.ok, false);
    if (!badRadius.ok) assert.ok(badRadius.fieldErrors.radiusKm);

    const missingAdminName = buildCreateSearchPayload({
      keyword: "cafes",
      businessType: "b2c",
      targetingMode: "administrative",
      language: "en",
      center: { lat: 28.63, lng: 77.21 },
      radiusKm: 10,
      adminLevel: "district",
      adminLocationName: " ",
    });
    assert.equal(missingAdminName.ok, false);
    if (!missingAdminName.ok) assert.ok(missingAdminName.fieldErrors.adminLocationName);
  });
});
