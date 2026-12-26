"use client";

import React, { useEffect } from "react";
import { ErrorState } from "@/components/common/error-state";
import { useLanguage } from "@/hooks/use-language";

export default function ErrorBoundaryPage({
  error,
  retry,
}: {
  error: unknown;
  retry: () => void;
}) {
  const { t } = useLanguage();

  useEffect(() => {
    console.error(error);
  }, [error]);

  const detail =
    error instanceof Error && error.message ? error.message : t.errors.genericDesc;

  return (
    <div className="mx-auto max-w-2xl py-12">
      <ErrorState
        title={t.errors.genericTitle}
        description={detail}
        onRetry={retry}
        retryLabel={t.common.retry}
      />
    </div>
  );
}
