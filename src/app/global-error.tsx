"use client";

import React from "react";

export default function GlobalError({
  retry,
}: {
  error: unknown;
  retry: () => void;
}) {
  return (
    <html lang="en">
      <body className="flex min-h-screen items-center justify-center bg-[#f5f7fb] p-6 font-sans text-[#0b1a33]">
        <div className="max-w-md rounded-xl border border-slate-200 bg-white p-6 text-center shadow-sm">
          <h2 className="text-lg font-semibold">Something went wrong</h2>
          <p className="mt-2 text-sm text-slate-600">
            An unexpected application error occurred in LOCAL FALCON V3.
          </p>
          <button
            type="button"
            onClick={() => retry()}
            className="mt-5 inline-flex items-center justify-center rounded-lg bg-[#0f2547] px-4 py-2 text-sm font-medium text-white hover:bg-[#173566] cursor-pointer"
          >
            Try again
          </button>
        </div>
      </body>
    </html>
  );
}
