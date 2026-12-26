"use client";

import React from "react";
import { Building2, Sparkles, UserCheck } from "lucide-react";
import { Label } from "@/components/ui/label";
import { useLanguage } from "@/hooks/use-language";
import { cn } from "@/lib/utils";
import type { BusinessMode } from "@/types/domain";

interface BusinessModeToggleProps {
  value: BusinessMode;
  onChange: (value: BusinessMode) => void;
}

export function BusinessModeToggle({ value, onChange }: BusinessModeToggleProps) {
  const { t } = useLanguage();

  const options: Array<{
    id: BusinessMode;
    label: string;
    desc: string;
    icon: React.ComponentType<{ className?: string }>;
  }> = [
    { id: "auto", label: t.search.modeAuto, desc: t.search.modeAutoDesc, icon: Sparkles },
    { id: "b2b", label: t.search.modeB2B, desc: t.search.modeB2BDesc, icon: Building2 },
    { id: "b2c", label: t.search.modeB2C, desc: t.search.modeB2CDesc, icon: UserCheck },
  ];

  return (
    <div className="space-y-2">
      <Label>{t.search.modeLabel}</Label>
      <div
        role="radiogroup"
        aria-label={t.search.modeLabel}
        className="grid grid-cols-3 gap-2"
      >
        {options.map((option) => {
          const Icon = option.icon;
          const selected = value === option.id;
          return (
            <button
              key={option.id}
              type="button"
              role="radio"
              aria-checked={selected}
              onClick={() => onChange(option.id)}
              className={cn(
                "flex flex-col items-start rounded-lg border p-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer",
                selected
                  ? "border-primary bg-primary text-primary-foreground shadow-xs"
                  : "border-border bg-card text-foreground hover:bg-muted"
              )}
            >
              <div className="flex items-center gap-1.5 text-xs font-semibold">
                <Icon
                  className={cn(
                    "h-3.5 w-3.5",
                    selected ? "text-blue-200" : "text-primary"
                  )}
                />
                <span>{option.label}</span>
              </div>
              <span
                className={cn(
                  "mt-1 text-[10px] leading-tight",
                  selected ? "text-slate-200" : "text-muted-foreground"
                )}
              >
                {option.desc}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
