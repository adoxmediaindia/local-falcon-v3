import type { TranslationDictionary } from "@/types/i18n";

export type NavIconKey =
  | "LayoutDashboard"
  | "Globe2"
  | "Search"
  | "History"
  | "TrendingUp"
  | "Target"
  | "Bookmark"
  | "Users"
  | "FileBarChart2"
  | "Settings";

export interface NavItemConfig {
  id: string;
  href: string;
  labelKey: keyof TranslationDictionary["nav"];
  icon: NavIconKey;
}

export const NAVIGATION_ITEMS: readonly NavItemConfig[] = [
  {
    id: "overview",
    href: "/",
    labelKey: "overview",
    icon: "LayoutDashboard",
  },
  {
    id: "market-opportunity",
    href: "/market-opportunity",
    labelKey: "marketOpportunity",
    icon: "Globe2",
  },
  {
    id: "new-search",
    href: "/new-search",
    labelKey: "newSearch",
    icon: "Search",
  },
  {
    id: "search-history",
    href: "/search-history",
    labelKey: "searchHistory",
    icon: "History",
  },
  {
    id: "market-demand",
    href: "/market-demand",
    labelKey: "marketDemand",
    icon: "TrendingUp",
  },
  {
    id: "opportunities",
    href: "/opportunities",
    labelKey: "opportunities",
    icon: "Target",
  },
  {
    id: "saved-prospects",
    href: "/saved-prospects",
    labelKey: "savedProspects",
    icon: "Bookmark",
  },
  {
    id: "crm",
    href: "/crm",
    labelKey: "crm",
    icon: "Users",
  },
  {
    id: "reports",
    href: "/reports",
    labelKey: "reports",
    icon: "FileBarChart2",
  },
  {
    id: "settings",
    href: "/settings",
    labelKey: "settings",
    icon: "Settings",
  },
] as const;
