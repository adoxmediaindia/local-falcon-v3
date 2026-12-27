import { apiDownloadBlob, apiRequest } from "@/lib/api-client";
import type {
  AdminOverview,
  AdminUserItem,
  AgencyBranding,
  AuditLogItem,
  AuthSessionResponse,
  AuthUser,
  CompetitorRecord,
  CreateLeadPayload,
  CreateSearchPayload,
  DashboardSummaryResponse,
  LeadActivityRecord,
  LeadRecord,
  LeadStatusOption,
  LocalFalconApiRegistry,
  LoginRequest,
  LogoutResponse,
  MarketCountryProfile,
  MarketOpportunityPayload,
  MarketOpportunityResponse,
  MarketScenarioSettings,
  PaginatedResponse,
  ProviderHealthItem,
  RegisterRequest,
  ReportApiRecord,
  RunSearchPayload,
  SearchHistoryQueryParams,
  SearchHistoryResponse,
  SearchMetricPublic,
  SearchRecordResponse,
  SearchResultsQueryParams,
  SearchResultsResponse,
  UpdateLeadPayload,
} from "./interfaces";

export const apiServices: LocalFalconApiRegistry = {
  auth: {
    register: (payload: RegisterRequest, signal) =>
      apiRequest<AuthSessionResponse>("/v1/auth/register", {
        method: "POST",
        body: payload,
        signal,
      }),
    login: (payload: LoginRequest, signal) =>
      apiRequest<AuthSessionResponse>("/v1/auth/login", {
        method: "POST",
        body: payload,
        signal,
      }),
    refresh: (csrfToken, signal) =>
      apiRequest<AuthSessionResponse>("/v1/auth/refresh", {
        method: "POST",
        headers: csrfToken ? { "X-CSRF-Token": csrfToken } : undefined,
        signal,
      }),
    logout: (csrfToken, signal) =>
      apiRequest<LogoutResponse>("/v1/auth/logout", {
        method: "POST",
        headers: csrfToken ? { "X-CSRF-Token": csrfToken } : undefined,
        signal,
      }),
    me: (signal) => apiRequest<AuthUser>("/v1/auth/me", { signal }),
  },
  dashboard: {
    getSummary: (signal) =>
      apiRequest<DashboardSummaryResponse>("/v1/dashboard/summary", { signal }),
  },
  search: {
    createSearch: (payload: CreateSearchPayload, signal) =>
      apiRequest<SearchRecordResponse>("/v1/search", {
        method: "POST",
        body: payload,
        signal,
      }),
    runSearch: (searchId: string, payload: RunSearchPayload = {}, signal) =>
      apiRequest<SearchRecordResponse>(
        `/v1/search/${encodeURIComponent(searchId)}/run`,
        {
          method: "POST",
          body: payload,
          signal,
        }
      ),
    getSearchById: (searchId: string, signal) =>
      apiRequest<SearchRecordResponse>(`/v1/search/${encodeURIComponent(searchId)}`, {
        method: "GET",
        signal,
      }),
    getResults: (searchId: string, params: SearchResultsQueryParams = {}, signal) => {
      const qs = new URLSearchParams();
      if (params.page !== undefined) qs.set("page", String(params.page));
      if (params.pageSize !== undefined) qs.set("page_size", String(params.pageSize));
      if (params.opportunity) qs.set("opportunity", params.opportunity);
      if (params.websiteStatus) qs.set("website_status", params.websiteStatus);
      if (params.q) qs.set("q", params.q);
      const query = qs.toString();
      return apiRequest<SearchResultsResponse>(
        `/v1/search/${encodeURIComponent(searchId)}/results${query ? `?${query}` : ""}`,
        { method: "GET", signal }
      );
    },
    listHistory: (params: SearchHistoryQueryParams = {}, signal) => {
      const qs = new URLSearchParams();
      if (params.page !== undefined) qs.set("page", String(params.page));
      if (params.pageSize !== undefined) qs.set("page_size", String(params.pageSize));
      if (params.status) qs.set("status", params.status);
      if (params.targetingMode) qs.set("targeting_mode", params.targetingMode);
      const query = qs.toString();
      return apiRequest<SearchHistoryResponse>(
        `/v1/search/history${query ? `?${query}` : ""}`,
        { method: "GET", signal }
      );
    },
  },
  intelligence: {
    listMarketDemand: (params = {}, signal) => {
      const qs = new URLSearchParams();
      if (params.page !== undefined) qs.set("page", String(params.page));
      if (params.pageSize !== undefined) qs.set("page_size", String(params.pageSize));
      const query = qs.toString();
      return apiRequest<PaginatedResponse<SearchMetricPublic>>(
        `/v1/market-demand${query ? `?${query}` : ""}`,
        { signal }
      );
    },
    listOpportunities: (params = {}, signal) => {
      const qs = new URLSearchParams();
      if (params.page !== undefined) qs.set("page", String(params.page));
      if (params.pageSize !== undefined) qs.set("page_size", String(params.pageSize));
      if (params.classification) qs.set("classification", params.classification);
      if (params.q) qs.set("q", params.q);
      const query = qs.toString();
      return apiRequest<PaginatedResponse<CompetitorRecord>>(
        `/v1/opportunities${query ? `?${query}` : ""}`,
        { signal }
      );
    },
  },
  marketOpportunity: {
    listCountries: (signal) =>
      apiRequest<MarketCountryProfile[]>("/v1/market-opportunity/countries", { signal }),
    analyseMarket: (payload: MarketOpportunityPayload, signal) =>
      apiRequest<MarketOpportunityResponse>("/v1/market-opportunity/analyse", {
        method: "POST",
        body: payload,
        signal,
      }),
  },
  crm: {
    listStatuses: (signal) =>
      apiRequest<{ statuses: LeadStatusOption[] }>("/v1/leads/statuses", { signal }),
    listLeads: (params = {}, signal) => {
      const qs = new URLSearchParams();
      if (params.page !== undefined) qs.set("page", String(params.page));
      if (params.pageSize !== undefined) qs.set("page_size", String(params.pageSize));
      if (params.status) qs.set("status", params.status);
      if (params.q) qs.set("q", params.q);
      const query = qs.toString();
      return apiRequest<PaginatedResponse<LeadRecord>>(
        `/v1/leads${query ? `?${query}` : ""}`,
        { signal }
      );
    },
    createLead: (payload: CreateLeadPayload, signal) =>
      apiRequest<LeadRecord>("/v1/leads", { method: "POST", body: payload, signal }),
    updateLead: (leadId: string, payload: UpdateLeadPayload, signal) =>
      apiRequest<LeadRecord>(`/v1/leads/${encodeURIComponent(leadId)}`, {
        method: "PATCH",
        body: payload,
        signal,
      }),
    deleteLead: (leadId: string, signal) =>
      apiRequest<{ deleted: boolean; id: string }>(
        `/v1/leads/${encodeURIComponent(leadId)}`,
        { method: "DELETE", signal }
      ),
    listActivities: (leadId: string, signal) =>
      apiRequest<{ items: LeadActivityRecord[] }>(
        `/v1/leads/${encodeURIComponent(leadId)}/activities`,
        { signal }
      ),
    addActivity: (leadId: string, payload, signal) =>
      apiRequest<LeadActivityRecord>(
        `/v1/leads/${encodeURIComponent(leadId)}/activities`,
        { method: "POST", body: payload, signal }
      ),
    downloadExportCsv: (status) => {
      const query = status ? `?status=${encodeURIComponent(status)}` : "";
      return apiDownloadBlob(`/v1/leads/export${query}`);
    },
  },
  reports: {
    listReports: (signal) =>
      apiRequest<{ items: ReportApiRecord[]; total: number }>("/v1/reports", { signal }),
    createReport: (payload, signal) =>
      apiRequest<ReportApiRecord>("/v1/reports", { method: "POST", body: payload, signal }),
    downloadReport: (reportId: string) =>
      apiDownloadBlob(`/v1/reports/${encodeURIComponent(reportId)}/download`),
  },
  admin: {
    getOverview: (signal) => apiRequest<AdminOverview>("/v1/admin/overview", { signal }),
    listUsers: (signal) =>
      apiRequest<{ items: AdminUserItem[] }>("/v1/admin/users", { signal }),
    updateUser: (userId, payload, signal) =>
      apiRequest<AdminUserItem>(`/v1/admin/users/${encodeURIComponent(userId)}`, {
        method: "PATCH",
        body: payload,
        signal,
      }),
    listProviders: (signal) =>
      apiRequest<{ items: ProviderHealthItem[] }>("/v1/admin/providers", { signal }),
    testProvider: (providerId, signal) =>
      apiRequest<{
        provider_id: string;
        status: string;
        message: string;
        configured: boolean;
      }>(`/v1/admin/providers/${encodeURIComponent(providerId)}/test`, {
        method: "POST",
        signal,
      }),
    getDemandSettings: (signal) =>
      apiRequest<{
        multiplier: number;
        estimation_method_version: string;
        branding: AgencyBranding;
      }>("/v1/admin/settings/demand", { signal }),
    updateDemandMultiplier: (multiplier, signal) =>
      apiRequest<{ multiplier: number }>("/v1/admin/settings/demand", {
        method: "PUT",
        body: { multiplier },
        signal,
      }),
    updateBranding: (payload, signal) =>
      apiRequest<{ branding: AgencyBranding }>("/v1/admin/settings/branding", {
        method: "PUT",
        body: payload,
        signal,
      }),
    getMarketScenarios: (signal) =>
      apiRequest<MarketScenarioSettings>("/v1/admin/settings/market-scenarios", {
        signal,
      }),
    updateMarketScenarios: (payload, signal) =>
      apiRequest<MarketScenarioSettings>("/v1/admin/settings/market-scenarios", {
        method: "PUT",
        body: payload,
        signal,
      }),
    listAuditLogs: (limit = 50, signal) =>
      apiRequest<{ items: AuditLogItem[] }>(`/v1/admin/audit-logs?limit=${limit}`, {
        signal,
      }),
  },
};

export type * from "./interfaces";
