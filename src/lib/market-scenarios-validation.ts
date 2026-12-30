import type { MarketScenarioSettings } from "@/services/api/interfaces";

export const DEFAULT_INDIA_BASELINE_SETTINGS = {
  india_general_search_min: 12000,
  india_general_search_max: 20000,
  india_general_intent_min: 8000,
  india_general_intent_max: 15000,
  india_b2b_search_min: 6000,
  india_b2b_search_max: 10000,
  india_b2b_intent_min: 4500,
  india_b2b_intent_max: 7500,
  lost_opportunity_share_pct_min: 55,
  lost_opportunity_share_pct_max: 75,
} as const;

export function validateMarketScenarioSettings(
  s: MarketScenarioSettings
): string | null {
  const volumeFields: Array<[string, number]> = [
    ["India B2C Search Volume Minimum", s.india_general_search_min],
    ["India B2C Search Volume Maximum", s.india_general_search_max],
    ["India B2C Website Intent Minimum", s.india_general_intent_min],
    ["India B2C Website Intent Maximum", s.india_general_intent_max],
    ["India B2B Search Volume Minimum", s.india_b2b_search_min],
    ["India B2B Search Volume Maximum", s.india_b2b_search_max],
    ["India B2B Website Intent Minimum", s.india_b2b_intent_min],
    ["India B2B Website Intent Maximum", s.india_b2b_intent_max],
    ["Lost Opportunity % Minimum", s.lost_opportunity_share_pct_min],
    ["Lost Opportunity % Maximum", s.lost_opportunity_share_pct_max],
  ];

  for (const [label, value] of volumeFields) {
    if (!Number.isFinite(value) || value < 0) {
      return `${label} cannot be negative.`;
    }
  }

  if (s.india_general_search_min < 100 || s.india_general_search_max < 100) {
    return "India B2C Search Volume values must be at least 100.";
  }
  if (s.india_general_intent_min < 50 || s.india_general_intent_max < 50) {
    return "India B2C Website Intent values must be at least 50.";
  }
  if (s.india_general_search_min >= s.india_general_search_max) {
    return "India B2C Search Volume Minimum must be lower than Search Volume Maximum.";
  }
  if (s.india_general_intent_min >= s.india_general_intent_max) {
    return "India B2C Website Intent Minimum must be lower than Website Intent Maximum.";
  }
  if (s.india_general_intent_min > s.india_general_search_min) {
    return "India B2C Website Intent Minimum cannot exceed India B2C Search Volume Minimum.";
  }
  if (s.india_general_intent_max > s.india_general_search_max) {
    return "India B2C Website Intent Maximum cannot exceed India B2C Search Volume Maximum.";
  }

  if (s.india_b2b_search_min < 100 || s.india_b2b_search_max < 100) {
    return "India B2B Search Volume values must be at least 100.";
  }
  if (s.india_b2b_intent_min < 50 || s.india_b2b_intent_max < 50) {
    return "India B2B Website Intent values must be at least 50.";
  }
  if (s.india_b2b_search_min >= s.india_b2b_search_max) {
    return "India B2B Search Volume Minimum must be lower than Search Volume Maximum.";
  }
  if (s.india_b2b_intent_min >= s.india_b2b_intent_max) {
    return "India B2B Website Intent Minimum must be lower than Website Intent Maximum.";
  }
  if (s.india_b2b_intent_min > s.india_b2b_search_min) {
    return "India B2B Website Intent Minimum cannot exceed India B2B Search Volume Minimum.";
  }
  if (s.india_b2b_intent_max > s.india_b2b_search_max) {
    return "India B2B Website Intent Maximum cannot exceed India B2B Search Volume Maximum.";
  }

  if (
    s.lost_opportunity_share_pct_min < 10 ||
    s.lost_opportunity_share_pct_max > 95
  ) {
    return "Lost Opportunity % values must be between 10 and 95.";
  }
  if (s.lost_opportunity_share_pct_min >= s.lost_opportunity_share_pct_max) {
    return "Lost Opportunity % Minimum must be lower than Lost Opportunity % Maximum.";
  }

  return null;
}
