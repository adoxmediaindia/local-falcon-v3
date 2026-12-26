"use client";

import React, { useState } from "react";
import { Minus, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import { MAP_CONFIG } from "@/config/map";
import { useLanguage } from "@/hooks/use-language";
import { clampRadiusKm, formatAreaKm2 } from "@/lib/geo";

interface RadiusControlProps {
  value: number;
  areaKm2: number;
  onChange: (nextKm: number) => void;
  disabled?: boolean;
}

export function RadiusControl({
  value,
  areaKm2,
  onChange,
  disabled = false,
}: RadiusControlProps) {
  const { t } = useLanguage();
  const [draftInput, setDraftInput] = useState<string | null>(null);
  const [rangeError, setRangeError] = useState<string | null>(null);

  const displayValue = draftInput ?? String(value);

  const handleDecrement = () => {
    setDraftInput(null);
    setRangeError(null);
    onChange(clampRadiusKm(value - MAP_CONFIG.radiusStepKm));
  };

  const handleIncrement = () => {
    setDraftInput(null);
    setRangeError(null);
    onChange(clampRadiusKm(value + MAP_CONFIG.radiusStepKm));
  };

  const handleInputChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const raw = event.target.value;
    setDraftInput(raw);

    if (raw.trim() === "") {
      setRangeError(t.search.radiusRangeError);
      return;
    }

    const parsed = Number(raw);
    if (!Number.isFinite(parsed)) {
      setRangeError(t.search.radiusRangeError);
      return;
    }

    if (parsed < MAP_CONFIG.minRadiusKm || parsed > MAP_CONFIG.maxRadiusKm) {
      setRangeError(t.search.radiusRangeError);
      return;
    }

    setRangeError(null);
    onChange(Math.round(parsed));
  };

  const handleInputBlur = () => {
    if (draftInput === null) return;
    const parsed = Number(draftInput);
    if (!Number.isFinite(parsed) || draftInput.trim() === "") {
      setDraftInput(null);
      setRangeError(null);
      return;
    }
    const clamped = clampRadiusKm(parsed);
    setDraftInput(null);
    setRangeError(null);
    if (clamped !== value) {
      onChange(clamped);
    }
  };

  return (
    <div className="space-y-3 rounded-xl border border-border bg-muted/30 p-3.5">
      <div className="flex items-center justify-between gap-2">
        <Label htmlFor="radius-numeric-input">{t.search.radiusLabel}</Label>
        <span className="text-xs font-semibold text-primary tabular-nums">
          {value} {t.common.km}
          <span className="ml-1.5 font-normal text-muted-foreground">
            (≈ {formatAreaKm2(areaKm2)} {t.common.kmSq})
          </span>
        </span>
      </div>

      {/* Synchronized slider */}
      <Slider
        value={[value]}
        min={MAP_CONFIG.minRadiusKm}
        max={MAP_CONFIG.maxRadiusKm}
        step={MAP_CONFIG.radiusStepKm}
        disabled={disabled}
        aria-label={t.search.radiusLabel}
        onValueChange={([next]) => {
          if (typeof next === "number") {
            setDraftInput(null);
            setRangeError(null);
            onChange(clampRadiusKm(next));
          }
        }}
      />

      {/* Scale labels + +/- + numeric input */}
      <div className="flex items-center justify-between text-[10px] font-medium text-muted-foreground">
        <span>
          {MAP_CONFIG.minRadiusKm} {t.common.km}
        </span>
        <span>
          {MAP_CONFIG.maxRadiusKm} {t.common.km}
        </span>
      </div>

      <div className="flex items-center gap-2">
        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={handleDecrement}
          disabled={disabled || value <= MAP_CONFIG.minRadiusKm}
          aria-label={t.search.radiusDecrease}
        >
          <Minus className="h-4 w-4" aria-hidden="true" />
        </Button>

        <div className="relative flex-1">
          <Input
            id="radius-numeric-input"
            type="number"
            inputMode="numeric"
            min={MAP_CONFIG.minRadiusKm}
            max={MAP_CONFIG.maxRadiusKm}
            step={1}
            value={displayValue}
            onChange={handleInputChange}
            onBlur={handleInputBlur}
            disabled={disabled}
            aria-label={t.search.radiusInputLabel}
            aria-invalid={Boolean(rangeError)}
            className="pr-10 text-center font-semibold tabular-nums"
          />
          <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs font-medium text-muted-foreground">
            {t.common.km}
          </span>
        </div>

        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={handleIncrement}
          disabled={disabled || value >= MAP_CONFIG.maxRadiusKm}
          aria-label={t.search.radiusIncrease}
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
        </Button>
      </div>

      {rangeError ? (
        <p role="alert" className="text-[11px] font-medium text-red-700">
          {rangeError}
        </p>
      ) : null}
    </div>
  );
}
