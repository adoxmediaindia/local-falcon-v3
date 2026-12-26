"use client";

import React, { useRef, useState } from "react";
import { AlertCircle, Loader2, MapPin, Search, X } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useGeocoding } from "@/hooks/use-geocoding";
import { useLanguage } from "@/hooks/use-language";
import type { GeocodingResult } from "@/services/geocoding";

interface LocationSearchInputProps {
  onSelectLocation: (result: GeocodingResult) => void;
}

export function LocationSearchInput({ onSelectLocation }: LocationSearchInputProps) {
  const { locale, t } = useLanguage();
  const [query, setQuery] = useState("");
  const [isOpen, setIsOpen] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const { results, isLoading, error, hasSearched, clearResults, providerAttribution } =
    useGeocoding(query, locale);

  const handleSelect = (item: GeocodingResult) => {
    onSelectLocation(item);
    setQuery(item.label);
    setIsOpen(false);
    clearResults();
  };

  const handleClear = () => {
    setQuery("");
    clearResults();
    setIsOpen(false);
    inputRef.current?.focus();
  };

  const showDropdown =
    isOpen && query.trim().length >= 2 && (isLoading || hasSearched || Boolean(error));

  return (
    <div className="relative space-y-2">
      <Label htmlFor="location-search-input">{t.search.locationLabel}</Label>
      <div className="relative">
        <Search
          className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
          aria-hidden="true"
        />
        <Input
          ref={inputRef}
          id="location-search-input"
          type="text"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setIsOpen(true);
          }}
          onFocus={() => setIsOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "Escape") setIsOpen(false);
          }}
          placeholder={t.search.locationPlaceholder}
          autoComplete="off"
          role="combobox"
          aria-expanded={showDropdown}
          aria-controls="location-search-results"
          aria-autocomplete="list"
          className="pl-9 pr-9"
        />
        {query ? (
          <button
            type="button"
            onClick={handleClear}
            aria-label={t.common.clear}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        ) : null}
      </div>

      {showDropdown ? (
        <div
          id="location-search-results"
          role="listbox"
          className="absolute left-0 right-0 z-30 mt-1 max-h-64 overflow-y-auto rounded-lg border border-border bg-popover p-1 shadow-lg"
        >
          {isLoading ? (
            <div className="flex items-center gap-2 px-3 py-3 text-xs text-muted-foreground">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-accent" aria-hidden="true" />
              <span>{t.search.locationSearching}</span>
            </div>
          ) : null}

          {!isLoading && error ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md bg-red-50 px-3 py-2.5 text-xs text-red-800"
            >
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <div>
                <div className="font-semibold">{t.search.locationErrorTitle}</div>
                <div className="mt-0.5 text-[11px]">{error}</div>
              </div>
            </div>
          ) : null}

          {!isLoading && !error && hasSearched && results.length === 0 ? (
            <div className="px-3 py-3 text-xs text-muted-foreground">
              {t.search.locationNoResults}
            </div>
          ) : null}

          {!isLoading &&
            !error &&
            results.map((item) => (
              <button
                key={item.id}
                type="button"
                role="option"
                aria-selected="false"
                onClick={() => handleSelect(item)}
                className="flex w-full items-start gap-2.5 rounded-md px-2.5 py-2 text-left transition-colors hover:bg-muted focus-visible:bg-muted focus-visible:outline-none cursor-pointer"
              >
                <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
                <div className="min-w-0">
                  <div className="truncate text-xs font-medium text-foreground">
                    {item.label}
                  </div>
                  {item.secondaryLabel ? (
                    <div className="truncate text-[11px] text-muted-foreground">
                      {item.secondaryLabel}
                    </div>
                  ) : null}
                </div>
              </button>
            ))}
        </div>
      ) : null}

      <p className="text-[11px] text-muted-foreground">
        {t.search.locationHelper} ({providerAttribution})
      </p>
    </div>
  );
}
