"use client";

import React, { useCallback, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  BookmarkPlus,
  Check,
  ExternalLink,
  Info,
  Loader2,
  Search,
} from "lucide-react";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MAP_CONFIG } from "@/config/map";
import { useLanguage } from "@/hooks/use-language";
import {
  ApiHttpError,
  ApiNotConfiguredError,
  isBackendConfigured,
} from "@/lib/api-client";
import {
  buildGeodesicCircle,
  clampRadiusKm,
  formatCoordinate,
  getCircleAreaKm2,
} from "@/lib/geo";
import { buildCreateSearchPayload } from "@/lib/search-validation";
import {
  apiServices,
  type CompetitorRecord,
  type SearchRecordResponse,
  type SearchResultsResponse,
} from "@/services/api";
import type { GeocodingResult } from "@/services/geocoding";
import type {
  AdministrativeLevel,
  BusinessMode,
  GeoPoint,
  TargetingScopeType,
} from "@/types/domain";
import { BusinessModeToggle } from "./components/business-mode-toggle";
import { LocationSearchInput } from "./components/location-search-input";
import { RadiusControl } from "./components/radius-control";
import { SearchSummaryCard } from "./components/search-summary-card";
import { TargetingScopeControl } from "./components/targeting-scope-control";
import { CoverageMap } from "./map/coverage-map";
import { MapErrorBoundary } from "./map/map-error-boundary";

export function NewSearchView() {
  const { locale, t } = useLanguage();
  const { refreshSession } = useAuth();

  const [keyword, setKeyword] = useState("");
  const [category, setCategory] = useState("");
  const [businessMode, setBusinessMode] = useState<BusinessMode>("auto");
  const [targetingScope, setTargetingScope] = useState<TargetingScopeType>("radius");
  const [adminLevel, setAdminLevel] = useState<AdministrativeLevel>("district");
  const [adminLocationName, setAdminLocationName] = useState("");

  const [fieldErrors, setFieldErrors] = useState<{
    keyword?: string;
    radiusKm?: string;
    adminLocationName?: string;
    coordinates?: string;
  }>({});

  const [center, setCenter] = useState<GeoPoint>(MAP_CONFIG.defaultCenter);
  const [locationLabel, setLocationLabel] = useState<string>(
    MAP_CONFIG.defaultCenterLabel
  );
  const [radiusKm, setRadiusKm] = useState<number>(MAP_CONFIG.defaultRadiusKm);

  const [flyToSignal, setFlyToSignal] = useState(0);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitStage, setSubmitStage] = useState<string | null>(null);
  const [isRunningProviders, setIsRunningProviders] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [createdSearch, setCreatedSearch] = useState<SearchRecordResponse | null>(null);
  const [searchResults, setSearchResults] = useState<SearchResultsResponse | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [savedCompIds, setSavedCompIds] = useState<Record<string, boolean>>({});
  const [savingCompId, setSavingCompId] = useState<string | null>(null);
  const [crmNotice, setCrmNotice] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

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

  const loadResultsForSearch = useCallback(
    async (searchId: string) => {
      const results = await withRefresh(() =>
        apiServices.search.getResults(searchId, { page: 1, pageSize: 50 })
      );
      setSearchResults(results);
      setCreatedSearch(results.search);
    },
    [withRefresh]
  );

  const handleRunAnalysis = useCallback(
    async (targetId?: string) => {
      const sid = targetId ?? createdSearch?.id;
      if (!sid) return;
      setIsRunningProviders(true);
      setRunError(null);
      try {
        const updated = await withRefresh(() =>
          apiServices.search.runSearch(sid, {
            analyze_websites: true,
            max_businesses: 20,
            max_website_checks: 5,
          })
        );
        setCreatedSearch(updated);
        if (updated.status === "failed") {
          setRunError(
            updated.discovery_provider_message ||
              updated.status_message ||
              "Business discovery failed."
          );
        }
        await loadResultsForSearch(sid);
      } catch (err) {
        setRunError(err instanceof Error ? err.message : t.search.summaryErrorTitle);
      } finally {
        setIsRunningProviders(false);
      }
    },
    [createdSearch?.id, loadResultsForSearch, t.search.summaryErrorTitle, withRefresh]
  );

  const handleSaveToCrm = useCallback(
    async (comp: CompetitorRecord) => {
      setSavingCompId(comp.id);
      setCrmNotice(null);
      try {
        await withRefresh(() =>
          apiServices.crm.createLead({
            competitor_id: comp.id,
            business_name: comp.business_name,
            phone: comp.phone,
            email: comp.email,
            address: comp.address,
            website: comp.website_url,
            status: "new_lead",
          })
        );
        setSavedCompIds((prev) => ({ ...prev, [comp.id]: true }));
        setCrmNotice({
          kind: "ok",
          text:
            locale === "hi"
              ? `"${comp.business_name}" CRM में सहेजा गया।`
              : `Saved "${comp.business_name}" to CRM.`,
        });
      } catch (err) {
        if (err instanceof ApiHttpError && err.status === 409) {
          setSavedCompIds((prev) => ({ ...prev, [comp.id]: true }));
          setCrmNotice({
            kind: "ok",
            text:
              locale === "hi"
                ? "यह व्यवसाय पहले से CRM में मौजूद है।"
                : "This business is already saved in your CRM.",
          });
        } else {
          setCrmNotice({
            kind: "err",
            text: err instanceof Error ? err.message : t.errors.genericDesc,
          });
        }
      } finally {
        setSavingCompId(null);
      }
    },
    [locale, t.errors.genericDesc, withRefresh]
  );

  const areaKm2 = useMemo(() => {
    const circle = buildGeodesicCircle(center, radiusKm);
    return getCircleAreaKm2(circle);
  }, [center, radiusKm]);

  const handleSelectLocation = useCallback(
    (result: GeocodingResult) => {
      if (targetingScope === "administrative") {
        setAdminLocationName(result.secondaryLabel || result.label.split(",")[0] || result.label);
        setFieldErrors((prev) => ({ ...prev, adminLocationName: undefined }));
      }
      setCenter(result.point);
      setLocationLabel(result.label);
      setFlyToSignal((prev) => prev + 1);
    },
    [targetingScope]
  );

  const handleMarkerCenterChange = useCallback((nextPoint: GeoPoint) => {
    setCenter(nextPoint);
    setLocationLabel(
      `${formatCoordinate(nextPoint.lat)}, ${formatCoordinate(nextPoint.lng)}`
    );
  }, []);

  const handleRadiusChange = useCallback((nextKm: number) => {
    setRadiusKm(clampRadiusKm(nextKm));
    setFieldErrors((prev) => ({ ...prev, radiusKm: undefined }));
  }, []);

  const handleResetCenter = useCallback(() => {
    setCenter(MAP_CONFIG.defaultCenter);
    setLocationLabel(MAP_CONFIG.defaultCenterLabel);
    setRadiusKm(MAP_CONFIG.defaultRadiusKm);
    setFlyToSignal((prev) => prev + 1);
  }, []);

  const handleAnalyse = async (event: React.FormEvent) => {
    event.preventDefault();
    setSubmitError(null);
    setRunError(null);
    setCrmNotice(null);
    setCreatedSearch(null);
    setSearchResults(null);
    setSavedCompIds({});

    const validated = buildCreateSearchPayload({
      keyword,
      category,
      businessType: businessMode,
      targetingMode: targetingScope,
      language: locale,
      center,
      radiusKm,
      adminLevel,
      adminLocationName,
    });

    if (!validated.ok) {
      setFieldErrors(validated.fieldErrors);
      return;
    }

    setFieldErrors({});
    setIsSubmitting(true);
    setSubmitStage(locale === "hi" ? "खोज सहेजी जा रही है…" : "Creating search…");

    try {
      const record = await withRefresh(() =>
        apiServices.search.createSearch(validated.payload)
      );
      setCreatedSearch(record);

      // Immediately execute real configured providers so the user gets results in one click.
      setSubmitStage(
        locale === "hi"
          ? "व्यवसाय खोजे जा रहे हैं…"
          : "Discovering businesses & checking providers…"
      );
      setIsRunningProviders(true);
      try {
        const updated = await withRefresh(() =>
          apiServices.search.runSearch(record.id, {
            analyze_websites: true,
            max_businesses: 20,
            max_website_checks: 5,
          })
        );
        setCreatedSearch(updated);
        if (updated.status === "failed") {
          setRunError(
            updated.discovery_provider_message ||
              updated.status_message ||
              "Business discovery failed."
          );
        }
        setSubmitStage(locale === "hi" ? "परिणाम लोड हो रहे हैं…" : "Loading results…");
        await loadResultsForSearch(record.id);
      } catch (runErr) {
        setRunError(
          runErr instanceof Error ? runErr.message : t.search.summaryErrorTitle
        );
      } finally {
        setIsRunningProviders(false);
      }
    } catch (error) {
      if (error instanceof ApiNotConfiguredError) {
        setSubmitError(t.search.backendNoticeDesc);
      } else if (error instanceof ApiHttpError) {
        setSubmitError(error.message);
      } else {
        setSubmitError(
          error instanceof Error ? error.message : t.search.summaryErrorTitle
        );
      }
    } finally {
      setIsSubmitting(false);
      setSubmitStage(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.search.title}
        subtitle={t.search.subtitle}
        badge={
          <Badge variant="outline">
            {isBackendConfigured() ? t.common.configured : t.common.awaitingBackend}
          </Badge>
        }
      />

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Left control panel */}
        <div className="space-y-4 xl:col-span-5 2xl:col-span-4">
          <Card>
            <CardHeader>
              <CardTitle>{t.search.formTitle}</CardTitle>
              <CardDescription>{t.search.formDesc}</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleAnalyse} className="space-y-5" noValidate>
                {/* Business keyword */}
                <div className="space-y-2">
                  <Label htmlFor="business-keyword-input">
                    {t.search.keywordLabel}
                  </Label>
                  <Input
                    id="business-keyword-input"
                    type="text"
                    value={keyword}
                    onChange={(e) => {
                      setKeyword(e.target.value);
                      if (fieldErrors.keyword) {
                        setFieldErrors((prev) => ({ ...prev, keyword: undefined }));
                      }
                    }}
                    placeholder={t.search.keywordPlaceholder}
                    aria-invalid={Boolean(fieldErrors.keyword)}
                    aria-describedby="keyword-helper"
                    required
                  />
                  {fieldErrors.keyword ? (
                    <p role="alert" className="text-[11px] font-medium text-red-700">
                      {fieldErrors.keyword}
                    </p>
                  ) : (
                    <p id="keyword-helper" className="text-[11px] text-muted-foreground">
                      {t.search.keywordHelper}
                    </p>
                  )}
                </div>

                {/* Optional category */}
                <div className="space-y-2">
                  <Label htmlFor="business-category-input">
                    {t.search.categoryLabel}
                  </Label>
                  <Input
                    id="business-category-input"
                    type="text"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    placeholder={t.search.categoryPlaceholder}
                  />
                </div>

                {/* Auto / Manual B2B / B2C */}
                <BusinessModeToggle value={businessMode} onChange={setBusinessMode} />

                {/* Location search (geocoding provider abstraction) */}
                <LocationSearchInput onSelectLocation={handleSelectLocation} />

                {/* Targeting scope: Radius vs Administrative boundary */}
                <TargetingScopeControl
                  scope={targetingScope}
                  adminLevel={adminLevel}
                  adminLocationName={adminLocationName}
                  adminLocationError={fieldErrors.adminLocationName}
                  onScopeChange={(nextScope) => {
                    setTargetingScope(nextScope);
                    setFieldErrors({});
                  }}
                  onAdminLevelChange={(nextLevel) => {
                    setAdminLevel(nextLevel);
                    if (nextLevel === "country" && !adminLocationName.trim()) {
                      setAdminLocationName("India");
                    }
                    setFieldErrors((prev) => ({ ...prev, adminLocationName: undefined }));
                  }}
                  onAdminLocationNameChange={(name) => {
                    setAdminLocationName(name);
                    if (fieldErrors.adminLocationName) {
                      setFieldErrors((prev) => ({
                        ...prev,
                        adminLocationName: undefined,
                      }));
                    }
                  }}
                />

                {/* Radius controls (hidden for administrative targeting) */}
                {targetingScope === "radius" ? (
                  <>
                    <RadiusControl
                      value={radiusKm}
                      areaKm2={areaKm2}
                      onChange={handleRadiusChange}
                    />

                    {/* Coordinates readout (only shown for radius targeting) */}
                    <div className="grid grid-cols-2 gap-3 rounded-lg border border-border bg-card px-3 py-2.5 text-xs">
                      <div>
                        <div className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                          {t.search.latitude}
                        </div>
                        <div className="mt-0.5 font-mono font-medium text-foreground">
                          {formatCoordinate(center.lat, 6)}
                        </div>
                      </div>
                      <div>
                        <div className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                          {t.search.longitude}
                        </div>
                        <div className="mt-0.5 font-mono font-medium text-foreground">
                          {formatCoordinate(center.lng, 6)}
                        </div>
                      </div>
                    </div>
                  </>
                ) : null}

                {/* Submit error */}
                {submitError ? (
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-900"
                  >
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-700" aria-hidden="true" />
                    <div>
                      <div className="font-semibold">{t.search.summaryErrorTitle}</div>
                      <p className="mt-0.5 leading-relaxed">{submitError}</p>
                    </div>
                  </div>
                ) : null}

                {/* Analyse action */}
                <Button
                  type="submit"
                  size="lg"
                  className="w-full"
                  disabled={isSubmitting || isRunningProviders}
                >
                  {isSubmitting || isRunningProviders ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>{submitStage || t.search.analysing}</span>
                    </>
                  ) : (
                    <>
                      <Search className="h-4 w-4" aria-hidden="true" />
                      <span>{t.search.analyseButton}</span>
                    </>
                  )}
                </Button>
              </form>
            </CardContent>
          </Card>

          {createdSearch ? (
            <SearchSummaryCard
              record={createdSearch}
              areaKm2={createdSearch.targeting_mode === "radius" ? areaKm2 : null}
              onRunAnalysis={() => void handleRunAnalysis(createdSearch.id)}
              isRunning={isRunningProviders}
              runError={runError}
            />
          ) : null}
        </div>

        {/* Right interactive MapLibre canvas */}
        <div className="xl:col-span-7 2xl:col-span-8">
          <MapErrorBoundary
            title={t.search.mapErrorTitle}
            description={t.search.mapErrorDesc}
            retryLabel={t.common.retry}
          >
            <CoverageMap
              center={center}
              radiusKm={radiusKm}
              targetingScope={targetingScope}
              locationLabel={
                targetingScope === "administrative"
                  ? adminLocationName.trim() || t.search.scopeAdministrative
                  : locationLabel
              }
              onCenterChange={handleMarkerCenterChange}
              onResetCenter={handleResetCenter}
              flyToSignal={flyToSignal}
              fitSignal={0}
            />
          </MapErrorBoundary>
        </div>
      </div>

      {/* Inline Search Results Panel (real persisted data only) */}
      {searchResults ? (
        <Card id="search-results-panel">
          <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle>
                {locale === "hi"
                  ? `"${searchResults.search.keyword}" के खोज परिणाम`
                  : `Search Results for "${searchResults.search.keyword}"`}
              </CardTitle>
              <CardDescription className="mt-1">
                {searchResults.search.status_message}
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                variant={
                  searchResults.search.status === "completed"
                    ? "success"
                    : searchResults.search.status === "failed"
                      ? "destructive"
                      : "warning"
                }
                className="capitalize"
              >
                {searchResults.search.status}
              </Badge>
              <Button asChild size="sm" variant="outline">
                <Link
                  href={`/search-history?id=${encodeURIComponent(searchResults.search.id)}`}
                >
                  <span>{t.search.viewInHistory}</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            {/* Market Demand & Website Demand Cards */}
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-lg border border-border bg-card p-4">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                  {locale === "hi"
                    ? "अनुमानित मासिक खोज मात्रा"
                    : "Estimated Monthly Search Volume"}
                </div>
                {searchResults.metrics.length > 0 &&
                searchResults.metrics[0].search_volume_min !== null &&
                searchResults.metrics[0].search_volume_max !== null ? (
                  <div className="mt-2 space-y-1">
                    <div className="text-xl font-bold tabular-nums text-primary">
                      {searchResults.metrics[0].search_volume_min.toLocaleString("en-IN")} –{" "}
                      {searchResults.metrics[0].search_volume_max.toLocaleString("en-IN")}
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      {searchResults.metrics[0].provider} · {searchResults.metrics[0].confidence}
                    </div>
                  </div>
                ) : (
                  <div className="mt-2 space-y-1">
                    <div className="text-sm font-semibold text-amber-800">
                      {searchResults.search.keyword_provider_message ||
                        (locale === "hi"
                          ? "कीवर्ड वॉल्यूम प्रदाता कॉन्फ़िगर नहीं है"
                          : "Keyword volume provider not configured")}
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      {locale === "hi"
                        ? "DataForSEO क्रेडेंशियल के बिना कोई खोज मात्रा नहीं दिखाई जाती।"
                        : "Real monthly search volume requires DataForSEO credentials."}
                    </p>
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-border bg-card p-4">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                  {locale === "hi"
                    ? "अनुमानित वेबसाइट मांग"
                    : "Estimated Website Demand"}
                </div>
                {searchResults.metrics.length > 0 &&
                searchResults.metrics[0].website_demand_min !== null &&
                searchResults.metrics[0].website_demand_max !== null ? (
                  <div className="mt-2 space-y-1">
                    <div className="text-xl font-bold tabular-nums text-primary">
                      {searchResults.metrics[0].website_demand_min.toLocaleString("en-IN")} –{" "}
                      {searchResults.metrics[0].website_demand_max.toLocaleString("en-IN")}
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      {locale === "hi" ? "अनुमानित मासिक रेंज" : "Estimated monthly range"}
                    </div>
                  </div>
                ) : (
                  <div className="mt-2 space-y-1">
                    <div className="text-sm font-semibold text-muted-foreground">
                      {locale === "hi" ? "उपलब्ध नहीं" : "Unavailable"}
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      {locale === "hi"
                        ? "सत्यापित कीवर्ड खोज मात्रा आवश्यक है।"
                        : "Requires verified keyword volume source metrics."}
                    </p>
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-border bg-card p-4">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                  {locale === "hi" ? "खोजे गए व्यवसाय" : "Businesses Discovered"}
                </div>
                <div className="mt-2 text-xl font-bold tabular-nums text-primary">
                  {searchResults.competitors_total}
                </div>
                <div className="mt-1 text-[11px] text-muted-foreground">
                  {locale === "hi" ? "मालिक की खरीद मंशा: असत्यापित" : "Verified owner buying intent: Not verified"}
                </div>
              </div>
            </div>

            {searchResults.search.keyword_provider_status === "not_configured" ? (
              <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
                <div>
                  <span className="font-semibold">
                    {searchResults.search.keyword_provider_message ||
                      "Keyword volume provider not configured"}
                    .
                  </span>{" "}
                  <span>
                    {locale === "hi"
                      ? "नीचे दिखाए गए व्यवसाय OpenStreetMap से स्वतंत्र रूप से खोजे गए हैं। कोई खोज मात्रा या वेबसाइट मांग मनगढ़ंत नहीं है।"
                      : "Business discovery below runs independently via OpenStreetMap. No search volume or website demand values are fabricated."}
                  </span>
                </div>
              </div>
            ) : null}

            {crmNotice ? (
              <div
                role={crmNotice.kind === "err" ? "alert" : "status"}
                className={`rounded-lg border px-3 py-2 text-xs ${
                  crmNotice.kind === "err"
                    ? "border-red-200 bg-red-50 text-red-900"
                    : "border-emerald-200 bg-emerald-50 text-emerald-900"
                }`}
              >
                {crmNotice.text}
              </div>
            ) : null}

            {/* Discovered Businesses List */}
            {searchResults.competitors.length === 0 ? (
              <div
                className={`rounded-lg border border-dashed p-5 text-center text-xs ${
                  searchResults.search.status === "failed"
                    ? "border-red-200 bg-red-50 text-red-900"
                    : "border-border text-muted-foreground"
                }`}
              >
                {searchResults.search.discovery_provider_message ||
                  (searchResults.search.status === "failed"
                    ? locale === "hi"
                      ? "व्यवसाय खोज विफल रही। कृपया पुनः प्रयास करें।"
                      : "Business discovery failed. Click Retry Discovery to try again."
                    : locale === "hi"
                      ? "इस कीवर्ड और क्षेत्र के लिए OpenStreetMap में कोई व्यवसाय नहीं मिला।"
                      : "No matching businesses were found in OpenStreetMap for this keyword and area.")}
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {searchResults.competitors.map((comp) => {
                  const isSaved = Boolean(savedCompIds[comp.id]);
                  const locationLine = [
                    comp.category,
                    comp.address || comp.city,
                    comp.city &&
                    comp.address &&
                    !comp.address.toLowerCase().includes(comp.city.toLowerCase())
                      ? comp.city
                      : null,
                    comp.source,
                  ]
                    .filter(Boolean)
                    .join(" · ");

                  return (
                    <div
                      key={comp.id}
                      className="flex flex-col justify-between rounded-lg border border-border bg-card p-3.5 text-xs"
                    >
                      <div className="space-y-2">
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="font-semibold text-foreground">
                              {comp.business_name}
                            </div>
                            {locationLine ? (
                              <div className="mt-0.5 text-[11px] text-muted-foreground">
                                {locationLine}
                              </div>
                            ) : null}
                          </div>
                          <Button
                            type="button"
                            size="sm"
                            variant={isSaved ? "secondary" : "outline"}
                            disabled={savingCompId === comp.id || isSaved}
                            onClick={() => void handleSaveToCrm(comp)}
                            className="h-7 shrink-0 text-[11px]"
                          >
                            {isSaved ? (
                              <>
                                <Check className="h-3 w-3" aria-hidden="true" />
                                <span>{locale === "hi" ? "सहेजा गया" : "Saved"}</span>
                              </>
                            ) : savingCompId === comp.id ? (
                              <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                            ) : (
                              <>
                                <BookmarkPlus className="h-3 w-3" aria-hidden="true" />
                                <span>{locale === "hi" ? "CRM में सहेजें" : "Save to CRM"}</span>
                              </>
                            )}
                          </Button>
                        </div>

                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge variant="outline" className="text-[10px]">
                            {comp.website_status_label}
                          </Badge>
                          <Badge
                            variant={
                              comp.opportunity_classification ===
                                "Website Missing in Available Data" ||
                              comp.opportunity_classification === "Website Opportunity High"
                                ? "warning"
                                : "secondary"
                            }
                            className="text-[10px]"
                          >
                            {comp.opportunity_classification}
                          </Badge>
                          {comp.website_url ? (
                            <a
                              href={comp.website_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-[10px] font-medium text-accent hover:underline"
                            >
                              <span>Website</span>
                              <ExternalLink className="h-2.5 w-2.5" aria-hidden="true" />
                            </a>
                          ) : null}
                        </div>

                        {comp.phone || comp.email ? (
                          <div className="flex flex-wrap gap-x-3 text-[11px] text-muted-foreground">
                            {comp.phone ? <span>{comp.phone}</span> : null}
                            {comp.email ? <span>{comp.email}</span> : null}
                          </div>
                        ) : null}

                        {comp.website_analysis?.issues &&
                        comp.website_analysis.issues.length > 0 ? (
                          <p className="text-[11px] text-muted-foreground">
                            {comp.website_analysis.issues.join(" · ")}
                          </p>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
