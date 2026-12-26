"use client";

import React from "react";
import Link from "next/link";
import {
  ArrowRight,
  Bookmark,
  FileBarChart2,
  History,
  Target,
  TrendingUp,
  Users,
  type LucideIcon,
} from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useLanguage } from "@/hooks/use-language";
import type { TranslationDictionary } from "@/types/i18n";

type ModuleKey = keyof TranslationDictionary["modules"];

const MODULE_ICONS: Record<ModuleKey, LucideIcon> = {
  searchHistory: History,
  marketDemand: TrendingUp,
  opportunities: Target,
  savedProspects: Bookmark,
  crm: Users,
  reports: FileBarChart2,
};

interface ModuleEmptyViewProps {
  moduleKey: ModuleKey;
}

export function ModuleEmptyView({ moduleKey }: ModuleEmptyViewProps) {
  const { t } = useLanguage();
  const content = t.modules[moduleKey];
  const Icon = MODULE_ICONS[moduleKey];

  return (
    <div className="space-y-6">
      <PageHeader
        title={content.title}
        subtitle={content.subtitle}
        badge={<Badge variant="outline">{t.common.awaitingBackend}</Badge>}
        actions={
          <Button asChild>
            <Link href="/new-search">
              <span>{t.common.startNewSearch}</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </Button>
        }
      />

      <Card>
        <CardContent className="p-6">
          <EmptyState
            icon={Icon}
            title={content.emptyTitle}
            description={content.emptyDesc}
            action={
              <div className="flex flex-wrap items-center justify-center gap-2">
                <Button asChild>
                  <Link href="/new-search">{t.common.startNewSearch}</Link>
                </Button>
                <Button asChild variant="outline">
                  <Link href="/settings">{t.common.openSettings}</Link>
                </Button>
              </div>
            }
          />
        </CardContent>
      </Card>
    </div>
  );
}
