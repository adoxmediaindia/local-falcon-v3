"use client";

import React from "react";
import { CircleDot, Info, Map } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useLanguage } from "@/hooks/use-language";
import { cn } from "@/lib/utils";
import type { AdministrativeLevel, TargetingScopeType } from "@/types/domain";

interface TargetingScopeControlProps {
  scope: TargetingScopeType;
  adminLevel: AdministrativeLevel;
  adminLocationName: string;
  adminLocationError?: string | null;
  onScopeChange: (scope: TargetingScopeType) => void;
  onAdminLevelChange: (level: AdministrativeLevel) => void;
  onAdminLocationNameChange: (name: string) => void;
}

export function TargetingScopeControl({
  scope,
  adminLevel,
  adminLocationName,
  adminLocationError = null,
  onScopeChange,
  onAdminLevelChange,
  onAdminLocationNameChange,
}: TargetingScopeControlProps) {
  const { t } = useLanguage();

  const adminLevels: Array<{ id: AdministrativeLevel; label: string }> = [
    { id: "district", label: t.search.adminDistrict },
    { id: "state", label: t.search.adminState },
    { id: "country", label: t.search.adminCountry },
  ];

  return (
    <div className="space-y-2.5">
      <Label>{t.search.targetingScopeLabel}</Label>
      <div
        role="radiogroup"
        aria-label={t.search.targetingScopeLabel}
        className="grid grid-cols-2 gap-2"
      >
        <button
          type="button"
          role="radio"
          aria-checked={scope === "radius"}
          onClick={() => onScopeChange("radius")}
          className={cn(
            "flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer",
            scope === "radius"
              ? "border-primary bg-primary text-primary-foreground"
              : "border-border bg-card text-foreground hover:bg-muted"
          )}
        >
          <CircleDot className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{t.search.scopeRadius}</span>
        </button>

        <button
          type="button"
          role="radio"
          aria-checked={scope === "administrative"}
          onClick={() => onScopeChange("administrative")}
          className={cn(
            "flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer",
            scope === "administrative"
              ? "border-primary bg-primary text-primary-foreground"
              : "border-border bg-card text-foreground hover:bg-muted"
          )}
        >
          <Map className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{t.search.scopeAdministrative}</span>
        </button>
      </div>

      {scope === "administrative" ? (
        <div className="space-y-3 rounded-lg border border-blue-200 bg-accent-soft p-3">
          <div className="flex items-start gap-2">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
            <div className="space-y-0.5">
              <p className="text-xs font-semibold text-primary">
                {t.search.adminScopeNoticeTitle}
              </p>
              <p className="text-[11px] leading-relaxed text-slate-700">
                {t.search.adminScopeNoticeDesc}
              </p>
            </div>
          </div>

          <div className="space-y-1.5">
            <span className="block text-[11px] font-semibold text-primary">
              {t.search.adminLevelLabel}
            </span>
            <div className="grid grid-cols-3 gap-1.5">
              {adminLevels.map((lvl) => (
                <button
                  key={lvl.id}
                  type="button"
                  onClick={() => onAdminLevelChange(lvl.id)}
                  aria-pressed={adminLevel === lvl.id}
                  className={cn(
                    "rounded-md border px-2 py-1.5 text-[11px] font-medium transition-colors cursor-pointer",
                    adminLevel === lvl.id
                      ? "border-accent bg-accent text-white"
                      : "border-blue-200 bg-white text-primary hover:bg-blue-50"
                  )}
                >
                  {lvl.label}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="admin-location-name-input" className="text-primary">
              {t.search.adminNameLabel}
            </Label>
            <Input
              id="admin-location-name-input"
              type="text"
              value={adminLocationName}
              onChange={(e) => onAdminLocationNameChange(e.target.value)}
              placeholder={
                adminLevel === "country" ? "India" : t.search.adminNamePlaceholder
              }
              aria-invalid={Boolean(adminLocationError)}
              className="bg-white"
            />
            {adminLocationError ? (
              <p role="alert" className="text-[11px] font-medium text-red-700">
                {adminLocationError}
              </p>
            ) : (
              <p className="text-[11px] text-slate-600">{t.search.adminNameHelper}</p>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
