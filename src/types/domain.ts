export type BusinessMode = "auto" | "b2b" | "b2c";

export type TargetingScopeType = "radius" | "administrative";

export type AdministrativeLevel = "district" | "state" | "country";

export interface GeoPoint {
  lat: number;
  lng: number;
}

export interface SearchCriteria {
  keyword: string;
  businessMode: BusinessMode;
  targetingScope: TargetingScopeType;
  administrativeLevel: AdministrativeLevel | null;
  administrativeLabel: string | null;
  locationLabel: string;
  center: GeoPoint;
  radiusKm: number;
}

export interface KpiMetric {
  id:
    | "totalSearches"
    | "businessesDiscovered"
    | "websiteOpportunities"
    | "savedLeads"
    | "pendingFollowUps"
    | "reportsGenerated";
  value: number | null;
  updatedAt: string | null;
}

export interface SearchHistoryRecord {
  id: string;
  keyword: string;
  businessMode: BusinessMode;
  targetingScope: TargetingScopeType;
  locationLabel: string;
  center: GeoPoint | null;
  radiusKm: number | null;
  administrativeLevel: AdministrativeLevel | null;
  businessesFound: number | null;
  status: "queued" | "running" | "completed" | "failed";
  createdAt: string;
}

export interface ProspectRecord {
  id: string;
  name: string;
  category: string;
  location: string;
  hasWebsite: boolean | null;
  websiteUrl: string | null;
  opportunityType: "no_website" | "needs_redesign" | "seo_gap" | "unknown";
  savedAt: string;
}

export interface CrmLeadRecord {
  id: string;
  prospectId: string;
  businessName: string;
  stage: "new" | "contacted" | "qualified" | "proposal" | "won" | "lost";
  nextFollowUpAt: string | null;
  ownerName: string;
}

export interface ReportRecord {
  id: string;
  title: string;
  searchId: string;
  format: "pdf" | "csv" | "xlsx";
  generatedAt: string;
}

export interface ActivityRecord {
  id: string;
  type: "search" | "lead_saved" | "follow_up" | "report";
  title: string;
  timestamp: string;
}
