import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, it } from "node:test";
import {
  DEFAULT_INDIA_BASELINE_SETTINGS,
  validateMarketScenarioSettings,
} from "../src/lib/market-scenarios-validation.ts";

const VALID_BASE = {
  illustrative_scenarios_enabled: true,
  ...DEFAULT_INDIA_BASELINE_SETTINGS,
};

describe("validateMarketScenarioSettings", () => {
  it("accepts the default India B2C and B2B baselines", () => {
    assert.equal(validateMarketScenarioSettings(VALID_BASE), null);
    assert.equal(DEFAULT_INDIA_BASELINE_SETTINGS.india_general_search_min, 12000);
    assert.equal(DEFAULT_INDIA_BASELINE_SETTINGS.india_general_search_max, 20000);
    assert.equal(DEFAULT_INDIA_BASELINE_SETTINGS.india_general_intent_min, 8000);
    assert.equal(DEFAULT_INDIA_BASELINE_SETTINGS.india_general_intent_max, 15000);
    assert.equal(DEFAULT_INDIA_BASELINE_SETTINGS.india_b2b_search_min, 6000);
    assert.equal(DEFAULT_INDIA_BASELINE_SETTINGS.india_b2b_search_max, 10000);
    assert.equal(DEFAULT_INDIA_BASELINE_SETTINGS.india_b2b_intent_min, 4500);
    assert.equal(DEFAULT_INDIA_BASELINE_SETTINGS.india_b2b_intent_max, 7500);
  });

  it("rejects negative values, min >= max, and intent exceeding search volume", () => {
    assert.match(
      validateMarketScenarioSettings({ ...VALID_BASE, india_general_search_min: -1 }) ?? "",
      /negative/i
    );
    assert.match(
      validateMarketScenarioSettings({
        ...VALID_BASE,
        india_general_search_min: 20000,
        india_general_search_max: 20000,
      }) ?? "",
      /lower than/i
    );
    assert.match(
      validateMarketScenarioSettings({ ...VALID_BASE, india_general_intent_max: 21000 }) ?? "",
      /cannot exceed/i
    );
    assert.match(
      validateMarketScenarioSettings({ ...VALID_BASE, india_b2b_intent_min: 6500 }) ?? "",
      /cannot exceed/i
    );
    assert.match(
      validateMarketScenarioSettings({
        ...VALID_BASE,
        india_b2b_search_min: 10000,
        india_b2b_search_max: 9000,
      }) ?? "",
      /lower than/i
    );
    assert.match(
      validateMarketScenarioSettings({
        ...VALID_BASE,
        lost_opportunity_share_pct_min: 75,
        lost_opportunity_share_pct_max: 75,
      }) ?? "",
      /lower than/i
    );
  });
});

describe("AdminView India Baseline Volume Settings UI", () => {
  const adminSrc = readFileSync(
    resolve(import.meta.dirname, "../src/features/admin/admin-view.tsx"),
    "utf8"
  );

  it("renders the India Baseline Volume Settings section with B2C and B2B controls", () => {
    assert.equal(adminSrc.includes("India Baseline Volume Settings"), true);
    assert.equal(adminSrc.includes("India B2C Baseline"), true);
    assert.equal(adminSrc.includes("India B2B Baseline"), true);
    assert.equal(adminSrc.includes("validateMarketScenarioSettings"), true);
    assert.equal(adminSrc.includes("Reset to Defaults"), true);
  });
});
