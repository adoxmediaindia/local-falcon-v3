import type { Metadata } from "next";
import React, { Suspense } from "react";
import { Loader2 } from "lucide-react";
import { SearchHistoryView } from "@/features/search/search-history-view";

export const metadata: Metadata = {
  title: "Search History — LOCAL FALCON V3",
};

export default function SearchHistoryPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-accent" aria-hidden="true" />
        </div>
      }
    >
      <SearchHistoryView />
    </Suspense>
  );
}
