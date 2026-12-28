import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, it } from "node:test";

const VIEW_PATH = resolve(
  import.meta.dirname,
  "../src/features/market-opportunity/market-opportunity-view.tsx"
);

describe("MarketOpportunityView clean dashboard contract", () => {
  const source = readFileSync(VIEW_PATH, "utf8");

  it("removes the yellow warning/disclaimer banner and duplicate warning badges", () => {
    assert.equal(source.includes("border-amber-300 bg-amber-50"), false);
    assert.equal(source.includes("Simulated Scenario — Not Actual Google Data"), false);
    assert.equal(source.includes("वास्तविक Google खोज संख्या नहीं"), false);
    assert.equal(source.includes("Strict Data Provenance Banner"), false);
    assert.equal(source.includes("AlertTriangle"), false);
  });

  it("preserves core Market Opportunity features and data-source tracking", () => {
    assert.equal(source.includes("sticky top-16"), true);
    assert.equal(source.includes("Estimated Monthly Search Volume"), true);
    assert.equal(source.includes("Estimated Monthly Website-Opening Intent"), true);
    assert.equal(source.includes("Potential Lost Online Opportunity"), true);
    assert.equal(source.includes("Geographic Market Coverage"), true);
    assert.equal(source.includes("Demand Comparison by Location"), true);
    assert.equal(source.includes("Opportunity Range Breakdown"), true);
    assert.equal(source.includes("result.data_source_label"), true);
    assert.equal(source.includes("result.data_source_mode"), true);
    assert.equal(source.includes('(["auto", "b2b", "b2c"] as BusinessMode[])'), true);
    assert.equal(source.includes("resultsAnchorRef.current?.scrollIntoView"), true);
  });
});
