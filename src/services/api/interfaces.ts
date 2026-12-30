import type {
  AdministrativeLevel,
  BusinessMode,
  TargetingScopeType,
} from "@/types/domain";

/**
 * Typed service contracts aligned with the FastAPI /api/v1 backend.
 * Zero fake implementations or fabricated responses exist.
 */

export type UserRole = "admin" | "manager" | "member" | "viewer";

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface AuthSessionResponse {
  user: AuthUser;
  token_type: "bearer";
  expires_at: string;
  csrf_token: string;
}

export interface LogoutResponse {
  revoked: boolean;
  message: string;
}

export interface AuthService {
  register(payload: RegisterRequest, signal?: AbortSignal): Promise<AuthSessionResponse>;
  login(payload: LoginRequest, signal?: AbortSignal): Promise<AuthSessionResponse>;
  refresh(csrfToken?: string, signal?: AbortSignal): Promise<AuthSessionResponse>;
  logout(csrfToken?: string, signal?: AbortSignal): Promise<LogoutResponse>;
  me(signal?: AbortSignal): Promise<AuthUser>;
}

export interface DashboardSummaryKpis {
  totalSearches: number;
  businessesDiscovered: number;
  websiteOpportunities: number;
  savedLeads: number;
  pendingFollowUps: number;
  reportsGenerated: number;
}

export interface ChartBucket {
  label: string;
  count: number;
}

export interface UpcomingFollowUp {
  id: string;
  business_name: string;
  status: LeadStatusValue;
  follow_up_date: string | null;
}

export interface DashboardSummaryResponse {
  kpis: DashboardSummaryKpis;
  charts: {
    searchActivity: ChartBucket[];
    opportunityBreakdown: ChartBucket[];
  };
  recentSearches: SearchRecordResponse[];
  upcomingFollowUps: UpcomingFollowUp[];
}

export interface DashboardService {
  getSummary(signal?: AbortSignal): Promise<DashboardSummaryResponse>;
}

export type LocationType =
  | "village"
  | "locality"
  | "town"
  | "city"
  | "district"
  | "state"
  | "country";

export type SearchStatus =
  | "pending"
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export interface CreateSearchPayload {
  keyword: string;
  category?: string | null;
  business_type: BusinessMode;
  targeting_mode: TargetingScopeType;
  latitude?: number;
  longitude?: number;
  radius_km?: number;
  location_id?: string;
  location_name?: string;
  location_type?: LocationType | AdministrativeLevel;
  language: "en" | "hi";
}

export interface RunSearchPayload {
  analyze_websites?: boolean;
  max_businesses?: number;
  max_website_checks?: number;
}

export interface LocationSummary {
  id: string;
  name: string;
  location_type: LocationType;
  latitude: number | null;
  longitude: number | null;
  has_boundary_geometry: boolean;
  data_source: string | null;
}

export interface SearchMetricPublic {
  id: string;
  search_id: string;
  provider: string;
  source_period: string | null;
  search_volume_min: number | null;
  search_volume_max: number | null;
  website_demand_min: number | null;
  website_demand_max: number | null;
  confidence: string;
  estimation_method_version: string | null;
  geographic_coverage: Record<string, unknown> | null;
  fetched_at: string;
  keyword?: string | null;
  business_type?: string | null;
}

export interface WebsiteAnalysisDetails {
  reachable?: boolean | null;
  http_status?: number | null;
  has_ssl?: boolean;
  mobile_viewport?: boolean;
  load_time_ms?: number | null;
  title?: string | null;
  meta_description?: string | null;
  has_contact_info?: boolean;
  has_whatsapp_link?: boolean;
  has_enquiry_form?: boolean;
  has_product_or_service_info?: boolean;
  issues?: string[];
  robots_allowed?: boolean | null;
}

export interface CompetitorRecord {
  id: string;
  search_id: string;
  business_name: string;
  category: string | null;
  address: string | null;
  city: string | null;
  district: string | null;
  state: string | null;
  phone: string | null;
  email: string | null;
  website_url: string | null;
  latitude: number | null;
  longitude: number | null;
  source: string;
  source_record_id: string | null;
  website_status: string;
  website_status_label: string;
  opportunity_classification: string;
  website_analysis: WebsiteAnalysisDetails | null;
  last_verified_at: string | null;
  created_at: string;
}

export interface SearchRecordResponse {
  id: string;
  user_id: string | null;
  keyword: string;
  normalized_keyword: string;
  related_keywords?: string[];
  category: string | null;
  business_type: BusinessMode;
  classified_business_type?: string | null;
  targeting_mode: TargetingScopeType;
  location_id: string | null;
  location: LocationSummary | null;
  latitude: number | null;
  longitude: number | null;
  radius_km: number | null;
  language: "en" | "hi";
  status: SearchStatus;
  progress_percent?: number;
  progress_stage?: string | null;
  provider_status: "unavailable" | "partial" | "available";
  status_message: string;
  keyword_provider_status?: "configured" | "not_configured" | "error";
  keyword_provider_message?: string | null;
  discovery_provider_message?: string | null;
  metrics_available: boolean;
  competitors_count: number;
  created_at: string;
  updated_at: string;
}

export interface SearchResultsResponse {
  search: SearchRecordResponse;
  metrics: SearchMetricPublic[];
  competitors: CompetitorRecord[];
  competitors_total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface SearchHistoryResponse {
  items: SearchRecordResponse[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface SearchHistoryQueryParams {
  page?: number;
  pageSize?: number;
  status?: SearchStatus;
  targetingMode?: TargetingScopeType;
}

export interface SearchResultsQueryParams {
  page?: number;
  pageSize?: number;
  opportunity?: string;
  websiteStatus?: string;
  q?: string;
}

export interface SearchService {
  createSearch(
    payload: CreateSearchPayload,
    signal?: AbortSignal
  ): Promise<SearchRecordResponse>;
  runSearch(
    searchId: string,
    payload?: RunSearchPayload,
    signal?: AbortSignal
  ): Promise<SearchRecordResponse>;
  getSearchById(
    searchId: string,
    signal?: AbortSignal
  ): Promise<SearchRecordResponse>;
  getResults(
    searchId: string,
    params?: SearchResultsQueryParams,
    signal?: AbortSignal
  ): Promise<SearchResultsResponse>;
  listHistory(
    params?: SearchHistoryQueryParams,
    signal?: AbortSignal
  ): Promise<SearchHistoryResponse>;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface IntelligenceService {
  listMarketDemand(
    params?: { page?: number; pageSize?: number },
    signal?: AbortSignal
  ): Promise<PaginatedResponse<SearchMetricPublic>>;
  listOpportunities(
    params?: { page?: number; pageSize?: number; classification?: string; q?: string },
    signal?: AbortSignal
  ): Promise<PaginatedResponse<CompetitorRecord>>;
}

export type LeadStatusValue =
  | "new_lead"
  | "not_contacted"
  | "contacted"
  | "interested"
  | "demo_required"
  | "demo_given"
  | "follow_up"
  | "negotiation"
  | "advance_received"
  | "closed_won"
  | "closed_lost";

export interface LeadStatusOption {
  value: LeadStatusValue;
  label: string;
}

export interface LeadRecord {
  id: string;
  user_id: string;
  competitor_id: string | null;
  business_name: string;
  contact_name: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  website: string | null;
  status: LeadStatusValue;
  status_label: string;
  notes: string | null;
  follow_up_date: string | null;
  deal_amount: number | null;
  created_at: string;
  updated_at: string;
  possible_duplicates?: Array<{ id: string; business_name: string; status: string }>;
}

export interface CreateLeadPayload {
  competitor_id?: string | null;
  business_name: string;
  contact_name?: string | null;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  website?: string | null;
  status?: LeadStatusValue;
  notes?: string | null;
  follow_up_date?: string | null;
  deal_amount?: number | null;
}

export interface UpdateLeadPayload {
  business_name?: string;
  contact_name?: string | null;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  website?: string | null;
  status?: LeadStatusValue;
  notes?: string | null;
  follow_up_date?: string | null;
  deal_amount?: number | null;
}

export interface LeadActivityRecord {
  id: string;
  lead_id: string;
  activity_type: string;
  previous_status?: string | null;
  new_status?: string | null;
  note: string | null;
  scheduled_follow_up_at: string | null;
  created_at: string;
}

export interface CrmService {
  listStatuses(signal?: AbortSignal): Promise<{ statuses: LeadStatusOption[] }>;
  listLeads(
    params?: { page?: number; pageSize?: number; status?: string; q?: string },
    signal?: AbortSignal
  ): Promise<PaginatedResponse<LeadRecord>>;
  createLead(payload: CreateLeadPayload, signal?: AbortSignal): Promise<LeadRecord>;
  updateLead(
    leadId: string,
    payload: UpdateLeadPayload,
    signal?: AbortSignal
  ): Promise<LeadRecord>;
  deleteLead(leadId: string, signal?: AbortSignal): Promise<{ deleted: boolean; id: string }>;
  listActivities(
    leadId: string,
    signal?: AbortSignal
  ): Promise<{ items: LeadActivityRecord[] }>;
  addActivity(
    leadId: string,
    payload: { activity_type: string; note: string; scheduled_follow_up_at?: string | null },
    signal?: AbortSignal
  ): Promise<LeadActivityRecord>;
  downloadExportCsv(status?: string): Promise<{ blob: Blob; filename: string | null }>;
}

export interface ReportApiRecord {
  id: string;
  search_id: string | null;
  title: string;
  language: "en" | "hi";
  report_format: string;
  status: string;
  download_url: string | null;
  created_at: string;
}

export interface ReportsService {
  listReports(signal?: AbortSignal): Promise<{ items: ReportApiRecord[]; total: number }>;
  createReport(
    payload: { search_id: string; title?: string; language: "en" | "hi" },
    signal?: AbortSignal
  ): Promise<ReportApiRecord>;
  downloadReport(reportId: string): Promise<{ blob: Blob; filename: string | null }>;
}

export interface AdminOverview {
  users_total: number;
  searches_total: number;
  leads_total: number;
  reports_total: number;
  audit_events_total: number;
  demand_multiplier: number;
}

export interface AdminUserItem {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface ProviderHealthItem {
  provider_id: string;
  category: string;
  configured: boolean;
  enabled: boolean;
  attribution: string;
  pricing_model: string;
  india_coverage: string;
  notes: string | null;
}

export interface AgencyBranding {
  agency_name: string;
  product_name: string;
  tagline: string;
  contact_email: string | null;
  website: string | null;
  disclaimer: string;
}

export interface AuditLogItem {
  id: string;
  actor_user_id: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  details: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string;
}

export interface MarketCountryProfile {
  code: string;
  name: string;
  region: string;
  currency_code: string;
  sample_regions: string[];
}

export interface MarketOpportunityPayload {
  keyword: string;
  country_code: string;
  country_name?: string | null;
  state_region?: string | null;
  city_area?: string | null;
  radius_km?: number | null;
  business_type: BusinessMode;
  language: "en" | "hi";
}

export interface MarketOpportunityMetrics {
  estimated_monthly_search_volume_min: number | null;
  estimated_monthly_search_volume_max: number | null;
  estimated_website_opening_intent_min: number | null;
  estimated_website_opening_intent_max: number | null;
  illustrative_intent_pct_min: number | null;
  illustrative_intent_pct_max: number | null;
  potential_lost_opportunity_min: number | null;
  potential_lost_opportunity_max: number | null;
  illustrative_lost_share_pct_min?: number | null;
  illustrative_lost_share_pct_max?: number | null;
  verified_owner_buying_intent: string;
}

export interface MarketCoverageSummary {
  country_code: string;
  country_name: string;
  region: string;
  state_region: string | null;
  city_area: string | null;
  geographic_scope: "country" | "state" | "city" | "radius";
  radius_km: number | null;
  coverage_label: string;
  internet_penetration_pct: number | null;
  digital_search_tier: string;
  local_market_scale: string;
  country_scaling_factor?: number | null;
  factors_considered: string[];
}

export interface LocationComparisonItem {
  label: string;
  scope: string;
  country_code: string;
  search_volume_min: number;
  search_volume_max: number;
  website_intent_min: number;
  website_intent_max: number;
  is_selected: boolean;
}

export interface MarketOpportunityResponse {
  keyword: string;
  normalized_keyword: string;
  business_type_requested: BusinessMode;
  classified_business_type: string;
  keyword_category: string;
  related_keywords: string[];
  data_source_mode: "live_provider" | "illustrative_scenario" | "unavailable";
  is_illustrative: boolean;
  data_source_label: string;
  provider_configured: boolean;
  provider_citation: string | null;
  metrics: MarketOpportunityMetrics;
  coverage: MarketCoverageSummary;
  location_comparison: LocationComparisonItem[];
  disclaimer: string;
}

export interface MarketScenarioSettings {
  illustrative_scenarios_enabled: boolean;
  india_general_search_min: number;
  india_general_search_max: number;
  india_general_intent_min: number;
  india_general_intent_max: number;
  india_general_intent_pct_min?: number;
  india_general_intent_pct_max?: number;
  india_b2b_search_min: number;
  india_b2b_search_max: number;
  india_b2b_intent_min: number;
  india_b2b_intent_max: number;
  lost_opportunity_share_pct_min: number;
  lost_opportunity_share_pct_max: number;
  country_overrides?: Array<Record<string, unknown>>;
}

export interface MarketOpportunityService {
  listCountries(signal?: AbortSignal): Promise<MarketCountryProfile[]>;
  analyseMarket(
    payload: MarketOpportunityPayload,
    signal?: AbortSignal
  ): Promise<MarketOpportunityResponse>;
}

export interface AdminService {
  getOverview(signal?: AbortSignal): Promise<AdminOverview>;
  listUsers(signal?: AbortSignal): Promise<{ items: AdminUserItem[] }>;
  updateUser(
    userId: string,
    payload: { role?: UserRole; is_active?: boolean },
    signal?: AbortSignal
  ): Promise<AdminUserItem>;
  listProviders(signal?: AbortSignal): Promise<{ items: ProviderHealthItem[] }>;
  testProvider(
    providerId: string,
    signal?: AbortSignal
  ): Promise<{
    provider_id: string;
    status: string;
    message: string;
    configured: boolean;
  }>;
  getDemandSettings(signal?: AbortSignal): Promise<{
    multiplier: number;
    estimation_method_version: string;
    branding: AgencyBranding;
  }>;
  updateDemandMultiplier(
    multiplier: number,
    signal?: AbortSignal
  ): Promise<{ multiplier: number }>;
  updateBranding(
    payload: AgencyBranding,
    signal?: AbortSignal
  ): Promise<{ branding: AgencyBranding }>;
  getMarketScenarios(signal?: AbortSignal): Promise<MarketScenarioSettings>;
  updateMarketScenarios(
    payload: MarketScenarioSettings,
    signal?: AbortSignal
  ): Promise<MarketScenarioSettings>;
  listAuditLogs(
    limit?: number,
    signal?: AbortSignal
  ): Promise<{ items: AuditLogItem[] }>;
}

export interface LocalFalconApiRegistry {
  auth: AuthService;
  dashboard: DashboardService;
  search: SearchService;
  intelligence: IntelligenceService;
  marketOpportunity: MarketOpportunityService;
  crm: CrmService;
  reports: ReportsService;
  admin: AdminService;
}
