"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Loader2, RefreshCw, ShieldAlert, ShieldCheck } from "lucide-react";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiHttpError } from "@/lib/api-client";
import {
  DEFAULT_INDIA_BASELINE_SETTINGS,
  validateMarketScenarioSettings,
} from "@/lib/market-scenarios-validation";
import {
  apiServices,
  type AdminOverview,
  type AdminUserItem,
  type AgencyBranding,
  type AuditLogItem,
  type MarketScenarioSettings,
  type ProviderHealthItem,
  type UserRole,
} from "@/services/api";

export function AdminView() {
  const { user, refreshSession } = useAuth();
  const isAdmin = user?.role === "admin";

  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [providers, setProviders] = useState<ProviderHealthItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [multiplierInput, setMultiplierInput] = useState("0.70");
  const [branding, setBranding] = useState<AgencyBranding | null>(null);
  const [scenarios, setScenarios] = useState<MarketScenarioSettings | null>(null);
  const [savingScenarios, setSavingScenarios] = useState(false);
  const [scenarioError, setScenarioError] = useState<string | null>(null);

  const [reloadToken, setReloadToken] = useState(0);
  const [loadedKey, setLoadedKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [savingMultiplier, setSavingMultiplier] = useState(false);
  const [savingBranding, setSavingBranding] = useState(false);
  const [testingProvider, setTestingProvider] = useState<string | null>(null);
  const [providerTestResults, setProviderTestResults] = useState<
    Record<string, { status: string; message: string }>
  >({});

  const handleTestProvider = async (providerId: string) => {
    setTestingProvider(providerId);
    try {
      const res = await withRefresh(() => apiServices.admin.testProvider(providerId));
      setProviderTestResults((prev) => ({
        ...prev,
        [providerId]: { status: res.status, message: res.message },
      }));
    } catch (err) {
      setProviderTestResults((prev) => ({
        ...prev,
        [providerId]: {
          status: "error",
          message: err instanceof Error ? err.message : "Test failed.",
        },
      }));
    } finally {
      setTestingProvider(null);
    }
  };

  const requestKey = `${reloadToken}:${isAdmin}`;
  const isLoading = isAdmin && loadedKey !== requestKey;

  const withRefresh = useCallback(
    async <T,>(fn: () => Promise<T>): Promise<T> => {
      try {
        return await fn();
      } catch (err) {
        if (err instanceof ApiHttpError && err.status === 401) {
          const refreshed = await refreshSession();
          if (!refreshed) throw err;
          return await fn();
        }
        throw err;
      }
    },
    [refreshSession]
  );

  useEffect(() => {
    if (!isAdmin) return;
    let active = true;
    const load = async () => {
      try {
        const [ov, uRes, pRes, sRes, aRes, mRes] = await Promise.all([
          withRefresh(() => apiServices.admin.getOverview()),
          withRefresh(() => apiServices.admin.listUsers()),
          withRefresh(() => apiServices.admin.listProviders()),
          withRefresh(() => apiServices.admin.getDemandSettings()),
          withRefresh(() => apiServices.admin.listAuditLogs(50)),
          withRefresh(() => apiServices.admin.getMarketScenarios()),
        ]);
        if (!active) return;
        setOverview(ov);
        setUsers(uRes.items);
        setProviders(pRes.items);
        setMultiplierInput(String(sRes.multiplier));
        setBranding(sRes.branding);
        setAuditLogs(aRes.items);
        setScenarios(mRes);
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load admin console.");
      } finally {
        if (active) setLoadedKey(requestKey);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [isAdmin, requestKey, withRefresh]);

  if (!isAdmin) {
    return (
      <div className="space-y-6">
        <PageHeader title="Admin Panel" subtitle="Restricted to administrators." />
        <Card>
          <CardContent className="flex items-center gap-3 p-6 text-sm text-red-900">
            <ShieldAlert className="h-5 w-5 shrink-0 text-red-700" aria-hidden="true" />
            <span>You do not have administrator permissions to view this module.</span>
          </CardContent>
        </Card>
      </div>
    );
  }

  const handleSaveMultiplier = async (e: React.FormEvent) => {
    e.preventDefault();
    const val = Number(multiplierInput);
    if (!Number.isFinite(val) || val <= 0 || val > 1) {
      setNotice("Multiplier must be between 0.01 and 1.00.");
      return;
    }
    setSavingMultiplier(true);
    setNotice(null);
    try {
      const res = await withRefresh(() => apiServices.admin.updateDemandMultiplier(val));
      setMultiplierInput(String(res.multiplier));
      setNotice(`Demand multiplier updated to ${res.multiplier} and logged in audit trail.`);
      setReloadToken((n) => n + 1);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to update multiplier.");
    } finally {
      setSavingMultiplier(false);
    }
  };

  const handleSaveBranding = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!branding) return;
    setSavingBranding(true);
    setNotice(null);
    try {
      await withRefresh(() => apiServices.admin.updateBranding(branding));
      setNotice("Agency report branding saved.");
      setReloadToken((n) => n + 1);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to update branding.");
    } finally {
      setSavingBranding(false);
    }
  };

  const handleSaveScenarios = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scenarios) return;
    const validationError = validateMarketScenarioSettings(scenarios);
    if (validationError) {
      setScenarioError(validationError);
      setNotice(null);
      return;
    }
    setSavingScenarios(true);
    setScenarioError(null);
    setNotice(null);
    try {
      const updated = await withRefresh(() =>
        apiServices.admin.updateMarketScenarios(scenarios)
      );
      setScenarios(updated);
      setNotice(
        "India Baseline Volume Settings saved and audit-logged. All foreign countries now recalculate automatically from this baseline."
      );
      setReloadToken((n) => n + 1);
    } catch (err) {
      setScenarioError(
        err instanceof Error
          ? err.message
          : "Failed to update India Baseline Volume Settings."
      );
    } finally {
      setSavingScenarios(false);
    }
  };

  const handleResetScenarioDefaults = () => {
    if (!scenarios) return;
    setScenarioError(null);
    setScenarios({
      ...scenarios,
      ...DEFAULT_INDIA_BASELINE_SETTINGS,
    });
  };

  const handleRoleChange = async (targetId: string, role: UserRole) => {
    try {
      await withRefresh(() => apiServices.admin.updateUser(targetId, { role }));
      setReloadToken((n) => n + 1);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to update role.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Admin Panel"
        subtitle="Manage users, demand estimation controls, providers, branding, and audit logs."
        badge={
          <Badge variant="default" className="gap-1">
            <ShieldCheck className="h-3 w-3" aria-hidden="true" />
            <span>Admin RBAC</span>
          </Badge>
        }
        actions={
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setReloadToken((n) => n + 1)}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} aria-hidden="true" />
            <span>Refresh</span>
          </Button>
        }
      />

      {notice ? (
        <div role="status" className="rounded-lg border border-blue-200 bg-accent-soft px-3.5 py-2 text-xs text-primary">
          {notice}
        </div>
      ) : null}

      {error ? (
        <ErrorState
          title="Admin API error"
          description={error}
          onRetry={() => setReloadToken((n) => n + 1)}
          retryLabel="Retry"
        />
      ) : null}

      {isLoading && !overview ? (
        <Skeleton className="h-32 w-full rounded-xl" />
      ) : overview ? (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
          {[
            ["Users", overview.users_total],
            ["Searches", overview.searches_total],
            ["Leads", overview.leads_total],
            ["Reports", overview.reports_total],
            ["Audit Events", overview.audit_events_total],
          ].map(([label, val]) => (
            <Card key={String(label)}>
              <CardContent className="p-4">
                <p className="text-xs text-muted-foreground">{label}</p>
                <p className="mt-1 text-2xl font-bold tabular-nums">{val}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Internal Demand Multiplier (admin-only!) */}
        <Card>
          <CardHeader>
            <CardTitle>Demand Estimation Settings (Admin Only)</CardTitle>
            <CardDescription>
              Default multiplier is 0.70. Never exposed to standard workspace users or PDF reports.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSaveMultiplier} className="flex items-end gap-3">
              <div className="flex-1 space-y-1.5">
                <Label htmlFor="admin-multiplier">Website Demand Multiplier (0.01 – 1.00)</Label>
                <Input
                  id="admin-multiplier"
                  type="number"
                  step="0.01"
                  min="0.01"
                  max="1"
                  value={multiplierInput}
                  onChange={(e) => setMultiplierInput(e.target.value)}
                />
              </div>
              <Button type="submit" disabled={savingMultiplier}>
                {savingMultiplier ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                <span>Save</span>
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Agency branding */}
        <Card>
          <CardHeader>
            <CardTitle>PDF Report Branding</CardTitle>
          </CardHeader>
          <CardContent>
            {branding ? (
              <form onSubmit={handleSaveBranding} className="space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <Label htmlFor="brand-agency">Agency name</Label>
                    <Input
                      id="brand-agency"
                      value={branding.agency_name}
                      onChange={(e) => setBranding({ ...branding, agency_name: e.target.value })}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="brand-product">Product name</Label>
                    <Input
                      id="brand-product"
                      value={branding.product_name}
                      onChange={(e) => setBranding({ ...branding, product_name: e.target.value })}
                    />
                  </div>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="brand-disclaimer">Disclaimer</Label>
                  <Input
                    id="brand-disclaimer"
                    value={branding.disclaimer}
                    onChange={(e) => setBranding({ ...branding, disclaimer: e.target.value })}
                  />
                </div>
                <Button type="submit" size="sm" disabled={savingBranding}>
                  Save Branding
                </Button>
              </form>
            ) : (
              <Skeleton className="h-24 w-full" />
            )}
          </CardContent>
        </Card>
      </div>

      {/* India Baseline Volume Settings */}
      <Card>
        <CardHeader>
          <CardTitle>India Baseline Volume Settings</CardTitle>
          <CardDescription>
            Adjust India&apos;s B2C and B2B monthly search volume and website-opening intent baselines (used only when live DataForSEO provider data is unavailable). All supported foreign countries (USA, UAE, UK, Germany, France, Italy, Spain, Netherlands, Canada, Australia, Singapore, and others) automatically recalculate using these values multiplied by their population-first country scaling factors. Keyword-specific variation remains active.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {scenarios ? (
            <form onSubmit={handleSaveScenarios} className="space-y-5" noValidate>
              {scenarioError ? (
                <div
                  role="alert"
                  className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-medium text-red-900"
                >
                  {scenarioError}
                </div>
              ) : null}

              <label className="flex items-center gap-2 text-xs font-medium text-foreground cursor-pointer">
                <input
                  type="checkbox"
                  checked={scenarios.illustrative_scenarios_enabled}
                  onChange={(e) => {
                    setScenarioError(null);
                    setScenarios({
                      ...scenarios,
                      illustrative_scenarios_enabled: e.target.checked,
                    });
                  }}
                  className="h-4 w-4 rounded border-border accent-primary"
                />
                <span>Enable illustrative scenario estimates when live provider data is unavailable</span>
              </label>

              {/* B2C Baseline Group */}
              <div className="space-y-2.5 rounded-lg border border-border/80 bg-muted/20 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-primary">
                    India B2C Baseline
                  </h3>
                  <span className="text-[11px] text-muted-foreground">
                    Defaults: Search 12,000–20,000 · Intent 8,000–15,000
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="space-y-1">
                    <Label htmlFor="sc-gen-min">Search Volume Minimum</Label>
                    <Input
                      id="sc-gen-min"
                      type="number"
                      min={100}
                      max={10000000}
                      value={scenarios.india_general_search_min}
                      onChange={(e) => {
                        setScenarioError(null);
                        setScenarios({
                          ...scenarios,
                          india_general_search_min: e.target.value === "" ? 0 : Number(e.target.value),
                        });
                      }}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sc-gen-max">Search Volume Maximum</Label>
                    <Input
                      id="sc-gen-max"
                      type="number"
                      min={100}
                      max={10000000}
                      value={scenarios.india_general_search_max}
                      onChange={(e) => {
                        setScenarioError(null);
                        setScenarios({
                          ...scenarios,
                          india_general_search_max: e.target.value === "" ? 0 : Number(e.target.value),
                        });
                      }}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sc-gen-imin">Website Intent Minimum</Label>
                    <Input
                      id="sc-gen-imin"
                      type="number"
                      min={50}
                      max={10000000}
                      value={scenarios.india_general_intent_min}
                      onChange={(e) => {
                        setScenarioError(null);
                        setScenarios({
                          ...scenarios,
                          india_general_intent_min: e.target.value === "" ? 0 : Number(e.target.value),
                        });
                      }}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sc-gen-imax">Website Intent Maximum</Label>
                    <Input
                      id="sc-gen-imax"
                      type="number"
                      min={50}
                      max={10000000}
                      value={scenarios.india_general_intent_max}
                      onChange={(e) => {
                        setScenarioError(null);
                        setScenarios({
                          ...scenarios,
                          india_general_intent_max: e.target.value === "" ? 0 : Number(e.target.value),
                        });
                      }}
                    />
                  </div>
                </div>
              </div>

              {/* B2B Baseline Group */}
              <div className="space-y-2.5 rounded-lg border border-border/80 bg-muted/20 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-primary">
                    India B2B Baseline
                  </h3>
                  <span className="text-[11px] text-muted-foreground">
                    Defaults: Search 6,000–10,000 · Intent 4,500–7,500
                  </span>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="space-y-1">
                    <Label htmlFor="sc-b2b-min">Search Volume Minimum</Label>
                    <Input
                      id="sc-b2b-min"
                      type="number"
                      min={100}
                      max={10000000}
                      value={scenarios.india_b2b_search_min}
                      onChange={(e) => {
                        setScenarioError(null);
                        setScenarios({
                          ...scenarios,
                          india_b2b_search_min: e.target.value === "" ? 0 : Number(e.target.value),
                        });
                      }}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sc-b2b-max">Search Volume Maximum</Label>
                    <Input
                      id="sc-b2b-max"
                      type="number"
                      min={100}
                      max={10000000}
                      value={scenarios.india_b2b_search_max}
                      onChange={(e) => {
                        setScenarioError(null);
                        setScenarios({
                          ...scenarios,
                          india_b2b_search_max: e.target.value === "" ? 0 : Number(e.target.value),
                        });
                      }}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sc-b2b-imin">Website Intent Minimum</Label>
                    <Input
                      id="sc-b2b-imin"
                      type="number"
                      min={50}
                      max={10000000}
                      value={scenarios.india_b2b_intent_min}
                      onChange={(e) => {
                        setScenarioError(null);
                        setScenarios({
                          ...scenarios,
                          india_b2b_intent_min: e.target.value === "" ? 0 : Number(e.target.value),
                        });
                      }}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sc-b2b-imax">Website Intent Maximum</Label>
                    <Input
                      id="sc-b2b-imax"
                      type="number"
                      min={50}
                      max={10000000}
                      value={scenarios.india_b2b_intent_max}
                      onChange={(e) => {
                        setScenarioError(null);
                        setScenarios({
                          ...scenarios,
                          india_b2b_intent_max: e.target.value === "" ? 0 : Number(e.target.value),
                        });
                      }}
                    />
                  </div>
                </div>
              </div>

              {/* Lost Opportunity Share */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="space-y-1">
                  <Label htmlFor="sc-lost-pmin">Lost Opportunity % Min (of Intent)</Label>
                  <Input
                    id="sc-lost-pmin"
                    type="number"
                    min={10}
                    max={95}
                    value={scenarios.lost_opportunity_share_pct_min}
                    onChange={(e) => {
                      setScenarioError(null);
                      setScenarios({
                        ...scenarios,
                        lost_opportunity_share_pct_min: e.target.value === "" ? 0 : Number(e.target.value),
                      });
                    }}
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="sc-lost-pmax">Lost Opportunity % Max (of Intent)</Label>
                  <Input
                    id="sc-lost-pmax"
                    type="number"
                    min={10}
                    max={95}
                    value={scenarios.lost_opportunity_share_pct_max}
                    onChange={(e) => {
                      setScenarioError(null);
                      setScenarios({
                        ...scenarios,
                        lost_opportunity_share_pct_max: e.target.value === "" ? 0 : Number(e.target.value),
                      });
                    }}
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button type="submit" size="sm" disabled={savingScenarios}>
                  {savingScenarios ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
                  <span>Save India Baseline Settings</span>
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={savingScenarios}
                  onClick={handleResetScenarioDefaults}
                >
                  Reset to Defaults
                </Button>
              </div>
            </form>
          ) : (
            <Skeleton className="h-28 w-full" />
          )}
        </CardContent>
      </Card>

      {/* Providers registry */}
      <Card>
        <CardHeader>
          <CardTitle>Data Provider Registry (Secrets Masked)</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-muted/40 text-[11px] uppercase text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5">Provider</th>
                <th className="px-4 py-2.5">Category</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Pricing</th>
                <th className="px-4 py-2.5">India Coverage</th>
                <th className="px-4 py-2.5">Connection Test</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {providers.map((p) => {
                const res = providerTestResults[p.provider_id];
                return (
                  <tr key={p.provider_id}>
                    <td className="px-4 py-2.5 font-mono font-medium">{p.provider_id}</td>
                    <td className="px-4 py-2.5 capitalize">{p.category}</td>
                    <td className="px-4 py-2.5">
                      <Badge variant={p.configured ? "success" : "warning"}>
                        {p.configured ? "Configured" : "Needs Credentials"}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground">{p.pricing_model}</td>
                    <td className="px-4 py-2.5 text-muted-foreground">{p.india_coverage}</td>
                    <td className="px-4 py-2.5">
                      <div className="flex flex-col gap-1">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={testingProvider === p.provider_id}
                          onClick={() => handleTestProvider(p.provider_id)}
                          className="h-7 w-fit text-[11px]"
                        >
                          {testingProvider === p.provider_id ? (
                            <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                          ) : null}
                          <span>Test</span>
                        </Button>
                        {res ? (
                          <span className="max-w-xs text-[10px] leading-snug text-muted-foreground">
                            <strong className="text-foreground">{res.status}:</strong> {res.message}
                          </span>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* Users table */}
      <Card>
        <CardHeader>
          <CardTitle>Workspace Users</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-muted/40 text-[11px] uppercase text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Email</th>
                <th className="px-4 py-2.5">Role</th>
                <th className="px-4 py-2.5">Active</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-4 py-2.5 font-medium">{u.name}</td>
                  <td className="px-4 py-2.5 text-muted-foreground">{u.email}</td>
                  <td className="px-4 py-2.5">
                    <select
                      aria-label={`Role for ${u.email}`}
                      value={u.role}
                      onChange={(e) => handleRoleChange(u.id, e.target.value as UserRole)}
                      className="h-7 rounded border border-border bg-card px-2 text-xs"
                    >
                      <option value="admin">admin</option>
                      <option value="manager">manager</option>
                      <option value="member">member</option>
                      <option value="viewer">viewer</option>
                    </select>
                  </td>
                  <td className="px-4 py-2.5">
                    <Badge variant={u.is_active ? "success" : "destructive"}>
                      {u.is_active ? "Active" : "Disabled"}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* Audit logs */}
      <Card>
        <CardHeader>
          <CardTitle>Recent Audit Logs</CardTitle>
        </CardHeader>
        <CardContent className="max-h-72 overflow-y-auto p-0">
          <ul className="divide-y divide-border text-xs">
            {auditLogs.map((log) => (
              <li key={log.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5">
                <div>
                  <span className="font-mono font-semibold text-primary">{log.action}</span>
                  <span className="ml-2 text-muted-foreground">
                    {log.target_type ?? ""} {log.target_id ?? ""}
                  </span>
                </div>
                <span className="text-[11px] text-muted-foreground">
                  {new Date(log.created_at).toLocaleString()}
                </span>
              </li>
            ))}
            {auditLogs.length === 0 ? (
              <li className="px-4 py-4 text-center text-muted-foreground">No audit events recorded yet.</li>
            ) : null}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}
