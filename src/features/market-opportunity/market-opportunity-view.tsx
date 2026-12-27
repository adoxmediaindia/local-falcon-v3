"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Globe2,
  Info,
  Loader2,
  MapPin,
  Search,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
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
import { useLanguage } from "@/hooks/use-language";
import { ApiHttpError } from "@/lib/api-client";
import {
  apiServices,
  type MarketCountryProfile,
  type MarketOpportunityResponse,
} from "@/services/api";
import type { BusinessMode } from "@/types/domain";

const FALLBACK_COUNTRIES: MarketCountryProfile[] = [
  { code: "IN", name: "India", region: "South Asia", currency_code: "INR", sample_regions: ["Maharashtra", "Delhi", "Karnataka", "Rajasthan"] },
  { code: "US", name: "United States", region: "North America", currency_code: "USD", sample_regions: ["California", "Texas", "New York", "Florida"] },
  { code: "GB", name: "United Kingdom", region: "Europe", currency_code: "GBP", sample_regions: ["Greater London", "Manchester"] },
  { code: "AE", name: "United Arab Emirates", region: "Middle East", currency_code: "AED", sample_regions: ["Dubai", "Abu Dhabi"] },
  { code: "SG", name: "Singapore", region: "Southeast Asia", currency_code: "SGD", sample_regions: ["Central Region"] },
  { code: "CA", name: "Canada", region: "North America", currency_code: "CAD", sample_regions: ["Ontario", "British Columbia"] },
  { code: "AU", name: "Australia", region: "Oceania", currency_code: "AUD", sample_regions: ["New South Wales", "Victoria"] },
  { code: "DE", name: "Germany", region: "Europe", currency_code: "EUR", sample_regions: ["Bavaria", "Berlin"] },
];

const QUICK_SCENARIOS = [
  { label: "India Dental Clinic (B2C)", keyword: "dental clinic", country: "IN", state: "", city: "", mode: "auto" as BusinessMode },
  { label: "India Manufacturer (B2B)", keyword: "packaging manufacturer", country: "IN", state: "", city: "", mode: "auto" as BusinessMode },
  { label: "US Restaurant (B2C)", keyword: "restaurant", country: "US", state: "Texas", city: "Austin", mode: "auto" as BusinessMode },
  { label: "US Exporter / Supplier (B2B)", keyword: "industrial supplier", country: "US", state: "California", city: "", mode: "auto" as BusinessMode },
  { label: "UAE Salon (B2C)", keyword: "salon", country: "AE", state: "Dubai", city: "Dubai", mode: "auto" as BusinessMode },
] as const;

function formatPctRange(minPct: number | null | undefined, maxPct: number | null | undefined): string | null {
  if (minPct === null || minPct === undefined || maxPct === null || maxPct === undefined) {
    return null;
  }
  return minPct === maxPct ? `${minPct}%` : `${minPct}–${maxPct}%`;
}

function formatRange(minVal: number | null, maxVal: number | null, locale: "en" | "hi"): string {
  if (minVal === null || maxVal === null) return "—";
  const fmt = locale === "hi" ? "hi-IN" : "en-IN";
  return `${minVal.toLocaleString(fmt)} – ${maxVal.toLocaleString(fmt)}`;
}

export function MarketOpportunityView() {
  const { locale } = useLanguage();
  const { refreshSession } = useAuth();
  const isHi = locale === "hi";

  const [countries, setCountries] = useState<MarketCountryProfile[]>(FALLBACK_COUNTRIES);
  const [keyword, setKeyword] = useState("dental clinic");
  const [countryCode, setCountryCode] = useState("IN");
  const [customCountryName, setCustomCountryName] = useState("");
  const [stateRegion, setStateRegion] = useState("");
  const [cityArea, setCityArea] = useState("");
  const [useRadius, setUseRadius] = useState(false);
  const [radiusKm, setRadiusKm] = useState("10");
  const [businessType, setBusinessType] = useState<BusinessMode>("auto");

  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<MarketOpportunityResponse | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const resultsAnchorRef = useRef<HTMLDivElement | null>(null);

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
    let active = true;
    void withRefresh(() => apiServices.marketOpportunity.listCountries())
      .then((list) => {
        if (active && list.length > 0) setCountries(list);
      })
      .catch(() => {
        // Keep safe country list options for UX
      });
    return () => {
      active = false;
    };
  }, [withRefresh]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const selectedCountry = useMemo(
    () => countries.find((c) => c.code === countryCode) ?? null,
    [countries, countryCode]
  );

  const executeAnalysis = useCallback(
    async (overrides?: {
      keyword?: string;
      countryCode?: string;
      stateRegion?: string;
      cityArea?: string;
      businessType?: BusinessMode;
      useRadius?: boolean;
      radiusKm?: string;
    }) => {
      const kw = (overrides?.keyword ?? keyword).trim();
      if (kw.length < 2) {
        abortRef.current?.abort();
        setResult(null);
        setIsLoading(false);
        setError(
          isHi
            ? "कृपया कम से कम 2 अक्षरों का व्यावसायिक कीवर्ड दर्ज करें।"
            : "Please enter a business keyword (at least 2 characters)."
        );
        return;
      }

      const cc = overrides?.countryCode ?? countryCode;
      const st = (overrides?.stateRegion ?? stateRegion).trim();
      const ct = (overrides?.cityArea ?? cityArea).trim();
      const bt = overrides?.businessType ?? businessType;
      const rEnabled = overrides?.useRadius ?? useRadius;
      const rVal = Number(overrides?.radiusKm ?? radiusKm);

      if (rEnabled && (!Number.isFinite(rVal) || rVal < 1 || rVal > 100)) {
        abortRef.current?.abort();
        setResult(null);
        setIsLoading(false);
        setError(isHi ? "रेडियस 1 से 100 किमी के बीच होना चाहिए।" : "Radius must be between 1 and 100 km.");
        return;
      }

      // Cancel any previous in-flight request & clear old results immediately
      // so previous and current keyword data can never mix.
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setError(null);
      setResult(null);
      setIsLoading(true);
      try {
        const res = await withRefresh(() =>
          apiServices.marketOpportunity.analyseMarket(
            {
              keyword: kw,
              country_code: cc,
              country_name: cc === "OTHER" ? customCountryName.trim() || "International Market" : undefined,
              state_region: st || null,
              city_area: ct || null,
              radius_km: rEnabled ? Math.round(rVal) : null,
              business_type: bt,
              language: locale,
            },
            controller.signal
          )
        );
        if (controller.signal.aborted) return;
        setResult(res);
        window.setTimeout(() => {
          resultsAnchorRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
        }, 60);
      } catch (err) {
        if (controller.signal.aborted) return;
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(err instanceof Error ? err.message : isHi ? "विश्लेषण विफल रहा।" : "Failed to analyse market.");
      } finally {
        if (!controller.signal.aborted) setIsLoading(false);
      }
    },
    [businessType, cityArea, countryCode, customCountryName, isHi, keyword, locale, radiusKm, stateRegion, useRadius, withRefresh]
  );

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void executeAnalysis();
  };

  const applyQuickScenario = (s: (typeof QUICK_SCENARIOS)[number]) => {
    setKeyword(s.keyword);
    setCountryCode(s.country);
    setStateRegion(s.state);
    setCityArea(s.city);
    setBusinessType(s.mode);
    setUseRadius(false);
    void executeAnalysis({
      keyword: s.keyword,
      countryCode: s.country,
      stateRegion: s.state,
      cityArea: s.city,
      businessType: s.mode,
      useRadius: false,
    });
  };

  const funnelChartData = useMemo(() => {
    if (!result || result.metrics.estimated_monthly_search_volume_max === null) return [];
    return [
      {
        stage: isHi ? "मासिक खोज" : "Monthly Searches",
        Min: result.metrics.estimated_monthly_search_volume_min ?? 0,
        Max: result.metrics.estimated_monthly_search_volume_max ?? 0,
      },
      {
        stage: isHi ? "वेबसाइट मंशा" : "Website Intent",
        Min: result.metrics.estimated_website_opening_intent_min ?? 0,
        Max: result.metrics.estimated_website_opening_intent_max ?? 0,
      },
      {
        stage: isHi ? "संभावित नुकसान" : "Lost Opportunity",
        Min: result.metrics.potential_lost_opportunity_min ?? 0,
        Max: result.metrics.potential_lost_opportunity_max ?? 0,
      },
    ];
  }, [isHi, result]);

  const locationChartData = useMemo(() => {
    if (!result) return [];
    return result.location_comparison.map((item) => ({
      location: item.label,
      Searches: Math.round((item.search_volume_min + item.search_volume_max) / 2),
      Intent: Math.round((item.website_intent_min + item.website_intent_max) / 2),
    }));
  }, [result]);

  return (
    <div className="space-y-6">
      <PageHeader
        title={isHi ? "LOCAL FALCON — वैश्विक बाजार अवसर" : "LOCAL FALCON — Global Market Opportunity"}
        subtitle={
          isHi
            ? "बिक्री प्रस्तुति के लिए गतिशील बाजार मांग, वेबसाइट-ओपनिंग मंशा और वैश्विक तुलना।"
            : "Dynamic sales presentation view for local and global market demand, website-opening intent, and location comparisons."
        }
        badge={
          result ? (
            <Badge
              variant={result.data_source_mode === "live_provider" ? "success" : "warning"}
            >
              {result.data_source_label}
            </Badge>
          ) : (
            <Badge variant="outline">India · US · Global</Badge>
          )
        }
        actions={
          <Button asChild variant="outline" size="sm">
            <Link href="/new-search">
              <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{isHi ? "लाइव मैप खोज" : "Live Map & OSM Discovery"}</span>
            </Link>
          </Button>
        }
      />

      {/* Sales Input Control Panel */}
      <Card className="border-primary/15 shadow-sm">
        <CardHeader className="pb-4">
          <div className="flex flex-col gap-2 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <Globe2 className="h-4 w-4 text-accent" aria-hidden="true" />
                <span>{isHi ? "बाजार विश्लेषण पैरामीटर" : "Market Research Inputs"}</span>
              </CardTitle>
              <CardDescription>
                {isHi
                  ? "देश, राज्य, शहर और व्यावसायिक कीवर्ड दर्ज करें — इंटरनेट पहुंच, खोज व्यवहार और B2B/B2C मंशा के आधार पर।"
                  : "Enter a keyword and target market. Models multi-factor internet population, search behaviour, category, B2B/B2C intent, and coverage."}
              </CardDescription>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {QUICK_SCENARIOS.map((s) => (
                <button
                  key={s.label}
                  type="button"
                  onClick={() => applyQuickScenario(s)}
                  className="rounded-full border border-border bg-muted/50 px-2.5 py-1 text-[11px] font-medium text-foreground transition-colors hover:border-accent hover:bg-accent-soft hover:text-primary cursor-pointer"
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
              <div className="space-y-1.5 xl:col-span-2">
                <Label htmlFor="mo-keyword">
                  {isHi ? "व्यावसायिक कीवर्ड" : "Business Keyword"}
                </Label>
                <Input
                  id="mo-keyword"
                  value={keyword}
                  onChange={(e) => setKeyword(e.target.value)}
                  placeholder={
                    isHi
                      ? "जैसे: dental clinic, manufacturer, exporter"
                      : "e.g., dental clinic, manufacturer, wholesaler, restaurant"
                  }
                  required
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="mo-country">{isHi ? "देश" : "Country"}</Label>
                <select
                  id="mo-country"
                  value={countryCode}
                  onChange={(e) => {
                    setCountryCode(e.target.value);
                    setStateRegion("");
                    setCityArea("");
                  }}
                  className="h-9 w-full rounded-lg border border-input bg-card px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {countries.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.name} ({c.code})
                    </option>
                  ))}
                  <option value="OTHER">{isHi ? "अन्य देश…" : "Other country…"}</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="mo-state">{isHi ? "राज्य / क्षेत्र (वैकल्पिक)" : "State / Region (optional)"}</Label>
                <Input
                  id="mo-state"
                  list="mo-state-suggestions"
                  value={stateRegion}
                  onChange={(e) => setStateRegion(e.target.value)}
                  placeholder={
                    selectedCountry?.sample_regions?.[0]
                      ? `e.g., ${selectedCountry.sample_regions[0]}`
                      : "State or region"
                  }
                />
                {selectedCountry?.sample_regions?.length ? (
                  <datalist id="mo-state-suggestions">
                    {selectedCountry.sample_regions.map((r) => (
                      <option key={r} value={r} />
                    ))}
                  </datalist>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="mo-city">{isHi ? "शहर / स्थानीय क्षेत्र (वैकल्पिक)" : "City / Local Area (optional)"}</Label>
                <Input
                  id="mo-city"
                  value={cityArea}
                  onChange={(e) => setCityArea(e.target.value)}
                  placeholder={isHi ? "जैसे: Jaipur, Austin, Dubai" : "e.g., Jaipur, Austin, London"}
                />
              </div>
            </div>

            <div className="flex flex-wrap items-end justify-between gap-4 border-t border-border/70 pt-4">
              <div className="flex flex-wrap items-end gap-4">
                {countryCode === "OTHER" ? (
                  <div className="w-48 space-y-1">
                    <Label htmlFor="mo-custom-country">
                      {isHi ? "देश का नाम" : "Country name"}
                    </Label>
                    <Input
                      id="mo-custom-country"
                      value={customCountryName}
                      onChange={(e) => setCustomCountryName(e.target.value)}
                      placeholder="e.g., Netherlands"
                    />
                  </div>
                ) : null}

                <div className="space-y-1">
                  <span className="block text-xs font-medium text-foreground">
                    {isHi ? "श्रेणी (B2B / B2C)" : "Segment"}
                  </span>
                  <div className="inline-flex rounded-lg border border-border bg-muted/30 p-0.5">
                    {(["auto", "b2b", "b2c"] as BusinessMode[]).map((mode) => (
                      <button
                        key={mode}
                        type="button"
                        onClick={() => setBusinessType(mode)}
                        className={`rounded-md px-3 py-1 text-xs font-semibold uppercase transition-colors cursor-pointer ${
                          businessType === mode
                            ? "bg-primary text-primary-foreground shadow-xs"
                            : "text-muted-foreground hover:text-foreground"
                        }`}
                      >
                        {mode}
                      </button>
                    ))}
                  </div>
                </div>

                <label className="flex items-center gap-2 pb-1.5 text-xs font-medium text-foreground cursor-pointer">
                  <input
                    type="checkbox"
                    checked={useRadius}
                    onChange={(e) => setUseRadius(e.target.checked)}
                    className="h-4 w-4 rounded border-border accent-primary"
                  />
                  <span>{isHi ? "वैकल्पिक रेडियस (किमी)" : "Optional radius (km)"}</span>
                </label>

                {useRadius ? (
                  <div className="flex items-center gap-2 pb-0.5">
                    <input
                      type="range"
                      min={1}
                      max={100}
                      value={Number(radiusKm) || 10}
                      onChange={(e) => setRadiusKm(e.target.value)}
                      aria-label="Radius in kilometers"
                      className="w-28 accent-primary"
                    />
                    <Input
                      type="number"
                      min={1}
                      max={100}
                      value={radiusKm}
                      onChange={(e) => setRadiusKm(e.target.value)}
                      className="h-8 w-20 text-center tabular-nums"
                    />
                    <span className="text-xs text-muted-foreground">km</span>
                  </div>
                ) : null}
              </div>

              <Button type="submit" size="lg" disabled={isLoading} className="min-w-[180px]">
                {isLoading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    <span>{isHi ? "विश्लेषण जारी…" : "Analysing Market…"}</span>
                  </>
                ) : (
                  <>
                    <Search className="h-4 w-4" aria-hidden="true" />
                    <span>{isHi ? "बाजार विश्लेषण करें" : "Analyse Market"}</span>
                  </>
                )}
              </Button>
            </div>

            {error ? (
              <div
                role="alert"
                className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-900"
              >
                <AlertCircle className="h-4 w-4 shrink-0 text-red-700" aria-hidden="true" />
                <span>{error}</span>
              </div>
            ) : null}
          </form>
        </CardContent>
      </Card>

      {/* Initial Empty / Sales Prompt */}
      {!result && !isLoading ? (
        <Card className="border-dashed bg-muted/20">
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <TrendingUp className="h-10 w-10 text-primary/40" aria-hidden="true" />
            <h2 className="mt-3 text-base font-semibold text-primary">
              {isHi
                ? "अपना बाजार विश्लेषण शुरू करें"
                : "Ready for your sales presentation"}
            </h2>
            <p className="mt-1 max-w-lg text-xs text-muted-foreground">
              {isHi
                ? "ऊपर किसी भी कीवर्ड और देश का चयन करें या त्वरित उदाहरण चुनें। सिस्टम लाइव प्रदाता डेटा उपलब्ध होने पर उसी का उपयोग करता है, अन्यथा स्पष्ट रूप से चिह्नित उदाहरण परिदृश्य अनुमान दिखाता है।"
                : "Enter a keyword and target country above, or click a quick demo scenario. Live provider metrics are used automatically when configured; otherwise clearly labelled illustrative scenario estimates are displayed."}
            </p>
          </CardContent>
        </Card>
      ) : null}

      {/* Dynamic Results Screen (always rendered on the SAME page) */}
      {result ? (
        <div ref={resultsAnchorRef} className="scroll-mt-20 space-y-5">
          {/* Sticky Result Header: keeps searched keyword & location visible while scrolling */}
          <div className="sticky top-16 z-20 rounded-xl border border-primary/20 bg-white/95 px-4 py-3 shadow-sm backdrop-blur supports-[backdrop-filter]:bg-white/90">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                    {isHi ? "खोजा गया कीवर्ड:" : "Keyword:"}
                  </span>
                  <h2 className="truncate text-lg font-extrabold text-primary sm:text-xl">
                    {result.keyword}
                  </h2>
                  <Badge variant="default" className="uppercase">
                    {result.classified_business_type === "auto"
                      ? "GENERAL"
                      : result.classified_business_type}
                  </Badge>
                  <Badge variant="outline">{result.keyword_category}</Badge>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                  <span className="inline-flex items-center gap-1 font-medium text-foreground">
                    <MapPin className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                    {result.coverage.coverage_label}
                  </span>
                  {result.is_illustrative &&
                  typeof result.coverage.country_scaling_factor === "number" ? (
                    <Badge variant="secondary" className="text-[10px]">
                      {result.coverage.country_code === "IN"
                        ? isHi
                          ? "आधार स्केल: 1.0x (भारत)"
                          : "Baseline: 1.0x (India)"
                        : isHi
                          ? `देश स्केल: ${result.coverage.country_scaling_factor}x (भारत = 1.0x)`
                          : `Market Scale: ${result.coverage.country_scaling_factor}x vs India (1.0x)`}
                    </Badge>
                  ) : null}
                </div>
              </div>
              <Badge
                variant={result.data_source_mode === "live_provider" ? "success" : "warning"}
                className="shrink-0"
              >
                {result.data_source_label}
              </Badge>
            </div>
          </div>

          {/* Strict Data Provenance Banner */}
          <div
            className={`flex items-start gap-3 rounded-xl border p-4 text-xs ${
              result.is_illustrative
                ? "border-amber-300 bg-amber-50 text-amber-950"
                : result.data_source_mode === "live_provider"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-950"
                  : "border-red-200 bg-red-50 text-red-950"
            }`}
          >
            {result.is_illustrative ? (
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" aria-hidden="true" />
            ) : result.data_source_mode === "live_provider" ? (
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700" aria-hidden="true" />
            ) : (
              <Info className="mt-0.5 h-5 w-5 shrink-0 text-red-700" aria-hidden="true" />
            )}
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-bold">{result.data_source_label}</span>
                {result.provider_citation ? (
                  <Badge variant="success">Source: {result.provider_citation}</Badge>
                ) : result.is_illustrative ? (
                  <Badge variant="warning">
                    {isHi ? "वास्तविक Google खोज संख्या नहीं" : "Simulated Scenario — Not Actual Google Data"}
                  </Badge>
                ) : null}
              </div>
              <p className="leading-relaxed opacity-90">{result.disclaimer}</p>
            </div>
          </div>

          {/* 3 Hero Demand Metric Cards */}
          <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Card className="border-primary/20 bg-gradient-to-br from-primary to-[#15315c] text-white shadow-md">
              <CardHeader className="pb-2">
                <CardDescription className="text-[11px] font-semibold uppercase tracking-wider text-blue-200">
                  {isHi ? "अनुमानित मासिक खोज मात्रा" : "Estimated Monthly Search Volume"}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2">
                <div className="text-3xl font-extrabold tracking-tight tabular-nums sm:text-4xl">
                  {formatRange(
                    result.metrics.estimated_monthly_search_volume_min,
                    result.metrics.estimated_monthly_search_volume_max,
                    locale
                  )}
                </div>
                <p className="text-xs text-blue-100/90">
                  {result.is_illustrative
                    ? isHi
                      ? "चयनित बाजार के लिए उदाहरण मासिक रेंज"
                      : "Illustrative monthly scenario range"
                    : isHi
                      ? "लाइव प्रदाता से प्राप्त रेंज"
                      : "Live provider monthly range"}
                </p>
              </CardContent>
            </Card>

            <Card className="border-accent/25 bg-white shadow-sm">
              <CardHeader className="pb-2">
                <CardDescription className="text-[11px] font-semibold uppercase tracking-wider text-accent">
                  {isHi ? "अनुमानित मासिक वेबसाइट-ओपनिंग मंशा" : "Estimated Monthly Website-Opening Intent"}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2">
                <div className="text-3xl font-extrabold tracking-tight text-primary tabular-nums sm:text-4xl">
                  {formatRange(
                    result.metrics.estimated_website_opening_intent_min,
                    result.metrics.estimated_website_opening_intent_max,
                    locale
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  {result.is_illustrative &&
                  formatPctRange(
                    result.metrics.illustrative_intent_pct_min,
                    result.metrics.illustrative_intent_pct_max
                  ) ? (
                    <Badge variant="accent">
                      {formatPctRange(
                        result.metrics.illustrative_intent_pct_min,
                        result.metrics.illustrative_intent_pct_max
                      )}{" "}
                      {isHi ? "उदाहरण मंशा" : "of searches (illustrative)"}
                    </Badge>
                  ) : null}
                  <span>
                    {isHi ? "मालिक की पुष्टि: असत्यापित" : "Verified owner intent: Not verified"}
                  </span>
                </div>
              </CardContent>
            </Card>

            <Card className="border-amber-200 bg-white shadow-sm">
              <CardHeader className="pb-2">
                <CardDescription className="text-[11px] font-semibold uppercase tracking-wider text-amber-700">
                  {isHi ? "संभावित खोया ऑनलाइन अवसर" : "Potential Lost Online Opportunity"}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2">
                <div className="text-3xl font-extrabold tracking-tight text-amber-800 tabular-nums sm:text-4xl">
                  {formatRange(
                    result.metrics.potential_lost_opportunity_min,
                    result.metrics.potential_lost_opportunity_max,
                    locale
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  {result.is_illustrative &&
                  formatPctRange(
                    result.metrics.illustrative_lost_share_pct_min,
                    result.metrics.illustrative_lost_share_pct_max
                  ) ? (
                    <Badge variant="warning">
                      {formatPctRange(
                        result.metrics.illustrative_lost_share_pct_min,
                        result.metrics.illustrative_lost_share_pct_max
                      )}{" "}
                      {isHi ? "वेबसाइट मंशा का जोखिम" : "of website intent at risk"}
                    </Badge>
                  ) : null}
                  <span>
                    {isHi
                      ? "प्रभावी वेबसाइट न होने पर जोखिम में मंशा — वास्तविक खोई बिक्री नहीं"
                      : "Illustrative intent at risk without an effective website — not verified lost customers or revenue"}
                  </span>
                </div>
              </CardContent>
            </Card>
          </section>

          {/* Keyword Category & Geographic Coverage Strip */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs uppercase tracking-wide text-muted-foreground">
                  {isHi ? "कीवर्ड श्रेणी" : "Keyword Category"}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="default" className="uppercase">
                    {result.classified_business_type === "auto"
                      ? "GENERAL"
                      : result.classified_business_type}
                  </Badge>
                  <span className="text-sm font-semibold text-primary">
                    {result.keyword_category}
                  </span>
                </div>
                {result.related_keywords.length > 0 ? (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {result.related_keywords.map((rk) => (
                      <Badge key={rk} variant="outline" className="text-[10px] font-normal">
                        {rk}
                      </Badge>
                    ))}
                  </div>
                ) : null}
              </CardContent>
            </Card>

            <Card className="lg:col-span-2">
              <CardHeader className="pb-2">
                <CardTitle className="text-xs uppercase tracking-wide text-muted-foreground">
                  {isHi ? "भौगोलिक बाजार कवरेज" : "Geographic Market Coverage"}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-semibold text-primary">
                    <MapPin className="h-4 w-4 text-accent" aria-hidden="true" />
                    <span>{result.coverage.coverage_label}</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant="secondary">{result.coverage.local_market_scale}</Badge>
                    <Badge variant="outline">{result.coverage.digital_search_tier}</Badge>
                    {result.coverage.internet_penetration_pct !== null ? (
                      <Badge variant="accent">
                        {result.coverage.internet_penetration_pct}% internet access (ref.)
                      </Badge>
                    ) : null}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                  <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                  <span className="font-medium text-foreground">
                    {isHi ? "मॉडल कारक:" : "Model factors:"}
                  </span>
                  <span>{result.coverage.factors_considered.join(" · ")}</span>
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Attractive Sales Charts */}
          <section className="grid grid-cols-1 gap-4 xl:grid-cols-12">
            <Card className="xl:col-span-7">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <BarChart3 className="h-4 w-4 text-accent" aria-hidden="true" />
                  <span>
                    {isHi ? "स्थान के अनुसार मांग की तुलना" : "Demand Comparison by Location"}
                  </span>
                </CardTitle>
                <CardDescription>
                  {isHi
                    ? "स्थानीय बाजार से राज्य, देश और वैश्विक समकक्ष बाजारों की उदाहरण तुलना (हीरो कार्ड देश-स्तरीय आधार दर्शाते हैं)"
                    : "Illustrative midpoint comparison across local tier, state, country, and peer markets (hero cards show country-scaled baseline)"}
                </CardDescription>
              </CardHeader>
              <CardContent>
                {locationChartData.length > 0 ? (
                  <div className="h-[300px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={locationChartData} margin={{ top: 10, right: 16, left: 0, bottom: 8 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" />
                        <XAxis dataKey="location" tick={{ fontSize: 11, fill: "#475569" }} stroke="#cbd5e1" />
                        <YAxis tick={{ fontSize: 11, fill: "#475569" }} stroke="#cbd5e1" />
                        <Tooltip formatter={(val) => Number(val).toLocaleString("en-IN")} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Bar dataKey="Searches" name={isHi ? "मासिक खोज" : "Est. Monthly Searches"} fill="#0f2547" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="Intent" name={isHi ? "वेबसाइट मंशा" : "Website-Opening Intent"} fill="#1d4ed8" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="py-16 text-center text-xs text-muted-foreground">
                    {isHi
                      ? "लाइव प्रदाता मोड में केवल चयनित बाजार का वास्तविक डेटा दिखाया जाता है।"
                      : "Location scenario comparison chart is displayed in illustrative scenario mode."}
                  </p>
                )}
              </CardContent>
            </Card>

            <Card className="xl:col-span-5">
              <CardHeader>
                <CardTitle>
                  {isHi ? "अवसर फ़नल (न्यूनतम बनाम अधिकतम)" : "Opportunity Range Breakdown"}
                </CardTitle>
                <CardDescription>
                  {isHi
                    ? "खोज से वेबसाइट मंशा और संभावित खोए अवसर तक"
                    : "From monthly searches to website-opening intent and lost opportunity"}
                </CardDescription>
              </CardHeader>
              <CardContent>
                {funnelChartData.length > 0 ? (
                  <div className="h-[300px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={funnelChartData} margin={{ top: 10, right: 16, left: 0, bottom: 8 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" />
                        <XAxis dataKey="stage" tick={{ fontSize: 11, fill: "#475569" }} stroke="#cbd5e1" />
                        <YAxis tick={{ fontSize: 11, fill: "#475569" }} stroke="#cbd5e1" />
                        <Tooltip formatter={(val) => Number(val).toLocaleString("en-IN")} />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Bar dataKey="Min" name={isHi ? "न्यूनतम" : "Low Estimate"} fill="#64748b" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="Max" name={isHi ? "अधिकतम" : "High Estimate"} fill="#d97706" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="py-16 text-center text-xs text-muted-foreground">—</p>
                )}
              </CardContent>
            </Card>
          </section>

          {/* Action CTA to Live Competitor Discovery */}
          <Card className="border-primary/10 bg-accent-soft/60">
            <CardContent className="flex flex-col items-start justify-between gap-3 py-4 sm:flex-row sm:items-center">
              <div className="text-xs text-slate-800">
                <span className="font-semibold text-primary">
                  {isHi ? "अगला कदम:" : "Next Step for Sales Call:"}
                </span>{" "}
                {isHi
                  ? "लाइव OpenStreetMap से वास्तविक स्थानीय प्रतिस्पर्धियों और उनकी वेबसाइट कमियों को खोजें।"
                  : "Discover real nearby businesses and inspect their website gaps using live OpenStreetMap discovery."}
              </div>
              <Button asChild size="sm">
                <Link href="/new-search">
                  <span>{isHi ? "वास्तविक व्यवसाय खोजें" : "Run Live Business Discovery"}</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </Button>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
