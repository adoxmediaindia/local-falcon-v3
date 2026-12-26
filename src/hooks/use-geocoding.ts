"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { geocodingProvider, type GeocodingResult } from "@/services/geocoding";
import type { Locale } from "@/types/i18n";

interface UseGeocodingState {
  results: GeocodingResult[];
  isLoading: boolean;
  error: string | null;
  hasSearched: boolean;
  searchedQuery: string;
}

const INITIAL_STATE: UseGeocodingState = {
  results: [],
  isLoading: false,
  error: null,
  hasSearched: false,
  searchedQuery: "",
};

export function useGeocoding(query: string, language: Locale) {
  const [state, setState] = useState<UseGeocodingState>(INITIAL_STATE);
  const abortRef = useRef<AbortController | null>(null);
  const trimmedQuery = query.trim();

  const runSearch = useCallback(
    async (rawQuery: string) => {
      const trimmed = rawQuery.trim();
      abortRef.current?.abort();

      if (trimmed.length < 2) {
        setState(INITIAL_STATE);
        return;
      }

      const controller = new AbortController();
      abortRef.current = controller;

      setState({
        results: [],
        isLoading: true,
        error: null,
        hasSearched: false,
        searchedQuery: trimmed,
      });

      try {
        const items = await geocodingProvider.search(trimmed, {
          limit: 6,
          language,
          signal: controller.signal,
        });

        if (controller.signal.aborted) return;

        setState({
          results: items,
          isLoading: false,
          error: null,
          hasSearched: true,
          searchedQuery: trimmed,
        });
      } catch (err) {
        if (controller.signal.aborted) return;
        const message =
          err instanceof Error ? err.message : "Unable to reach geocoding provider.";
        setState({
          results: [],
          isLoading: false,
          error: message,
          hasSearched: true,
          searchedQuery: trimmed,
        });
      }
    },
    [language]
  );

  useEffect(() => {
    if (trimmedQuery.length < 2) {
      abortRef.current?.abort();
      return;
    }

    const timer = window.setTimeout(() => {
      void runSearch(trimmedQuery);
    }, 380);

    return () => {
      window.clearTimeout(timer);
    };
  }, [trimmedQuery, runSearch]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const clearResults = useCallback(() => {
    abortRef.current?.abort();
    setState(INITIAL_STATE);
  }, []);

  const isStale = trimmedQuery.length < 2 || state.searchedQuery !== trimmedQuery;

  return {
    results: isStale ? [] : state.results,
    isLoading: trimmedQuery.length >= 2 && (isStale || state.isLoading),
    error: isStale ? null : state.error,
    hasSearched: isStale ? false : state.hasSearched,
    runSearch,
    clearResults,
    providerAttribution: geocodingProvider.attribution,
    providerId: geocodingProvider.id,
  };
}
